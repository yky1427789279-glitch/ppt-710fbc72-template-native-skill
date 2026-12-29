"""Batch geometry / typography / contrast audit (warn-only).

``run_batch_audit`` measures the final PPTX against the run artifacts
(``template_profile.json``, ``template_map.json``, ``render_report.json``) and
writes ``geometry-report.json`` into ``out_dir``.

It complements — and never duplicates — the finalize compliance checks
(``render_fonts``, ``footer_and_page_numbers``, ``figure_policy``,
``render_overflow_clipping``): it adds title/footer/page-number rectangle
uniformity, the explicit font-size ladder, empty-placeholder residue, image
aspect fidelity, WCAG 2.x contrast and a theme-font audit.

Every finding carries ``severity == "warn"``: nothing here can fail a run or
change delivery status.  Missing or unreadable inputs degrade to
``not_executed`` entries instead of raising.
"""
from __future__ import annotations

import colorsys
import re
from collections import Counter
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from .core import estimate_lines, now_iso, read_json, write_json

try:  # python-pptx is the only non-stdlib dependency
    from pptx import Presentation
    from pptx.oxml.ns import qn
except Exception:  # pragma: no cover - degrades to not_executed at runtime
    Presentation = None  # type: ignore
    qn = None  # type: ignore

SCHEMA = "batch-audit/v1"
EMU_PER_PT = 12700
RECT_TOLERANCE = 0.01  # 1 % of slide width / height
MAX_FINDINGS = 200
MAX_SAMPLES = 20
NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
DEFAULT_POLICY = {
    "contrast_min_ratio": 4.5,
    "contrast_min_ratio_large": 3.0,
    "aspect_tolerance": 0.03,
    "hard_min_body_pt": 14.0,
    "hard_min_caption_pt": 10.0,
    "hard_min_title_pt": 20.0,
    "hard_min_label_pt": 10.0,
    "hard_min_table_pt": 10.0,
    "title_max_lines": 2,
    "figure_min_short_side_pt": 144.0,
}
_SYSCLR = {"windowtext": "000000", "window": "FFFFFF"}
_SCHEME_ALIASES = {"tx1": "dk1", "bg1": "lt1", "tx2": "dk2", "bg2": "lt2"}
_EXCLUDED_ROLES = {"cover", "section", "divider"}
_FONT_KEYS = ("major_latin", "major_ea", "minor_latin", "minor_ea")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
# Font-name fragments that indicate a CJK-capable face in an exported PDF.
_CJK_FONT_HINTS = (
    "notosanssc", "notosanscjk", "notoserifsc", "notoserifcjk", "sourcehan", "msyh", "microsoftyahei",
    "simsun", "simhei", "kaiti", "fangsong", "msgothic", "msmincho", "hiragino", "pingfang",
    "wenquanyi", "droidsansfallback", "arialunicode", "stsong", "stheiti",
)
# Label-shaped paragraphs: a card's numbered step label, a key-message band or a
# key-number band is annotation text, not body prose, so it carries the label floor.
_LABEL_SHAPES = ("CLAIM_", "CALLOUT_")
_COMPOSITE_TEXT_SHAPES = ("CARD_TEXT_",)


# ---------------------------------------------------------------------------
# Small defensive helpers
# ---------------------------------------------------------------------------

def _policy_values(policy: Any) -> dict[str, float]:
    """Policy thresholds, falling back to the documented defaults."""
    values = dict(DEFAULT_POLICY)
    if isinstance(policy, dict):
        for key, default in DEFAULT_POLICY.items():
            raw = policy.get(key)
            if raw is None or isinstance(raw, bool):
                continue
            try:
                values[key] = type(default)(raw)
            except (TypeError, ValueError):
                continue
    return values


def _as_dict(value: Any) -> dict[str, Any] | None:
    """Accept a dict, a JSON file path or None; never raise."""
    if isinstance(value, dict):
        return value
    if isinstance(value, (str, Path)):
        try:
            loaded = read_json(value)
        except Exception:
            return None
        return loaded if isinstance(loaded, dict) else None
    return None


def _add(sink, fid, slide, metric, expected, actual, message, *, violation=True, uniformity=False):
    """Record a warn-only finding; violations drive ``all_pass``."""
    if len(sink["findings"]) < MAX_FINDINGS:
        sink["findings"].append(
            {
                "id": fid,
                "severity": "warn",
                "slide": slide,
                "metric": metric,
                "expected": expected,
                "actual": actual,
                "message": message,
            }
        )
    if violation:
        sink["violations"].append(fid)
    if uniformity:
        sink["uniformity"].append(fid)


def _rect(shape) -> tuple[int, int, int, int] | None:
    try:
        return (int(shape.left or 0), int(shape.top or 0), int(shape.width or 0), int(shape.height or 0))
    except Exception:
        return None


def _ph_type(shape) -> str:
    try:
        return str(shape.placeholder_format.type).split(" ")[0].split(".")[-1].upper()
    except Exception:
        return ""


def _role(shape) -> str:
    """Classify a shape for the font ladder; unknown shapes stay ``other``.

    ``CLAIM_`` (key-message band) and ``CALLOUT_`` (key-number band) are label
    shapes: they are short annotation text with the label floor, not body prose.
    """
    name = str(getattr(shape, "name", "") or "")
    ph = _ph_type(shape)
    if ph in {"TITLE", "CENTER_TITLE"} or name.startswith("TITLE_"):
        return "title"
    if name.startswith("CAPTION_"):
        return "caption"
    if ph in {"FOOTER", "SLIDE_NUMBER", "DATE"} or name.startswith(("FOOTER_", "PAGE_NUMBER_")):
        return "footer"
    if getattr(shape, "has_table", False):
        return "table"
    if name.startswith(_LABEL_SHAPES):
        return "label"
    if ph in {"BODY", "OBJECT", "TEXT"} or name.startswith(("BODY_", "CARD_TEXT_")):
        return "body"
    return "other"


def _shape_text(shape) -> str:
    try:
        if getattr(shape, "has_text_frame", False):
            return (shape.text_frame.text or "").strip()
    except Exception:
        pass
    return ""


def _has_graphic(shape) -> bool:
    if getattr(shape, "has_table", False) or getattr(shape, "has_chart", False):
        return True
    try:
        return str(shape.shape_type).split(" ")[0].split(".")[-1].upper() in {"PICTURE", "LINKED_PICTURE"}
    except Exception:
        return False


def _iter_runs(shape):
    """Yield (label, paragraph, run, cell_element) for text frames and table cells."""
    try:
        if getattr(shape, "has_text_frame", False):
            for pi, para in enumerate(shape.text_frame.paragraphs):
                for run in para.runs:
                    yield f"p{pi}", para, run, None
        if getattr(shape, "has_table", False):
            for ri, row in enumerate(shape.table.rows):
                for ci, cell in enumerate(row.cells):
                    for para in cell.text_frame.paragraphs:
                        for run in para.runs:
                            yield f"cell{ri}-{ci}", para, run, cell._tc
    except Exception:
        return


def _run_size(run) -> float | None:
    try:
        return round(float(run.font.size.pt), 2) if run.font.size is not None else None
    except Exception:
        return None


def _run_bold(run) -> bool | None:
    try:
        return None if run.font.bold is None else bool(run.font.bold)
    except Exception:
        return None


def _layout_size(layout: Any, types: set[str]) -> float | None:
    if not isinstance(layout, dict):
        return None
    for ph in layout.get("placeholders") or []:
        if isinstance(ph, dict) and str(ph.get("type") or "").upper() in types:
            size = ph.get("size_pt")
            if isinstance(size, (int, float)) and not isinstance(size, bool):
                return float(size)
    return None


def _explicit_size(shape) -> float | None:
    for _label, _para, run, _cell in _iter_runs(shape):
        size = _run_size(run)
        if size is not None:
            return size
    return None


# ---------------------------------------------------------------------------
# Colour resolution (best effort; unresolvable colours are never guessed)
# ---------------------------------------------------------------------------

def _hex_to_rgb(value: Any) -> tuple[int, int, int] | None:
    try:
        text = str(value or "").strip().lstrip("#").upper()
        if len(text) != 6:
            return None
        return tuple(int(text[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    except Exception:
        return None


def _apply_modifiers(rgb, element):
    """Best-effort lumMod / lumOff / tint / shade (OOXML values are 1/1000 %)."""
    channels = [c / 255.0 for c in rgb]
    for child in element:
        tag = child.tag.split("}")[-1]
        try:
            amount = int(child.get("val")) / 100000.0
        except (TypeError, ValueError):
            continue
        if tag in {"lumMod", "lumOff"}:
            h, l, s = colorsys.rgb_to_hls(*channels)
            l = max(0.0, min(1.0, l * amount if tag == "lumMod" else l + amount))
            channels = list(colorsys.hls_to_rgb(h, l, s))
        elif tag == "tint":
            channels = [c * amount + (1.0 - amount) for c in channels]
        elif tag == "shade":
            channels = [c * amount for c in channels]
    return tuple(max(0, min(255, int(round(c * 255)))) for c in channels)


def _resolve_color(element, theme: dict[str, str]):
    """Resolve an OOXML colour element to (r, g, b); None when unresolvable."""
    if element is None:
        return None
    tag = element.tag.split("}")[-1]
    if tag == "srgbClr":
        base = element.get("val")
    elif tag == "sysClr":
        base = element.get("lastClr")
    elif tag == "schemeClr":
        name = str(element.get("val") or "").lower()
        base = theme.get(_SCHEME_ALIASES.get(name, name)) or theme.get(name)
    else:
        return None
    base = _SYSCLR.get(str(base or "").lower(), base)
    rgb = _hex_to_rgb(base)
    return None if rgb is None else _apply_modifiers(rgb, element)


def _solid_fill_color(element, theme):
    """Colour of an element's own ``a:solidFill`` child; None when absent."""
    if element is None or qn is None:
        return None
    fill = element.find(qn("a:solidFill"))
    if fill is None:
        return None
    for tag in ("a:srgbClr", "a:schemeClr", "a:sysClr"):
        child = fill.find(qn(tag))
        if child is not None:
            return _resolve_color(child, theme)
    return None


def _bg_element_color(element, theme):
    """Slide/master ``p:bg`` colour (solid fill or ``p:bgRef`` colour)."""
    if element is None or qn is None:
        return None
    bg = element.find(".//" + qn("p:bg"))
    if bg is None:
        return None
    for tag in ("a:srgbClr", "a:schemeClr", "a:sysClr"):
        child = bg.find(".//" + qn(tag))
        if child is not None:
            return _resolve_color(child, theme)
    return None


def _theme_colors(prs, profile: dict[str, Any] | None) -> dict[str, str]:
    """Theme colour scheme from the deck itself, else from the template profile."""
    colors: dict[str, str] = {}
    try:
        for part in prs.part.package.iter_parts():
            name = str(part.partname)
            if "theme" in name and "theme1.xml" in name:
                scheme = ET.fromstring(part.blob).find(".//a:clrScheme", NS)
                for child in scheme if scheme is not None else []:
                    for sub in child:
                        # sysClr carries the usable value in lastClr, not in val.
                        value = sub.get("lastClr") if sub.tag.endswith("}sysClr") else sub.get("val")
                        if value:
                            colors[child.tag.split("}")[-1]] = str(value).upper()
                break
    except Exception:
        colors = {}
    if not colors:
        for key, value in (((profile or {}).get("theme") or {}).get("colors") or {}).items():
            if value:
                colors[str(key)] = _SYSCLR.get(str(value).lower(), str(value).upper())
    return colors


def _luminance(rgb) -> float:
    def channel(value: float) -> float:
        c = value / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(fg, bg) -> float:
    a, b = _luminance(fg), _luminance(bg)
    return round((max(a, b) + 0.05) / (min(a, b) + 0.05), 2)


def _run_color(run, para, theme):
    rpr = run._r.find(qn("a:rPr")) if qn is not None else None
    color = _solid_fill_color(rpr, theme)
    if color is None and qn is not None:
        ppr = para._p.find(qn("a:pPr"))
        color = _solid_fill_color(ppr.find(qn("a:defRPr")) if ppr is not None else None, theme)
    return color


def _shape_fill(shape, theme):
    """Explicit solid fill of a shape's own spPr; None when absent or noFill."""
    return _solid_fill_color(getattr(shape._element, "spPr", None), theme)


def _underlay_color(slide, shape, theme):
    """Fill of the topmost filled shape underneath ``shape`` (document z-order).

    Only shapes drawn before the text shape and covering at least half of its
    area count; partial overlaps are never treated as the background.
    """
    rect = _rect(shape)
    if not rect or rect[2] <= 0 or rect[3] <= 0:
        return None
    area = rect[2] * rect[3]
    color = None
    for other in slide.shapes:
        if other._element is shape._element:
            break  # later shapes are drawn above the text shape
        other_rect = _rect(other)
        if not other_rect:
            continue
        overlap_w = min(rect[0] + rect[2], other_rect[0] + other_rect[2]) - max(rect[0], other_rect[0])
        overlap_h = min(rect[1] + rect[3], other_rect[1] + other_rect[3]) - max(rect[1], other_rect[1])
        if overlap_w <= 0 or overlap_h <= 0 or overlap_w * overlap_h < 0.5 * area:
            continue
        fill = _shape_fill(other, theme)
        if fill is not None:
            color = fill
    return color


def _background_color(shape, slide, master, theme, text_rgb, cell):
    """Effective background: own fill → underlay → slide bg → master bg → theme."""
    if cell is not None:
        # Cell backgrounds otherwise come from the table style, which python-pptx
        # does not resolve; only an explicit cell fill is measurable, never guessed.
        return _solid_fill_color(cell.find(qn("a:tcPr")) if qn is not None else None, theme)
    color = _shape_fill(shape, theme)
    if color is None:
        color = _underlay_color(slide, shape, theme)
    if color is None:
        color = _bg_element_color(slide._element, theme)
    if color is None and master is not None:
        color = _bg_element_color(master._element, theme)
    if color is None and theme and text_rgb is not None:
        key = "lt1" if _luminance(text_rgb) < 0.5 else "dk1"
        color = _hex_to_rgb(theme.get(key))
    return color


# ---------------------------------------------------------------------------
# Deck scan
# ---------------------------------------------------------------------------

def _open_deck(pptx_path: Any, not_executed: list[str]):
    if Presentation is None:
        not_executed.append("deck_scan: python-pptx is not importable")
        return None
    if not pptx_path:
        not_executed.append("deck_scan: no pptx path supplied")
        return None
    path = Path(str(pptx_path))
    if not path.is_file():
        not_executed.append(f"deck_scan: pptx not found ({path.name})")
        return None
    try:
        return Presentation(str(path))
    except Exception as exc:
        not_executed.append(f"deck_scan: {type(exc).__name__}")
        return None


def _picture_info(shape) -> dict[str, Any] | None:
    """Placed vs source aspect ratio (crop adjusted) for a picture shape."""
    try:
        px = shape.image.size
        crops = [float(getattr(shape, attr, 0.0) or 0.0) for attr in ("crop_left", "crop_right", "crop_top", "crop_bottom")]
    except Exception:
        return None
    rect = _rect(shape)
    if not px or not px[0] or not px[1] or not rect or rect[2] <= 0 or rect[3] <= 0:
        return None
    eff_w = px[0] * max(0.0, 1.0 - crops[0] - crops[1])
    eff_h = px[1] * max(0.0, 1.0 - crops[2] - crops[3])
    if eff_w <= 0 or eff_h <= 0:
        return None
    source_ratio = eff_w / eff_h
    placed_ratio = rect[2] / rect[3]
    return {
        "name": str(getattr(shape, "name", "") or ""),
        "source_ratio": round(source_ratio, 4),
        "placed_ratio": round(placed_ratio, 4),
        "deviation": round(abs(placed_ratio - source_ratio) / source_ratio, 4),
        "short_side_pt": round(min(rect[2], rect[3]) / EMU_PER_PT, 2),
        "cropped": any(abs(c) > 0.001 for c in crops),
    }


def _scan_slides(prs, profile: dict[str, Any] | None, tmap: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Collect raw per-slide records; no threshold is applied here."""
    layouts: dict[str, dict[str, Any]] = {}
    for layout in (profile or {}).get("layouts") or []:
        if isinstance(layout, dict):
            for key in (layout.get("partname"), layout.get("name")):
                if key:
                    layouts[str(key)] = layout
    mapped: dict[int, dict[str, Any]] = {}
    for entry in (tmap or {}).get("slides") or []:
        if isinstance(entry, dict) and entry.get("slide"):
            try:
                mapped[int(entry["slide"])] = entry
            except (TypeError, ValueError):
                continue
    records: list[dict[str, Any]] = []
    for index, slide in enumerate(prs.slides, start=1):
        entry = mapped.get(index) or {}
        key = entry.get("layout_partname") or entry.get("layout")
        if not key:
            try:
                key = str(slide.slide_layout.part.partname)
            except Exception:
                key = None
        layout = layouts.get(str(key)) if key else None
        role = entry.get("role")
        if role is None and isinstance(layout, dict):
            role = "cover" if layout.get("is_cover") else ("section" if layout.get("is_section") else "content")
        record: dict[str, Any] = {
            "slide": index,
            "role": role,
            "layout": layout,
            "title_rect": None,
            "title_text": "",
            "title_size_pt": None,
            "footer_rect": None,
            "number_rect": None,
            "empty_placeholders": [],
            "runs": [],
            "pictures": [],
            "has_cjk": False,
        }
        for shape in slide.shapes:
            rect = _rect(shape)
            shape_role = _role(shape)
            name = str(getattr(shape, "name", "") or "")
            ph = _ph_type(shape)
            if shape_role == "title" and record["title_rect"] is None:
                record["title_rect"] = rect
                record["title_text"] = _shape_text(shape)
                record["title_size_pt"] = _explicit_size(shape) or _layout_size(layout, {"TITLE", "CENTER_TITLE"})
            if record["footer_rect"] is None and (name.startswith("FOOTER_") or ph == "FOOTER"):
                record["footer_rect"] = rect
            if record["number_rect"] is None and (name.startswith("PAGE_NUMBER_") or ph == "SLIDE_NUMBER"):
                record["number_rect"] = rect
            if getattr(shape, "is_placeholder", False) and not _shape_text(shape) and not _has_graphic(shape):
                record["empty_placeholders"].append(name or "placeholder")
            shape_runs: list[dict[str, Any]] = []
            for label, _para, run, _cell in _iter_runs(shape):
                try:
                    font_name = run.font.name
                except Exception:
                    font_name = None
                shape_runs.append(
                    {
                        "role": shape_role,
                        "where": label,
                        "size_pt": _run_size(run),
                        "bold": _run_bold(run),
                        "font": str(font_name) if font_name else None,
                    }
                )
            # A composite text shape (a card) carries a bold lead label above its body
            # prose. The label is annotation text and uses the label floor, so it must
            # not be measured against the body floor.
            if shape_runs and name.startswith(_COMPOSITE_TEXT_SHAPES):
                sizes = [r["size_pt"] for r in shape_runs if r["size_pt"] is not None]
                if sizes:
                    largest = max(sizes)
                    for r in shape_runs:
                        if r["bold"] and r["size_pt"] is not None and r["size_pt"] < largest:
                            r["role"] = "label"
            record["runs"].extend(shape_runs)
            if _CJK_RE.search(_shape_text(shape) or ""):
                record["has_cjk"] = True
            picture = _picture_info(shape)
            if picture:
                record["pictures"].append(picture)
        records.append(record)
    if records and not any(r["role"] for r in records):
        records[0]["role"] = "cover"  # documented fallback: exclude slide 1 only
    for record in records:
        record["excluded"] = str(record["role"] or "content").lower() in _EXCLUDED_ROLES
    return records


# ---------------------------------------------------------------------------
# Measurements
# ---------------------------------------------------------------------------

def _measure_slide_size(ctx) -> None:
    prs, metrics, geometry, sink = ctx["prs"], ctx["metrics"], ctx["geometry"], ctx["sink"]
    width, height = int(prs.slide_width or 0), int(prs.slide_height or 0)
    metrics["slide_size_emu"] = [width, height]
    metrics["slide_size_distinct"] = 1  # a PPTX has one presentation-level size
    declared = [(ctx["profile"] or {}).get("slide_width_emu"), (ctx["profile"] or {}).get("slide_height_emu")]
    if width and height and all(isinstance(v, int) and not isinstance(v, bool) for v in declared):
        if abs(declared[0] - width) > RECT_TOLERANCE * width or abs(declared[1] - height) > RECT_TOLERANCE * height:
            geometry["slide_size_uniform"] = False
            _add(sink, "slide_size_mismatch", None, "slide_size", declared, [width, height],
                 "deck slide size differs from the profiled template slide size", uniformity=True)
    else:
        ctx["not_executed"].append("slide_size: template profile declares no slide size")


def _measure_uniformity(ctx, content: list[dict[str, Any]]) -> None:
    prs, metrics, geometry, sink = ctx["prs"], ctx["metrics"], ctx["geometry"], ctx["sink"]
    tol_w = RECT_TOLERANCE * int(prs.slide_width or 0)
    tol_h = RECT_TOLERANCE * int(prs.slide_height or 0)
    specs = (
        ("title_rect", "title_rect", "title_rect_uniform", "title_rect_deviation"),
        ("footer_rect", "footer_rect", "footer_rect_uniform", "footer_rect_deviation"),
        ("number_rect", "slide_number_rect", "slide_number_rect_uniform", "slide_number_rect_deviation"),
    )
    for key, metric, geometry_key, fid in specs:
        pairs = [(r["slide"], r[key]) for r in content if r[key] is not None]
        metrics[f"{metric}_present"] = [slide for slide, _rect_ in pairs]
        metrics[f"{metric}_missing"] = [r["slide"] for r in content if r[key] is None]
        metrics[f"{metric}_present_count"] = len(pairs)
        modal = Counter(rect for _slide, rect in pairs).most_common(1)[0][0] if pairs else None
        metrics[f"{metric}_modal"] = list(modal) if modal else None
        deviations = []
        if modal and len(pairs) > 1:
            for slide, rect in pairs:
                deltas = [abs(rect[i] - modal[i]) for i in range(4)]
                if deltas[0] > tol_w or deltas[2] > tol_w or deltas[1] > tol_h or deltas[3] > tol_h:
                    deviations.append({"slide": slide, "rect": list(rect)})
                    _add(sink, fid, slide, metric, list(modal), list(rect),
                         f"{metric} deviates from the modal rect by more than 1% of the slide size",
                         uniformity=True)
        metrics[f"{metric}_deviations"] = deviations[:MAX_SAMPLES]
        geometry[geometry_key] = not deviations
        if not pairs:
            ctx["not_executed"].append(f"{metric}_uniformity: no content slide carries this shape")


def _measure_title_lines(ctx, content: list[dict[str, Any]]) -> None:
    limits, metrics, sink = ctx["limits"], ctx["metrics"], ctx["sink"]
    estimates = []
    for record in content:
        rect, text, size = record["title_rect"], record["title_text"], record["title_size_pt"]
        if not rect or not text:
            continue
        if not size:
            ctx["not_executed"].append(f"title_lines: slide {record['slide']} title size unresolved")
            continue
        lines = estimate_lines(text, rect[2] / EMU_PER_PT, float(size))
        estimates.append({"slide": record["slide"], "lines": lines, "size_pt": size})
        if lines > limits["title_max_lines"]:
            _add(sink, "title_line_overflow", record["slide"], "title_lines", limits["title_max_lines"], lines,
                 "estimated title line count exceeds the policy maximum")
    metrics["title_line_estimates"] = estimates[:MAX_SAMPLES]


def _measure_font_sizes(ctx, records: list[dict[str, Any]]) -> None:
    limits, metrics, sink = ctx["limits"], ctx["metrics"], ctx["sink"]
    floors = {
        "title": limits["hard_min_title_pt"],
        "body": limits["hard_min_body_pt"],
        "caption": limits["hard_min_caption_pt"],
        "label": limits["hard_min_label_pt"],
        "table": limits["hard_min_table_pt"],
    }
    ladder: dict[str, set[float]] = {}
    by_slide: dict[int, dict[str, set[float]]] = {}
    below = {role: 0 for role in floors}
    inherited: dict[int, int] = {}
    for record in records:
        for run in record["runs"]:
            role, size = run["role"], run["size_pt"]
            if size is None:
                inherited[record["slide"]] = inherited.get(record["slide"], 0) + 1
                continue
            ladder.setdefault(role, set()).add(size)
            by_slide.setdefault(record["slide"], {}).setdefault(role, set()).add(size)
            floor = floors.get(role)
            if floor is not None and size < floor:
                below[role] += 1
                _add(sink, f"{role}_font_below_floor", record["slide"], f"{role}_font_size_pt", floor, size,
                     f"{role} run at {size} pt is below the policy floor of {floor} pt")
    metrics["font_size_ladder"] = {role: sorted(sizes) for role, sizes in sorted(ladder.items())}
    metrics["font_size_by_slide"] = {
        slide: {role: sorted(sizes) for role, sizes in sorted(roles.items())}
        for slide, roles in list(sorted(by_slide.items()))[:40]
    }
    metrics["font_size_run_count"] = sum(len(r["runs"]) for r in records)
    metrics["font_size_inherited_runs"] = sum(inherited.values())
    metrics["font_size_below_floor"] = below
    for slide, count in sorted(inherited.items())[:MAX_SAMPLES]:
        _add(sink, "font_size_inherited", slide, "font_size_pt", None, count,
             f"informational: {count} run(s) inherit their font size from the layout/master",
             violation=False)


def _measure_placeholders(ctx, records: list[dict[str, Any]]) -> None:
    metrics, geometry, sink = ctx["metrics"], ctx["geometry"], ctx["sink"]
    residue = [{"slide": r["slide"], "shape": name} for r in records for name in r["empty_placeholders"]]
    for record in records:
        if record["empty_placeholders"]:
            _add(sink, "empty_placeholder_residue", record["slide"], "empty_placeholders", 0,
                 len(record["empty_placeholders"]),
                 "placeholder(s) without text, picture or table: " + ", ".join(record["empty_placeholders"][:6]))
    metrics["empty_placeholder_count"] = len(residue)
    metrics["empty_placeholders"] = residue[:MAX_SAMPLES]
    geometry["empty_placeholder_residue"] = bool(residue)


def _measure_images(ctx, records: list[dict[str, Any]]) -> None:
    limits, metrics, geometry, sink = ctx["limits"], ctx["metrics"], ctx["geometry"], ctx["sink"]
    pictures = [dict(pic, slide=record["slide"]) for record in records for pic in record["pictures"]]
    violations = 0
    for pic in pictures:
        if pic["deviation"] > limits["aspect_tolerance"]:
            violations += 1
            _add(sink, "image_aspect_deviation", pic["slide"], "image_aspect_ratio", pic["source_ratio"],
                 pic["placed_ratio"],
                 f"picture {pic['name']} placed ratio deviates {pic['deviation']:.1%} from its source pixel ratio")
        if pic["short_side_pt"] < limits["figure_min_short_side_pt"]:
            _add(sink, "figure_below_min_short_side", pic["slide"], "figure_short_side_pt",
                 limits["figure_min_short_side_pt"], pic["short_side_pt"],
                 f"picture {pic['name']} short side is below the policy minimum")
    metrics["picture_count"] = len(pictures)
    metrics["image_aspect_violations"] = violations
    metrics["image_aspect_worst"] = sorted(pictures, key=lambda item: -item["deviation"])[:MAX_SAMPLES]
    metrics["figure_short_side_min_pt"] = min((p["short_side_pt"] for p in pictures), default=None)
    geometry["image_aspect_within_tolerance"] = violations == 0
    if not pictures:
        ctx["not_executed"].append("image_aspect: deck contains no picture shapes")


def _measure_contrast(ctx) -> dict[str, Any]:
    prs, limits, sink = ctx["prs"], ctx["limits"], ctx["sink"]
    theme = _theme_colors(prs, ctx["profile"])
    body_threshold = limits["contrast_min_ratio"]
    large_threshold = limits["contrast_min_ratio_large"]
    pairs: list[dict[str, Any]] = []
    unresolved: list[str] = []
    for index, slide in enumerate(prs.slides, start=1):
        try:
            master = slide.slide_layout.slide_master
        except Exception:
            master = None
        for shape in slide.shapes:
            if not (getattr(shape, "has_text_frame", False) or getattr(shape, "has_table", False)):
                continue
            name = str(getattr(shape, "name", "") or "shape")
            for _label, para, run, cell in _iter_runs(shape):
                if not (run.text or "").strip():
                    continue
                fg = _run_color(run, para, theme)
                if fg is None:
                    unresolved.append(f"slide {index}: {name} text colour unresolved")
                    continue
                bg = _background_color(shape, slide, master, theme, fg, cell)
                if bg is None:
                    reason = "table cell background unresolved (table style)" if cell is not None else "background unresolved"
                    unresolved.append(f"slide {index}: {name} {reason}")
                    continue
                size = _run_size(run)
                bold = _run_bold(run)
                ratio = _contrast_ratio(fg, bg)
                threshold = None
                if size is None:
                    unresolved.append(f"slide {index}: {name} font size unresolved (no threshold applied)")
                else:
                    large = size >= 18 or (size >= 14 and bool(bold))
                    threshold = large_threshold if large else body_threshold
                    if ratio < threshold:
                        _add(sink, "contrast_below_threshold", index, "contrast_ratio", threshold, ratio,
                             f"{name}: {ratio}:1 text/background contrast is below the {threshold}:1 threshold")
                pairs.append(
                    {
                        "slide": index,
                        "shape": name,
                        "role": _role(shape),
                        "ratio": ratio,
                        "fg": "%02X%02X%02X" % fg,
                        "bg": "%02X%02X%02X" % bg,
                        "size_pt": size,
                        "bold": bold,
                        "threshold": threshold,
                    }
                )
    pairs.sort(key=lambda item: item["ratio"])
    ctx["metrics"]["contrast_measured_pairs"] = len(pairs)
    ctx["metrics"]["contrast_min_ratio"] = pairs[0]["ratio"] if pairs else None
    return {
        "min_ratio": pairs[0]["ratio"] if pairs else None,
        "pairs": pairs[:MAX_SAMPLES],
        "threshold_body": body_threshold,
        "threshold_large": large_threshold,
        "not_executed": list(dict.fromkeys(unresolved))[:40],
    }


def _font_seen(expected: str, pdf_fonts: list[str]) -> bool:
    needle = "".join(str(expected).split()).lower()
    if not needle:
        return True
    for font in pdf_fonts:
        hay = "".join(str(font).split()).lower()
        if needle in hay or hay in needle:
            return True
    return False


def _measure_font_audit(ctx, records: list[dict[str, Any]]) -> dict[str, Any]:
    not_executed: list[str] = []
    fonts = (((ctx["profile"] or {}).get("theme") or {}).get("fonts")) or {}
    declared = {key: str(fonts[key]) for key in _FONT_KEYS if fonts.get(key)}
    if not declared:
        not_executed.append("theme_declared: template profile carries no theme fonts")
    overrides = sorted({run["font"] for record in records for run in record["runs"] if run.get("font")})
    if not records:
        not_executed.append("explicit_run_overrides: no deck runs were scanned")
    pdf = (ctx["render"] or {}).get("pdf") if isinstance(ctx["render"], dict) else None
    pdf_fonts = [str(f) for f in pdf["fonts"]] if isinstance(pdf, dict) and isinstance(pdf.get("fonts"), list) else []
    not_seen: list[str] = []
    if not pdf_fonts:
        not_executed.append("pdf_embedded: render_report.pdf.fonts is unavailable (pdffonts is not used)")
    else:
        not_seen = [name for name in dict.fromkeys(declared.values()) if not _font_seen(name, pdf_fonts)]
    # East-Asian substitution: the Latin theme font can be present in the PDF while CJK
    # glyphs are rendered with a different font, which is the classic "font fallback
    # changed the layout" risk. Disclose it instead of reporting a clean font audit.
    has_cjk = any(record.get("has_cjk") for record in records)
    ea_declared = [declared[key] for key in ("major_ea", "minor_ea") if declared.get(key)]
    ea_substitution: dict[str, Any] | None = None
    if has_cjk and ea_declared:
        if not pdf_fonts:
            not_executed.append("ea_substitution: render_report.pdf.fonts is unavailable")
        else:
            cjk_fonts = [f for f in pdf_fonts if any(hint in "".join(str(f).split()).lower() for hint in _CJK_FONT_HINTS)]
            declared_covers_cjk = any(_font_seen(name, cjk_fonts) for name in dict.fromkeys(ea_declared)) if cjk_fonts else False
            if cjk_fonts and not declared_covers_cjk:
                ea_substitution = {
                    "declared_ea": list(dict.fromkeys(ea_declared)),
                    "cjk_text_present": True,
                    "pdf_cjk_fonts": cjk_fonts,
                    "pdf_fonts": pdf_fonts,
                    "note": (
                        "The declared East-Asian theme font is not the font that rendered the CJK glyphs in the "
                        "exported PDF, so the export substituted a CJK font. The PPTX keeps the theme font names; "
                        "check line breaks, glyph widths and pagination in the exported PDF."
                    ),
                }
                _add(
                    ctx["sink"],
                    "ea_font_substituted",
                    None,
                    "ea_font",
                    list(dict.fromkeys(ea_declared)),
                    cjk_fonts,
                    "CJK text was rendered with a substituted font in the exported PDF",
                    violation=False,
                )
    return {
        "theme_declared": declared,
        "explicit_run_overrides": overrides,
        "pdf_embedded": pdf_fonts,
        "declared_not_seen": not_seen,
        "ea_substitution": ea_substitution,
        "not_executed": not_executed,
        "note": "pdffonts is not available; PDF font names come only from render_report.pdf.fonts.",
    }


def _run_measurements(ctx) -> None:
    prs = ctx["prs"]
    records = _scan_slides(prs, ctx["profile"], ctx["tmap"])
    content = [record for record in records if not record["excluded"]]
    ctx["metrics"]["slide_count"] = len(records)
    ctx["metrics"]["content_slide_count"] = len(content)
    ctx["metrics"]["excluded_slides"] = [r["slide"] for r in records if r["excluded"]]
    # Each measurement is isolated: one failing sub-audit degrades to not_executed
    # instead of losing the measurements that already succeeded.
    steps = (
        ("slide_size", lambda: _measure_slide_size(ctx)),
        ("uniformity", lambda: _measure_uniformity(ctx, content)),
        ("title_lines", lambda: _measure_title_lines(ctx, content)),
        ("font_sizes", lambda: _measure_font_sizes(ctx, records)),
        ("placeholders", lambda: _measure_placeholders(ctx, records)),
        ("images", lambda: _measure_images(ctx, records)),
        ("contrast", lambda: ctx.__setitem__("contrast", _measure_contrast(ctx))),
        ("font_audit", lambda: ctx.__setitem__("font_audit", _measure_font_audit(ctx, records))),
    )
    for label, step in steps:
        try:
            step()
        except Exception as exc:
            ctx["not_executed"].append(f"{label}: {type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def run_batch_audit(*, pptx_path, template_profile, template_map, render_report, policy, out_dir) -> dict:
    """Measure geometry / typography / contrast and write ``geometry-report.json``.

    Warn-only: no finding uses a severity other than ``"warn"`` and nothing here
    changes delivery status.  Any missing input degrades to ``not_executed``.
    """
    limits = _policy_values(policy)
    not_executed: list[str] = []
    metrics: dict[str, Any] = {"not_executed": not_executed}
    geometry = {
        "title_rect_uniform": True,
        "footer_rect_uniform": True,
        "slide_number_rect_uniform": True,
        "slide_size_uniform": True,
        "empty_placeholder_residue": False,
        "image_aspect_within_tolerance": True,
    }
    ctx: dict[str, Any] = {
        "prs": _open_deck(pptx_path, not_executed),
        "profile": _as_dict(template_profile),
        "tmap": _as_dict(template_map),
        "render": _as_dict(render_report),
        "limits": limits,
        "metrics": metrics,
        "geometry": geometry,
        "sink": {"findings": [], "violations": [], "uniformity": []},
        "not_executed": not_executed,
        "contrast": {
            "min_ratio": None,
            "pairs": [],
            "threshold_body": limits["contrast_min_ratio"],
            "threshold_large": limits["contrast_min_ratio_large"],
            "not_executed": ["contrast: deck not scanned"],
        },
        "font_audit": {
            "theme_declared": {},
            "explicit_run_overrides": [],
            "pdf_embedded": [],
            "declared_not_seen": [],
            "not_executed": ["font_audit: deck not scanned"],
            "note": "pdffonts is not available; PDF font names come only from render_report.pdf.fonts.",
        },
    }
    if ctx["prs"] is not None:
        try:
            _run_measurements(ctx)
        except Exception as exc:  # never raise into the pipeline
            not_executed.append(f"batch_audit: {type(exc).__name__}: {exc}")
    result = {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "all_pass": not ctx["sink"]["violations"],
        "batch_consistency": not ctx["sink"]["uniformity"],
        "geometry_consistency": geometry,
        "findings": ctx["sink"]["findings"],
        "metrics": metrics,
        "font_audit": ctx["font_audit"],
        "contrast": ctx["contrast"],
        "report_path": "",
    }
    target = Path(str(out_dir)) / "geometry-report.json" if out_dir else None
    if target is not None:
        result["report_path"] = str(target)
        try:
            write_json(target, result)
        except Exception as exc:
            result["report_path"] = ""
            metrics["report_write_error"] = f"{type(exc).__name__}: {exc}"
    return result
