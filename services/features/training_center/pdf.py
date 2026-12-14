"""One-page certificate. The picture is drawn on the server and wrapped in a PDF."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

_FONT = Path(__file__).resolve().parents[3] / "frontend" / "public" / "fonts" / "NotoSansSC-Regular.ttf"
_FONT_BOLD = Path(__file__).resolve().parents[3] / "frontend" / "public" / "fonts" / "NotoSansSC-Bold.ttf"
_PAGE_W = 1754
_PAGE_H = 1240
_PDF_W = 841.89
_PDF_H = 595.28


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def _center(draw: ImageDraw.ImageDraw, text: str, y: int, font: ImageFont.FreeTypeFont, fill: str) -> None:
    box = draw.textbbox((0, 0), text, font=font)
    width = box[2] - box[0]
    draw.text(((_PAGE_W - width) / 2, y), text, font=font, fill=fill)


def render_certificate_image(
    *,
    title: str,
    holder_name: str,
    number: str,
    issued_on: str,
    hours_label: str,
    issuer: str,
) -> bytes:
    """A landscape certificate as JPEG bytes."""
    image = Image.new("RGB", (_PAGE_W, _PAGE_H), "#f7f3ea")
    draw = ImageDraw.Draw(image)
    draw.rectangle((36, 36, _PAGE_W - 36, _PAGE_H - 36), outline="#1e3a5f", width=4)
    draw.rectangle((52, 52, _PAGE_W - 52, _PAGE_H - 52), outline="#c4a35a", width=2)
    title_font = _font(_FONT_BOLD, 72)
    name_font = _font(_FONT_BOLD, 64)
    body_font = _font(_FONT, 36)
    small_font = _font(_FONT, 28)
    _center(draw, title, 180, title_font, "#1e3a5f")
    _center(draw, holder_name, 420, name_font, "#1c1917")
    _center(draw, hours_label, 560, body_font, "#44403c")
    _center(draw, f"证书编号  {number}", 680, body_font, "#1e3a5f")
    _center(draw, f"签发日期  {issued_on}", 760, small_font, "#57534e")
    _center(draw, issuer, 980, body_font, "#1e3a5f")
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def jpeg_to_pdf(jpeg: bytes, pixel_w: int, pixel_h: int) -> bytes:
    """A one-page PDF whose only content is the JPEG."""
    content = f"q {_PDF_W:.2f} 0 0 {_PDF_H:.2f} 0 0 cm /Im Do Q\n".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_PDF_W:.2f} {_PDF_H:.2f}] "
            f"/Contents 4 0 R /Resources << /XObject << /Im 5 0 R >> >> >>"
        ).encode("ascii"),
        b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"endstream",
        (
            f"<< /Type /XObject /Subtype /Image /Width {pixel_w} /Height {pixel_h} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpeg)} >>\nstream\n"
        ).encode("ascii")
        + jpeg
        + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode("ascii"))
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def build_certificate_pdf(
    *,
    title: str,
    holder_name: str,
    number: str,
    issued_on: str,
    hours_label: str,
    issuer: str,
) -> bytes:
    """The downloadable certificate."""
    jpeg = render_certificate_image(
        title=title,
        holder_name=holder_name,
        number=number,
        issued_on=issued_on,
        hours_label=hours_label,
        issuer=issuer,
    )
    return jpeg_to_pdf(jpeg, _PAGE_W, _PAGE_H)
