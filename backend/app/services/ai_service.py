import hashlib
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.models.workspace import (
    AIRequest,
    AISuggestion,
    Branch,
    CaseContext,
    Revision,
)
from app.schemas.workspace import (
    AIActionIn,
    AIRequestCreateIn,
    AIRequestOut,
    AIStateOut,
    AISuggestionOut,
    CaseContextCreateIn,
    CaseContextOut,
    CaseContextUpdateItemIn,
    CaseSummaryOut,
    ClauseItem,
)
from app.services.base_service import (
    BaseWorkspaceService,
    clauses_to_dicts,
    new_id,
)
from app.services.document_utils import dump_content_json
from app.services.merge_engine import compute_clauses_hash


class AIService(BaseWorkspaceService):
    """Case-scoped AI suggestions, async states, service allowlist, and sourced context governance."""

    def _allowed_services(self) -> list[str]:
        return [s.strip() for s in settings.allowed_ai_services.split(",") if s.strip()]

    def _context_hash(self, case_id: str, legacy_instruction: Optional[str]) -> str:
        items = self.db.scalars(
            select(CaseContext)
            .where(CaseContext.case_id == case_id, CaseContext.is_active.is_(True))
            .order_by(CaseContext.id)
        ).all()
        parts = [f"{i.id}:{i.instruction_text}:{i.source_ref or ''}" for i in items]
        if legacy_instruction:
            parts.append(f"legacy:{legacy_instruction}")
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()

    def _flag_stale_context_requests(self, case_id: str) -> None:
        pending = self.db.scalars(
            select(AIRequest).where(
                AIRequest.case_id == case_id,
                AIRequest.status.in_(["queued", "running", "waiting_for_review", "proposed"]),
            )
        ).all()
        for req in pending:
            req.status = "context_changed"

    def _to_ai_out(
        self, req: AIRequest, current_head_id: Optional[str], current_ctx_hash: str
    ) -> AIRequestOut:
        is_stale = bool(
            req.base_revision_id and current_head_id and req.base_revision_id != current_head_id
        )
        context_changed = req.status == "context_changed" or (
            bool(req.context_snapshot_hash) and req.context_snapshot_hash != current_ctx_hash
        )
        return AIRequestOut(
            id=req.id,
            request_id=req.request_id,
            attempt_number=req.attempt_number,
            case_id=req.case_id,
            document_id=req.document_id,
            branch_id=req.branch_id,
            base_revision_id=req.base_revision_id,
            requested_by_user_id=req.requested_by_user_id,
            instruction=req.instruction,
            selection_text=req.selection_text,
            status=req.status,
            progress=getattr(req, "progress", 100),
            target_service=getattr(req, "target_service", "local-demo"),
            clause_id=getattr(req, "clause_id", None),
            error_message=getattr(req, "error_message", None),
            feedback=getattr(req, "feedback", None),
            is_stale=is_stale,
            context_changed=context_changed,
            suggestions=[
                AISuggestionOut(
                    id=s.id,
                    ai_request_id=s.ai_request_id,
                    proposed_text=s.proposed_text,
                    resolution_status=s.resolution_status,
                    applied_revision_id=s.applied_revision_id,
                )
                for s in req.suggestions
            ],
            created_at=req.created_at,
        )

    def get_ai_state(
        self, user_id: Optional[str], case_id: str, authorization: Optional[str] = None
    ) -> AIStateOut:
        _, case, _ = self._require_case_access(user_id, case_id, authorization=authorization)
        branches = self._get_case_branches(case_id)
        draft_branch = next((b for b in branches if not b.is_default), branches[0] if branches else None)
        branch_heads = {b.id: b.head_revision_id for b in branches}

        ctx_rows = self.db.scalars(
            select(CaseContext)
            .where(CaseContext.case_id == case_id, CaseContext.is_active.is_(True))
            .order_by(CaseContext.created_at.desc())
        ).all()
        ctx_hash = self._context_hash(case_id, case.context_instruction)

        reqs = self.db.scalars(
            select(AIRequest)
            .options(selectinload(AIRequest.suggestions))
            .where(AIRequest.case_id == case_id)
            .order_by(AIRequest.created_at.desc())
        ).all()

        return AIStateOut(
            case_id=case.id,
            context_instruction=case.context_instruction,
            contexts=[
                CaseContextOut(
                    id=c.id,
                    case_id=c.case_id,
                    title=c.title,
                    instruction_text=c.instruction_text,
                    source_document_id=c.source_document_id,
                    source_ref=c.source_ref,
                    is_active=c.is_active,
                    created_by_user_id=c.created_by_user_id,
                    created_at=c.created_at,
                )
                for c in ctx_rows
            ],
            allowed_services=self._allowed_services(),
            current_branch_id=draft_branch.id if draft_branch else None,
            current_head_revision_id=draft_branch.head_revision_id if draft_branch else None,
            requests=[
                self._to_ai_out(
                    r,
                    branch_heads.get(r.branch_id or "", draft_branch.head_revision_id if draft_branch else None),
                    ctx_hash,
                )
                for r in reqs
            ],
        )

    def update_case_context_instruction(
        self,
        user_id: Optional[str],
        case_id: str,
        instruction: Optional[str],
        authorization: Optional[str] = None,
    ) -> CaseSummaryOut:
        actor, case, membership = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        case.context_instruction = instruction.strip() if instruction and instruction.strip() else None
        self._flag_stale_context_requests(case_id)
        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="case_context_updated",
            summary="Updated private case AI context instruction; pending proposals flagged.",
        )
        self.db.commit()
        return CaseSummaryOut(
            id=case.id,
            firm_id=case.firm_id,
            firm_name=case.firm.name,
            client_id=case.client_id,
            client_name=case.client.name,
            title=case.title,
            status=case.status,
            is_restricted=case.is_restricted,
            user_role=membership.role,
            context_instruction=case.context_instruction,
        )

    def create_case_context(
        self,
        user_id: Optional[str],
        case_id: str,
        payload: CaseContextCreateIn,
        authorization: Optional[str] = None,
    ) -> CaseContextOut:
        actor, case, _ = self._require_case_access(
            user_id, case_id, {"partner", "editor"}, authorization=authorization
        )
        ctx = CaseContext(
            id=new_id("CTX"),
            case_id=case_id,
            title=payload.title.strip(),
            instruction_text=payload.instruction_text.strip(),
            source_document_id=payload.source_document_id,
            source_ref=payload.source_ref,
            is_active=True,
            created_by_user_id=actor.id,
        )
        self.db.add(ctx)
        self._flag_stale_context_requests(case_id)
        self._log_event(
            firm_id=case.firm_id,
            case_id=case_id,
            actor_user_id=actor.id,
            event_type="case_context_added",
            summary=f"Added sourced context '{ctx.title}'.",
        )
        self.db.commit()
        self.db.refresh(ctx)
        return CaseContextOut(
            id=ctx.id,
            case_id=ctx.case_id,
            title=ctx.title,
            instruction_text=ctx.instruction_text,
            source_document_id=ctx.source_document_id,
            source_ref=ctx.source_ref,
            is_active=ctx.is_active,
            created_by_user_id=ctx.created_by_user_id,
            created_at=ctx.created_at,
        )

    def update_case_context_item(
        self,
        user_id: Optional[str],
        context_id: str,
        payload: CaseContextUpdateItemIn,
        authorization: Optional[str] = None,
    ) -> CaseContextOut:
        ctx = self.db.get(CaseContext, context_id)
        if not ctx:
            raise HTTPException(status_code=404, detail="Case context item not found.")
        actor, case, _ = self._require_case_access(
            user_id, ctx.case_id, {"partner", "editor"}, authorization=authorization
        )
        if payload.title is not None:
            ctx.title = payload.title.strip()
        if payload.instruction_text is not None:
            ctx.instruction_text = payload.instruction_text.strip()
        if payload.source_ref is not None:
            ctx.source_ref = payload.source_ref.strip()
        if payload.is_active is not None:
            ctx.is_active = payload.is_active
        self._flag_stale_context_requests(case.id)
        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="case_context_modified",
            summary=f"Updated/deleted sourced context '{ctx.title}'; pending AI proposals flagged.",
        )
        self.db.commit()
        self.db.refresh(ctx)
        return CaseContextOut(
            id=ctx.id,
            case_id=ctx.case_id,
            title=ctx.title,
            instruction_text=ctx.instruction_text,
            source_document_id=ctx.source_document_id,
            source_ref=ctx.source_ref,
            is_active=ctx.is_active,
            created_by_user_id=ctx.created_by_user_id,
            created_at=ctx.created_at,
        )

    def _generate_local_rewrite(self, instruction: str, selection_text: str) -> str:
        cleaned = selection_text.strip()
        if "not exceed INR 3,000,000" in cleaned:
            return "The Seller's total liability under this agreement is limited to INR 3,000,000."
        if "shall not exceed" in cleaned:
            return cleaned.replace("shall not exceed", "is capped at")
        if "clearer" in instruction.lower() or "plain" in instruction.lower():
            return f"{cleaned} (Clarified per instruction: {instruction.strip()})"
        return f"[Revised per '{instruction.strip()}']: {cleaned}"

    def create_ai_request(
        self,
        user_id: Optional[str],
        payload: AIRequestCreateIn,
        authorization: Optional[str] = None,
    ) -> AIRequestOut:
        actor, case, _ = self._require_case_access(
            user_id, payload.case_id, {"partner", "editor"}, authorization=authorization
        )
        allowed = self._allowed_services()
        if payload.target_service not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"AI service '{payload.target_service}' is not authorized to receive case data. Allowed: {allowed}.",
            )

        branches = self._get_case_branches(case.id)
        branch = (
            next((b for b in branches if b.id == payload.branch_id), None)
            if payload.branch_id
            else next((b for b in branches if not b.is_default), branches[0] if branches else None)
        )
        base_rev_id = payload.base_revision_id or (branch.head_revision_id if branch else None)
        ctx_hash = self._context_hash(case.id, case.context_instruction)

        if payload.simulate_mode == "fail":
            initial_status = "failed"
            progress = 100
            err_msg = "Simulated AI service failure."
        elif payload.simulate_mode == "delay":
            initial_status = "queued"
            progress = 25
            err_msg = None
        else:
            initial_status = "waiting_for_review"
            progress = 100
            err_msg = None

        req_id = new_id("req")
        ai_req = AIRequest(
            id=new_id("AIREQ"),
            request_id=req_id,
            attempt_number=1,
            case_id=case.id,
            document_id=payload.document_id,
            branch_id=branch.id if branch else None,
            base_revision_id=base_rev_id,
            requested_by_user_id=actor.id,
            instruction=payload.instruction.strip(),
            selection_text=payload.selection_text.strip(),
            status=initial_status,
            progress=progress,
            target_service=payload.target_service,
            context_snapshot_hash=ctx_hash,
            clause_id=payload.clause_id,
            error_message=err_msg,
        )
        self.db.add(ai_req)
        self.db.flush()

        if payload.simulate_mode == "normal":
            proposed = self._generate_local_rewrite(ai_req.instruction, ai_req.selection_text)
            self.db.add(
                AISuggestion(
                    id=new_id("AISUG"),
                    ai_request_id=ai_req.id,
                    proposed_text=proposed,
                    resolution_status="pending",
                )
            )

        self._log_event(
            firm_id=case.firm_id,
            case_id=case.id,
            actor_user_id=actor.id,
            event_type="ai_rewrite_requested",
            summary=f"AI rewrite attempt 1 ({ai_req.status}) on base revision {base_rev_id}.",
            request_id=req_id,
        )
        self.db.commit()
        self.db.expire_all()
        loaded = self.db.scalar(
            select(AIRequest).options(selectinload(AIRequest.suggestions)).where(AIRequest.id == ai_req.id)
        )
        return self._to_ai_out(loaded, branch.head_revision_id if branch else None, ctx_hash)

    def handle_ai_action(
        self,
        user_id: Optional[str],
        ai_request_id: str,
        payload: AIActionIn,
        authorization: Optional[str] = None,
    ) -> AIRequestOut:
        ai_req = self.db.scalar(
            select(AIRequest).options(selectinload(AIRequest.suggestions)).where(AIRequest.id == ai_request_id)
        )
        if not ai_req:
            raise HTTPException(status_code=404, detail="AI request not found.")
        actor, case, _ = self._require_case_access(
            user_id, ai_req.case_id, {"partner", "editor"}, authorization=authorization
        )

        branch = self.db.get(Branch, ai_req.branch_id) if ai_req.branch_id else None
        current_head_id = branch.head_revision_id if branch else None
        ctx_hash = self._context_hash(case.id, case.context_instruction)
        suggestion = ai_req.suggestions[0] if ai_req.suggestions else None

        if payload.action == "deliver":
            # Check attempt isolation: if a newer attempt exists, reject/ignore old reply
            newer_attempt = self.db.scalar(
                select(AIRequest).where(
                    AIRequest.request_id == ai_req.request_id,
                    AIRequest.attempt_number > ai_req.attempt_number,
                )
            )
            if newer_attempt:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Ignored stale reply for attempt {ai_req.attempt_number}; attempt {newer_attempt.attempt_number} is active.",
                )
            if payload.attempt_number is not None and payload.attempt_number != ai_req.attempt_number:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Attempt number mismatch; old reply ignored.",
                )
            if ai_req.status == "cancelled":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Request was cancelled; late reply cannot modify the draft.",
                )
            if suggestion:
                # Duplicate delivery idempotency: do not duplicate suggestion
                return self._to_ai_out(ai_req, current_head_id, ctx_hash)

            proposed = payload.proposed_text or self._generate_local_rewrite(
                ai_req.instruction, ai_req.selection_text
            )
            self.db.add(
                AISuggestion(
                    id=new_id("AISUG"),
                    ai_request_id=ai_req.id,
                    proposed_text=proposed,
                    resolution_status="pending",
                )
            )
            ai_req.progress = 100
            if ai_req.status != "context_changed":
                ai_req.status = "waiting_for_review"
            self.db.commit()

        elif payload.action == "feedback":
            ai_req.feedback = (payload.feedback or "").strip()
            self.db.commit()

        elif payload.action == "cancel":
            ai_req.status = "cancelled"
            if suggestion:
                suggestion.resolution_status = "cancelled"
            self._log_event(
                firm_id=case.firm_id,
                case_id=case.id,
                actor_user_id=actor.id,
                event_type="ai_rewrite_cancelled",
                summary=f"Cancelled AI request {ai_req.request_id} (attempt {ai_req.attempt_number}).",
                request_id=ai_req.request_id,
            )
            self.db.commit()

        elif payload.action == "reject":
            ai_req.status = "rejected"
            if suggestion:
                suggestion.resolution_status = "rejected"
            self._log_event(
                firm_id=case.firm_id,
                case_id=case.id,
                actor_user_id=actor.id,
                event_type="ai_rewrite_rejected",
                summary=f"Rejected AI suggestion on request {ai_req.request_id}.",
                request_id=ai_req.request_id,
            )
            self.db.commit()

        elif payload.action == "retry":
            max_attempt = max(
                self.db.scalars(
                    select(AIRequest.attempt_number).where(AIRequest.request_id == ai_req.request_id)
                ).all()
                or [ai_req.attempt_number]
            )
            new_attempt = max_attempt + 1
            new_req = AIRequest(
                id=new_id("AIREQ"),
                request_id=ai_req.request_id,
                attempt_number=new_attempt,
                case_id=ai_req.case_id,
                document_id=ai_req.document_id,
                branch_id=ai_req.branch_id,
                base_revision_id=current_head_id or ai_req.base_revision_id,
                requested_by_user_id=actor.id,
                instruction=ai_req.instruction,
                selection_text=ai_req.selection_text,
                status="waiting_for_review",
                progress=100,
                target_service=ai_req.target_service,
                context_snapshot_hash=ctx_hash,
                clause_id=ai_req.clause_id,
            )
            self.db.add(new_req)
            self.db.flush()
            self.db.add(
                AISuggestion(
                    id=new_id("AISUG"),
                    ai_request_id=new_req.id,
                    proposed_text=self._generate_local_rewrite(new_req.instruction, new_req.selection_text),
                    resolution_status="pending",
                )
            )
            self._log_event(
                firm_id=case.firm_id,
                case_id=case.id,
                actor_user_id=actor.id,
                event_type="ai_rewrite_retried",
                summary=f"Retried AI request {new_req.request_id} as attempt {new_attempt}.",
                request_id=new_req.request_id,
            )
            self.db.commit()
            loaded_new = self.db.scalar(
                select(AIRequest).options(selectinload(AIRequest.suggestions)).where(AIRequest.id == new_req.id)
            )
            return self._to_ai_out(loaded_new, current_head_id, ctx_hash)

        elif payload.action == "accept":
            if ai_req.status == "cancelled":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Cannot accept a cancelled AI request.",
                )
            if ai_req.status == "context_changed" or (
                ai_req.context_snapshot_hash and ai_req.context_snapshot_hash != ctx_hash
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Case context instruction changed after this proposal was generated. Retry to create a fresh proposal.",
                )
            if suggestion and suggestion.resolution_status == "accepted":
                return self._to_ai_out(ai_req, current_head_id, ctx_hash)
            if ai_req.base_revision_id and current_head_id and ai_req.base_revision_id != current_head_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Stale AI proposal: created against {ai_req.base_revision_id}, "
                        f"but branch head is now {current_head_id}."
                    ),
                )
            if not suggestion or not branch:
                raise HTTPException(status_code=400, detail="No suggestion or target branch available.")

            clauses = self._resolve_branch_clauses(case.id, branch)
            target_cid = payload.clause_id or ai_req.clause_id
            updated_clauses: list[ClauseItem] = []
            replaced = False
            for c in clauses:
                if (target_cid and c.id == target_cid and ai_req.selection_text in c.text) or (
                    not target_cid and ai_req.selection_text in c.text
                ):
                    new_text = c.text.replace(ai_req.selection_text, suggestion.proposed_text)
                    updated_clauses.append(
                        ClauseItem(
                            id=c.id,
                            heading=c.heading,
                            text=new_text,
                            source_ref=c.source_ref,
                            style=c.style,
                            runs=c.runs,
                            blocks=c.blocks,
                        )
                    )
                    replaced = True
                else:
                    updated_clauses.append(c)

            if not replaced:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Selected text was modified or removed in the current draft. Cannot apply outdated AI suggestion.",
                )

            c_dicts = clauses_to_dicts(updated_clauses)
            rev = Revision(
                id=new_id("REV"),
                branch_id=branch.id,
                parent_revision_id=branch.head_revision_id,
                base_revision_id=branch.head_revision_id,
                author_user_id=actor.id,
                summary=f"Applied AI rewrite ({ai_req.request_id} attempt {ai_req.attempt_number})",
                request_id=f"{ai_req.request_id}-att-{ai_req.attempt_number}",
                content_json=dump_content_json(c_dicts),
                content_hash=compute_clauses_hash(c_dicts),
            )
            self.db.add(rev)
            self.db.flush()
            branch.head_revision_id = rev.id
            suggestion.resolution_status = "accepted"
            suggestion.applied_revision_id = rev.id
            ai_req.status = "completed"

            self._log_event(
                firm_id=case.firm_id,
                case_id=case.id,
                actor_user_id=actor.id,
                event_type="ai_rewrite_accepted",
                summary=f"Accepted AI rewrite {ai_req.request_id} -> saved revision {rev.id}.",
                request_id=ai_req.request_id,
            )
            self.db.commit()

        elif payload.action == "undo":
            if not suggestion or suggestion.resolution_status != "accepted" or not branch:
                ai_req.status = "waiting_for_review"
                if suggestion:
                    suggestion.resolution_status = "pending"
                self.db.commit()
            else:
                applied_rev = (
                    self.db.get(Revision, suggestion.applied_revision_id)
                    if suggestion.applied_revision_id
                    else None
                )
                if applied_rev and applied_rev.parent_revision_id:
                    parent_rev = self.db.get(Revision, applied_rev.parent_revision_id)
                    revert_rev = Revision(
                        id=new_id("REV"),
                        branch_id=branch.id,
                        parent_revision_id=branch.head_revision_id,
                        base_revision_id=branch.head_revision_id,
                        author_user_id=actor.id,
                        summary=f"Undo AI rewrite ({ai_req.request_id})",
                        content_json=parent_rev.content_json if parent_rev else None,
                        content_hash=parent_rev.content_hash if parent_rev else None,
                    )
                    self.db.add(revert_rev)
                    self.db.flush()
                    branch.head_revision_id = revert_rev.id
                suggestion.resolution_status = "undone"
                ai_req.status = "undone"
                self._log_event(
                    firm_id=case.firm_id,
                    case_id=case.id,
                    actor_user_id=actor.id,
                    event_type="ai_rewrite_undone",
                    summary=f"Undid AI rewrite {ai_req.request_id}.",
                    request_id=ai_req.request_id,
                )
                self.db.commit()

        self.db.expire_all()
        loaded = self.db.scalar(
            select(AIRequest).options(selectinload(AIRequest.suggestions)).where(AIRequest.id == ai_req.id)
        )
        return self._to_ai_out(loaded, branch.head_revision_id if branch else None, ctx_hash)
