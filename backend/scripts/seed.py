import json
from pathlib import Path
import sys
import uuid

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete  # noqa: E402

from app.db.session import get_session_factory, verify_database_connection  # noqa: E402
from app.models.workspace import (  # noqa: E402
    ActivityEvent,
    AIRequest,
    AISuggestion,
    Branch,
    Case,
    CaseContext,
    CaseMembership,
    Client,
    Comment,
    Document,
    DocumentVersion,
    FactReview,
    Firm,
    FirmMembership,
    Folder,
    Invitation,
    MergeConflictLog,
    ReviewApproval,
    ReviewRequest,
    Revision,
    User,
    UserSession,
)
from app.services.security import hash_password  # noqa: E402
from app.services.document_utils import (  # noqa: E402
    build_clauses_from_file,
    dump_content_json,
    resolve_source_file,
)

DEMO_PASSWORDS = {
    "A-PARTNER": "demo-maya-2026",
    "A-EDITOR-1": "demo-arjun-2026",
    "A-EDITOR-2": "demo-nisha-2026",
    "A-REVIEWER": "demo-kabir-2026",
    "B-MEMBER": "demo-leena-2026",
}

FIRM_CITIES = {
    "FIRM-A": "New Delhi",
    "FIRM-B": "Bengaluru",
}

DOC_TITLES = {
    "SRC-AGREEMENT": "Sahyadri Acquisition Agreement",
    "SRC-TERMS": "Sahyadri Commercial Terms",
    "SRC-CLIENT-NOTE": "Sahyadri English/Hindi Client Note",
    "SRC-DILIGENCE": "Sahyadri Document Review Note",
    "SRC-AMENDMENTS": "Sahyadri Requested Amendments",
    "SRC-CLOSING": "Sahyadri Closing Checklist",
    "SRC-ARAVALI-BRIEF": "Aravali Restricted Dispute Brief",
    "SRC-MALABAR-AGREEMENT": "Malabar Supplier Agreement",
}


def _mime_for_path(path_str: str) -> str:
    if path_str.endswith(".pdf"):
        return "application/pdf"
    if path_str.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return "application/octet-stream"


def clear_all_data(db) -> None:
    """Delete all workspace rows in dependency order."""
    for model in [
        ActivityEvent,
        AISuggestion,
        AIRequest,
        CaseContext,
        MergeConflictLog,
        ReviewApproval,
        ReviewRequest,
        Comment,
        FactReview,
        Revision,
        Branch,
        DocumentVersion,
        Document,
        Folder,
        Invitation,
        CaseMembership,
        Case,
        Client,
        FirmMembership,
        Firm,
        UserSession,
        User,
    ]:
        db.execute(delete(model))


def seed_workspace(reset_first: bool = False) -> None:
    verify_database_connection()
    seed_data = json.loads((ROOT_DIR / "seed_data.json").read_text(encoding="utf-8"))
    manifest = json.loads((ROOT_DIR / "source_manifest.json").read_text(encoding="utf-8"))
    ai_cases = json.loads((ROOT_DIR / "ai_cases.json").read_text(encoding="utf-8"))

    factory = get_session_factory()
    with factory() as db:
        if reset_first:
            clear_all_data(db)
            db.flush()

        existing_firm = db.get(Firm, seed_data["firms"][0]["id"])
        if existing_firm and not reset_first:
            print("Database already seeded. Run backend/scripts/reset.py to restore starting state.")
            return

        for f in seed_data["firms"]:
            db.add(Firm(id=f["id"], name=f["name"], city=FIRM_CITIES.get(f["id"])))

        for c in seed_data["clients"]:
            db.add(Client(id=c["id"], firm_id=c["firm_id"], name=c["name"]))

        for m in seed_data["matters"]:
            db.add(
                Case(
                    id=m["id"],
                    firm_id=m["firm_id"],
                    client_id=m["client_id"],
                    title=m["name"],
                    status="active",
                    is_restricted=(m["id"] == "A-RESTRICTED-002"),
                    context_instruction=(
                        "Preserve exact INR liability caps and notice periods unless partner-approved."
                        if m["id"] == "A-ACQ-001"
                        else None
                    ),
                )
            )

        for u in seed_data["users"]:
            demo_pw = DEMO_PASSWORDS.get(u["id"], "demo-local-2026")
            db.add(
                User(
                    id=u["id"],
                    email=u["email"],
                    full_name=u["name"],
                    demo_password_label=demo_pw,
                    password_hash=hash_password(demo_pw),
                    is_active=True,
                )
            )
            db.add(
                FirmMembership(
                    firm_id=u["firm_id"],
                    user_id=u["id"],
                    role=u["role"],
                )
            )

        for mm in seed_data["matter_memberships"]:
            db.add(
                CaseMembership(
                    case_id=mm["matter_id"],
                    user_id=mm["user_id"],
                    role=mm["role"],
                    invitation_status="accepted",
                )
            )

        # Default folders per case
        for m in seed_data["matters"]:
            db.add(
                Folder(
                    id=f"FLD-{m['id']}-ROOT",
                    case_id=m["id"],
                    parent_folder_id=None,
                    name="Source & Working Files",
                )
            )

        # Import document metadata from source_manifest.json (v1 initial import; v2 kept as replacement check)
        doc_by_source: dict[tuple[str, str], Document] = {}
        version_by_key: dict[tuple[str, int], DocumentVersion] = {}

        for entry in manifest["logical_source_revisions"]:
            case_id = entry["matter_id"]
            source_id = entry["source_id"]
            src_rev = entry["source_revision"]
            file_info = entry["files"][0]
            file_path = file_info["path"]
            file_name = Path(file_path).name

            # Keep v2 of SRC-AGREEMENT out of initial active import or store as available replacement metadata
            doc_key = (case_id, source_id)
            if doc_key not in doc_by_source:
                doc = Document(
                    id=f"DOC-{case_id}-{source_id}",
                    case_id=case_id,
                    folder_id=f"FLD-{case_id}-ROOT",
                    source_id=source_id,
                    title=DOC_TITLES.get(source_id, source_id),
                    file_name=file_name,
                    mime_type=_mime_for_path(file_path),
                    current_version_number=1,
                )
                db.add(doc)
                doc_by_source[doc_key] = doc
                db.flush()

            doc = doc_by_source[doc_key]
            replaces_id = None
            if entry["replaces_source_revision"] is not None:
                prev = version_by_key.get((source_id, entry["replaces_source_revision"]))
                replaces_id = prev.id if prev else None

            ver = DocumentVersion(
                id=f"VER-{doc.id}-V{src_rev}",
                document_id=doc.id,
                version_number=src_rev,
                replaces_version_id=replaces_id,
                source_path=file_path,
                sha256=file_info["sha256"],
                status="pending_replacement_check" if src_rev > 1 else "imported_metadata",
            )
            db.add(ver)
            version_by_key[(source_id, src_rev)] = ver

        # Initial main & draft branches + revisions with real extracted source clauses
        primary_doc_paths = {
            "A-ACQ-001": "sources/01_acquisition_agreement_v1.docx",
            "A-RESTRICTED-002": "sources/08_aravali_restricted_dispute.pdf",
            "B-MATTER-001": "sources/09_malabar_supplier_agreement.docx",
        }
        case_clauses: dict[str, list[dict]] = {}
        for m in seed_data["matters"]:
            case_id = m["id"]
            src_rel = primary_doc_paths.get(case_id)
            clauses = (
                build_clauses_from_file(resolve_source_file(src_rel), src_rel)
                if src_rel
                else []
            )
            case_clauses[case_id] = clauses

            main_branch = Branch(
                id=f"BR-{case_id}-MAIN",
                case_id=case_id,
                name="main",
                is_default=True,
            )
            db.add(main_branch)
            db.flush()

            rev1 = Revision(
                id=f"REV-{case_id}-001",
                revision_uid=str(uuid.uuid5(uuid.NAMESPACE_DNS, f"vaidh-{case_id}-001")),
                branch_id=main_branch.id,
                author_user_id="A-PARTNER" if m["firm_id"] == "FIRM-A" else "B-MEMBER",
                summary="Initial workspace baseline imported from primary source document",
                request_id=f"seed-{case_id}-001",
                content_json=dump_content_json(clauses),
            )
            db.add(rev1)
            db.flush()
            main_branch.head_revision_id = rev1.id

        # Add a draft branch, review request, comment, and AI demo request on A-ACQ-001
        acq_draft_branch = Branch(
            id="BR-A-ACQ-001-AMEND",
            case_id="A-ACQ-001",
            document_id="DOC-A-ACQ-001-SRC-AGREEMENT",
            name="draft/liability-cap-review",
            is_default=False,
        )
        db.add(acq_draft_branch)
        db.flush()

        draft_clauses = [dict(c) for c in case_clauses.get("A-ACQ-001", [])]
        if len(draft_clauses) >= 2:
            draft_clauses[1] = {
                **draft_clauses[1],
                "text": draft_clauses[1]["text"] + " [Draft Amendment: Verify INR 3,000,000 cap vs INR 5,000,000 commercial terms.]",
            }

        acq_rev2 = Revision(
            id="REV-A-ACQ-001-002",
            revision_uid=str(uuid.uuid5(uuid.NAMESPACE_DNS, "vaidh-A-ACQ-001-002")),
            branch_id=acq_draft_branch.id,
            parent_revision_id="REV-A-ACQ-001-001",
            base_revision_id="REV-A-ACQ-001-001",
            author_user_id="A-EDITOR-1",
            summary="Draft branch revision flagging liability cap & commercial terms alignment",
            request_id="seed-A-ACQ-001-002",
            content_json=dump_content_json(draft_clauses),
        )
        db.add(acq_rev2)
        db.flush()
        acq_draft_branch.head_revision_id = acq_rev2.id

        db.add(
            ReviewRequest(
                id="RR-A-ACQ-001-01",
                case_id="A-ACQ-001",
                source_branch_id="BR-A-ACQ-001-AMEND",
                target_branch_id="BR-A-ACQ-001-MAIN",
                base_revision_id="REV-A-ACQ-001-001",
                head_revision_id="REV-A-ACQ-001-002",
                requested_by_user_id="A-EDITOR-1",
                title="Align liability cap and notice period with commercial terms",
                status="In Review",
            )
        )

        db.add(
            Comment(
                id="CMT-A-ACQ-001-01",
                case_id="A-ACQ-001",
                document_id="DOC-A-ACQ-001-SRC-AGREEMENT",
                branch_id="BR-A-ACQ-001-AMEND",
                revision_id="REV-A-ACQ-001-002",
                author_user_id="A-REVIEWER",
                paragraph_id="clause-2",
                anchor_location="Clause 2 (Liability Cap)",
                quoted_text="The Seller’s aggregate liability under this agreement shall not exceed INR 3,000,000.",
                anchor_status="resolved",
                body="Confirm whether INR 3,000,000 or proposed INR 5,000,000 applies.",
                status="open",
            )
        )

        db.add(
            CaseContext(
                id="CTX-A-ACQ-001-01",
                case_id="A-ACQ-001",
                title="Liability cap & notice period rule",
                instruction_text="Preserve exact INR liability caps and notice periods unless partner-approved.",
                source_document_id="DOC-A-ACQ-001-SRC-CLIENT-NOTE",
                source_ref="sources/03_bilingual_client_note.docx",
                is_active=True,
                created_by_user_id="A-PARTNER",
            )
        )

        example_ai = ai_cases["example"]
        db.add(
            AIRequest(
                id="AIREQ-DEMO-001",
                request_id="demo-req-001",
                attempt_number=1,
                case_id=example_ai["matter_id"],
                document_id="DOC-A-ACQ-001-SRC-AGREEMENT",
                branch_id="BR-A-ACQ-001-AMEND",
                base_revision_id="REV-A-ACQ-001-002",
                requested_by_user_id="A-EDITOR-1",
                instruction=example_ai["instruction"],
                selection_text=example_ai["selection"],
                status="proposed",
            )
        )
        db.flush()
        db.add(
            AISuggestion(
                id="AISUG-DEMO-001",
                ai_request_id="AIREQ-DEMO-001",
                proposed_text=example_ai["proposed_text"],
                resolution_status="pending",
            )
        )

        db.add_all(
            [
                ActivityEvent(
                    firm_id="FIRM-A",
                    case_id="A-ACQ-001",
                    actor_user_id="A-PARTNER",
                    event_type="case_seeded",
                    summary="Imported Phase 1 placeholder metadata for Sahyadri acquisition.",
                    request_id="seed-evt-1",
                ),
                ActivityEvent(
                    firm_id="FIRM-A",
                    case_id="A-RESTRICTED-002",
                    actor_user_id="A-PARTNER",
                    event_type="case_seeded",
                    summary="Initialized restricted Aravali Research dispute workspace.",
                    request_id="seed-evt-2",
                ),
                ActivityEvent(
                    firm_id="FIRM-B",
                    case_id="B-MATTER-001",
                    actor_user_id="B-MEMBER",
                    event_type="case_seeded",
                    summary="Initialized Malabar Trading supplier dispute workspace.",
                    request_id="seed-evt-3",
                ),
            ]
        )

        db.commit()
        print("Seeded Phase 1 workspace data successfully.")


if __name__ == "__main__":
    seed_workspace(reset_first=False)
