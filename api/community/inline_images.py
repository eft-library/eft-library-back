"""Pictures pasted into the editor arrive inside the post as data:image/...;base64.

They are stored on the image server like uploaded pictures, and the post keeps a link.
"""
import base64
import hashlib
import io
import re

from PIL import Image

BUCKET = "eftlibrary"
FOLDER = "tkl_community/posts_image"
PUBLIC_URL = f"https://image.eftlibrary.com/{BUCKET}"
FORMATS = ("PNG", "JPEG", "GIF", "WEBP")
IMAGE_MAX_BYTES = 10 * 1024 * 1024
IMAGE_MAX_PIXELS = 50_000_000
INLINE = re.compile(r"""(<img\b[^>]*?\ssrc\s*=\s*["'])data:image/[a-z.+-]+;base64,([A-Za-z0-9+/=\s]+)(["'])""", re.I)


class InlineImageTooLarge(ValueError):
    pass


def convert(encoded: str) -> tuple[str, bytes]:
    encoded = re.sub(r"\s", "", encoded)
    if len(encoded) > ((IMAGE_MAX_BYTES + 2) // 3) * 4:
        raise InlineImageTooLarge
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > IMAGE_MAX_BYTES:
        raise InlineImageTooLarge
    try:
        image = Image.open(io.BytesIO(raw), formats=FORMATS)
    except Image.DecompressionBombError:
        raise InlineImageTooLarge from None
    if image.width * image.height > IMAGE_MAX_PIXELS:
        raise InlineImageTooLarge
    image.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="WEBP", quality=90, method=6)
    # The name depends on the picture, so storing it twice reuses the same object.
    return f"{FOLDER}/inline_{hashlib.sha256(raw).hexdigest()[:32]}.webp", buffer.getvalue()


def replace_images(contents: str, client=None, *, reject_oversized=False) -> tuple[str, int, int]:
    """Return new contents, moved and failed counts. Without ``client`` nothing is uploaded."""
    moved = failed = 0
    uploads = []

    def swap(match):
        nonlocal moved, failed
        try:
            name, data = convert(match.group(2))
        except InlineImageTooLarge:
            if reject_oversized:
                raise
            failed += 1
            return match.group()
        except (ValueError, OSError, Image.DecompressionBombError):
            failed += 1
            return match.group()
        if client is not None:
            uploads.append((name, data))
        moved += 1
        return f"{match.group(1)}{PUBLIC_URL}/{name}{match.group(3)}"

    result = INLINE.sub(swap, contents)
    # Validate every image before starting uploads, including those after a failed upload.
    for name, data in uploads:
        client.put_object(BUCKET, name, data=io.BytesIO(data), length=len(data), content_type="image/webp")
    return result, moved, failed
