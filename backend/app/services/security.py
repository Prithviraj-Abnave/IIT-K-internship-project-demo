import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

ALLOWED_UPLOAD_EXTENSIONS = {".docx", ".pdf", ".txt", ".md"}
ALLOWED_MIME_PREFIXES = (
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
    "application/octet-stream",
)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256."""
    use_salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), use_salt.encode("utf-8"), 100_000)
    return f"pbkdf2_sha256${use_salt}${dk.hex()}"


def verify_password(password: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt=salt)
        return hmac.compare_digest(candidate, stored_hash)
    except ValueError:
        return False


def hash_session_token(token: str) -> str:
    return hashlib.sha256(f"{settings.auth_secret_key}:{token}".encode("utf-8")).hexdigest()


def _get_fernet() -> Fernet:
    """Return configured Fernet key or derive a deterministic local dev key from AUTH_SECRET_KEY."""
    configured = (settings.file_encryption_key or "").strip()
    if configured:
        return Fernet(configured.encode("utf-8"))
    digest = hashlib.sha256(settings.auth_secret_key.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_file_bytes(data: bytes) -> tuple[bytes, str]:
    """Encrypt private file bytes with Fernet (AES-128-CBC + HMAC-SHA256)."""
    fernet = _get_fernet()
    return fernet.encrypt(data), "fernet-local-v1"


def decrypt_file_bytes(token: bytes) -> bytes:
    """Decrypt private file bytes."""
    fernet = _get_fernet()
    try:
        return fernet.decrypt(token)
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt stored private file.") from exc


def validate_upload_file(filename: str, content_type: Optional[str], data: bytes) -> None:
    """Validate file size, extension, and magic bytes for uploaded case files."""
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        max_mb = settings.max_upload_bytes // (1024 * 1024)
        raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")

    lower = filename.lower()
    ext = "." + lower.rsplit(".", 1)[-1] if "." in lower else ""
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type '{ext or 'unknown'}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))}."
        )

    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise ValueError("Invalid PDF file signature.")
    if ext == ".docx" and not data.startswith(b"PK"):
        raise ValueError("Invalid DOCX file signature.")
    if content_type and not any(content_type.startswith(p) for p in ALLOWED_MIME_PREFIXES):
        raise ValueError(f"Unsupported content type '{content_type}'.")


def session_expiry(hours: int = 24) -> datetime:
    return datetime.now(timezone.utc) + timedelta(hours=hours)
