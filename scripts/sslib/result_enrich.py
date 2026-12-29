"""Additive ``result.json`` enrichment.

Everything here is derived from artifacts that already exist in the run
(``template_profile.json``, ``template_map.json``, the final PPTX, the compliance
checks and the audit reports). Nothing in this module can change delivery status:
it only adds fields that let a reader verify the delivered deck page by page
without opening the PPTX.
"""
from __future__ import annotations

from typing import Any

SCHEMA_RULE_MAP = "template-rule-map/v1"
SCHEMA_MAPPING = "font-color-layout-mapping/v1"
SCHEMA_COVERAGE = "element-coverage/v1"

_MATERIAL_HINTS = (
    "missing", "not supplied", "no supplied", "absent", "unreadable", "not found", "not provided",
    "缺失", "未提供", "无法读取", "找不到",
)
_RUN_FAILED_HINTS = (
    "could not be produced", "failed", "failure", "error", "unavailable", "timeout", "timed out",
    "exception", "not executed", "失败", "报错", "超时",
)


# ---------------------------------------------------------------------------
# uncertainty taxonomy
# ---------------------------------------------------------------------------

def classify_uncertainty(note: str) -> str:
    """Map a free-text uncertainty to one of the three required classes."""
    text = str(note or "").lower()
    if any(hint in text for hint in _RUN_FAILED_HINTS):
        return "run_failed"
    if any(hint in text for hint in _MATERIAL_HINTS):
        return "material_missing"
    return "cannot_judge"


def categorise_uncertainty(
    uncertainty: list[str] | None,
    *,
    extra_detail: list[dict[str, Any]] | None = None,
    missing_information: list[str] | None = None,
) -> dict[str, Any]:
    """Return prefixed strings plus a structured detail list.

    ``uncertainty`` keeps its list-of-strings shape so an existing contract reader
    still works; each entry gains a ``[category]`` prefix and the structured
    ``uncertainty_detail`` carries the same information field by field.
    """
    prefixed: list[str] = []
    detail: list[dict[str, Any]] = []
    seen: set[str] = set()
    for note in list(uncertainty or []):
        text = str(note or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        category = classify_uncertainty(text)
        prefixed.append(f"[{category}] {text}")
        detail.append({"category": category, "note": text, "source": "finalize"})
    for item in list(extra_detail or []):
        if not isinstance(item, dict):
            continue
        note = str(item.get("note") or "").strip()
        if not note:
            continue
        category = str(item.get("category") or classify_uncertainty(note))
        if category not in {"material_missing", "cannot_judge", "run_failed"}:
            category = classify_uncertainty(note)
        entry = {"category": category, "note": note, "source": str(item.get("source") or "finalize")}
        if note not in seen:
            prefixed.append(f"[{category}] {note}")
            seen.add(note)
        detail.append(entry)
    gaps = [str(g).strip() for g in list(missing_information or []) if str(g).strip()]
    return {
        "uncertainty": prefixed,
        "uncertainty_detail": detail,
        "missing_information": list(dict.fromkeys(gaps)),
    }


# ---------------------------------------------------------------------------
# template rule map
# ---------------------------------------------------------------------------

def _norm_part(value: Any) -> str:
    text = str(value or "")
    return text if text.startswith("/") else ("/" + text if text else "")


def _profile_layout(template_profile: dict[str, Any] | None, partname: Any, name: Any) -> dict[str, Any]:
    layouts = (template_profile or {}).get("layouts") or []
    wanted_part = _norm_part(partname)
    wanted_name = str(name or "")
    for layout in layouts:
        if not isinstance(layout, dict):
            continue
        if wanted_part and _norm_part(layout.get("partname")) == wanted_part:
            return layout
    for layout in layouts:
        if not isinstance(layout, dict):
            continue
        if wanted_name and str(layout.get("name") or "") == wanted_name:
            return layout
        if wanted_name and str(layout.get("qualified_name") or "").endswith(":" + wanted_name):
            return layout
    return {}


def _placeholder_view(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        out.append({
            "idx": item.get("idx"),
            "type": item.get("type") or item.get("placeholder_type"),
            "box": item.get("box") or item.get("rect"),
            "size_pt": item.get("size_pt"),
            "name": item.get("name"),
        })
    return out


def build_template_rule_map(
    template_map: dict[str, Any] | None,
    template_profile: dict[str, Any] | None,
    content_map: list[dict[str, Any]] | None,
    *,
    batch_audit: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Per slide: what the template offered, what was applied, and why."""
    theme = (template_profile or {}).get("theme") or {}
    by_slide = {int(c.get("slide") or 0): c for c in (content_map or []) if isinstance(c, dict)}
    slides = (template_map or {}).get("slides") or []
    font_by_slide = ((batch_audit or {}).get("metrics") or {}).get("font_size_by_slide") or {}
    out: list[dict[str, Any]] = []
    for entry in slides:
        if not isinstance(entry, dict):
            continue
        try:
            slide_no = int(entry.get("slide") or 0)
        except Exception:
            slide_no = 0
        layout = _profile_layout(template_profile, entry.get("layout_partname"), entry.get("layout"))
        cm = by_slide.get(slide_no) or {}
        role = str(cm.get("role") or "")
        original = {
            "layout_placeholders": _placeholder_view(layout.get("placeholders")),
            "theme_fonts": theme.get("fonts") or {},
            "theme_colors": theme.get("colors") or {},
            "title_size_pt": layout.get("title_size_pt"),
            "body_size_pt": layout.get("body_size_pt"),
            "chrome": {
                "footer_box": layout.get("footer_box"),
                "slide_number_box": layout.get("slide_number_box"),
                "date_box": layout.get("date_box"),
            },
            "layout_flags": {
                "is_cover": layout.get("is_cover"),
                "is_section": layout.get("is_section"),
                "has_picture": layout.get("has_picture"),
                "body_slot_count": layout.get("body_slot_count"),
            },
        }
        applied = {
            "placeholder_bindings": entry.get("planned_placeholder_bindings") or entry.get("placeholders") or [],
            "fallbacks": entry.get("fallbacks") or [],
            "autofit": entry.get("autofit") or [],
            "warnings": entry.get("warnings") or [],
            "explicit_sizes_pt": font_by_slide.get(slide_no) or font_by_slide.get(str(slide_no)) or {},
        }
        rationale_parts = []
        if role:
            rationale_parts.append(f"role={role}")
        if entry.get("layout"):
            rationale_parts.append(f"layout={entry.get('layout')}")
        if applied["fallbacks"]:
            rationale_parts.append("placeholder fallback recorded")
        if applied["autofit"]:
            rationale_parts.append("text fitted inside the template rectangle")
        rationale = "; ".join(rationale_parts) or "template layout applied without recorded deviation"
        out.append({
            "slide": slide_no,
            "source_slide": entry.get("source_slide"),
            "role": role or None,
            "target_layout": {
                "name": entry.get("layout"),
                "partname": entry.get("layout_partname"),
                "master_partname": entry.get("master_partname"),
                "reference_layout_partname": entry.get("reference_layout_partname"),
            },
            "placeholders": _placeholder_view(entry.get("placeholders")),
            "template_original": original,
            "applied": applied,
            "rationale": rationale,
            "inheritance": {
                "layout_partname": entry.get("layout_partname"),
                "master_partname": entry.get("master_partname"),
                "reference_layout_partname": entry.get("reference_layout_partname"),
                "inherited_from_template": bool(entry.get("layout_partname")),
            },
        })
    return out


# ---------------------------------------------------------------------------
# font / colour / layout mapping
# ---------------------------------------------------------------------------

def build_font_color_layout_mapping(
    template_profile: dict[str, Any] | None,
    *,
    batch_audit: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
    template_map: dict[str, Any] | None = None,
    slide_count: int | None = None,
) -> dict[str, Any]:
    theme = (template_profile or {}).get("theme") or {}
    fonts = theme.get("fonts") or {}
    colors = theme.get("colors") or {}
    audit = batch_audit or {}
    font_audit = audit.get("font_audit") or {}
    metrics = audit.get("metrics") or {}
    geometry = audit.get("geometry_consistency") or {}
    layouts_used = []
    for entry in (template_map or {}).get("slides") or []:
        if isinstance(entry, dict) and entry.get("layout"):
            layouts_used.append(str(entry.get("layout")))
    policy_version = str((policy or {}).get("version") or "unknown")
    return {
        "schema": SCHEMA_MAPPING,
        "policy_version": policy_version,
        "fonts": {
            "template_original": {
                "major_latin": fonts.get("major_latin"),
                "major_ea": fonts.get("major_ea"),
                "minor_latin": fonts.get("minor_latin"),
                "minor_ea": fonts.get("minor_ea"),
            },
            "applied": {
                "explicit_run_overrides": font_audit.get("explicit_run_overrides") or [],
                "observed_ladder_pt": metrics.get("font_size_ladder") or {},
                "pdf_embedded": font_audit.get("pdf_embedded") or [],
                "declared_not_seen": font_audit.get("declared_not_seen") or [],
                "ea_substitution": font_audit.get("ea_substitution"),
                "floors_pt": {
                    "title": (policy or {}).get("hard_min_title_pt"),
                    "body": (policy or {}).get("hard_min_body_pt"),
                    "label": (policy or {}).get("hard_min_label_pt"),
                    "caption": (policy or {}).get("hard_min_caption_pt"),
                    "table": (policy or {}).get("hard_min_table_pt"),
                },
            },
            "rationale": (
                "Text inherits the template theme fonts; an explicit run size is written only where the "
                "layout defines none, and no run is auto-shrunk below the policy floors."
            ),
        },
        "colors": {
            "template_original": colors,
            "applied": {
                "body_text": colors.get("dk1") or colors.get("tx1"),
                "accent_text": "theme accent1, adjusted only when the resolved contrast is below the policy ratio",
                "card_fill": "theme accent1 blended 90% toward white",
                "callout_fill": "theme accent1 blended 86% toward white",
                "contrast_min_ratio": (policy or {}).get("contrast_min_ratio"),
                "contrast_min_ratio_large": (policy or {}).get("contrast_min_ratio_large"),
                "measured_min_ratio": (audit.get("contrast") or {}).get("min_ratio"),
            },
            "rationale": (
                "Colours come from the template theme; a text colour is darkened or lightened only to reach "
                "the policy contrast ratio against the resolved background, and geometry is never changed for it."
            ),
        },
        "layout": {
            "template_original": {
                "slide_width_emu": (template_profile or {}).get("slide_width_emu"),
                "slide_height_emu": (template_profile or {}).get("slide_height_emu"),
                "masters": (template_profile or {}).get("masters"),
                "layouts": len((template_profile or {}).get("layouts") or []),
            },
            "applied": {
                "slides": slide_count,
                "layouts_used": list(dict.fromkeys(layouts_used)),
                "geometry_consistency": geometry,
            },
            "rationale": (
                "Each slide uses a real template layout; placeholder geometry is inherited and only the "
                "content inside a placeholder is fitted."
            ),
        },
    }


# ---------------------------------------------------------------------------
# six-element coverage
# ---------------------------------------------------------------------------

def build_element_coverage(
    *,
    checks: list[dict[str, Any]] | None,
    plan: dict[str, Any] | None,
    content_map: list[dict[str, Any]] | None,
    export_ok: bool,
    batch_audit: dict[str, Any] | None = None,
    notes_missing: list[Any] | None = None,
    figures_used: int = 0,
    tables_used: int = 0,
    evidence_refs: int = 0,
) -> dict[str, Any]:
    """Coverage of the six elements the task statement names, with evidence pointers."""
    status_by_id = {}
    for check in checks or []:
        if isinstance(check, dict) and check.get("id"):
            status_by_id[str(check["id"])] = str(check.get("status") or "")

    def _state(ids: list[str], *, extra_ok: bool = True) -> str:
        seen = [status_by_id.get(i) for i in ids if i in status_by_id]
        if not seen:
            return "not_executed"
        if any(s == "fail" for s in seen):
            return "warn"
        if any(s == "warn" for s in seen):
            return "warn"
        if not extra_ok:
            return "warn"
        return "pass"

    story = (plan or {}).get("story") or {}
    story_ok = bool(story.get("question") or story.get("main_claim"))
    notes_gap = len(notes_missing or [])
    elements = [
        {
            "element": "论文主线",
            "status": _state(["narrative_roles", "story_contract"], extra_ok=story_ok),
            "evidence": ["plan.json#/story", "ghost_deck.md", "compliance:narrative_roles", "compliance:story_contract"],
            "note": "question / main claim / key evidence / boundary are carried in plan.story and the ordered titles.",
        },
        {
            "element": "页结构",
            "status": _state(["slide_count", "content_map_completeness", "plan_validation"]),
            "evidence": ["result.json#/slides", "result.json#/content_map", "template_rule_map", "compliance:slide_count"],
            "note": "one claim per page, role sequence and requested slide count are checked against the workorder.",
        },
        {
            "element": "图表引用",
            "status": _state(["figure_policy", "table_policy", "evidence_integrity"], extra_ok=bool(figures_used or tables_used or evidence_refs)),
            "evidence": ["claim_source_map.json", "evidence-map.md", "result.json#/evidence_lookup", "compliance:figure_policy", "compliance:table_policy"],
            "note": f"figures={figures_used}, tables={tables_used}, evidence references={evidence_refs}.",
        },
        {
            "element": "讲解逻辑",
            "status": _state(["speaker_notes"], extra_ok=notes_gap == 0),
            "evidence": ["speaker-notes.md", "result.json#/slides[*].notes_talk", "compliance:speaker_notes"],
            "note": "notes are the talk track, not a copy of the page text; a duplication check is reported per page.",
        },
        {
            "element": "模板约束",
            "status": _state(["template_inheritance", "placeholder_inheritance", "footer_and_page_numbers"]),
            "evidence": ["template_map.json", "template-verification.json", "template_rule_map", "compliance:template_inheritance"],
            "note": "masters, layouts, theme and notesMaster parts are byte-compared with the reference template.",
        },
        {
            "element": "导出渲染",
            "status": _state(["export_pdf", "render_text_fidelity", "render_fonts", "render_overflow_clipping", "render_previews"], extra_ok=export_ok),
            "evidence": ["presentation.pdf", "preview/montage.png", "render_report.json", "compliance:export_pdf"],
            "note": "the exported PDF and the PPTX are compared page by page for text, fonts and overflow.",
        },
    ]
    return {
        "schema": SCHEMA_COVERAGE,
        "elements": elements,
        "note": (
            "Coverage is derived from the final artifacts and the compliance checks. It reports whether the "
            "element was produced and audited, not whether the scientific interpretation is correct."
        ),
    }


# ---------------------------------------------------------------------------
# slides[] extension
# ---------------------------------------------------------------------------

def extend_slides(
    slides: list[dict[str, Any]] | None,
    content_map: list[dict[str, Any]] | None,
    *,
    page_gold: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Add layout/master, evidence ids, anchors and per-page acceptance to ``slides``."""
    by_slide = {int(c.get("slide") or 0): c for c in (content_map or []) if isinstance(c, dict)}
    gold_by_slide = {int(g.get("slide") or 0): g for g in (page_gold or []) if isinstance(g, dict)}
    out: list[dict[str, Any]] = []
    for item in list(slides or []):
        if not isinstance(item, dict):
            continue
        try:
            slide_no = int(item.get("slide") or 0)
        except Exception:
            slide_no = 0
        cm = by_slide.get(slide_no) or {}
        gold = gold_by_slide.get(slide_no) or {}
        evidence_ids: list[str] = []
        for ev in cm.get("evidence") or []:
            if isinstance(ev, dict):
                eid = str(ev.get("id") or "")
            else:
                eid = str(ev or "")
            if eid:
                evidence_ids.append(eid)
        enriched = dict(item)
        enriched.update({
            "layout": cm.get("layout"),
            "layout_partname": cm.get("layout_partname"),
            "master_partname": cm.get("master_partname"),
            "source_anchor": cm.get("source_anchor"),
            "evidence": list(dict.fromkeys(evidence_ids)),
            "evidence_status": cm.get("evidence_status"),
            "notes_present": cm.get("notes_present"),
            "edit": cm.get("edit"),
            "narrative_role": gold.get("narrative_role"),
            "must_have": gold.get("must_have") or [],
            "acceptance": [
                {
                    "rule": check.get("rule"),
                    "threshold": check.get("threshold"),
                    "acceptable_range": check.get("acceptable_range"),
                    "actual": check.get("actual"),
                    "status": check.get("status"),
                    "locator": check.get("locator"),
                }
                for check in (gold.get("checks") or [])
                if isinstance(check, dict)
            ],
        })
        out.append(enriched)
    return out
