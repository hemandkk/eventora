"""Server-side PNG/PDF rendering for tickets and confirmations."""

import base64
import binascii
import io
import re

import segno
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from app.core.exceptions import AppError

VARIABLE = re.compile(r"\{\{\s*(\w+)\s*\}\}")

DEFAULT_TICKET_LAYOUT = {
    "width": 1000,
    "height": 420,
    "background": "#fffdf8",
    "elements": [
        {"type": "shape", "x": 0, "y": 0, "w": 24, "h": 420, "color": "#0f766e"},
        {"type": "text", "x": 60, "y": 40, "w": 600, "h": 60, "content": "{{event_name}}",
         "font_size": 42, "color": "#111827"},
        {"type": "text", "x": 60, "y": 112, "w": 600, "h": 30, "content": "{{date}} · {{venue}}",
         "font_size": 22, "color": "#4b5563"},
        {"type": "text", "x": 60, "y": 190, "w": 600, "h": 50, "content": "{{attendee_name}}",
         "font_size": 36, "color": "#111827"},
        {"type": "text", "x": 60, "y": 248, "w": 600, "h": 30, "content": "{{package}}",
         "font_size": 24, "color": "#0f766e"},
        {"type": "text", "x": 60, "y": 350, "w": 600, "h": 30,
         "content": "Ticket {{ticket_id}} · {{registration_id}}", "font_size": 18, "color": "#6b7280"},
        {"type": "qr", "x": 710, "y": 80, "w": 250, "h": 250},
    ],
}


def fill(template: str, context: dict[str, str]) -> str:
    return VARIABLE.sub(lambda match: str(context.get(match.group(1), match.group(0))), template)


def decode_image(data_url: str) -> Image.Image:
    match = re.match(r"^data:image/(png|jpeg);base64,(.+)$", data_url or "", re.DOTALL)
    if not match:
        raise AppError("invalid_image", "Images must be PNG or JPEG", 400)
    try:
        image = Image.open(io.BytesIO(base64.b64decode(match.group(2), validate=True)))
        if image.width * image.height > 4_000_000:
            raise AppError("invalid_image", "Images must be under 4 megapixels", 400)
        return image.convert("RGBA")
    except (binascii.Error, UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError("invalid_image", "The image could not be read", 400) from exc


def qr_image(payload: str, size: int) -> Image.Image:
    buffer = io.BytesIO()
    segno.make(payload, error="m").save(buffer, kind="png", scale=10, border=2)
    buffer.seek(0)
    return Image.open(buffer).convert("RGBA").resize((size, size), Image.Resampling.NEAREST)


def qr_data_url(payload: str) -> str:
    return segno.make(payload, error="m").png_data_uri(scale=6, border=2)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split(" "):
            candidate = f"{line} {word}".strip()
            if line and draw.textlength(candidate, font=font) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    return lines


def _text(draw, box, text: str, size: int, color: str, align: str = "left") -> int:
    """Draw wrapped text inside box and return the y position after the last line."""
    x, y, width, height = box
    font = ImageFont.load_default(size=size)
    line_height = round(size * 1.35)
    cursor = y
    for line in _wrap(draw, text, font, width):
        if cursor + size > y + height:
            break
        offset = 0
        if align != "left":
            spare = width - draw.textlength(line, font=font)
            offset = spare / 2 if align == "center" else spare
        draw.text((x + offset, cursor), line, font=font, fill=color)
        cursor += line_height
    return cursor


def render_ticket(
    layout: dict, context: dict[str, str], qr_payload: str, photo: bytes | None = None
) -> Image.Image:
    canvas = Image.new("RGB", (layout["width"], layout["height"]), layout.get("background", "#ffffff"))
    draw = ImageDraw.Draw(canvas)
    for element in layout.get("elements", []):
        x, y, w, h = (int(element[key]) for key in ("x", "y", "w", "h"))
        color = element.get("color") or "#111827"
        kind = element["type"]
        if kind == "shape":
            draw.rounded_rectangle((x, y, x + w, y + h), radius=element.get("radius", 0), fill=color)
        elif kind == "text":
            _text(
                draw,
                (x, y, w, h),
                fill(element.get("content", ""), context),
                int(element.get("font_size", 24)),
                color,
                element.get("align", "left"),
            )
        elif kind == "qr":
            code = qr_image(qr_payload, min(w, h))
            canvas.paste(code, (x, y), code)
        elif kind == "photo" and photo:
            face = ImageOps.fit(Image.open(io.BytesIO(photo)).convert("RGB"), (w, h))
            canvas.paste(face, (x, y))
        elif kind == "image" and element.get("src"):
            picture = decode_image(element["src"])
            picture.thumbnail((w, h))
            canvas.paste(picture, (x, y), picture)
    return canvas


def render_confirmation(
    *,
    heading: str,
    body: str,
    details: list[tuple[str, str]],
    codes: list[tuple[str, str]],
) -> list[Image.Image]:
    """A4 pages at 150 DPI: the message and details first, then one QR block per ticket."""
    width, height, margin = 1240, 1754, 100
    pages = [Image.new("RGB", (width, height), "#ffffff")]
    draw = ImageDraw.Draw(pages[0])
    draw.rectangle((0, 0, width, 24), fill="#0f766e")
    y = _text(draw, (margin, 110, width - 2 * margin, 260), heading, 56, "#111827") + 30
    y = _text(draw, (margin, y, width - 2 * margin, 600), body, 28, "#374151") + 40
    for label, value in details:
        draw.text((margin, y), label, font=ImageFont.load_default(size=24), fill="#6b7280")
        y = _text(draw, (margin + 320, y, width - 2 * margin - 320, 100), value, 26, "#111827") + 8
    y += 40
    for caption, payload in codes:
        if y + 300 > height - margin:
            pages.append(Image.new("RGB", (width, height), "#ffffff"))
            draw = ImageDraw.Draw(pages[-1])
            y = margin
        pages[-1].paste(qr_image(payload, 260), (margin, y))
        _text(draw, (margin + 300, y + 90, width - 2 * margin - 300, 180), caption, 28, "#111827")
        y += 300
    return pages


def to_bytes(pages: list[Image.Image], fmt: str) -> bytes:
    buffer = io.BytesIO()
    if fmt == "pdf":
        pages[0].save(buffer, "PDF", resolution=150, save_all=True, append_images=pages[1:])
    else:
        pages[0].save(buffer, "PNG")
    return buffer.getvalue()
