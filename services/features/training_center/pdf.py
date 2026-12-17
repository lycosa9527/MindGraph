"""One-page certificate. The picture is drawn on the server and wrapped in a PDF."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Literal
from urllib.parse import quote

import qrcode
from PIL import Image, ImageDraw, ImageFont
from qrcode.constants import ERROR_CORRECT_M

from services.features.training_center.errors import TrainingCenterError
from services.infrastructure.sync.mindmap_export_fonts_cos import ensure_font_cached_from_cos
from utils.public_hosts import CANONICAL_PUBLIC_ORIGIN
from utils.public_https_url import normalize_external_base_url

_FONT = "NotoSansSC-Regular.ttf"
_FONT_BOLD = "NotoSansSC-Bold.ttf"
_PAGE_W = 1754
_PAGE_H = 1240
_TEXT_W = _PAGE_W - 420
_PDF_W = 841.89
_PDF_H = 595.28
TemplateId = Literal["classic", "blueprint", "jade"]


@dataclass(frozen=True)
class _Palette:
    paper: str
    ink: str
    accent: str
    muted: str


_PALETTES = {
    "classic": _Palette("#fffbf2", "#142f4e", "#ae8037", "#665a49"),
    "blueprint": _Palette("#f8fbff", "#102c64", "#215dd7", "#41597d"),
    "jade": _Palette("#f8fcf7", "#12493f", "#237969", "#48665e"),
}


def _classic(draw: ImageDraw.ImageDraw, colors: _Palette) -> None:
    for inset, width, color in ((34, 7, colors.ink), (51, 2, colors.accent), (65, 2, colors.accent)):
        draw.rectangle((inset, inset, _PAGE_W - inset, _PAGE_H - inset), outline=color, width=width)
    for x, dx in ((0, 1), (_PAGE_W, -1)):
        for y, dy in ((0, 1), (_PAGE_H, -1)):
            for offset in (0, 12):
                points = [(65, 211), (104, 174), (104, 104), (174, 104), (211, 65)]
                draw.line(
                    [(x + dx * (a + offset), y + dy * (b + offset)) for a, b in points],
                    colors.accent,
                    width=3,
                )
            draw.regular_polygon((x + dx * 151, y + dy * 151, 17), 4, rotation=45, fill=colors.accent)


def _blueprint(draw: ImageDraw.ImageDraw, colors: _Palette) -> None:
    draw.polygon([(0, 0), (585, 0), (0, 375)], fill="#d8e8ff")
    draw.polygon([(0, 0), (450, 0), (0, 265)], fill=colors.accent)
    draw.polygon([(0, 0), (0, 535), (142, 0)], fill=colors.ink)
    draw.polygon([(1754, 1240), (1754, 830), (1100, 1240)], fill="#d8e8ff")
    draw.polygon([(1754, 1240), (1754, 980), (1300, 1240)], fill=colors.accent)
    draw.polygon([(1754, 1240), (1754, 710), (1612, 1240)], fill=colors.ink)
    for x in range(50, 208, 24):
        for y in range(1000, 1200, 24):
            draw.circle((x, y), 3, fill="#a4bfed")
            draw.circle((_PAGE_W - x, _PAGE_H - y), 3, fill="#a4bfed")


def _jade(draw: ImageDraw.ImageDraw, colors: _Palette) -> None:
    draw.rectangle((34, 34, 1720, 1206), outline=colors.accent, width=2)
    draw.circle((1594, 157), 68, fill="#f4dfb7")
    for index, color in enumerate(("#def1e6", "#c9e7d9", "#9fcebf", "#609f92", "#23665d")):
        points = []
        for x in range(0, _PAGE_W + 10, 8):
            height = 260 * abs(x / _PAGE_W * 2 - 1) ** 3
            wave = 34 * math.sin(x / 92 + index) + 24 * math.cos(x / 53 - index)
            points.append((x, int(1120 - height + wave + index * 36)))
        draw.polygon([*points, (_PAGE_W, _PAGE_H), (0, _PAGE_H)], fill=color)
    for radius in range(140, 420, 12):
        draw.arc((-radius, -radius, radius, radius), 4, 86, fill="#c7e1d6", width=2)


def _ornament(draw: ImageDraw.ImageDraw, colors: _Palette) -> None:
    x = _PAGE_W // 2
    for direction in (-1, 1):
        draw.line((x + direction * 65, 371, x + direction * 390, 371), fill=colors.accent, width=2)
    for rotation in (0, 45):
        draw.regular_polygon((x, 371, 36), 4, rotation=rotation, outline=colors.accent, width=3)
    draw.regular_polygon((x, 371, 15), 4, rotation=45, fill=colors.accent)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        path = ensure_font_cached_from_cos(name)
        if not path:
            raise TrainingCenterError("certificate_unavailable")
        return ImageFont.truetype(str(path), size)
    except OSError as exc:
        raise TrainingCenterError("certificate_unavailable") from exc


def _center(
    draw: ImageDraw.ImageDraw, text: str, y: int, font: ImageFont.FreeTypeFont, fill: str, *, max_width: int = _TEXT_W
) -> None:
    text = " ".join(text.split())
    width = draw.textlength(text, font=font)
    if width > max_width:
        # Long organization names and titles must still fit inside the frame.
        font = font.font_variant(size=max(1, int(font.size * max_width / width)))
    draw.text((_PAGE_W // 2, y), text, font=font, fill=fill, anchor="ma")


def _verification_badge(image: Image.Image, number: str, *, sample: bool) -> None:
    """Keep the QR quiet zone white even over the patterned corners."""
    base = normalize_external_base_url(os.getenv("EXTERNAL_BASE_URL", "")) or CANONICAL_PUBLIC_ORIGIN
    target = "sample" if sample else quote(number, safe="")
    code = qrcode.QRCode(error_correction=ERROR_CORRECT_M, border=4)
    code.add_data(f"{base}/certificate/{target}")
    code.make(fit=True)
    # Use an integral pixel size per module, without softening the QR edges.
    code.box_size = 246 // (code.modules_count + 2 * code.border)
    stamp = code.make_image(fill_color="black", back_color="white").get_image()
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1324, 798, 1580, 1096), radius=14, fill="white", outline="#dae2e6", width=2)
    image.paste(stamp, (1452 - stamp.width // 2, 926 - stamp.height // 2))
    caption = "扫码核验（样张）" if sample else "扫码核验证书"
    draw.text((1452, 1063), caption, font=_font(_FONT, 23), fill="#243a50", anchor="mm")


def render_certificate_image(
    *,
    title: str,
    holder_name: str,
    number: str,
    issued_on: str,
    hours_label: str,
    issuer: str,
    template_id: str = "classic",
    sample: bool = False,
) -> bytes:
    """A landscape certificate as JPEG bytes."""
    colors = _PALETTES[template_id]
    image = Image.new("RGB", (_PAGE_W, _PAGE_H), colors.paper)
    draw = ImageDraw.Draw(image)
    {"classic": _classic, "blueprint": _blueprint, "jade": _jade}[template_id](draw, colors)
    _ornament(draw, colors)
    body = _font(_FONT, 36)
    small = _font(_FONT, 29)
    _center(draw, "迈特学院    /    MindSchool", 116, _font(_FONT_BOLD, 32), colors.accent)
    _center(draw, title, 194, _font(_FONT_BOLD, 82), colors.ink)
    _center(draw, "兹  证  明", 446, small, colors.muted)
    _center(draw, holder_name, 501, _font(_FONT_BOLD, 68), colors.ink)
    _center(draw, "已完成规定课程学习，并通过素养评测，特发此证。", 651, body, colors.ink)
    _center(draw, hours_label, 736, body, colors.muted)
    draw.line((727, 861, 1027, 861), fill=colors.accent, width=3)
    _center(draw, issuer, 898, _font(_FONT_BOLD, 37), colors.ink, max_width=840)
    _center(draw, f"证书编号  {number}      /      签发日期  {issued_on}", 1000, small, colors.muted, max_width=840)
    _verification_badge(image, number, sample=sample)
    if sample:
        draw.rounded_rectangle((1235, 476, 1535, 572), radius=12, outline="#ad3b32", width=5)
        draw.text((1385, 523), "样张  SAMPLE", font=body, fill="#ad3b32", anchor="mm")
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
    template_id: str = "classic",
) -> bytes:
    """The downloadable certificate."""
    jpeg = render_certificate_image(
        title=title,
        holder_name=holder_name,
        number=number,
        issued_on=issued_on,
        hours_label=hours_label,
        issuer=issuer,
        template_id=template_id,
    )
    return jpeg_to_pdf(jpeg, _PAGE_W, _PAGE_H)


def certificate_sample(*, title: str, issuer: str, template_id: TemplateId, serial_prefix: str, pdf: bool) -> bytes:
    """Render unsaved settings. The sample suffix is outside the verification alphabet."""
    image = render_certificate_image(
        title=title,
        holder_name="林晓",
        number=f"{serial_prefix}-0000-DEMO-00000",
        issued_on=datetime.now(timezone(timedelta(hours=8))).date().isoformat(),
        hours_label="完成学时  12.0",
        issuer=issuer,
        template_id=template_id,
        sample=True,
    )
    return jpeg_to_pdf(image, _PAGE_W, _PAGE_H) if pdf else image
