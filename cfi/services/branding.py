"""Owner branding: validate and store the business logo, and build the printable QR poster.

Rules enforced here:
- Only PNG or SVG, at most MAX_UPLOAD_BYTES. PNGs are decoded and re-encoded (metadata stripped, size capped).
- SVGs are parsed with defusedxml (no DTDs, no entities) and rebuilt from an allow-list of elements and
  attributes. Scripts, event handlers, foreignObject, external references and CSS imports are dropped.
- Logos are scoped to one tenant. Public access goes through a QR token, never a tenant id.
"""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import qrcode
from defusedxml import ElementTree as SafeET
from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from cfi.db.models import TenantBrandAsset
from cfi.services.audit import record_audit_event

MAX_UPLOAD_BYTES = 512 * 1024
MAX_RASTER_SIDE = 1024
LOGO = "logo"
LOGO_RASTER = "logo_raster"
ASSETS = Path(__file__).resolve().parent.parent / "assets" / "poster"

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

ALLOWED_ELEMENTS = {
    "svg", "g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan",
    "defs", "lineargradient", "radialgradient", "stop", "clippath", "mask", "title", "desc", "use",
    "symbol", "pattern",
}
ALLOWED_ATTRS = {
    "id", "class", "viewbox", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r",
    "rx", "ry", "d", "points", "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width",
    "stroke-linecap", "stroke-linejoin", "stroke-opacity", "stroke-dasharray", "stroke-dashoffset",
    "stroke-miterlimit", "opacity", "transform", "font-family", "font-size", "font-weight",
    "font-style", "text-anchor", "dominant-baseline", "letter-spacing", "offset", "stop-color",
    "stop-opacity", "gradientunits", "gradienttransform", "spreadmethod", "fx", "fy", "clip-path",
    "clip-rule", "mask", "preserveaspectratio", "style", "href", "patternunits", "patterntransform",
    "direction", "xml:space", "version", "dx", "dy", "rotate", "visibility", "display",
}
URL_RE = re.compile(r"url\(\s*['\"]?\s*([^)'\"\s]*)", re.IGNORECASE)
BAD_VALUE_RE = re.compile(r"javascript:|vbscript:|data:|expression\s*\(|@import|behavior\s*:", re.I)


class BrandingError(Exception):
    def __init__(self, code: str, http_status: int = 422):
        super().__init__(code)
        self.code = code
        self.http_status = http_status


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _attr_name(name: str) -> str:
    if name.startswith("{"):
        ns, local = name[1:].split("}", 1)
        if ns == XLINK_NS and local == "href":
            return "href"
        if ns == "http://www.w3.org/XML/1998/namespace":
            return "xml:" + local
        return ""  # any other namespaced attribute is dropped
    return name.lower()


def _safe_value(name: str, value: str) -> bool:
    if BAD_VALUE_RE.search(value):
        return False
    if name == "href":
        return value.startswith("#")  # internal references only
    for target in URL_RE.findall(value):
        if not target.startswith("#"):
            return False
    return True


def sanitize_svg(raw: bytes) -> bytes:
    """Return a rebuilt SVG that keeps only allow-listed elements and attributes."""
    try:
        root = SafeET.fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except Exception as exc:  # defusedxml raises several types; all mean "not a safe SVG"
        raise BrandingError("invalid_svg") from exc
    if _local(root.tag) != "svg":
        raise BrandingError("invalid_svg")

    def rebuild(node) -> ET.Element | None:
        name = _local(node.tag)
        if name not in ALLOWED_ELEMENTS:
            return None
        canonical = {"lineargradient": "linearGradient", "radialgradient": "radialGradient",
                     "clippath": "clipPath"}.get(name, name)
        out = ET.Element(f"{{{SVG_NS}}}{canonical}")
        for key, value in node.attrib.items():
            attr = _attr_name(key)
            if not attr or attr.startswith("on") or attr not in ALLOWED_ATTRS:
                continue
            if not _safe_value(attr, value):
                continue
            if attr == "href":
                out.set(f"{{{XLINK_NS}}}href", value)
                out.set("href", value)
            elif attr == "viewbox":
                out.set("viewBox", value)
            elif attr in {"gradientunits", "gradienttransform", "spreadmethod", "preserveaspectratio",
                          "patternunits", "patterntransform"}:
                out.set({"gradientunits": "gradientUnits", "gradienttransform": "gradientTransform",
                         "spreadmethod": "spreadMethod", "preserveaspectratio": "preserveAspectRatio",
                         "patternunits": "patternUnits", "patterntransform": "patternTransform"}[attr],
                        value)
            else:
                out.set(attr, value)
        if node.text and name in {"text", "tspan", "title", "desc"}:
            out.text = node.text
        for child in list(node):
            kept = rebuild(child)
            if kept is not None:
                out.append(kept)
                if child.tail and name in {"text", "tspan"}:
                    kept.tail = child.tail
        return out

    clean = rebuild(root)
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)
    data = ET.tostring(clean, encoding="utf-8", xml_declaration=False)
    if len(data) > MAX_UPLOAD_BYTES:
        raise BrandingError("file_too_large", 413)
    return data


def normalize_png(raw: bytes) -> bytes:
    """Decode, cap the size, and re-encode a PNG. Drops metadata and anything that is not pixels."""
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise BrandingError("invalid_png")
    try:
        probe = Image.open(BytesIO(raw))
        if probe.format != "PNG" or probe.width * probe.height > 4096 * 4096:
            raise BrandingError("invalid_png")
        probe.verify()
        image = Image.open(BytesIO(raw))
        image.load()
    except BrandingError:
        raise
    except Exception as exc:
        raise BrandingError("invalid_png") from exc
    image = image.convert("RGBA")
    image.thumbnail((MAX_RASTER_SIDE, MAX_RASTER_SIDE))
    out = BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _put(db: Session, tenant_id: str, kind: str, content_type: str, data: bytes, actor: str) -> None:
    row = db.get(TenantBrandAsset, (tenant_id, kind))
    if row is None:
        row = TenantBrandAsset(tenant_id=tenant_id, kind=kind)
        db.add(row)
    row.content_type = content_type
    row.data = data
    row.sha256 = hashlib.sha256(data).hexdigest()
    row.size_bytes = len(data)
    row.updated_by = actor[:160]
    row.updated_at = datetime.now(timezone.utc)


def store_logo(db: Session, tenant_id: str, filename: str, content_type: str, raw: bytes,
               raster: bytes | None, actor: str) -> TenantBrandAsset:
    if not raw:
        raise BrandingError("empty_file")
    if len(raw) > MAX_UPLOAD_BYTES or (raster is not None and len(raster) > MAX_UPLOAD_BYTES * 2):
        raise BrandingError("file_too_large", 413)
    name = (filename or "").lower()
    is_png = raw.startswith(b"\x89PNG\r\n\x1a\n")
    is_svg = not is_png and (name.endswith(".svg") or content_type == "image/svg+xml")
    if is_png:
        data = normalize_png(raw)
        _put(db, tenant_id, LOGO, "image/png", data, actor)
        _put(db, tenant_id, LOGO_RASTER, "image/png", data, actor)
    elif is_svg:
        data = sanitize_svg(raw)
        _put(db, tenant_id, LOGO, "image/svg+xml", data, actor)
        existing = db.get(TenantBrandAsset, (tenant_id, LOGO_RASTER))
        if raster:
            _put(db, tenant_id, LOGO_RASTER, "image/png", normalize_png(raster), actor)
        elif existing is not None:
            db.delete(existing)  # an old raster would not match the new logo
    else:
        raise BrandingError("unsupported_type", 415)
    db.flush()
    record_audit_event(db, tenant_id, "branding.logo_updated", "tenant_brand_asset", tenant_id,
                       {"content_type": "image/png" if is_png else "image/svg+xml", "actor": actor})
    return db.get(TenantBrandAsset, (tenant_id, LOGO))


def delete_logo(db: Session, tenant_id: str, actor: str) -> bool:
    rows = db.query(TenantBrandAsset).filter_by(tenant_id=tenant_id).all()
    for row in rows:
        db.delete(row)
    if rows:
        record_audit_event(db, tenant_id, "branding.logo_deleted", "tenant_brand_asset", tenant_id,
                           {"actor": actor})
    return bool(rows)


def get_logo(db: Session, tenant_id: str, kind: str = LOGO) -> TenantBrandAsset | None:
    return db.get(TenantBrandAsset, (tenant_id, kind))


# Poster ---------------------------------------------------------------------------------------
# Pixel sizes at 200 dpi, so the PDF page is exactly A4 or A5. "share" is a phone-friendly PNG.
SIZES = {"a4": (1654, 2339), "a5": (1165, 1654), "share": (1080, 1528)}
DPI = 200
CREAM = (245, 237, 227)
TEAL = (15, 94, 90)
WHITE = (255, 255, 255)


def _asset(name: str) -> Image.Image:
    return Image.open(ASSETS / name).convert("RGBA")


def _fit(image: Image.Image, box_w: int, box_h: int) -> Image.Image:
    scale = min(box_w / image.width, box_h / image.height)
    size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
    return image.resize(size, Image.LANCZOS)


def build_poster(portal_url: str, logo_png: bytes | None, size: str) -> Image.Image:
    """Business logo on top, the QR in the middle, Rafiq and the attribution line at the bottom."""
    if size not in SIZES:
        raise BrandingError("invalid_size")
    width, height = SIZES[size]
    unit = width / 100
    page = Image.new("RGB", (width, height), CREAM)
    draw = ImageDraw.Draw(page)
    margin = int(5 * unit)
    draw.rounded_rectangle((margin, margin, width - margin, height - margin), radius=int(4 * unit),
                           fill=WHITE, outline=(229, 220, 208), width=max(2, int(unit * 0.25)))

    y = margin + int(6 * unit)
    if logo_png:
        logo = _fit(Image.open(BytesIO(logo_png)).convert("RGBA"), int(48 * unit), int(22 * unit))
        page.paste(logo, ((width - logo.width) // 2, y + (int(22 * unit) - logo.height) // 2), logo)
    y += int(22 * unit) + int(4 * unit)

    cta = _fit(_asset("cta.png"), int(80 * unit), int(18 * unit))
    page.paste(cta, ((width - cta.width) // 2, y), cta)
    y += cta.height + int(3 * unit)

    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2, box_size=10)
    qr.add_data(portal_url)
    qr.make(fit=True)
    qr_side = int(58 * unit)
    qr_img = qr.make_image(fill_color=TEAL, back_color="white").convert("RGB")
    qr_img = qr_img.resize((qr_side, qr_side), Image.NEAREST)
    pad = int(2 * unit)
    qx = (width - qr_side) // 2
    draw.rounded_rectangle((qx - pad, y - pad, qx + qr_side + pad, y + qr_side + pad),
                           radius=int(3 * unit), outline=TEAL, width=max(3, int(unit * 0.6)), fill=WHITE)
    page.paste(qr_img, (qx, y))

    footer = _fit(_asset("footer.png"), int(80 * unit), int(16 * unit))
    footer_y = height - margin - int(4 * unit) - footer.height
    page.paste(footer, ((width - footer.width) // 2, footer_y), footer)
    return page


def poster_bytes(portal_url: str, logo_png: bytes | None, size: str, fmt: str) -> tuple[bytes, str]:
    if fmt not in ("pdf", "png"):
        raise BrandingError("invalid_format")
    page = build_poster(portal_url, logo_png, size)
    out = BytesIO()
    if fmt == "pdf":
        page.save(out, format="PDF", resolution=DPI)
        return out.getvalue(), "application/pdf"
    page.save(out, format="PNG", optimize=True, dpi=(DPI, DPI))
    return out.getvalue(), "image/png"
