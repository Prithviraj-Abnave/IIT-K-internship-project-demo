from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select

from app.models.workspace import Branch, Revision
from app.schemas.workspace import ClauseItem, PresenceMemberOut, RecoveryResolveIn, RevisionOut
from app.services.base_service import (
    BaseWorkspaceService,
    clauses_from_revision,
    clauses_to_dicts,
    new_id,
)
from app.services.collab_engine import merge_offline_draft
from app.services.document_utils import dump_content_json
from app.services.merge_engine import compute_clauses_hash
from app.services.presence import presence_hub


class CollabService(BaseWorkspaceService):
    """Real-time participant presence and non-destructive 3-way offline recovery."""

    def get_case_presence(
        self, user_id: Optional[str], case_id: str, authorization: Optional[str] = None
    ) -> list[PresenceMemberOut]:
        from app.models.workspace import CaseMembership, User

        self._require_case_access(user_id, case_id, authorization=authorization)
        online_map = {m["user_id"]: m for m in presence_hub.get_online_members(case_id)}
        members_stmt = (
            select(CaseMembership, User)
            .join(User, User.id == CaseMembership.user_id)
            .where(CaseMembership.case_id == case_id, CaseMembership.invitation_status == "accepted")
            .order_by(User.id)
        )
        now = datetime.now(timezone.utc)
        result: list[PresenceMemberOut] = []
        for cm, u in self.db.execute(members_stmt).all():
            live = online_map.get(u.id)
            result.append(
                PresenceMemberOut(
                    user_id=u.id,
                    full_name=u.full_name,
                    role=cm.role,
                    status=live["status"] if live else "offline",
                    last_seen=datetime.fromisoformat(live["last_seen"]) if live else now,
                    active_document_id=live.get("active_document_id") if live else None,
                )
            )
        return result

    def resolve_offline_recovery(
        self,
        user_id: Optional[str],
        case_id: str,
        payload: RecoveryResolveIn,
        authorization: Optional[str] = None,
    ) -> RevisionOut:
        actor, case, _ = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        branch = self.db.scalar(
            select(Branch).where(Branch.id == payload.branch_id, Branch.case_id == case_id)
        )
        if not branch:
            raise HTTPException(status_code=404, detail="Branch not found in case.")

        if payload.resolution == "accept_server":
            head_rev = self.db.get(Revision, branch.head_revision_id) if branch.head_revision_id else None
            if not head_rev:
                raise HTTPException(status_code=404, detail="Server head revision not found.")
            self._log_event(
                firm_id=case.firm_id,
                case_id=case_id,
                actor_user_id=actor.id,
                event_type="recovery_accepted_server",
                summary=f"Discarded offline local draft and accepted server revision {head_rev.id}.",
            )
            self.db.commit()
            return RevisionOut(
                id=head_rev.id,
                revision_uid=head_rev.revision_uid,
                branch_id=head_rev.branch_id,
                parent_revision_id=head_rev.parent_revision_id,
                base_revision_id=head_rev.base_revision_id,
                author_user_id=head_rev.author_user_id,
                author_name=actor.full_name,
                summary=head_rev.summary,
                request_id=head_rev.request_id,
                clauses=clauses_from_revision(head_rev),
                created_at=head_rev.created_at,
            )

        if payload.resolution == "create_recovery_branch":
            import uuid
            rec_name = (payload.recovery_branch_name or f"recovery/{actor.id.lower()}-{uuid.uuid4().hex[:4]}").strip()
            rec_branch = Branch(
                id=new_id("BR"),
                case_id=case_id,
                document_id=branch.document_id,
                name=rec_name,
                is_default=False,
            )
            self.db.add(rec_branch)
            self.db.flush()
            c_dicts = clauses_to_dicts(payload.local_clauses)
            rev = Revision(
                id=new_id("REV"),
                branch_id=rec_branch.id,
                parent_revision_id=payload.base_revision_id or branch.head_revision_id,
                base_revision_id=payload.base_revision_id or branch.head_revision_id,
                author_user_id=actor.id,
                summary=payload.summary or f"Offline draft recovered into branch '{rec_name}'",
                content_json=dump_content_json(c_dicts),
                content_hash=compute_clauses_hash(c_dicts),
            )
            self.db.add(rev)
            self.db.flush()
            rec_branch.head_revision_id = rev.id
            self._log_event(
                firm_id=case.firm_id,
                case_id=case_id,
                actor_user_id=actor.id,
                event_type="recovery_branch_created",
                summary=f"Created offline recovery branch '{rec_name}' (rev {rev.id}).",
            )
            self.db.commit()
            return RevisionOut(
                id=rev.id,
                revision_uid=rev.revision_uid,
                branch_id=rev.branch_id,
                parent_revision_id=rev.parent_revision_id,
                base_revision_id=rev.base_revision_id,
                author_user_id=rev.author_user_id,
                author_name=actor.full_name,
                summary=rev.summary,
                request_id=rev.request_id,
                clauses=payload.local_clauses,
                created_at=rev.created_at,
            )

        if payload.resolution == "smart_merge":
            base_rev = self.db.get(Revision, payload.base_revision_id) if payload.base_revision_id else None
            server_rev = self.db.get(Revision, branch.head_revision_id) if branch.head_revision_id else None
            base_dicts = [c.model_dump() for c in clauses_from_revision(base_rev)]
            server_dicts = [c.model_dump() for c in clauses_from_revision(server_rev)]
            local_dicts = clauses_to_dicts(payload.local_clauses)

            merged = merge_offline_draft(base_dicts, local_dicts, server_dicts)
            resolutions = payload.resolutions or {}

            if merged["has_conflicts"]:
                unresolved = [c for c in merged["conflicts"] if c["clause_id"] not in resolutions]
                if unresolved:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail={
                            "message": "Offline edits conflict on the same sentence/clause; resolve conflicts without discarding work.",
                            "conflicts": unresolved,
                        },
                    )
                # Apply explicit user resolutions
                final_clauses = []
                for cl in merged["merged_clauses"]:
                    if cl["id"] in resolutions:
                        final_clauses.append({**cl, "text": resolutions[cl["id"]]})
                    else:
                        final_clauses.append(cl)
                # Add any conflicted clauses not in merged_clauses
                existing_ids = {c["id"] for c in final_clauses}
                for conf in merged["conflicts"]:
                    if conf["clause_id"] not in existing_ids:
                        final_clauses.append(
                            {
                                "id": conf["clause_id"],
                                "heading": conf["heading"],
                                "text": resolutions[conf["clause_id"]],
                                "source_ref": "Offline conflict resolved",
                            }
                        )
            else:
                final_clauses = merged["merged_clauses"]

            rev = Revision(
                id=new_id("REV"),
                branch_id=branch.id,
                parent_revision_id=branch.head_revision_id,
                base_revision_id=payload.base_revision_id or branch.head_revision_id,
                author_user_id=actor.id,
                summary=payload.summary or f"Smart-merged offline edits onto '{branch.name}'",
                content_json=dump_content_json(final_clauses),
                content_hash=compute_clauses_hash(final_clauses),
            )
            self.db.add(rev)
            self.db.flush()
            branch.head_revision_id = rev.id
            self._log_event(
                firm_id=case.firm_id,
                case_id=case_id,
                actor_user_id=actor.id,
                event_type="recovery_smart_merged",
                summary=f"Smart-merged offline draft into revision {rev.id} on '{branch.name}'.",
            )
            self.db.commit()
            return RevisionOut(
                id=rev.id,
                revision_uid=rev.revision_uid,
                branch_id=rev.branch_id,
                parent_revision_id=rev.parent_revision_id,
                base_revision_id=rev.base_revision_id,
                author_user_id=rev.author_user_id,
                author_name=actor.full_name,
                summary=rev.summary,
                request_id=rev.request_id,
                clauses=[ClauseItem(**c) for c in final_clauses],
                created_at=rev.created_at,
            )

        # keep_local -> force save onto target branch
        c_dicts = clauses_to_dicts(payload.local_clauses)
        rev = Revision(
            id=new_id("REV"),
            branch_id=branch.id,
            parent_revision_id=branch.head_revision_id,
            base_revision_id=payload.base_revision_id or branch.head_revision_id,
            author_user_id=actor.id,
            summary=payload.summary or f"Synced offline local draft onto '{branch.name}'",
            content_json=dump_content_json(c_dicts),
            content_hash=compute_clauses_hash(c_dicts),
        )
        self.db.add(rev)
        self.db.flush()
        branch.head_revision_id = rev.id
        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="recovery_kept_local",
            summary=f"Synced offline draft as revision {rev.id} on '{branch.name}'.",
        )
        self.db.commit()
        return RevisionOut(
            id=rev.id,
            revision_uid=rev.revision_uid,
            branch_id=rev.branch_id,
            parent_revision_id=rev.parent_revision_id,
            base_revision_id=rev.base_revision_id,
            author_user_id=rev.author_user_id,
            author_name=actor.full_name,
            summary=rev.summary,
            request_id=rev.request_id,
            clauses=payload.local_clauses,
            created_at=rev.created_at,
        )
