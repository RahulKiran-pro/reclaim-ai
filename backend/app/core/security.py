"""Security primitives: signed sessions, CSRF, scrypt hashing, image sanitization, and anti-injection."""

import base64
import hashlib
import hmac
import io
import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import UnauthorizedError, ValidationAppError

ALLOWED_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
MAX_IMAGE_DIMENSION = 4096
TARGET_IMAGE_MAX_EDGE = 1024
# Keep raw JPEG comfortably below ~500 KB so base64 (<670 KB) stays well under Firestore's 1 MiB document cap.
MAX_STORED_IMAGE_BYTES = 500_000

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAG_BREAKOUT_RE = re.compile(r"<\s*/?\s*untrusted_[a-z_]+\s*>", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class SanitizedImage:
    """Validated, metadata-stripped image output."""

    content: bytes
    content_type: str
    width: int
    height: int
    sha256: str


@dataclass(frozen=True)
class SignedSessionToken:
    """Decoded claims from a verified session cookie."""

    session_id: str
    csrf_token: str
    expires_at: datetime


def generate_session_id() -> str:
    return f"sess_{secrets.token_urlsafe(24)}"


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(24)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def create_signed_session_token(
    session_id: str,
    csrf_token: str,
    secret: str,
    ttl_hours: int = 72,
) -> str:
    """Create an HMAC-SHA256 signed, expiring session token."""
    expires_at = datetime.now(UTC) + timedelta(hours=ttl_hours)
    payload = {
        "sid": session_id,
        "csrf": csrf_token,
        "exp": int(expires_at.timestamp()),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def verify_signed_session_token(token: str, secret: str) -> SignedSessionToken:
    """Verify HMAC signature and expiration of a session token."""
    if not token or "." not in token:
        raise UnauthorizedError("Invalid session credential.")
    parts = token.split(".", 1)
    if len(parts) != 2:
        raise UnauthorizedError("Malformed session credential.")
    payload_b64, sig_b64 = parts
    expected_sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            raise UnauthorizedError("Session signature verification failed.")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except UnauthorizedError:
        raise
    except Exception as exc:
        raise UnauthorizedError("Unable to verify session credential.") from exc

    exp = payload.get("exp")
    sid = payload.get("sid")
    csrf = payload.get("csrf")
    if not isinstance(exp, int) or not isinstance(sid, str) or not isinstance(csrf, str):
        raise UnauthorizedError("Incomplete session credential.")
    expires_at = datetime.fromtimestamp(exp, tz=UTC)
    if expires_at <= datetime.now(UTC):
        raise UnauthorizedError("Session has expired.")
    return SignedSessionToken(session_id=sid, csrf_token=csrf, expires_at=expires_at)


def normalize_secret_answer(answer: str) -> str:
    """Canonical normalization for ownership verification answers."""
    cleaned = _CONTROL_CHARS_RE.sub("", answer or "")
    collapsed = _WHITESPACE_RE.sub(" ", cleaned.strip().lower())
    return collapsed


def hash_verification_answer(answer: str) -> str:
    """Hash a normalized verification answer using salted scrypt."""
    normalized = normalize_secret_answer(answer)
    if not normalized:
        raise ValidationAppError("Verification answer cannot be empty.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        normalized.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_verification_answer(candidate_answer: str, stored_hash: str) -> bool:
    """Constant-time verification of a candidate answer against a stored scrypt hash."""
    normalized = normalize_secret_answer(candidate_answer)
    if not normalized or not stored_hash.startswith("scrypt$"):
        return False
    parts = stored_hash.split("$")
    if len(parts) != 3:
        return False
    try:
        salt = _b64url_decode(parts[1])
        expected_digest = _b64url_decode(parts[2])
    except Exception:
        return False
    actual_digest = hashlib.scrypt(
        normalized.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=len(expected_digest),
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def sanitize_untrusted_text(text: str, *, max_length: int = 2000) -> str:
    """Remove control chars and prompt-delimiter breakout sequences from user text."""
    if not text:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub(" ", text)
    cleaned = _TAG_BREAKOUT_RE.sub("[filtered]", cleaned)
    cleaned = cleaned.strip()
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return cleaned


def wrap_untrusted_input(label: str, text: str, *, max_length: int = 2000) -> str:
    """Wrap sanitized untrusted user text in XML fences for safe AI prompting."""
    safe_label = re.sub(r"[^a-z0-9_]", "_", label.lower())
    safe_body = sanitize_untrusted_text(text, max_length=max_length)
    return f"<untrusted_{safe_label}>\n{safe_body}\n</untrusted_{safe_label}>"


def sanitize_and_reencode_image(
    raw_bytes: bytes,
    *,
    max_upload_bytes: int,
    max_image_pixels: int = 25_000_000,
) -> SanitizedImage:
    """Validate uploaded image bytes, strip metadata/EXIF, enforce dimensions, and re-encode JPEG."""
    if not raw_bytes:
        raise ValidationAppError("Uploaded image file is empty.")
    if len(raw_bytes) > max_upload_bytes:
        raise ValidationAppError(f"Image exceeds maximum allowed size of {max_upload_bytes // (1024 * 1024)} MB.")

    previous_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_image_pixels
    try:
        with Image.open(io.BytesIO(raw_bytes)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValidationAppError("Unsupported image format. Only JPEG, PNG, and WEBP images are accepted.")
            width, height = probe.size
            if width <= 0 or height <= 0:
                raise ValidationAppError("Invalid image dimensions.")
            if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                raise ValidationAppError(f"Image dimensions exceed {MAX_IMAGE_DIMENSION}x{MAX_IMAGE_DIMENSION} pixels.")
            if width * height > max_image_pixels:
                raise ValidationAppError("Image pixel count exceeds security limit.")
            probe.verify()

        with Image.open(io.BytesIO(raw_bytes)) as img:
            transposed = ImageOps.exif_transpose(img)
            if transposed.mode in ("RGBA", "LA", "P"):
                background = Image.new("RGB", transposed.size, (255, 255, 255))
                rgba = transposed.convert("RGBA")
                background.paste(rgba, mask=rgba.split()[3])
                rgb = background
            else:
                rgb = transposed.convert("RGB")

            rgb.thumbnail((TARGET_IMAGE_MAX_EDGE, TARGET_IMAGE_MAX_EDGE), Image.Resampling.LANCZOS)
            # Creating a fresh RGB image strips EXIF/XMP/IPTC/GPS metadata completely.
            clean_img = Image.new("RGB", rgb.size)
            clean_img.paste(rgb)

            out_bytes = b""
            out_w, out_h = clean_img.size
            for max_edge, quality in ((TARGET_IMAGE_MAX_EDGE, 84), (TARGET_IMAGE_MAX_EDGE, 72), (800, 64), (640, 52)):
                working = clean_img.copy()
                working.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
                out_buf = io.BytesIO()
                working.save(out_buf, format="JPEG", quality=quality, optimize=True)
                out_bytes = out_buf.getvalue()
                out_w, out_h = working.size
                if len(out_bytes) <= MAX_STORED_IMAGE_BYTES:
                    break
            if len(out_bytes) > MAX_STORED_IMAGE_BYTES:
                raise ValidationAppError("Processed image exceeds safe document storage size limit.")
    except ValidationAppError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValidationAppError("Invalid or unsafe image file.") from exc
    finally:
        Image.MAX_IMAGE_PIXELS = previous_limit

    digest = hashlib.sha256(out_bytes).hexdigest()
    return SanitizedImage(
        content=out_bytes,
        content_type="image/jpeg",
        width=out_w,
        height=out_h,
        sha256=digest,
    )
