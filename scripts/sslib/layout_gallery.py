"""Inspectable layout gallery generated from the actual template profile.

The gallery is deliberately a *structural wireframe*, not an Office rendering and
not a visual preview of template artwork.  It scales the profile's real slide and
placeholder EMU geometry, retains the global layout indices across all masters,
and uses the profiled theme colours.  Pillow is optional: every failure produces
an explanatory JSON record instead of breaking text-based ``inspect``.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from .core import now_iso, sha256_file, write_json

GALLERY_FILENAME = "layout-gallery.png"
REPORT_FILENAME = "layout-gallery.json"
GALLERY_NATURE = "structural_wireframe"
GALLERY_DISCLAIMER = "STRUCTURAL WIREFRAME — NOT AN OFFICE RENDER / NOT A TEMPLATE VISUAL PREVIEW"


class GalleryInputError(ValueError):
    """The profile cannot support a faithful structural gallery."""


def _load_pillow():
    """Import lazily so a Pillow-less environment can still run text inspect."""
    from PIL import Image, ImageDraw, ImageFont

    return Image, ImageDraw, ImageFont


def _as_int(value: Any, label: str) -> int:
    if isinstance(value, bool):
        raise GalleryInputError(f"{label} must be an integer, not {value!r}")
    try:
        return int(value)
    except Exception as exc:
        raise GalleryInputError(f"{label} is not an integer: {value!r}") from exc


def normalise_layouts(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalise without renumbering or de-duplicating same-named master layouts.

    ``index`` is the global selector emitted by inspect.  ``master_layout_index``
    is local to its master and is never substituted for that global selector.
    The returned placeholder labels are the exact strings drawn below each card.
    """
    layouts: list[dict[str, Any]] = []
    seen_global: set[int] = set()
    for source in (profile or {}).get("layouts") or []:
        if not isinstance(source, dict):
            raise GalleryInputError("layout entry is not an object")
        global_index = _as_int(source.get("index"), "layout global index")
        master_index = _as_int(source.get("master_index", 0), "layout master index")
        master_layout_index = _as_int(
            source.get("master_layout_index", 0), "master-local layout index"
        )
        if global_index in seen_global:
            raise GalleryInputError(f"duplicate global layout index in profile: {global_index}")
        seen_global.add(global_index)
        name = str(source.get("name") or "(unnamed layout)")
        qualified_name = f"M{master_index + 1}:{name}"
        placeholders: list[dict[str, Any]] = []
        for ph in source.get("placeholders") or []:
            if not isinstance(ph, dict):
                raise GalleryInputError(f"layout {global_index} placeholder is not an object")
            box_raw = ph.get("box") or [0, 0, 0, 0]
            if not isinstance(box_raw, (list, tuple)) or len(box_raw) != 4:
                raise GalleryInputError(f"layout {global_index} placeholder box is not [x,y,w,h]")
            box = [_as_int(v, f"layout {global_index} placeholder box") for v in box_raw]
            item = {
                "idx": _as_int(ph.get("idx", 0), "placeholder idx"),
                "type": str(ph.get("type") or "UNKNOWN").upper(),
                "name": str(ph.get("name") or ""),
                "box": box,
            }
            item["label"] = (
                f"{item['type']} idx={item['idx']} "
                f"[x={box[0]}, y={box[1]}, w={box[2]}, h={box[3]}] EMU"
            )
            placeholders.append(item)
        layouts.append(
            {
                "index": global_index,
                "master_index": master_index,
                "master_layout_index": master_layout_index,
                "name": name,
                "qualified_name": qualified_name,
                "profile_qualified_name": source.get("qualified_name"),
                "partname": source.get("partname"),
                "master_partname": source.get("master_partname"),
                "placeholders": placeholders,
                "heading": (
                    f"GLOBAL {global_index} | selector {qualified_name} | "
                    f"master M{master_index + 1} (master_index={master_index})"
                ),
            }
        )
    layouts.sort(key=lambda item: (item["index"], item["master_index"], item["master_layout_index"]))
    return layouts


def _base_record(profile: dict[str, Any] | None, work_dir: Path) -> dict[str, Any]:
    profile = profile if isinstance(profile, dict) else {}
    output = work_dir / GALLERY_FILENAME
    return {
        "schema": "layout-gallery/v1",
        "generated_at": now_iso(),
        "status": "unavailable",
        "nature": GALLERY_NATURE,
        "nature_label": "structural wireframe (not an Office render or template visual preview)",
        "disclaimer": GALLERY_DISCLAIMER,
        "is_office_render": False,
        "for_planning_only": True,
        "scientific_evidence": False,
        "path": str(output.resolve()),
        "report_path": str((work_dir / REPORT_FILENAME).resolve()),
        "exists": False,
        "source_profile": str((work_dir / "template_profile.json").resolve()),
        "template_sha256": profile.get("sha256"),
        "template_fingerprint": profile.get("fingerprint"),
        "slide_width_emu": profile.get("slide_width_emu"),
        "slide_height_emu": profile.get("slide_height_emu"),
        "slide_size_in": profile.get("slide_size_in"),
        "master_count": profile.get("masters"),
        "layout_count": len(profile.get("layouts") or []),
        "theme_part": (profile.get("theme") or {}).get("part"),
        "theme_colors_profiled": (profile.get("theme") or {}).get("colors") or {},
        "layouts": [],
        "reason_code": None,
        "reason": None,
    }


def _font_candidates(bold: bool) -> list[Path]:
    windows = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if bold:
        names = ["msyhbd.ttc", "msyh.ttc", "simhei.ttf", "segoeuib.ttf", "arialbd.ttf"]
    else:
        names = ["msyh.ttc", "simhei.ttf", "segoeui.ttf", "arial.ttf"]
    candidates = [windows / name for name in names]
    candidates.extend(
        Path(path)
        for path in [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/System/Library/Fonts/PingFang.ttc",
            "/Library/Fonts/Arial Unicode.ttf",
        ]
    )
    return candidates


class _FontBook:
    def __init__(self, image_font):
        self.image_font = image_font
        self.cache: dict[tuple[int, bool], Any] = {}
        self.selected: dict[str, str] = {}

    def get(self, size: int, bold: bool = False):
        key = (size, bold)
        if key in self.cache:
            return self.cache[key]
        font = None
        for candidate in _font_candidates(bold):
            if not candidate.is_file():
                continue
            try:
                font = self.image_font.truetype(str(candidate), size=size)
                self.selected[f"{size}:{'bold' if bold else 'regular'}"] = str(candidate)
                break
            except Exception:
                continue
        if font is None:
            try:
                font = self.image_font.load_default(size=size)
            except TypeError:  # Pillow < 10.1
                font = self.image_font.load_default()
            self.selected[f"{size}:{'bold' if bold else 'regular'}"] = "Pillow default (glyph fallback)"
        self.cache[key] = font
        return font


def _safe_text(draw, xy, text: str, *, font, fill, anchor=None) -> None:
    """Draw CJK when supported; substitute only on encoding-related font failure."""
    kwargs = {"font": font, "fill": fill}
    if anchor:
        kwargs["anchor"] = anchor
    value = str(text)
    try:
        draw.text(xy, value, **kwargs)
    except (UnicodeError, ValueError):
        # Some bitmap default fonts cannot encode CJK.  Never let a missing glyph
        # abort inspect; all original names remain intact in the JSON report.
        draw.text(xy, value.encode("ascii", "replace").decode("ascii"), **kwargs)


def _fit_text(draw, text: Any, font, max_width: int) -> str:
    value = str(text)
    try:
        if draw.textlength(value, font=font) <= max_width:
            return value
        suffix = "…"
        lo, hi = 0, len(value)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if draw.textlength(value[:mid] + suffix, font=font) <= max_width:
                lo = mid
            else:
                hi = mid - 1
        return value[:lo] + suffix
    except Exception:
        return value if len(value) < 70 else value[:67] + "..."


def _rgb(value: Any, fallback: str) -> tuple[int, int, int]:
    # python-pptx profile values can be sRGB val or a system colour's lastClr.
    system = {"windowtext": "000000", "window": "FFFFFF", "btnface": "F0F0F0", "highlight": "0078D4"}
    raw = system.get(str(value or "").replace(" ", "").lower(), str(value or ""))
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", raw):
        raw = fallback
    return tuple(int(raw[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _hex(colour: tuple[int, int, int]) -> str:
    return "#%02X%02X%02X" % colour


def _mix(foreground: tuple[int, int, int], background: tuple[int, int, int], amount: float = 0.13):
    return tuple(round(background[i] * (1 - amount) + foreground[i] * amount) for i in range(3))


def _luminance(colour: tuple[int, int, int]) -> float:
    return (0.2126 * colour[0] + 0.7152 * colour[1] + 0.0722 * colour[2]) / 255


def _theme_colour(colours: dict[str, Any], key: str, fallback: str) -> tuple[int, int, int]:
    return _rgb(colours.get(key), fallback)


def _scaled_rect(box: list[int], slide_rect: list[int], width_emu: int, height_emu: int) -> list[int]:
    x0, y0, x1, y1 = slide_rect
    sw, sh = x1 - x0, y1 - y0
    x, y, w, h = box
    return [
        round(x0 + x * sw / width_emu),
        round(y0 + y * sh / height_emu),
        round(x0 + (x + w) * sw / width_emu),
        round(y0 + (y + h) * sh / height_emu),
    ]


def _render_wireframe(profile, layouts, output_path: Path, Image, ImageDraw, ImageFont) -> dict[str, Any]:
    width_emu = _as_int(profile.get("slide_width_emu"), "slide_width_emu")
    height_emu = _as_int(profile.get("slide_height_emu"), "slide_height_emu")
    if width_emu <= 0 or height_emu <= 0:
        raise GalleryInputError("actual slide width and height must be positive")

    count = len(layouts)
    columns = 1 if count == 1 else (2 if count <= 4 else 3)
    rows = (count + columns - 1) // columns
    margin, gutter, card_w = 34, 26, 700
    header_h, title_h, slide_area_h = 154, 84, 390
    max_placeholders = max((len(item["placeholders"]) for item in layouts), default=0)
    legend_h = max(74, 28 + max_placeholders * 23)
    card_h = title_h + slide_area_h + legend_h + 24
    image_w = margin * 2 + columns * card_w + (columns - 1) * gutter
    image_h = header_h + margin + rows * card_h + (rows - 1) * gutter + margin

    image = Image.new("RGB", (image_w, image_h), (232, 237, 243))
    draw = ImageDraw.Draw(image)
    fonts = _FontBook(ImageFont)
    colours = (profile.get("theme") or {}).get("colors") or {}
    slide_bg = _theme_colour(colours, "lt1", "FFFFFF")
    slide_fg = _theme_colour(colours, "dk1", "000000")
    if abs(_luminance(slide_bg) - _luminance(slide_fg)) < 0.35:
        slide_fg = (0, 0, 0) if _luminance(slide_bg) > 0.5 else (255, 255, 255)
    accent1 = _theme_colour(colours, "accent1", "4F81BD")
    accent2 = _theme_colour(colours, "accent2", "C0504D")
    accent3 = _theme_colour(colours, "accent3", "9BBB59")
    accent4 = _theme_colour(colours, "accent4", "8064A2")
    accent5 = _theme_colour(colours, "accent5", "4BACC6")
    accent6 = _theme_colour(colours, "accent6", "F79646")

    _safe_text(draw, (margin, 24), "TEMPLATE LAYOUT GALLERY — STRUCTURAL WIREFRAME", font=fonts.get(30, True), fill=(23, 34, 48))
    _safe_text(draw, (margin, 66), GALLERY_DISCLAIMER, font=fonts.get(19, True), fill=(155, 45, 45))
    size_in = profile.get("slide_size_in") or [width_emu / 914400, height_emu / 914400]
    size_text = (
        f"Actual profile: {size_in[0]:g} × {size_in[1]:g} in | {width_emu} × {height_emu} EMU | "
        f"{profile.get('masters', '?')} master(s) | {count} layouts | "
        f"theme lt1={_hex(slide_bg)}, dk1={_hex(slide_fg)}, accent1={_hex(accent1)}"
    )
    _safe_text(draw, (margin, 105), _fit_text(draw, size_text, fonts.get(17), image_w - 2 * margin), font=fonts.get(17), fill=(48, 63, 79))
    _safe_text(draw, (margin, 130), "Boxes use actual placeholder EMU geometry; labels are structural, not template text or artwork.", font=fonts.get(15), fill=(67, 81, 96))

    type_colours = {
        "TITLE": accent1,
        "CENTER_TITLE": accent1,
        "SUBTITLE": accent2,
        "BODY": accent5,
        "OBJECT": accent5,
        "TEXT": accent5,
        "PICTURE": accent3,
        "TABLE": accent4,
        "CHART": accent4,
        "FOOTER": accent6,
        "DATE": accent6,
        "SLIDE_NUMBER": accent6,
    }
    rendered_cards: list[dict[str, Any]] = []
    for position, layout in enumerate(layouts):
        row, col = divmod(position, columns)
        card_x = margin + col * (card_w + gutter)
        card_y = header_h + margin + row * (card_h + gutter)
        draw.rounded_rectangle((card_x, card_y, card_x + card_w, card_y + card_h), radius=12, fill=(255, 255, 255), outline=(177, 187, 198), width=2)
        heading = f"GLOBAL {layout['index']} | {layout['qualified_name']}"
        _safe_text(draw, (card_x + 18, card_y + 14), _fit_text(draw, heading, fonts.get(21, True), card_w - 36), font=fonts.get(21, True), fill=(20, 35, 52))
        master = (
            f"master M{layout['master_index'] + 1} | master_index={layout['master_index']} | "
            f"local_layout={layout['master_layout_index']} | {layout.get('master_partname') or '(part unknown)'}"
        )
        _safe_text(draw, (card_x + 18, card_y + 47), _fit_text(draw, master, fonts.get(14), card_w - 36), font=fonts.get(14), fill=(71, 82, 96))

        area_x, area_y = card_x + 22, card_y + title_h
        area_w = card_w - 44
        scale = min(area_w / width_emu, slide_area_h / height_emu)
        slide_w = max(1, round(width_emu * scale))
        slide_h = max(1, round(height_emu * scale))
        slide_x = area_x + (area_w - slide_w) // 2
        slide_y = area_y + (slide_area_h - slide_h) // 2
        slide_rect = [slide_x, slide_y, slide_x + slide_w, slide_y + slide_h]
        draw.rectangle(slide_rect, fill=slide_bg, outline=slide_fg, width=2)
        _safe_text(draw, (slide_x + 8, slide_y + 5), f"WIREFRAME · {slide_w}×{slide_h}px", font=fonts.get(12), fill=slide_fg)

        rendered_placeholders: list[dict[str, Any]] = []
        for ph in layout["placeholders"]:
            rect = _scaled_rect(ph["box"], slide_rect, width_emu, height_emu)
            colour = type_colours.get(ph["type"], accent2)
            # Clip only the drawn line to the slide; exact unmodified geometry is
            # retained in the EMU label and rendered_rect_unclipped_px record.
            clipped = [max(slide_rect[0], rect[0]), max(slide_rect[1], rect[1]), min(slide_rect[2], rect[2]), min(slide_rect[3], rect[3])]
            if clipped[2] >= clipped[0] and clipped[3] >= clipped[1]:
                draw.rectangle(clipped, fill=_mix(colour, slide_bg), outline=colour, width=2)
                label = _fit_text(draw, f"{ph['type']} · idx {ph['idx']}", fonts.get(13, True), max(12, clipped[2] - clipped[0] - 8))
                if clipped[3] - clipped[1] >= 18 and clipped[2] - clipped[0] >= 28:
                    _safe_text(draw, (clipped[0] + 4, clipped[1] + 3), label, font=fonts.get(13, True), fill=slide_fg)
                if ph["type"] == "PICTURE" and clipped[2] - clipped[0] > 12 and clipped[3] - clipped[1] > 12:
                    draw.line((clipped[0], clipped[1], clipped[2], clipped[3]), fill=colour, width=1)
                    draw.line((clipped[0], clipped[3], clipped[2], clipped[1]), fill=colour, width=1)
            rendered_placeholders.append(
                {
                    "idx": ph["idx"],
                    "type": ph["type"],
                    "box_emu": ph["box"],
                    "rect_unclipped_px": rect,
                    "rect_clipped_px": clipped,
                }
            )

        legend_y = card_y + title_h + slide_area_h + 8
        _safe_text(draw, (card_x + 18, legend_y), "PLACEHOLDERS · actual [left, top, width, height] in EMU", font=fonts.get(14, True), fill=(42, 56, 72))
        for ph_pos, ph in enumerate(layout["placeholders"]):
            label = _fit_text(draw, ph["label"], fonts.get(13), card_w - 38)
            _safe_text(draw, (card_x + 20, legend_y + 24 + ph_pos * 23), label, font=fonts.get(13), fill=(50, 62, 75))
        if not layout["placeholders"]:
            _safe_text(draw, (card_x + 20, legend_y + 26), "(no layout placeholders in inspect profile)", font=fonts.get(14), fill=(80, 88, 98))
        rendered_cards.append(
            {
                "global_index": layout["index"],
                "qualified_selector": layout["qualified_name"],
                "master_index": layout["master_index"],
                "master_layout_index": layout["master_layout_index"],
                "card_rect_px": [card_x, card_y, card_x + card_w, card_y + card_h],
                "slide_rect_px": slide_rect,
                "placeholders": rendered_placeholders,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, format="PNG", optimize=True)
    return {
        "width": image_w,
        "height": image_h,
        "columns": columns,
        "rows": rows,
        "fonts": fonts.selected,
        "resolved_theme_colors": {"lt1": _hex(slide_bg), "dk1": _hex(slide_fg), "accent1": _hex(accent1)},
        "rendered_cards": rendered_cards,
    }


def generate_layout_gallery(profile: dict[str, Any] | None, work_dir: str | Path) -> dict[str, Any]:
    """Write ``layout-gallery.png`` plus an always-readable availability record.

    This function is intentionally non-throwing for dependency, font, drawing and
    validation failures.  Callers can therefore keep all existing text inspect,
    workorder and result-skeleton behaviour when the optional image is unavailable.
    """
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    profile = profile if isinstance(profile, dict) else {}
    record = _base_record(profile, work)
    output = work / GALLERY_FILENAME
    temporary = work / ".layout-gallery.tmp.png"
    try:
        # Do not leave a previous run's image looking like the current gallery
        # after a dependency/profile failure.
        output.unlink(missing_ok=True)
        temporary.unlink(missing_ok=True)
        if not (profile.get("layouts") or []):
            raise GalleryInputError("template profile contains no layouts; text inspect remains available")
        layouts = normalise_layouts(profile)
        record["layouts"] = layouts
        try:
            Image, ImageDraw, ImageFont = _load_pillow()
        except Exception as exc:
            record.update(
                {
                    "reason_code": "PILLOW_UNAVAILABLE",
                    "reason": f"Pillow is not importable; gallery unavailable ({type(exc).__name__}: {exc}). Text layout inspection is unchanged.",
                }
            )
            return record
        rendered = _render_wireframe(profile, layouts, temporary, Image, ImageDraw, ImageFont)
        with Image.open(temporary) as check:
            check.load()
            if list(check.size) != [rendered["width"], rendered["height"]]:
                raise RuntimeError(f"PNG size mismatch: {check.size}")
            extrema = check.convert("RGB").getextrema()
            if all(low == high for low, high in extrema):
                raise RuntimeError("generated gallery is a blank single-colour image")
            record["pixel_extrema"] = [list(pair) for pair in extrema]
        temporary.replace(output)
        record.update(rendered)
        record.update(
            {
                "status": "available",
                "exists": True,
                "bytes": output.stat().st_size,
                "sha256": sha256_file(output),
                "reason_code": None,
                "reason": None,
            }
        )
    except GalleryInputError as exc:
        record.update({"reason_code": "INVALID_TEMPLATE_PROFILE", "reason": f"Gallery unavailable: {exc}"})
    except Exception as exc:
        record.update(
            {
                "reason_code": "GALLERY_RENDER_FAILED",
                "reason": f"Gallery unavailable after {type(exc).__name__}: {exc}. Text layout inspection is unchanged.",
            }
        )
    finally:
        temporary.unlink(missing_ok=True)
        record["exists"] = output.is_file() and record.get("status") == "available"
        write_json(work / REPORT_FILENAME, record)
    return record
