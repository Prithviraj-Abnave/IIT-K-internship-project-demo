from app.services.ai_service import AIService
from app.services.auth_service import AuthAndFirmService
from app.services.collab_service import CollabService
from app.services.document_service import DocumentAndCaseService
from app.services.editor_service import EditorService
from app.services.merge_service import MergeAndRevisionService


class WorkspaceService(
    AuthAndFirmService,
    DocumentAndCaseService,
    EditorService,
    MergeAndRevisionService,
    AIService,
    CollabService,
):
    """Modular facade combining domain services for firms, documents, editor, merge, AI, and collaboration."""
