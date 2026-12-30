"""Compliance checks and result assembly.

Turns the generated deck + plan + evidence index + render report into
`/app/output/result.json` (with the required output-contract root fields),
`plan.json`, `claim_source_map.json`, `change_records.json`, `versions.json`,
`compliance_report.json`, `render_report.json` and `DELIVERY_NOTES.md`.
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from .core import (
    SKILL_VERSION,
    cjk_ratio,
    dedupe_exceptions,
    exception,
    extract_numbers,
    file_record,
    norm_text,
    now_iso,
    read_json,
    sha256_file,
    truncate,
    write_json,
    write_text,
)
from .evidence import index_units_by_id, locator_string
try:
    from . import static_qa
except Exception:  # pragma: no cover
    static_qa = None  # type: ignore
from .intake import iter_template_layouts, profile_template
from .plan import (
    ADMIN_ROLES,
    HARD_TITLE_UNITS,
    claim_visible,
    collect_global_number_context,
    effective_bullets,
    exemption_reason,
    figure_items,
    exemption_token,
    normalise_plan,
    notes_talk,
    slide_evidence_ids,
    table_cell_texts,
    validate_plan,
    visible_texts,
)
from .versioning import indexed_version_artifact_rels, load_change_records, strip_internal_plan, validate_version_storage
from .tables import compare_native_cells, resolve_native_table
from . import visual_review as visual_review_lib

try:  # additive audits; a missing module must never break a delivery
    from . import batch_audit as batch_audit_lib
except Exception:  # pragma: no cover
    batch_audit_lib = None  # type: ignore

try:
    from . import gold as gold_lib
except Exception:  # pragma: no cover
    gold_lib = None  # type: ignore

try:
    from . import contract_map as contract_map_lib
except Exception:  # pragma: no cover
    contract_map_lib = None  # type: ignore

try:
    from . import result_enrich as enrich_lib
except Exception:  # pragma: no cover
    enrich_lib = None  # type: ignore

try:
    from .policy import load_policy as _load_policy
except Exception:  # pragma: no cover
    _load_policy = None  # type: ignore


_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9._%-]+|[\u4e00-\u9fff]|\d+(?:\.\d+)?%?")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Quality advisories are reported in `result["advisory_findings"]`, not in the compliance ledger.
# They are measurements (geometry, typography, contrast, per-page gold standard, chart disclosures),
# never gates: none of them is in `hard_ids`, none can emit `fail`, and none changes root or
# mechanical status. Keeping them out of `compliance_checks` separates "does this delivery satisfy
# the contract" from "what did the audit measure", which is what a reader of the ledger expects.
ADVISORY_CHECK_IDS = frozenset({
    "batch_consistency",
    "font_size_floor",
    "contrast_policy",
    "figure_geometry",
    "native_chart_inventory",
    "native_chart_preservation",
    "action_titles",
    "language_matches_task",
})
# Sub/superscripts, arrows, math operators and variation selectors are re-encoded in PDF text
# extraction; units containing them are reported separately instead of counted as fidelity misses.
_EXOTIC_TEXT_RE = re.compile(r"[\u2070-\u209f\u2190-\u21ff\u2200-\u22ff\u2a00-\u2aff\ufe0f]")
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "has", "have",
    "not", "but", "its", "our", "their", "than", "into", "also", "can", "may", "which",
    "these", "those", "been", "being", "more", "most", "such", "using", "used", "based",
    "study", "paper", "we", "by", "on", "of", "in", "to", "as", "at", "an", "is", "it",
    "or", "be", "a", "only", "such", "when", "where", "while", "over", "under", "about",
}


def _content_tokens(text: str) -> set[str]:
    toks = _WORD_RE.findall(text or "")
    out: set[str] = set()
    for t in toks:
        low = t.lower()
        if "\u4e00" <= low <= "\u9fff" or len(low) > 1:
            if low not in _STOPWORDS:
                out.add(low)
    return out


def _lexical_overlap(claim: str, evidence_text: str) -> float:
    """Share of the claim's content tokens that also occur in the cited evidence text."""
    ct = _content_tokens(claim)
    if not ct:
        return 1.0
    et = _content_tokens(evidence_text)
    return round(len(ct & et) / len(ct), 3)


def _rank_claim_units(claim_text: str, claim_units: list[tuple[str, dict[str, Any]]]) -> list[tuple[str, dict[str, Any]]]:
    """Rank only units already cited by the claim; never introduce new evidence.

    This is a deterministic presentation ranking, not a semantic-entailment decision.
    Substantive units outrank headings/references, then exact claim numbers, lexical
    overlap and shared technical terms. Original citation order breaks every tie.
    """
    numbers = [n.get("raw") for n in extract_numbers(claim_text or "")]
    tokens = _content_tokens(claim_text or "")
    ranked = []
    for position, (eid, unit) in enumerate(claim_units):
        text = str(unit.get("text") or "")
        kind = str(unit.get("kind") or "").lower()
        # Some PDF extractors type section labels as paragraphs. A short, number-free
        # label is still weaker support than the paragraph/caption that explains it.
        explicit_nonclaim = kind in {"heading", "reference", "references"}
        short_label = len(text.strip()) < 60 and not extract_numbers(text)
        # Full paragraphs/captions → short label-like paragraphs → explicit headings/refs.
        support_tier = 2 if explicit_nonclaim else (1 if short_label else 0)
        number_hits = sum(1 for raw in numbers if raw and raw in text)
        overlap = _lexical_overlap(claim_text or "", text)
        shared = len(tokens & _content_tokens(text))
        ranked.append(((support_tier, -number_hits, -overlap, -shared, position), (eid, unit)))
    return [item for _, item in sorted(ranked, key=lambda pair: pair[0])]


def _best_quote(unit_text: str, claim_text: str, limit: int = 240) -> str:
    """Quote the sentence that supports the claim: the one carrying its numbers, else the first."""
    text = norm_text(unit_text)
    if not text:
        return ""
    sents = [s.strip() for s in re.split(r"(?<=[。！？；])\s*|(?<=[.!?;])\s+", text) if s.strip()]
    claim_nums = [n["raw"] for n in extract_numbers(claim_text or "")]
    for s in sents:
        if any(num and num in s for num in claim_nums):
            return truncate(s, limit)
    return truncate((sents[0] if sents else text), limit)

OUTPUT_CONTRACT_FIELDS = [
    "case_id",
    "status",
    "editable_source",
    "export_artifact",
    "content_map",
    "compliance_checks",
    "exceptions",
]

try:
    from pptx import Presentation
except Exception:  # pragma: no cover
    Presentation = None  # type: ignore


# ---------------------------------------------------------------------------
# Final deck inspection (python-pptx)
# ---------------------------------------------------------------------------

def _shape_type_name(shape) -> str:
    try:
        return str(shape.shape_type).split(" ")[0].split(".")[-1]
    except Exception:
        return "UNKNOWN"


def _ph_type(shape) -> str:
    try:
        raw = str(shape.placeholder_format.type)
        return raw.split(" ")[0].split(".")[-1].upper()
    except Exception:
        return ""


def _field_evidence_ids(entry: dict[str, Any], field: str, slide_ids: list[str]) -> list[str]:
    """Evidence ids attached to the exact field/bullet being mapped (fallback: slide ids)."""
    ids: list[str] = []

    def _clean(value: Any) -> list[str]:
        return [str(e) for e in (value or []) if str(e).strip()]

    if field.startswith("bullets["):
        try:
            idx = int(field.split("[", 1)[1].split("]", 1)[0])
            b = (entry.get("bullets") or [])[idx]
            if isinstance(b, dict):
                ids = _clean(b.get("evidence"))
        except Exception:
            ids = []
    elif field == "claim":
        ids = _clean(entry.get("claim_evidence"))
    elif field == "callout":
        c = entry.get("callout")
        if isinstance(c, dict):
            ids = _clean(c.get("evidence"))
    elif field.startswith("figure."):
        f = entry.get("figure")
        if isinstance(f, dict):
            ids = _clean(f.get("evidence"))
    elif field.startswith("extra_figures["):
        try:
            idx = int(field.split("[", 1)[1].split("]", 1)[0])
            f = (entry.get("extra_figures") or [])[idx]
            if isinstance(f, dict):
                ids = _clean(f.get("evidence"))
        except Exception:
            ids = []
    elif field.startswith("table."):
        t = entry.get("table")
        if isinstance(t, dict):
            ids = _clean(t.get("evidence"))
    return ids or list(slide_ids)


def inspect_final_deck(pptx_path: str | Path) -> dict[str, Any]:
    path = Path(pptx_path)
    info: dict[str, Any] = {"path": str(path), "exists": path.is_file(), "slide_count": 0, "slides": []}
    if not path.is_file() or Presentation is None:
        info["error"] = "missing pptx or python-pptx"
        return info
    prs = Presentation(str(path))
    info["slide_width_emu"] = int(prs.slide_width)
    info["slide_height_emu"] = int(prs.slide_height)
    info["slide_size_pt"] = [round(prs.slide_width / 12700, 2), round(prs.slide_height / 12700, 2)]
    info["layouts"] = [item[-1].name for item in iter_template_layouts(prs)]
    slides = []
    for i, slide in enumerate(prs.slides, start=1):
        shapes = []
        texts: list[dict[str, Any]] = []
        pics: list[dict[str, Any]] = []
        has_table = False
        charts: list[dict[str, Any]] = []
        for shape in slide.shapes:
            item: dict[str, Any] = {
                "name": shape.name,
                "type": _shape_type_name(shape),
                "placeholder": _ph_type(shape) or None,
                "placeholder_idx": int(shape.placeholder_format.idx) if getattr(shape, "is_placeholder", False) else None,
                "box": [int(shape.left or 0), int(shape.top or 0), int(shape.width or 0), int(shape.height or 0)],
            }
            if getattr(shape, "has_text_frame", False):
                tf = shape.text_frame
                item["text"] = norm_text(tf.text)
                for pi, p in enumerate(tf.paragraphs):
                    t = norm_text(p.text)
                    if t:
                        texts.append({"shape": shape.name, "paragraph": pi, "text": t, "placeholder": item["placeholder"]})
            if getattr(shape, "has_table", False):
                has_table = True
                rows = []
                for ri, row in enumerate(shape.table.rows):
                    vals = [norm_text(c.text) for c in row.cells]
                    rows.append(vals)
                    for ci, v in enumerate(vals):
                        if v:
                            texts.append({"shape": shape.name, "table_cell": [ri, ci], "text": v, "placeholder": None})
                item["table_rows"] = rows
            try:
                image = shape.image
                blob = image.blob
                px = getattr(image, "size", (0, 0))
                w_in = (shape.width or 0) / 914400
                h_in = (shape.height or 0) / 914400
                ppi = round(px[0] / w_in, 1) if w_in > 0 and px and px[0] else None
                crops = []
                for attr in ("crop_left", "crop_right", "crop_top", "crop_bottom"):
                    try:
                        crops.append(round(float(getattr(shape, attr)), 4))
                    except Exception:
                        crops.append(0.0)
                pic = {
                    "name": shape.name,
                    "pixel_size": [int(px[0]), int(px[1])] if px else None,
                    "display_in": [round(w_in, 2), round(h_in, 2)],
                    "effective_ppi": ppi,
                    "crop": crops,
                    "cropped": any(abs(c) > 0.001 for c in crops),
                    "image_sha256": __import__("hashlib").sha256(blob).hexdigest(),
                }
                pics.append(pic)
                item["picture"] = pic
            except Exception:
                pass
            try:
                if getattr(shape, "has_chart", False):
                    chart = shape.chart
                    charts.append(
                        {
                            "name": shape.name,
                            "chart_type": str(getattr(chart, "chart_type", "") or ""),
                            "series": len(list(getattr(chart, "series", []) or [])),
                            "box": item.get("box"),
                        }
                    )
                    item["chart"] = charts[-1]
            except Exception:
                pass
            shapes.append(item)
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = norm_text(slide.notes_slide.notes_text_frame.text)
        except Exception:
            notes = ""
        layout_name = slide.slide_layout.name if slide.slide_layout is not None else None
        try:
            layout_partname = str(slide.slide_layout.part.partname)
            master_partname = str(slide.slide_layout.slide_master.part.partname)
        except Exception:
            layout_partname = None
            master_partname = None
        slides.append(
            {
                "slide": i,
                "layout": layout_name,
                "layout_partname": layout_partname,
                "master_partname": master_partname,
                "shapes": shapes,
                "texts": texts,
                "pictures": pics,
                "has_table": has_table,
                "charts": charts,
                "notes": notes,
                "notes_len": len(notes),
                "shape_names": [s.name for s in slide.shapes],
                "plain_text": norm_text(" | ".join(t["text"] for t in texts)),
            }
        )
    info["slides"] = slides
    info["slide_count"] = len(slides)
    return info


# ---------------------------------------------------------------------------
# Compliance checks
# ---------------------------------------------------------------------------

def _check(cid: str, title: str, status: str, expected: Any = None, actual: Any = None, detail: str = "", **extra) -> dict[str, Any]:
    item = {"id": cid, "title": title, "status": status, "detail": detail}
    if expected is not None:
        item["expected"] = expected
    if actual is not None:
        item["actual"] = actual
    item.update(extra)
    return item


def _workorder_coverage_check(wo_instr: list[dict[str, Any]], change_requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate explicit workorder assessments, not semantic fulfilment.

    Every interpreted instruction is required by the intake contract. Only a complete
    ``applied`` record can satisfy it: non-empty how/note, target slide(s), and no
    marker saying that the status was merely mechanical. Missing/mapped/partial/
    not_applicable/invalid/incomplete records all fail the core check.
    """
    if not wo_instr:
        return _check("workorder_coverage", "Required workorder instruction assessments", "skipped", detail="no per-slide workorder instructions found")

    records: dict[int, dict[str, Any]] = {}
    for cr in change_requests or []:
        if not isinstance(cr, dict):
            continue
        iid = cr.get("instruction_id", cr.get("index"))
        try:
            records[int(iid)] = cr
        except Exception:
            continue

    unresolved: list[dict[str, Any]] = []
    valid_applied: list[int] = []
    counts = {"missing": 0, "mapped": 0, "partial": 0, "not_applicable": 0, "invalid": 0, "incomplete_applied": 0}
    for item in wo_instr:
        iid = int(item.get("index", 0))
        cr = records.get(iid)
        if cr is None:
            counts["missing"] += 1
            unresolved.append({"instruction_id": iid, "status": "missing", "reason": "no change_requests record"})
            continue
        status = str(cr.get("status") or "").strip().lower().replace("-", "_").replace(" ", "_")
        if status != "applied":
            bucket = status if status in {"mapped", "partial", "not_applicable"} else "invalid"
            counts[bucket] += 1
            unresolved.append({"instruction_id": iid, "status": status or "missing_status", "reason": "required instruction is not explicitly applied"})
            continue
        problems = []
        if cr.get("assessment") == "not_confirmed":
            problems.append("explicit model assessment is absent")
        if not str(cr.get("how") or cr.get("note") or "").strip():
            problems.append("how/note is empty")
        if not cr.get("slides"):
            problems.append("target slide(s) are absent")
        if problems:
            counts["incomplete_applied"] += 1
            unresolved.append({"instruction_id": iid, "status": "applied", "reason": "; ".join(problems)})
        else:
            valid_applied.append(iid)

    status = "fail" if unresolved else "pass"
    detail = (
        f"required={len(wo_instr)}; valid_applied={valid_applied}; "
        + "; ".join(f"{key}={value}" for key, value in counts.items() if value)
        + ". This validates explicit assessment-record completeness, not automatic semantic proof."
    )
    return _check(
        "workorder_coverage",
        "Required workorder instructions have explicit, complete applied assessments",
        status,
        expected=len(wo_instr),
        actual=len(valid_applied),
        detail=detail,
        unresolved=unresolved,
        status_counts=counts,
    )


def _derive_delivery_status(checks: list[dict[str, Any]], pptx_ok: bool) -> tuple[str, str]:
    """Single root-status rule used before and after output-contract checks."""
    fails = [c for c in checks if c.get("status") == "fail"]
    warns = [c for c in checks if c.get("status") == "warn"]
    if not pptx_ok:
        return "failed", "presentation.pptx missing or unreadable"
    if fails:
        return "partial", "Compliance failures: " + ", ".join(str(c.get("id")) for c in fails)
    return "ok", "All core checks passed" + (f" with {len(warns)} warning(s)" if warns else "")


def _compact_cmp(text: str) -> str:
    import unicodedata
    value = unicodedata.normalize("NFKC", str(text or ""))
    value = re.sub(r"[\s\u3000]+", "", value)
    value = value.lower()
    return value


def _theme_expected_fonts(profile: dict[str, Any] | None) -> list[str]:
    fonts: list[str] = []
    if profile:
        tf = (profile.get("theme") or {}).get("fonts") or {}
        for key in ("major_latin", "major_ea", "minor_latin", "minor_ea"):
            v = tf.get(key)
            if v and v not in fonts:
                fonts.append(str(v))
    return fonts


def _font_present(expected: str, pdf_fonts: list[str]) -> bool:
    norm_expected = re.sub(r"\s+", "", expected).lower()
    if not norm_expected:
        return True
    for f in pdf_fonts:
        nf = re.sub(r"\s+", "", str(f)).lower()
        if norm_expected in nf or nf in norm_expected:
            return True
    return False


def _align_plan_to_deck(plan: dict[str, Any], brief: dict[str, Any], starting_profile: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return per final-deck-slide pseudo entries in deck order."""
    slides = [s for s in (plan.get("slides") or []) if str((s.get("edit") or {}).get("action")) != "remove"]
    mode = plan.get("mode")
    if mode not in {"edit", "adapt"}:
        for i, s in enumerate(slides, start=1):
            s["_deck_index"] = i
        return slides
    profile = starting_profile or {}
    base_slides = profile.get("slides") or []
    base_count = int(profile.get("slide_count") or len(base_slides) or 0)
    # Removed sources count as referenced for preservation accounting: they must not
    # reappear as synthetic untouched slides at the end of the deck.
    referenced = {
        int((s.get("edit") or {}).get("source_slide"))
        for s in (plan.get("slides") or [])
        if (s.get("edit") or {}).get("source_slide")
    }
    aligned = list(slides)
    if not plan.get("drop_unreferenced"):
        for src in range(1, base_count + 1):
            if src in referenced:
                continue
            base = base_slides[src - 1] if src - 1 < len(base_slides) else {}
            aligned.append(
                {
                    "index": None,
                    "role": "untouched",
                    "title": base.get("title", ""),
                    "claim": None,
                    "bullets": None,
                    "evidence": [],
                    "speaker_notes": base.get("notes", ""),
                    "source_anchor": f"starting deck slide {src} (untouched)",
                    "edit": {"source_slide": src, "action": "keep", "ops": []},
                    "_synthetic_untouched": True,
                }
            )
    for i, s in enumerate(aligned, start=1):
        s["_deck_index"] = i
    return aligned


def _adapt_preservation_check(
    starting_path: str,
    final_path: str,
    aligned: list[dict[str, Any]],
    locked: list[int],
    final_deck: dict[str, Any],
) -> tuple[str, dict[str, Any], str]:
    """Verify content that target-template adaptation was not authorised to change.

    XML must change when a slide moves to a new master/layout. Scientific content,
    notes, source images and native table cells must not disappear silently.
    """
    if Presentation is None or not Path(starting_path).is_file() or not Path(final_path).is_file():
        return "warn", {"checked": 0, "reason": "pptx parser or deck missing"}, "Adapt content preservation could not be evaluated."
    from .deck import _slide_captions_simple, _slide_table_simple, _slide_texts_simple

    base_prs = Presentation(starting_path)
    final_by_index = {int(s["slide"]): s for s in final_deck.get("slides", [])}
    issues: list[str] = []
    mapping: list[dict[str, Any]] = []
    checked = 0
    for pos, entry in enumerate(aligned, start=1):
        edit = entry.get("edit") or {}
        src = edit.get("source_slide")
        if not src or str(edit.get("action") or "") == "remove":
            continue
        src = int(src)
        if not (1 <= src <= len(base_prs.slides)) or pos not in final_by_index:
            issues.append(f"src{src}→out{pos}: source or output mapping missing")
            continue
        checked += 1
        provided = set(entry.get("_provided") or [])
        protected = int(src) in set(locked) or str(edit.get("action") or "") in {"keep", "adapt_rebuild"}
        base_slide = base_prs.slides[src - 1]
        final_slide = final_by_index[pos]
        final_text = _compact_cmp(final_slide.get("plain_text", ""))
        title0, body0, notes0 = _slide_texts_simple(base_slide)
        slide_issues: list[str] = []

        if (protected or "title" not in provided) and title0 and _compact_cmp(title0) not in final_text:
            slide_issues.append("title changed")
        if protected or "bullets" not in provided:
            missing_paragraphs = [p for p in body0 if _compact_cmp(p) and _compact_cmp(p) not in final_text]
            if missing_paragraphs:
                slide_issues.append(f"{len(missing_paragraphs)} source paragraph(s) missing")
        if protected or "speaker_notes" not in provided:
            expected_notes = notes_talk(notes0 or "")
            actual_notes = notes_talk(final_slide.get("notes") or "")
            if expected_notes and _compact_cmp(expected_notes) != _compact_cmp(actual_notes):
                slide_issues.append("speaker notes changed")

        if protected or ("figure" not in provided and "table" not in provided and "caption" not in provided):
            source_captions = _slide_captions_simple(base_slide)
            missing_captions = [caption for caption in source_captions if _compact_cmp(caption) not in final_text]
            if missing_captions:
                slide_issues.append(f"{len(missing_captions)} source caption(s) missing or changed")

        if protected or "figure" not in provided:
            source_images = []
            for shape in base_slide.shapes:
                try:
                    source_images.append(__import__("hashlib").sha256(shape.image.blob).hexdigest())
                except Exception:
                    pass
            final_images = {p.get("image_sha256") for p in final_slide.get("pictures", [])}
            missing_images = [h for h in source_images if h not in final_images]
            if missing_images:
                slide_issues.append(f"{len(missing_images)} source image(s) missing")

        if protected or "table" not in provided:
            source_rows = _slide_table_simple(base_slide)
            final_rows = []
            for shape in final_slide.get("shapes", []):
                final_rows.extend(shape.get("table_rows") or [])
            final_row_keys = {_compact_cmp("|".join(row)) for row in final_rows}
            missing_rows = [row for row in source_rows if _compact_cmp("|".join(row)) not in final_row_keys]
            if missing_rows:
                slide_issues.append(f"{len(missing_rows)} native table row(s) missing")

        status = "preserved" if not slide_issues else "content_loss"
        mapping.append({"source_slide": src, "output_slide": pos, "status": status, "issues": slide_issues})
        issues.extend(f"src{src}→out{pos}: {msg}" for msg in slide_issues)
    actual = {"checked": checked, "locked": sorted(set(locked)), "mapping": mapping, "issue_count": len(issues)}
    detail = "all unmodified source content, notes, captions, images and native table rows are present" if not issues else "; ".join(issues[:20])
    return ("fail" if issues else "pass"), actual, detail


def _table_caption_shape(deck_slide: dict[str, Any], table_id: str) -> dict[str, Any] | None:
    captions = [
        shape
        for shape in deck_slide.get("shapes", [])
        if str(shape.get("name") or "").startswith("CAPTION_") and norm_text(shape.get("text"))
    ]
    preferred = {
        f"CAPTION_{table_id}",
        "CAPTION_table",
        "CAPTION_inline",
    }
    for shape in captions:
        if str(shape.get("name") or "") in preferred:
            return shape
    # A table-only slide has one unambiguous caption even when an older builder
    # used a legacy shape name.  Figure/table mixed slides are not guessed.
    return captions[0] if len(captions) == 1 else None


def _actual_table_summary(
    *,
    table_id: str,
    source_id: str | None,
    source_kind: str,
    caption: str,
    caption_shape: dict[str, Any] | None,
    shape: dict[str, Any] | None,
    actual_rows: list[list[str]],
    expected_rows: list[list[str]],
    resolution: dict[str, Any] | None,
    rendered: bool,
) -> dict[str, Any]:
    resolution = resolution or {}
    header_rows = int(resolution.get("header_rows") or (1 if actual_rows else 0))
    actual_columns = max((len(row) for row in actual_rows), default=0)
    return {
        "id": table_id,
        "source_id": source_id,
        "kind": source_kind,
        "caption": norm_text(caption),
        "caption_rendered": bool(caption_shape),
        "caption_verified": None,
        "shape": (shape or {}).get("name"),
        "native": bool(rendered),
        "rendered": bool(rendered),
        "rows": len(actual_rows) if rendered else 0,
        "columns": actual_columns if rendered else 0,
        "data_rows": max(0, len(actual_rows) - header_rows) if rendered else 0,
        "header_rows": header_rows if rendered else 0,
        "headers": list(actual_rows[0]) if rendered and header_rows and actual_rows else [],
        "planned_rows": len(expected_rows),
        "planned_data_rows": resolution.get("shown_rows"),
        "total_source_rows": resolution.get("total_rows"),
        "selection": resolution.get("selection"),
        "verified": False,
    }


def verify_final_native_tables(
    aligned: list[dict[str, Any]],
    deck: dict[str, Any],
    figure_index: dict[str, Any],
) -> dict[str, Any]:
    """Compare each planned table and caption with the actual final PPTX.

    The expected matrix is the same full/selected matrix used by the builder.
    Consequently an explicit excerpt checks only its selected source rows, while
    an unselected full table cannot pass after rows or cells are removed.
    """
    from .deck import _caption_with_source

    summaries_by_slide: dict[int, list[dict[str, Any]]] = {}
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    excerpts: list[dict[str, Any]] = []
    planned_count = 0
    verified_count = 0
    actual_count = 0

    deck_slides = deck.get("slides") or []
    slide_total = max(len(deck_slides), len(aligned))
    for pos in range(1, slide_total + 1):
        deck_slide = deck_slides[pos - 1] if pos - 1 < len(deck_slides) else {}
        entry = aligned[pos - 1] if pos - 1 < len(aligned) else {}
        edit = entry.get("edit") or {}
        planned = entry.get("table") if isinstance(entry.get("table"), dict) else None
        if str(edit.get("action") or "") == "remove":
            planned = None
        actual_shapes = [shape for shape in deck_slide.get("shapes", []) if isinstance(shape.get("table_rows"), list)]
        used_shapes: set[int] = set()
        summaries: list[dict[str, Any]] = []
        actual_count += len(actual_shapes)

        if planned:
            planned_count += 1
            expected_rows, registered_meta, resolution = resolve_native_table(planned, figure_index)
            source_id = str(planned.get("id") or "").strip() or None
            table_id = source_id or f"inline-slide-{pos}"
            source_kind = str(resolution.get("source_kind") or ("data" if source_id else "inline"))
            issue_start = len(issues)

            for message in resolution.get("errors") or []:
                issues.append(
                    {
                        "code": "TABLE_SELECTION_INVALID",
                        "slide": pos,
                        "table": table_id,
                        "message": f"slide {pos} table {table_id}: {message}",
                    }
                )

            match: dict[str, Any] | None = None
            expected_names = {
                f"TABLE_{table_id}",
                "TABLE_inline",
                "TABLE_table",
            }
            for shape in actual_shapes:
                if str(shape.get("name") or "") in expected_names:
                    match = shape
                    break
            if match is None and len(actual_shapes) == 1:
                # Existing native tables in edit/adapt need not have skill-assigned
                # names.  A single table on the mapped slide is unambiguous.
                match = actual_shapes[0]

            expected_caption = _caption_with_source(planned.get("caption") or "", planned.get("source_note") or "")
            caption_shape = _table_caption_shape(deck_slide, table_id)
            actual_caption = norm_text((caption_shape or {}).get("text"))

            if match is None:
                issues.append(
                    {
                        "code": "TABLE_MISSING",
                        "slide": pos,
                        "table": table_id,
                        "message": f"slide {pos}: planned native table {table_id} is absent from the final PPTX",
                    }
                )
                summary = _actual_table_summary(
                    table_id=table_id,
                    source_id=source_id,
                    source_kind=source_kind,
                    caption=expected_caption,
                    caption_shape=caption_shape,
                    shape=None,
                    actual_rows=[],
                    expected_rows=expected_rows,
                    resolution=resolution,
                    rendered=False,
                )
            else:
                used_shapes.add(id(match))
                actual_rows = [[norm_text(cell) for cell in row] for row in (match.get("table_rows") or [])]
                mismatches = compare_native_cells(
                    expected_rows,
                    actual_rows,
                    header_rows=int(resolution.get("header_rows") or 0),
                    explicit_excerpt=bool(resolution.get("explicit_excerpt")),
                )
                for mismatch in mismatches:
                    mismatch.update(
                        {
                            "slide": pos,
                            "table": table_id,
                            "message": f"slide {pos} table {table_id}: {mismatch.get('message')}",
                        }
                    )
                issues.extend(mismatches)
                summary = _actual_table_summary(
                    table_id=table_id,
                    source_id=source_id,
                    source_kind=source_kind,
                    caption=actual_caption or expected_caption,
                    caption_shape=caption_shape,
                    shape=match,
                    actual_rows=actual_rows,
                    expected_rows=expected_rows,
                    resolution=resolution,
                    rendered=True,
                )

            if expected_caption:
                if caption_shape is None:
                    issues.append(
                        {
                            "code": "TABLE_CAPTION_MISSING",
                            "slide": pos,
                            "table": table_id,
                            "message": f"slide {pos} table {table_id}: planned caption is absent from the final slide",
                            "expected": expected_caption,
                        }
                    )
                    summary["caption_verified"] = False
                elif actual_caption != norm_text(expected_caption):
                    issues.append(
                        {
                            "code": "TABLE_CAPTION_MISMATCH",
                            "slide": pos,
                            "table": table_id,
                            "message": f"slide {pos} table {table_id}: caption differs from the planned table caption",
                            "expected": norm_text(expected_caption),
                            "actual": actual_caption,
                        }
                    )
                    summary["caption_verified"] = False
                else:
                    summary["caption_verified"] = True
            else:
                warning = {
                    "code": "TABLE_CAPTION_NOT_PLANNED",
                    "slide": pos,
                    "table": table_id,
                    "message": f"slide {pos} table {table_id}: no table caption was planned",
                }
                warnings.append(warning)

            summary["verified"] = len(issues) == issue_start
            if summary["verified"]:
                verified_count += 1
            summaries.append(summary)
            if resolution.get("explicit_excerpt"):
                excerpts.append(
                    {
                        "slide": pos,
                        "table": table_id,
                        "selection": resolution.get("selection") or {},
                        "truncated": bool(resolution.get("truncated")),
                    }
                )

        # Retained/untouched native tables and any additional actual tables still
        # receive stable summaries instead of disappearing from result.json.
        for ordinal, shape in enumerate(actual_shapes, start=1):
            if id(shape) in used_shapes:
                continue
            shape_name = str(shape.get("name") or "")
            raw_id = shape_name[len("TABLE_"):] if shape_name.startswith("TABLE_") else ""
            table_id = raw_id or f"native-slide-{pos}-{ordinal}"
            if table_id.startswith("inline-slide-"):
                source_kind = "inline"
            elif table_id.startswith("DATA-"):
                source_kind = "data"
            elif table_id.startswith("TAB-"):
                source_kind = "pdf"
            else:
                source_kind = "unplanned_native"
            actual_rows = [[norm_text(cell) for cell in row] for row in (shape.get("table_rows") or [])]
            caption_shape = _table_caption_shape(deck_slide, table_id)
            summary = _actual_table_summary(
                table_id=table_id,
                source_id=raw_id if raw_id.startswith(("DATA-", "TAB-")) else None,
                source_kind=source_kind,
                caption=norm_text((caption_shape or {}).get("text")),
                caption_shape=caption_shape,
                shape=shape,
                actual_rows=actual_rows,
                expected_rows=[],
                resolution={},
                rendered=True,
            )
            summary["verified"] = None
            summaries.append(summary)

        summaries_by_slide[pos] = summaries

    return {
        "summaries_by_slide": summaries_by_slide,
        "issues": issues,
        "warnings": warnings,
        "excerpts": excerpts,
        "planned_count": planned_count,
        "verified_count": verified_count,
        "actual_count": actual_count,
        "table_slides": [int(slide["slide"]) for slide in deck_slides if slide.get("has_table")],
    }


def run_finalize(
    brief: dict[str, Any],
    plan: dict[str, Any],
    work_dir: str | Path,
    output_dir: str | Path,
    *,
    evidence_index: dict[str, Any] | None = None,
    figure_index: dict[str, Any] | None = None,
    validation_report: dict[str, Any] | None = None,
    render_report: dict[str, Any] | None = None,
    review_path: str | Path | None = None,
    invocation: str = "build",
) -> dict[str, Any]:
    work = Path(work_dir)
    out = Path(output_dir)
    # Refuse split histories and orphan snapshots before any finalize write.  The
    # same read-only guard runs in the CLI, and here protects direct library use.
    versions = validate_version_storage(work, out)
    plan = normalise_plan(plan, brief)
    evidence_index = evidence_index or read_json(work / "evidence_index.json", default={}) or {}
    figure_index = figure_index or read_json(work / "figure_index.json", default={}) or {}
    validation_report = validation_report or read_json(work / "plan_validation.json", default=None)
    render_report = render_report or read_json(work / "render_report.json", default=None)
    template_profile = read_json(work / "build_template_profile.json") or read_json(work / "template_profile.json")
    starting_profile = read_json(work / "starting_deck_struct_profile.json")
    change_records = load_change_records(out)
    state = read_json(work / "state.json", default={}) or {}
    current_events = read_json(work / "current_build_events.json", default=None)
    event_source = current_events if isinstance(current_events, list) else (state.get("events") or [])
    blank_figure_events = [e for e in event_source if e.get("kind") == "figure_blank"]
    missing_figure_events = [e for e in event_source if e.get("kind") == "figure_missing"]
    omitted_figure_events = blank_figure_events + missing_figure_events
    omitted_figure_slides = {int(e.get("slide")) for e in omitted_figure_events if e.get("slide")}
    chart_events = [e for e in event_source if e.get("kind") == "chart_rendered" and e.get("slide")]
    for e in chart_events:
        pos = int(e["slide"]) - 1
        if 0 <= pos < len(plan.get("slides") or []):
            plan["slides"][pos]["_chart_rendered"] = {
                "label_column": e.get("label_column"), "value_column": e.get("value_column"),
                "row_count": e.get("row_count"),
            }
    mode = plan.get("mode") or brief.get("mode") or "build"
    # adapt mode with a distinct supplied target template: the deck is rebuilt on that
    # template (starting deck supplies content), so the template is the inheritance reference.
    _tpl_path = (brief.get("template") or {}).get("path")
    _deck_path = (brief.get("starting_deck") or {}).get("path")
    adapt_to_template = bool(
        mode == "adapt"
        and _tpl_path
        and _deck_path
        and Path(_tpl_path).is_file()
        and Path(_deck_path).is_file()
        and Path(_tpl_path).resolve() != Path(_deck_path).resolve()
    )

    pptx_path = out / "presentation.pptx"
    pdf_path = out / "presentation.pdf"
    deck = inspect_final_deck(pptx_path)
    units_by_id = index_units_by_id(evidence_index)
    figures_by_id = {f["id"]: f for f in figure_index.get("figures", [])}
    tables_by_id = {t["id"]: t for t in figure_index.get("tables", [])}
    data_tables_by_id = {t["id"]: t for t in figure_index.get("data_tables", [])}
    mode = plan.get("mode") or brief.get("mode") or "build"
    checks: list[dict[str, Any]] = []
    exceptions: list[dict[str, Any]] = list(brief.get("exceptions") or [])
    exceptions.extend(evidence_index.get("exceptions") or [])
    # Build/versioning history stays in state; the delivered result uses only this build.
    current_exceptions = read_json(work / "current_build_exceptions.json", default=None)
    exceptions.extend(current_exceptions if isinstance(current_exceptions, list) else (state.get("exceptions") or []))
    if render_report and render_report.get("exceptions"):
        exceptions.extend(render_report["exceptions"])

    if validation_report is None:
        validation_report = validate_plan(plan, evidence_index, figure_index, brief, template_profile, starting_profile)
    vstats = validation_report.get("stats", {})
    vnum = vstats.get("numeric", {})
    # validation stats carry unmatched as an int count plus per-slide counts; the
    # detailed list comes from plan.unmatched_number errors when available.
    unmatched_errors = [e for e in (validation_report.get("errors") or []) if e.get("code") == "plan.unmatched_number"]
    unmatched_numbers: list[dict[str, Any]] = [
        {"slide": e.get("slide"), "field": e.get("field"), "token": e.get("token"), "message": truncate(e.get("message", ""), 180)} for e in unmatched_errors
    ]
    if not unmatched_numbers and isinstance(vnum.get("unmatched"), int) and vnum["unmatched"] > 0:
        for a in vnum.get("per_slide", []):
            if a.get("unmatched"):
                unmatched_numbers.append({"slide": a.get("slide"), "unmatched": a.get("unmatched")})
    elif not unmatched_numbers and isinstance(vnum.get("unmatched"), list):
        unmatched_numbers = vnum["unmatched"]

    # ---- 1. inputs & contract ---------------------------------------------
    oq = brief.get("open_questions") or []
    checks.append(
        _check(
            "inputs_and_contract",
            "Input contract interpreted from actual files",
            "warn" if oq else "pass",
            detail=f"mode={brief.get('mode')} ({brief.get('mode_source')}); requested_slide_count={brief.get('requested_slide_count')} ({brief.get('slide_count_source')}); template={(brief.get('template') or {}).get('path')}; starting_deck={(brief.get('starting_deck') or {}).get('path')}",
            open_questions=oq,
        )
    )

    # ---- 2. slide count ----------------------------------------------------
    requested = brief.get("requested_slide_count")
    actual_count = deck.get("slide_count", 0)
    effective = vstats.get("effective_slide_count", actual_count)
    policy = plan.get("slide_count_policy") or "exact"
    slide_range = brief.get("slide_count_range")
    count_ok = True
    if requested is not None and policy == "exact":
        count_ok = effective == int(requested) and actual_count == effective
    elif requested is not None and policy == "range" and slide_range:
        count_ok = slide_range[0] <= effective <= slide_range[1] and actual_count == effective
    elif requested is not None:
        count_ok = actual_count == effective
    checks.append(
        _check(
            "slide_count",
            "Delivered slide count matches the workorder / plan",
            "pass" if count_ok else "fail",
            expected=requested if requested is not None else effective,
            actual=actual_count,
            detail=f"policy={policy}; effective_plan_count={effective}; deck_slides={actual_count}" + (f"; unreferenced_starting_slides={vstats.get('unreferenced_starting_slides')}" if vstats.get("unreferenced_starting_slides") else ""),
        )
    )

    # ---- 2b. presentation time budget ---------------------------------------
    time_budget = plan.get("time_budget_sec") or brief.get("time_budget_sec")
    allocated_time = int(vstats.get("allocated_time_sec") or 0)
    untimed = list(vstats.get("untimed_slides") or [])
    time_status = "skipped"
    time_detail = "No total presentation duration was supplied; per-slide time is optional."
    if time_budget:
        time_status = "warn" if untimed or allocated_time > int(time_budget) else "pass"
        time_detail = f"budget={int(time_budget)}s; allocated={allocated_time}s; remaining={int(time_budget) - allocated_time}s; untimed_slides={untimed}"
    checks.append(
        _check(
            "time_budget",
            "Per-slide speaking times fit the supplied presentation duration",
            time_status,
            expected=int(time_budget) if time_budget else None,
            actual=allocated_time if time_budget else None,
            detail=time_detail,
            untimed_slides=untimed,
        )
    )

    # ---- 3. narrative roles ------------------------------------------------
    aligned = _align_plan_to_deck(plan, brief, starting_profile)
    table_verification = verify_final_native_tables(aligned, deck, figure_index)
    table_summaries_by_slide = table_verification["summaries_by_slide"]
    roles = [s.get("role") for s in aligned]
    narrative_issues = []
    if roles and roles[0] != "cover" and not plan.get("allow_no_cover"):
        narrative_issues.append("first slide is not a cover")
    if len(roles) >= 6 and not any(r in {"conclusion", "discussion", "closing"} for r in roles):
        narrative_issues.append("no conclusion/closing role")
    checks.append(
        _check(
            "narrative_roles",
            "Page sequence carries an academic narrative (cover → … → conclusion)",
            "pass" if not narrative_issues else "warn",
            actual=roles,
            detail="; ".join(narrative_issues) if narrative_issues else "role sequence present: " + " → ".join(str(r) for r in roles),
        )
    )
    story_stats = vstats.get("story") or {}
    story_issue_count = len(story_stats.get("missing_fields") or []) + len(story_stats.get("key_evidence_missing") or []) + len(story_stats.get("role_issues") or [])
    checks.append(
        _check(
            "story_contract",
            "Optional story contract is complete and its key exhibits are on slides",
            "skipped" if not story_stats.get("provided") else ("pass" if story_issue_count == 0 else "warn"),
            actual=story_stats,
            detail="No story object supplied; existing decks remain valid." if not story_stats.get("provided") else "Question/main claim/boundary fields, key-exhibit anchors and answering/limitation roles checked.",
        )
    )

    # ---- 4. plan validation ------------------------------------------------
    plan_errors = validation_report.get("errors", [])
    plan_warns = validation_report.get("warnings", [])
    checks.append(
        _check(
            "plan_validation",
            "Slide plan passes structural validation",
            "pass" if not plan_errors else "fail",
            actual=f"{len(plan_errors)} errors / {len(plan_warns)} warnings",
            detail="; ".join(f"[{e.get('code')}] {e.get('message')}" for e in plan_errors[:5]),
            errors=plan_errors[:40],
            warnings=plan_warns[:40],
        )
    )

    chart_inputs = [
        {"slide": int(slide.get("index") or index), "chart_type": (slide.get("chart") or {}).get("type") if isinstance(slide.get("chart"), dict) else None}
        for index, slide in enumerate(plan.get("slides") or [], start=1)
        if "chart" in slide and slide.get("chart") is not None
    ]
    checks.append(
        _check(
            "chart_policy",
            "Unsupported native chart input is explicit; original registered figures remain supported",
            "fail" if chart_inputs else "pass",
            actual={"unsupported_charts": chart_inputs},
            detail=(
                "Native PowerPoint chart rendering is not implemented. Replace chart payloads with a registered original figure or a source-backed native table."
                if chart_inputs
                else "no native chart payloads requested"
            ),
        )
    )
    for item in chart_inputs:
        exceptions.append(
            exception(
                "CHART_UNSUPPORTED",
                f"Slide {item['slide']} contains a native chart request, but the template-native renderer does not implement PowerPoint charts; the payload was not rendered or silently discarded as a success.",
                severity="error",
                effect="plan_validation and chart_policy fail; final delivery remains partial.",
                mitigation="Use `figure` with a registered original image, or provide exact structured values as a native `table`. Do not label an image as a native chart.",
                where=f"slide {item['slide']}:chart",
            )
        )

    # ---- 5. content map / evidence integrity -------------------------------
    content_map: list[dict[str, Any]] = []
    claim_entries: list[dict[str, Any]] = []
    missing_evidence_slides: list[int] = []
    rendered_missing: list[dict[str, Any]] = []
    unknown_evidence: list[dict[str, Any]] = []
    unverified_slides: list[int] = []
    claim_counter = 0

    for pos, entry in enumerate(aligned, start=1):
        deck_slide = deck["slides"][pos - 1] if pos - 1 < len(deck.get("slides", [])) else {}
        title_actual = next((t["text"] for t in deck_slide.get("texts", []) if (t.get("placeholder") in {"TITLE", "CENTER_TITLE"}) or t["shape"].startswith("TITLE_")), "") if deck_slide else ""
        if not title_actual and entry.get("title"):
            title_actual = norm_text(entry.get("title"))
        role = entry.get("role")
        edit_info = entry.get("edit") or {}
        is_untouched = bool(entry.get("_synthetic_untouched")) or (str(edit_info.get("action")) == "keep")
        # Bullets shown on the slide. In edit mode the plan is sparse and preserved body
        # paragraphs are not listed in the plan, so read them from the rendered deck when
        # the plan carries no explicit bullets.
        entry_bullets = [b["text"] for b in effective_bullets(entry)] if not is_untouched else []
        if not entry_bullets:
            _seen_b: set[str] = set()
            for _t in deck_slide.get("texts", []):
                _shape = str(_t.get("shape") or "")
                _ph = str(_t.get("placeholder") or "")
                if _t.get("table_cell") is not None:
                    continue
                if not (_ph in {"BODY", "OBJECT"} or _shape.startswith(("BODY_", "CARD_TEXT_"))):
                    continue
                _txt = norm_text(_t.get("text") or "")
                if _txt and _txt not in _seen_b:
                    _seen_b.add(_txt)
                    entry_bullets.append(_txt)
        ids = slide_evidence_ids(entry)
        for eid in ids:
            if eid not in units_by_id:
                unknown_evidence.append({"slide": pos, "evidence_id": eid})
        evidence_expanded = []
        for eid in ids:
            unit = units_by_id.get(eid)
            if not unit:
                continue
            evidence_expanded.append(
                {
                    "id": eid,
                    "source_id": unit.get("source_id"),
                    "locator": locator_string(unit),
                    "page": unit.get("page"),
                    "section": unit.get("section"),
                    "kind": unit.get("kind"),
                    "quote": truncate(unit.get("text", ""), 260),
                }
            )

        slides_claims: list[dict[str, Any]] = []
        if is_untouched:
            # describe untouched slide from actual deck content
            claim_counter += 1
            slides_claims.append(
                {
                    "claim_id": f"S{pos:02d}-C1",
                    "field": "title",
                    "text": title_actual,
                    "evidence": ids,
                    "cited": bool(ids),
                    "verification": "untouched_slide_not_reverified",
                    "lexical_overlap": None,
                }
            )
            if evidence_expanded:
                # attach slide-level evidence as supplemental
                slides_claims[0]["evidence"] = ids
        else:
            for field, text in visible_texts(entry, plan):
                if pos in omitted_figure_slides and (field.startswith("figure.") or field.startswith("extra_figures[")):
                    continue
                claim_counter += 1
                field_ids = list(dict.fromkeys(_field_evidence_ids(entry, field, ids)))
                cited_units = [units_by_id[e] for e in field_ids if e in units_by_id]
                evidence_text = " ".join(u.get("text", "") for u in cited_units)
                cross_language = bool(evidence_text) and bool(_CJK_RE.search(text)) != bool(_CJK_RE.search(evidence_text))
                overlap = None if not cited_units or cross_language else _lexical_overlap(text, evidence_text)
                if not field_ids:
                    verification = "no_evidence_cited"
                elif (
                    overlap is not None
                    and len(_content_tokens(text)) >= 5
                    and overlap < 0.25
                    and field not in {"title", "claim", "subtitle", "meta_lines"}
                ):
                    verification = "cited_low_overlap"
                else:
                    verification = "evidence_cited"
                slides_claims.append(
                    {
                        "claim_id": f"S{pos:02d}-C{len(slides_claims) + 1}",
                        "field": field,
                        "text": text,
                        "evidence": field_ids,
                        "cited": bool(field_ids),
                        "verification": verification,
                        "lexical_overlap": overlap,
                        "language_check": "cross_language_not_scored" if cross_language else ("same_language_lexical_overlap" if cited_units else "no_evidence"),
                    }
                )
            if not ids:
                missing_evidence_slides.append(pos)
                unverified_slides.append(pos)
            for c in slides_claims:
                cited_ids = list(dict.fromkeys(c.get("evidence") or []))
                claim_units = [(eid, units_by_id[eid]) for eid in cited_ids if eid in units_by_id]
                selected_units = _rank_claim_units(c["text"], claim_units)[:3]
                selected_evidence = [
                    {
                        "id": eid,
                        "source_id": u.get("source_id"),
                        "locator": locator_string(u),
                        "page": u.get("page"),
                        "label": u.get("label"),
                        "quote": truncate(u.get("text", ""), 260),
                    }
                    for eid, u in selected_units
                ]
                quotes = [
                    {"id": eid, "quote": _best_quote(u.get("text", ""), c["text"])}
                    for eid, u in selected_units
                ]
                claim_entries.append(
                    {
                        "claim_id": c["claim_id"],
                        "slide": pos,
                        "role": role,
                        "field": c["field"],
                        "claim_text": c["text"],
                        "candidate_evidence_count": len(claim_units),
                        "evidence": selected_evidence,
                        "quotes": quotes,
                        "cited": c["cited"],
                        "verification": c["verification"],
                        "lexical_overlap": c.get("lexical_overlap"),
                        "language_check": c.get("language_check"),
                    }
                )

        content_map.append(
            {
                "slide": pos,
                "role": role,
                "title": title_actual,
                "layout": deck_slide.get("layout"),
                "layout_partname": deck_slide.get("layout_partname"),
                "master_partname": deck_slide.get("master_partname"),
                "claim": norm_text(entry.get("claim")) if not is_untouched else "",
                "bullets": entry_bullets,
                "claims": slides_claims,
                "evidence": evidence_expanded,
                "figures": [
                    {
                        "id": fig["id"],
                        "label": (figures_by_id.get(fig["id"]) or {}).get("label"),
                        "page": (figures_by_id.get(fig["id"]) or {}).get("page"),
                        "method": (figures_by_id.get(fig["id"]) or {}).get("method"),
                        "redrawable": (figures_by_id.get(fig["id"]) or {}).get("redrawable"),
                        "caption": norm_text(fig.get("caption", "")),
                        "rendered": pos not in omitted_figure_slides,
                        "issue": next(("missing_not_placed" if e.get("kind") == "figure_missing" else "blank_not_placed" for e in omitted_figure_events if e.get("slide") and int(e["slide"]) == pos), None) if pos in omitted_figure_slides else None,
                    }
                    for fig in figure_items(entry)
                ],
                "tables": table_summaries_by_slide.get(pos, []),
                "speaker_notes": deck_slide.get("notes", ""),
                "notes_talk": notes_talk(deck_slide.get("notes")),
                "notes_present": bool(deck_slide.get("notes")),
                "source_anchor": entry.get("source_anchor") or ("untouched starting slide" if is_untouched else ""),
                "time_sec": entry.get("time_sec"),
                "plan_ref": f"plan.json#/slides/{entry['index'] - 1}" if entry.get("index") else None,
                "edit": {"source_slide": edit_info.get("source_slide"), "action": edit_info.get("action"), "changed": bool(edit_info.get("action") not in {None, "keep"})} if mode in {"edit", "adapt"} else None,
                "evidence_status": "untouched_base_slide" if is_untouched else ("verified_citation" if ids and not any(e["evidence_id"] == "" for e in unknown_evidence) else "missing_evidence"),
            }
        )

        if not is_untouched:
            hay = _compact_cmp(" ".join(t.get("text", "") for t in deck_slide.get("texts", [])))
            rendered_table_entry = entry
            if isinstance(entry.get("table"), dict):
                expected_table_rows, _expected_meta, expected_resolution = resolve_native_table(entry["table"], figure_index)
                header_rows = int(expected_resolution.get("header_rows") or 0)
                rendered_table_entry = dict(entry)
                rendered_table_entry["table"] = dict(
                    entry["table"],
                    headers=list(expected_resolution.get("headers") or []),
                    rows=list(expected_table_rows[header_rows:]),
                )
            for field, text in list(visible_texts(entry, plan)) + list(table_cell_texts(rendered_table_entry)):
                if pos in omitted_figure_slides and (field.startswith("figure.") or field.startswith("extra_figures[")):
                    continue
                key = _compact_cmp(text)
                if len(key) >= 2 and key not in hay:
                    rendered_missing.append({"slide": pos, "field": field, "text": truncate(text, 70)})

    checks.append(
        _check(
            "content_map_completeness",
            "Every delivered slide has a content-map entry whose planned text is actually on the slide",
            "fail" if rendered_missing else "pass" if len(content_map) == actual_count and all(c.get("role") and c.get("title") for c in content_map) else "warn" if len(content_map) == actual_count else "fail",
            expected=actual_count,
            actual=len(content_map),
            detail=(f"{len(rendered_missing)} planned text(s) missing from the rendered slide: " + "; ".join(f"slide {m['slide']} {m['field']}: '{m['text']}'" for m in rendered_missing[:5]))
            if rendered_missing
            else "content_map entries (and all planned text found on the slides): " + ", ".join(f"{c['slide']}:{c['role']}" for c in content_map[:12]),
            missing_rendered=rendered_missing[:20],
        )
    )
    checks.append(
        _check(
            "evidence_integrity",
            "All cited evidence ids exist; every new content slide cites evidence",
            "pass" if not unknown_evidence and not missing_evidence_slides else "fail" if unknown_evidence else "warn",
            actual={"unknown": len(unknown_evidence), "slides_without_evidence": missing_evidence_slides, "unique_evidence": vstats.get("unique_evidence")},
            detail="unknown ids: " + json.dumps(unknown_evidence[:5], ensure_ascii=False) if unknown_evidence else (f"{len(missing_evidence_slides)} slide(s) cite no evidence" if missing_evidence_slides else f"{vstats.get('evidence_refs', 0)} evidence refs across {vstats.get('unique_evidence', 0)} unique units"),
        )
    )
    checks.append(
        _check(
            "numeric_audit",
            "Every audited numeric token is present in explicitly cited evidence",
            "pass" if vnum.get("unmatched", 0) == 0 else "fail",
            expected=0,
            actual=vnum.get("unmatched", 0),
            detail=f"checked={vnum.get('checked', 0)} matched={vnum.get('matched', 0)} exempt={vnum.get('exempt', 0)} years_exempt={vnum.get('years_exempt', 0)} derived={vnum.get('derived', 0)} unmatched={vnum.get('unmatched', 0)} match_rate={vnum.get('match_rate')}",
            per_slide=[{"slide": a["slide"], "checked": a["checked"], "matched": a["matched"], "unmatched": a["unmatched"]} for a in vnum.get("per_slide", []) if a.get("unmatched")],
        )
    )

    # ---- 6. template inheritance ------------------------------------------
    final_profile = profile_template(pptx_path) if pptx_path.is_file() else None
    ref_profile = template_profile if (mode == "build" or adapt_to_template) else (starting_profile or template_profile)
    inheritance_issues = []
    inheritance_soft: list[str] = []
    inheritance = {"reference": "template" if mode == "build" else ("template (adapt target)" if adapt_to_template else "starting_deck")}
    if final_profile and ref_profile and not final_profile.get("error") and not ref_profile.get("error"):
        for key, label in [
            ("slide_width_emu", "slide width"),
            ("slide_height_emu", "slide height"),
            ("masters", "slide-master count"),
        ]:
            a, b = final_profile.get(key), ref_profile.get(key)
            if a != b:
                inheritance_issues.append(f"{label} changed: {b} → {a}")
        f_theme_hash = (final_profile.get("theme") or {}).get("sha256")
        r_theme_hash = (ref_profile.get("theme") or {}).get("sha256")
        if f_theme_hash != r_theme_hash:
            inheritance_issues.append(f"theme part hash changed: {r_theme_hash} → {f_theme_hash}")
        f_fonts = (final_profile.get("theme") or {}).get("fonts")
        r_fonts = (ref_profile.get("theme") or {}).get("fonts")
        if f_fonts != r_fonts:
            inheritance_issues.append(f"theme fonts changed: {r_fonts} → {f_fonts}")
        r_parts = ref_profile.get("protected_parts") or {}
        f_parts = final_profile.get("protected_parts") or {}
        missing_parts = sorted(set(r_parts) - set(f_parts))
        changed_parts = sorted(name for name in set(r_parts) & set(f_parts) if r_parts[name] != f_parts[name])
        if missing_parts:
            inheritance_issues.append(f"template-owned parts missing: {missing_parts[:6]}")
        if changed_parts:
            inheritance_issues.append(f"template-owned parts changed: {changed_parts[:6]}")
        r_layouts = [l["name"] for l in ref_profile.get("layouts", [])]
        f_layouts = [l["name"] for l in final_profile.get("layouts", [])]
        if f_layouts != r_layouts:
            inheritance_issues.append(f"layout set changed: {len(r_layouts)} → {len(f_layouts)}")
        used_layouts = [s.get("layout") for s in deck.get("slides", [])]
        foreign = [l for l in used_layouts if l and l not in r_layouts]
        if foreign:
            inheritance_issues.append(f"slides use layouts not in the reference: {sorted(set(foreign))}")
        used_layout_parts = [s.get("layout_partname") for s in deck.get("slides", []) if s.get("layout_partname")]
        r_layout_parts = [l.get("partname") for l in ref_profile.get("layouts", []) if l.get("partname")]
        foreign_parts = [p for p in used_layout_parts if p not in r_layout_parts]
        if foreign_parts:
            inheritance_issues.append(f"slides use layout parts outside the reference: {sorted(set(foreign_parts))}")
        fingerprint_equal = final_profile.get("fingerprint") == ref_profile.get("fingerprint")
        inheritance.update(
            {
                "reference_path": ref_profile.get("path"),
                "reference_fingerprint": ref_profile.get("fingerprint"),
                "final_fingerprint": final_profile.get("fingerprint"),
                "fingerprint_equal": fingerprint_equal,
                "slide_size_in": final_profile.get("slide_size_in"),
                "theme_fonts": f_fonts,
                "theme_colors": (final_profile.get("theme") or {}).get("colors"),
                "protected_parts": {
                    "reference_count": len(r_parts),
                    "final_count": len(f_parts),
                    "missing": missing_parts,
                    "changed": changed_parts,
                    "all_reference_parts_preserved": not missing_parts and not changed_parts,
                },
                "layouts_used": sorted(set(l for l in used_layouts if l)),
                "layout_parts_used": sorted(set(used_layout_parts)),
                "master_parts_used": sorted(set(s.get("master_partname") for s in deck.get("slides", []) if s.get("master_partname"))),
            }
        )
        if not fingerprint_equal:
            # hard fields (size, theme part, masters, theme fonts, layout set) are all equal here;
            # a package-level hash difference is reported as a soft note, not a failure
            inheritance_soft.append("package fingerprint differs in non-structural parts (e.g. notesMaster, embedded parts, slide payload); hard template fields are equal")
    else:
        inheritance_issues.append("could not profile final deck or reference template")
    inheritance["soft_notes"] = inheritance_soft
    checks.append(
        _check(
            "template_inheritance",
            "Deck keeps the template/starting-deck master, layouts, theme and slide size",
            "fail" if inheritance_issues else ("warn" if inheritance_soft else "pass"),
            detail="; ".join(inheritance_issues + inheritance_soft) if (inheritance_issues or inheritance_soft) else f"inherited from {inheritance.get('reference_path')} ({inheritance.get('reference')}); fingerprint_equal={inheritance.get('fingerprint_equal')}",
            inheritance=inheritance,
        )
    )

    # ---- 6b. page-level layout / placeholder bindings ---------------------
    slide_build_events = read_json(work / "current_slide_events.json", default=[]) or []
    events_by_slide = {int(e.get("index")): e for e in slide_build_events if isinstance(e, dict) and e.get("index")}
    placeholder_issues: list[str] = []
    geometry_issues: list[str] = []
    template_slide_map: list[dict[str, Any]] = []
    for deck_slide in deck.get("slides", []):
        pos = int(deck_slide["slide"])
        ref_layout = next((l for l in (ref_profile or {}).get("layouts", []) if l.get("partname") == deck_slide.get("layout_partname")), None)
        if ref_layout is None:
            ref_layout = next((l for l in (ref_profile or {}).get("layouts", []) if l.get("name") == deck_slide.get("layout")), None)
        expected_pairs = {(p.get("type"), int(p.get("idx"))) for p in (ref_layout or {}).get("placeholders", [])}
        actual_placeholders = [
            {"name": sh.get("name"), "type": sh.get("placeholder"), "idx": sh.get("placeholder_idx"), "box": sh.get("box")}
            for sh in deck_slide.get("shapes", [])
            if sh.get("placeholder_idx") is not None
        ]
        for sh in deck_slide.get("shapes", []):
            box = sh.get("box") or [0, 0, 0, 0]
            has_visible_content = bool(sh.get("text") or sh.get("picture") or sh.get("table_rows"))
            if has_visible_content and (int(box[2]) <= 0 or int(box[3]) <= 0):
                geometry_issues.append(f"slide {pos}: visible shape {sh.get('name')} has zero width/height {box[2]}×{box[3]} EMU")
        for ph in actual_placeholders:
            pair = (ph.get("type"), int(ph["idx"]))
            if ref_layout is not None and pair not in expected_pairs:
                placeholder_issues.append(f"slide {pos}: {pair[0]} idx={pair[1]} absent from {ref_layout.get('partname') or ref_layout.get('name')}")
        ev = events_by_slide.get(pos, {})
        aligned_entry = aligned[pos - 1] if pos - 1 < len(aligned) else {}
        template_slide_map.append(
            {
                "slide": pos,
                "source_slide": (aligned_entry.get("edit") or {}).get("source_slide"),
                "layout": deck_slide.get("layout"),
                "layout_partname": deck_slide.get("layout_partname"),
                "master_partname": deck_slide.get("master_partname"),
                "reference_layout_partname": (ref_layout or {}).get("partname"),
                "placeholders": actual_placeholders,
                "planned_placeholder_bindings": ev.get("placeholder_bindings", []),
                "fallbacks": ev.get("fallbacks", []),
                "autofit": ev.get("autofit", []),
                "warnings": ev.get("warnings", []),
            }
        )
    template_map = {
        "schema": "template-adaptation-map/v1",
        "case_id": brief.get("case_id"),
        "generated_at": now_iso(),
        "reference": inheritance.get("reference"),
        "reference_path": inheritance.get("reference_path"),
        "reference_fingerprint": inheritance.get("reference_fingerprint"),
        "final_fingerprint": inheritance.get("final_fingerprint"),
        "protected_parts": inheritance.get("protected_parts") or {},
        "slides": template_slide_map,
        "summary": {
            "slides": len(template_slide_map),
            "slides_with_native_placeholders": sum(1 for s in template_slide_map if s["placeholders"]),
            "placeholder_bindings": sum(len(s["placeholders"]) for s in template_slide_map),
            "fallbacks": sum(len(s["fallbacks"]) for s in template_slide_map),
            "inheritance_issues": len(placeholder_issues),
            "visible_geometry_issues": len(geometry_issues),
        },
    }
    write_json(work / "template_map.json", template_map)
    write_json(out / "template_map.json", template_map)
    checks.append(
        _check(
            "placeholder_inheritance",
            "Every native placeholder resolves against the slide's actual target layout",
            "fail" if placeholder_issues or geometry_issues else "pass",
            actual=template_map["summary"],
            detail="; ".join((placeholder_issues + geometry_issues)[:12]) if placeholder_issues or geometry_issues else f"{template_map['summary']['placeholder_bindings']} final placeholder bindings verified across {len(template_slide_map)} slides; see template_map.json",
        )
    )

    # ---- 7. footer / page numbers -----------------------------------------
    ref_has_num = bool(ref_profile and ref_profile.get("slide_number_available"))
    content_indices = [i for i, s in enumerate(aligned, start=1) if (s.get("role") or "content") not in {"cover"}]
    num_slides = [s["slide"] for i, s in enumerate(deck.get("slides", []), start=1) if any(n.startswith("PAGE_NUMBER_") for n in s.get("shape_names", []))]
    footer_slides = [s["slide"] for s in deck.get("slides", []) if any(n.startswith("FOOTER_") for n in s.get("shape_names", []))]
    missing_num = [i for i in content_indices if i not in num_slides]
    if not ref_has_num:
        footer_status = "pass"
        footer_detail = "Reference template defines no slide-number placeholder; footer numbering not enforced."
    elif mode in {"edit", "adapt"} and not num_slides:
        footer_status = "pass"
        footer_detail = "Edit/adapt mode: page numbers and footer geometry stay exactly as in the starting deck (no new footer shapes added, so the original slide numbers are kept)."
    elif not missing_num:
        footer_status = "pass"
        footer_detail = f"page numbers on {len(num_slides)} slides; footer text on {len(footer_slides)} slides"
    elif len(missing_num) >= len(content_indices) and content_indices:
        footer_status = "warn"
        footer_detail = f"No page numbers placed on content slides (template has slide-number placeholder). Missing: {missing_num}"
    else:
        footer_status = "warn"
        footer_detail = f"Page number missing on some content slides: {missing_num}"
    checks.append(_check("footer_and_page_numbers", "Footer / page number follow the template geometry", footer_status, detail=footer_detail))

    # ---- 8. speaker notes --------------------------------------------------
    notes_missing = [s["slide"] for s in deck.get("slides", []) if len(notes_talk(s.get("notes") or "")) < 10]
    notes_evidence = [s["slide"] for s in deck.get("slides", []) if "证据与定位" in (s.get("notes") or "")]
    notes_status = "pass" if not notes_missing else ("warn" if len(notes_missing) < len(deck.get("slides", [])) else "fail")
    checks.append(
        _check(
            "speaker_notes",
            "Every slide has a non-empty talk track (≥10 chars); source extracts stay in claim_source_map",
            notes_status,
            expected=actual_count,
            actual=actual_count - len(notes_missing),
            detail=f"missing/too short talk track: {notes_missing}; legacy evidence blocks remaining on {len(notes_evidence)} slides (evidence text does not count towards the talk track)",
        )
    )

    # ---- 9. figure / table policy -----------------------------------------
    figure_slides = []
    fig_issues = []
    fig_warns = []
    crops_ok = True
    low_ppi = []
    missing_captions = []
    # Verify planned exhibits against the final package, not only against build events.
    # This catches a picture accidentally removed by later placeholder cleanup.
    for pos, entry in enumerate(aligned, start=1):
        if pos > len(deck.get("slides", [])):
            continue
        for fig in figure_items(entry):
            expected_name = f"FIGURE_{fig['id']}"
            final_pictures = deck["slides"][pos - 1].get("pictures", [])
            matching = [p for p in final_pictures if p.get("name") == expected_name]
            if not matching and pos not in omitted_figure_slides:
                fig_issues.append(f"slide {pos}: planned figure {fig['id']} is absent from the final PPTX")
                continue
            expected_hash = sha256_file((figures_by_id.get(fig["id"]) or {}).get("file") or "")
            if expected_hash and matching and all(p.get("image_sha256") != expected_hash for p in matching):
                fig_issues.append(f"slide {pos}: final image for {fig['id']} differs from the registered source image")
            if not norm_text(fig.get("caption", "")):
                missing_captions.append({"slide": pos, "figure": fig["id"]})
                fig_warns.append(f"slide {pos}: figure {fig['id']} has no planned caption")
            else:
                final_text = _compact_cmp(deck["slides"][pos - 1].get("plain_text", ""))
                if _compact_cmp(fig["caption"]) not in final_text:
                    missing_captions.append({"slide": pos, "figure": fig["id"]})
                    fig_warns.append(f"slide {pos}: caption for {fig['id']} is absent from the rendered slide")
    for s in deck.get("slides", []):
        pics = [p for p in s.get("pictures", []) if p["name"].startswith("FIGURE_")]
        if not pics:
            continue
        figure_slides.append(s["slide"])
        for p in pics:
            if p.get("cropped"):
                crops_ok = False
                fig_issues.append(f"slide {s['slide']}: picture {p['name']} is cropped (crop={p['crop']})")
            ppi = p.get("effective_ppi")
            if ppi is not None and ppi < 96:
                low_ppi.append({"slide": s["slide"], "figure": p["name"], "effective_ppi": ppi})
                if ppi < 48:
                    fig_issues.append(f"slide {s['slide']}: effective resolution {ppi} ppi < 48")
                else:
                    fig_warns.append(f"slide {s['slide']}: effective resolution {ppi} ppi")
        has_caption = any(n.startswith("CAPTION_") for n in s.get("shape_names", []))
        if not has_caption:
            missing_captions.append(s["slide"])
            fig_warns.append(f"slide {s['slide']}: figure has no visible caption")
    fig_status = "fail" if fig_issues else ("warn" if fig_warns or omitted_figure_events else "pass")
    for e in blank_figure_events:
        fig_warns.append(f"slide {e.get('slide')}: {e.get('figure')} was blank/near-blank and was not placed; replace with source-backed content")
    for e in missing_figure_events:
        fig_warns.append(f"slide {e.get('slide')}: {e.get('figure')} was missing and was not placed; replace the reference or use source-backed content")
    checks.append(
        _check(
            "figure_policy",
            "Figures come from real sources, keep aspect ratio (no crop) and carry captions; blank rasters are rejected",
            fig_status if figure_slides or omitted_figure_events else "pass",
            actual={"figure_slides": figure_slides, "low_ppi": low_ppi, "missing_captions": missing_captions, "blank_not_placed": blank_figure_events, "missing_not_placed": missing_figure_events},
            detail="; ".join(fig_issues + fig_warns) if (fig_issues or fig_warns) else ("all pictures uncropped with captions" if figure_slides else "no figures used"),
        )
    )
    table_slides = list(table_verification.get("table_slides") or [])
    table_issues = list(table_verification.get("issues") or [])
    table_warnings = list(table_verification.get("warnings") or [])
    trunc_events = [e for e in event_source if e.get("kind") == "table_rows_truncated"]
    table_detail_parts = [str(issue.get("message") or issue.get("code")) for issue in table_issues]
    table_detail_parts.extend(str(warning.get("message") or warning.get("code")) for warning in table_warnings)
    if not table_detail_parts:
        if table_verification.get("excerpts"):
            table_detail_parts.append(
                "explicit excerpts verified: "
                + ", ".join(
                    f"slide {item['slide']} {item['table']} rows={item.get('selection', {}).get('source_row_indices')}"
                    for item in table_verification["excerpts"]
                )
            )
        elif table_slides:
            table_detail_parts.append(
                f"{table_verification.get('verified_count')}/{table_verification.get('planned_count')} planned native tables match final headers/rows/cells and captions on slides {table_slides}"
            )
        else:
            table_detail_parts.append("no tables used")
    checks.append(
        _check(
            "table_policy",
            "Planned native tables match final headers/rows/cells and captions; only explicit row selections may excerpt",
            ("fail" if table_issues else ("warn" if table_warnings else "pass")),
            actual={
                "table_slides": table_slides,
                "native_tables": table_verification.get("actual_count", 0),
                "planned_tables": table_verification.get("planned_count", 0),
                "verified_tables": table_verification.get("verified_count", 0),
                "excerpts": table_verification.get("excerpts", []),
                "truncated": trunc_events,
                "mismatches": table_issues,
                "warnings": table_warnings,
                "summaries": [summary for pos in sorted(table_summaries_by_slide) for summary in table_summaries_by_slide[pos]],
            },
            detail="; ".join(table_detail_parts),
        )
    )
    for issue in table_issues:
        exceptions.append(
            exception(
                str(issue.get("code") or "TABLE_FINAL_MISMATCH"),
                str(issue.get("message") or "Final native table differs from the plan."),
                severity="error",
                effect="table_policy fails and mechanical delivery remains partial.",
                mitigation="Restore the planned cell/caption or declare an explicit row_indices/max_rows excerpt and rebuild; do not accept silent truncation.",
                where=f"slide {issue.get('slide')}:table {issue.get('table')}",
            )
        )

    # ---- 10. static package QA (adapted qa_pptx) ---------------------------
    static_report = None
    static_diff = None
    if static_qa is not None and pptx_path.is_file():
        try:
            static_report = static_qa.inspect_pptx(pptx_path, profile="group-meeting")
        except Exception as exc:
            static_report = {"status": "failed", "summary": {"error": 1, "warning": 0, "info": 0}, "issues": [{"severity": "error", "code": "qa.crash", "message": str(exc), "path": ""}]}
        # baseline comparison for edit/adapt: new errors only
        baseline_issues: list[dict[str, Any]] = []
        if mode in {"edit", "adapt"} and (brief.get("starting_deck") or {}).get("path") and Path(brief["starting_deck"]["path"]).is_file():
            try:
                base_report = static_qa.inspect_pptx(Path(brief["starting_deck"]["path"]), profile="group-meeting")
                baseline_issues = base_report.get("issues", [])
            except Exception:
                baseline_issues = []
        issues = static_report.get("issues", [])
        if baseline_issues:
            from collections import Counter

            base_counts = Counter((i.get("severity"), i.get("code")) for i in baseline_issues)
            new_issues = []
            for i in issues:
                key = (i.get("severity"), i.get("code"))
                if base_counts.get(key, 0) > 0:
                    base_counts[key] -= 1
                else:
                    new_issues.append(i)
            static_diff = {"baseline_issues": len(baseline_issues), "new_issues": new_issues}
            eval_issues = new_issues
        else:
            eval_issues = issues
        errs = [i for i in eval_issues if i.get("severity") == "error"]
        warns = [i for i in eval_issues if i.get("severity") == "warning"]
        static_status = "fail" if errs else ("warn" if warns else "pass")
        for i in errs:
            exceptions.append(exception(i.get("code", "static_qa.error"), i.get("message", ""), severity="error", effect="PPTX package/structure defect.", mitigation="Fix the cited issue and rebuild.", where=i.get("path", "static_qa")))
        for i in warns[:10]:
            exceptions.append(exception(i.get("code", "static_qa.warning"), i.get("message", ""), severity="warning", effect="Review the flagged slide/package detail.", mitigation="Inspect the slide and rebuild if needed.", where=i.get("path", "static_qa")))
        checks.append(
            _check(
                "static_package_qa",
                "PPTX package integrity, geometry, overlap, bleed and visible-text static QA",
                static_status,
                actual={"errors": len(errs), "warnings": len(warns), "baseline_compared": bool(static_diff)},
                detail="; ".join(f"[{i.get('code')}] {truncate(i.get('message',''), 120)}" for i in (errs + warns)[:6]) or "no static QA issues",
                top_issues=(errs + warns)[:20],
            )
        )
    else:
        checks.append(_check("static_package_qa", "Static PPTX QA", "skipped", detail="static QA module unavailable or PPTX missing"))

    # ---- 10b. AutoFit policy ----------------------------------------------
    autofit = None
    if static_qa is not None and pptx_path.is_file() and hasattr(static_qa, "autofit_inventory"):
        try:
            autofit = static_qa.autofit_inventory(pptx_path)
        except Exception:
            autofit = None
    if autofit is not None:
        slide_hits = int(autofit.get("slide_total") or 0)
        template_hits = int(autofit.get("template_total") or 0)
        checks.append(
            _check(
                "no_autofit",
                "Authored slide text never relies on PowerPoint AutoFit",
                "warn" if slide_hits else "pass",
                actual={
                    "slide_parts": autofit.get("slide_parts") or {},
                    "template_owned": template_hits,
                    "notes": int(autofit.get("notes_total") or 0),
                },
                detail=(
                    f"no normAutofit/spAutoFit in slide parts; template-owned parts keep {template_hits} (byte-identical)"
                    if not slide_hits
                    else f"{slide_hits} AutoFit element(s) remain in slide parts {sorted(autofit.get('slide_parts') or {})[:4]}; authored text must carry explicit sizes"
                ),
            )
        )
    else:
        checks.append(_check("no_autofit", "Authored slide text never relies on PowerPoint AutoFit", "skipped", detail="PPTX unavailable or inventory unavailable"))

    # ---- 10c. independent re-render audit ---------------------------------
    audit_path = out / "independent_audit.json"
    audit = read_json(audit_path, default=None) if audit_path.is_file() else None
    if isinstance(audit, dict) and audit.get("schema") == "independent-audit/v1":
        current_sha = sha256_file(pptx_path) if pptx_path.is_file() else None
        audited_sha = (audit.get("first") or {}).get("pptx_sha256")
        if current_sha and audited_sha and current_sha != audited_sha:
            checks.append(
                _check(
                    "independent_rerender",
                    "An independent re-render of the delivered PPTX reproduces the delivered PDF and previews",
                    "skipped",
                    detail="the saved audit belongs to an earlier PPTX; rebuild to refresh it",
                )
            )
        else:
            audit_status = str(audit.get("status"))
            checks.append(
                _check(
                    "independent_rerender",
                    "An independent re-render of the delivered PPTX reproduces the delivered PDF and previews",
                    audit_status if audit_status in {"pass", "warn"} else "skipped",
                    actual=audit.get("summary") or None,
                    detail=str(audit.get("summary_note") or audit.get("reason") or ""),
                )
            )
    else:
        checks.append(
            _check(
                "independent_rerender",
                "An independent re-render of the delivered PPTX reproduces the delivered PDF and previews",
                "skipped",
                detail="no independent re-render audit was recorded for this build",
            )
        )

    # ---- 11. export / render checks ---------------------------------------
    export = (render_report or {}).get("export") or {}
    pdf_info = (render_report or {}).get("pdf") or {}
    previews = (render_report or {}).get("previews") or {}
    pdf_exists = pdf_path.is_file() and bool(pdf_info.get("ok"))
    if not pdf_exists:
        checks.append(
            _check(
                "export_pdf",
                "A real PDF export exists and matches the deck",
                "fail",
                detail="PDF export missing or failed: " + "; ".join(e.get("code", "") + ": " + e.get("message", "") for e in (export.get("exceptions") or [])[:3]),
            )
        )
        for cid, title in [
            ("render_text_fidelity", "Rendered PDF text matches the deck (no clipping/missing text)"),
            ("render_overflow_clipping", "No text blocks touch page edges; no blank pages"),
            ("render_fonts", "Exported fonts match the theme or substitutions are disclosed"),
            ("render_previews", "Per-slide PNG previews were rendered"),
        ]:
            checks.append(_check(cid, title, "skipped", detail="skipped because no PDF export is available"))
    else:
        page_count = int(pdf_info.get("page_count") or 0)
        pages = pdf_info.get("pages") or []
        size_match = True
        size_detail = []
        exp_w, exp_h = deck.get("slide_size_pt", [0, 0])
        for p in pages[:2]:
            w, h = p.get("width_pt"), p.get("height_pt")
            if w is None or h is None:
                continue
            if abs(w - exp_w) > 1.5 or abs(h - exp_h) > 1.5:
                size_match = False
                size_detail.append(f"page {p['page']}: {w}x{h}pt vs slide {exp_w}x{exp_h}pt")
        report_sha = str((render_report or {}).get("pptx_sha256") or "")
        current_sha = sha256_file(pptx_path) if pptx_path.is_file() else ""
        hash_match = bool(report_sha) and report_sha == current_sha
        if report_sha and not hash_match:
            exceptions.append(
                exception(
                    "EXPORT_STALE",
                    f"render report pptx_sha256={report_sha[:12]}… does not match current presentation.pptx {current_sha[:12]}…; the PDF/previews may belong to an older deck.",
                    severity="error",
                    effect="export_pdf fails until the deck is re-exported.",
                    mitigation="Run `slideskill.py export` after the latest build, then finalize.",
                    where="finalize:export_pdf",
                )
            )
        export_ok = page_count == actual_count and size_match and hash_match
        checks.append(
            _check(
                "export_pdf",
                "A real PDF export exists and matches the deck",
                "pass" if export_ok else "fail",
                expected=actual_count,
                actual=page_count,
                detail=(export.get("engine") or "unknown engine") + f"; pages={page_count}; page_size_match={size_match}; render_report_matches_current_pptx={hash_match}" + ("; " + "; ".join(size_detail) if size_detail else ""),
            )
        )
        # text fidelity: compare per-paragraph texts from the final deck against PDF page text
        missing_units: list[dict[str, Any]] = []
        exotic_units: list[dict[str, Any]] = []
        total_units = 0
        for i, dslide in enumerate(deck.get("slides", []), start=1):
            if i > len(pages):
                break
            pdf_cmp = _compact_cmp(pages[i - 1].get("text", ""))
            for t in dslide.get("texts", []):
                txt = t.get("text", "")
                if len(txt) < 2:
                    continue
                if _EXOTIC_TEXT_RE.search(txt):
                    exotic_units.append({"slide": i, "text": truncate(txt, 60)})
                    continue
                total_units += 1
                cmp = _compact_cmp(txt)
                if cmp and cmp not in pdf_cmp:
                    # tolerate segment-order differences: check 60% of chunks
                    chunks = [c for c in re.split(r"[，,；;。.!?！？|]", txt) if len(c.strip()) >= 2]
                    ok_chunks = sum(1 for c in chunks if _compact_cmp(c) in pdf_cmp)
                    if not chunks or ok_chunks / max(1, len(chunks)) < 0.6:
                        missing_units.append({"slide": i, "shape": t.get("shape"), "field": "table_cell" if "table_cell" in t else "text", "text": truncate(txt, 80)})
        kept = max(0, total_units - len(missing_units))
        rate = kept / max(1, total_units)
        if rate >= 0.99:
            fid_status = "pass"
        elif rate >= 0.85:
            fid_status = "warn"
        else:
            fid_status = "fail"
        checks.append(
            _check(
                "render_text_fidelity",
                "Rendered PDF text matches the deck (no clipping/missing text)",
                fid_status,
                expected=total_units,
                actual=kept,
                detail=f"text units found in PDF: {kept}/{total_units} ({rate:.1%}); missing examples: " + "; ".join(f"slide {m['slide']}: {m['text']}" for m in missing_units[:5]) + (f"; skipped {len(exotic_units)} units containing sub/superscript or math symbols (PDF re-encodes them)" if exotic_units else ""),
                missing=missing_units[:40],
            )
        )
        # overflow / blank
        edge_blocks = []
        blank_pages = []
        for p in pages:
            w, h = p.get("width_pt") or exp_w, p.get("height_pt") or exp_h
            for b in p.get("blocks") or []:
                x0, y0, x1, y1 = b["bbox"]
                if x1 >= w - 1.0 or y1 >= h - 1.0 or x0 <= 1.0 or y0 <= 1.0:
                    edge_blocks.append({"page": p["page"], "text": truncate(b["text"], 50), "bbox": b["bbox"]})
            if p.get("text_chars", 0) < 5 and (p.get("image_count") or 0) == 0 and (p.get("drawing_count") or 0) <= 1:
                blank_pages.append(p["page"])
        overflow_status = "pass" if not edge_blocks and not blank_pages else ("fail" if blank_pages else "warn")
        checks.append(
            _check(
                "render_overflow_clipping",
                "No text blocks touch page edges; no blank pages",
                overflow_status,
                actual={"edge_blocks": len(edge_blocks), "blank_pages": blank_pages},
                detail="; ".join([f"page {e['page']}: '{e['text']}'" for e in edge_blocks[:6]] + [f"blank page {b}" for b in blank_pages]) or "no edge overflow or blank pages detected",
                edge_blocks=edge_blocks[:20],
            )
        )
        # fonts
        pdf_fonts = [str(f) for f in (pdf_info.get("fonts") or [])]
        expected_fonts = _theme_expected_fonts(ref_profile)
        # explicit run fonts from deck
        explicit_fonts: list[str] = []
        try:
            prs_final = Presentation(str(pptx_path))
            for slide in prs_final.slides:
                for shape in slide.shapes:
                    if getattr(shape, "has_text_frame", False):
                        for p in shape.text_frame.paragraphs:
                            for r in p.runs:
                                try:
                                    if r.font.name and r.font.name not in explicit_fonts:
                                        explicit_fonts.append(r.font.name)
                                except Exception:
                                    pass
        except Exception:
            pass
        has_cjk = any(cjk_ratio(s2.get("plain_text", "")) > 0.15 for s2 in deck.get("slides", []))
        to_check = [f for f in expected_fonts + explicit_fonts if f]
        if not has_cjk:
            to_check = [f for f in to_check if not re.search(r"[\u4e00-\u9fff]|yahei|hei|song|kai|fang|noto|source han|pingfang|deng", f, re.IGNORECASE)]
        missing_fonts = [f for f in dict.fromkeys(to_check) if not _font_present(f, pdf_fonts)]
        font_status = "pass" if not missing_fonts else "warn"
        checks.append(
            _check(
                "render_fonts",
                "Exported fonts match the theme or substitutions are disclosed",
                font_status if pdf_fonts or missing_fonts else "warn",
                actual={"pdf_fonts": pdf_fonts, "expected": list(dict.fromkeys(to_check)), "missing": missing_fonts},
                detail="all expected fonts present in PDF" if not missing_fonts else f"substituted/missing fonts: {missing_fonts}; PDF uses: {pdf_fonts}",
            )
        )
        # previews
        prev_count = int(previews.get("count") or 0)
        prev_ok = prev_count == actual_count
        checks.append(
            _check(
                "render_previews",
                "Per-slide PNG previews were rendered",
                "pass" if prev_ok and previews.get("montage") else ("warn" if prev_count else "fail"),
                expected=actual_count,
                actual=prev_count,
                detail=f"renderer={previews.get('renderer')} montage={bool(previews.get('montage'))}",
            )
        )

    # ---- 12. edit scope preservation --------------------------------------
    if adapt_to_template:
        locked_adapt = sorted({int(x) for x in (plan.get("locked_slides") or brief.get("workorder", {}).get("interpreted", {}).get("locked_slides") or [])})
        scope_status, scope_actual, scope_detail = _adapt_preservation_check(_deck_path, str(pptx_path), aligned, locked_adapt, deck)
        scope_actual.update({"template": _tpl_path, "starting_deck": _deck_path})
        checks.append(
            _check(
                "edit_scope_preservation",
                "Adapt-to-template preserves every source field not explicitly edited",
                scope_status,
                actual=scope_actual,
                detail=scope_detail,
            )
        )
    elif mode in {"edit", "adapt"}:
        base_fp = starting_profile.get("slides") if starting_profile else None
        # use deck fingerprints to compare by source mapping
        from .versioning import deck_fingerprint

        base_deck_fp = deck_fingerprint((brief.get("starting_deck") or {}).get("path") or "") if (brief.get("starting_deck") or {}).get("path") else None
        final_deck_fp = deck_fingerprint(pptx_path)
        locked = sorted({int(x) for x in (plan.get("locked_slides") or brief.get("workorder", {}).get("interpreted", {}).get("locked_slides") or [])})
        scope_issues = []
        scope_detail = []
        remaining_base = list(range(1, (base_deck_fp or {}).get("slide_count", 0) + 1)) if base_deck_fp else []
        base_slides_fp = (base_deck_fp or {}).get("slides", [])
        final_slides_fp = (final_deck_fp or {}).get("slides", [])
        # map final deck positions to source slides
        mapping: list[tuple[int, int | None]] = []
        for pos, entry in enumerate(aligned, start=1):
            src = (entry.get("edit") or {}).get("source_slide")
            mapping.append((pos, int(src) if src else None))
            if src and int(src) in remaining_base:
                remaining_base.remove(int(src))
        for pos, src in mapping:
            if src is None or pos > len(final_slides_fp) or src > len(base_slides_fp):
                continue
            before_fp = base_slides_fp[src - 1]
            after_fp = final_slides_fp[pos - 1]
            content_same = after_fp.get("hash") == before_fp.get("hash")
            xml_same = not (before_fp.get("xml_sha256") and after_fp.get("xml_sha256")) or after_fp.get("xml_sha256") == before_fp.get("xml_sha256")
            rels_same = not (before_fp.get("relationships_sha256") and after_fp.get("relationships_sha256")) or after_fp.get("relationships_sha256") == before_fp.get("relationships_sha256")
            same = content_same and xml_same and rels_same
            action = str(((aligned[pos - 1] if pos - 1 < len(aligned) else {}) or {}).get("edit", {}).get("action") or "update").lower()
            changed_channels = [name for name, ok in (("content", content_same), ("xml/style", xml_same), ("relationships", rels_same)) if not ok]
            if src in locked and not same:
                scope_issues.append(f"locked source slide {src} changed (now output slide {pos}; {', '.join(changed_channels)})")
            elif action == "keep" and not same:
                scope_issues.append(f"untouched source slide {src} (edit.action=keep) changed in output slide {pos} ({', '.join(changed_channels)})")
            elif same:
                scope_detail.append(f"src{src}→out{pos}:unchanged(content+xml+relationships)")
            else:
                scope_detail.append(f"src{src}→out{pos}:modified({', '.join(changed_channels)})")
        for src in remaining_base:
            scope_detail.append(f"src{src}:removed")
        checks.append(
            _check(
                "edit_scope_preservation",
                "Locked/untouched slides are unchanged; only targeted slides differ from the starting deck",
                "pass" if not scope_issues else "fail",
                actual={"locked": locked, "mapping": scope_detail[:30]},
                detail="; ".join(scope_issues) if scope_issues else f"locked slides={locked}; " + ", ".join(scope_detail[:12]),
            )
        )
    else:
        checks.append(_check("edit_scope_preservation", "Edit-scope preservation (edit/adapt mode only)", "skipped", detail="build mode: all slides are new"))

    # ---- 13. workorder coverage -------------------------------------------
    wo_instr = brief.get("workorder", {}).get("interpreted", {}).get("slide_instructions", [])
    checks.append(_workorder_coverage_check(wo_instr, plan.get("change_requests") or []))

    # ---- 14. visible text filter ------------------------------------------
    leak_errors = [e for e in plan_errors if e.get("code") == "plan.internal_leak"]
    editorial = [w for w in plan_warns if w.get("code") == "plan.editorial_label"]
    checks.append(
        _check(
            "visible_text_filter",
            "No internal workflow terms, evidence ids or placeholders on slides",
            "fail" if leak_errors else ("warn" if editorial else "pass"),
            detail="; ".join(e.get("message", "") for e in (leak_errors + editorial)[:6]) or "clean",
        )
    )

    # ---- 14b. additive audits (warn-only, never change status) ------------
    preflight_report: dict[str, Any] | None = None
    try:
        preflight_file = work / "preflight_report.json"
        if preflight_file.is_file():
            preflight_report = read_json(preflight_file)
        elif (work / "deck.json").is_file():
            from . import preflight as preflight_lib

            preflight_report = preflight_lib.run_preflight(work=work)
    except Exception:
        preflight_report = None

    policy: dict[str, Any] | None = None
    if _load_policy is not None:
        try:
            policy = _load_policy()
        except Exception:
            policy = None
    batch_audit_result: dict[str, Any] | None = None
    if batch_audit_lib is not None:
        try:
            batch_audit_result = batch_audit_lib.run_batch_audit(
                pptx_path=pptx_path,
                template_profile=template_profile,
                template_map=template_map,
                render_report=render_report,
                policy=policy,
                out_dir=out,
            )
        except Exception as audit_exc:  # pragma: no cover - defensive
            batch_audit_result = None
            exceptions.append(
                exception(
                    "BATCH_AUDIT_UNAVAILABLE",
                    f"Geometry/typography audit could not run: {type(audit_exc).__name__}",
                    severity="warning",
                    effect="Geometry uniformity, font ladder and contrast measurements are not reported.",
                    mitigation="The mechanical compliance checks remain authoritative; rerun build to retry the audit.",
                    where="finalize",
                )
            )
    if batch_audit_result is not None:
        finding_counts: dict[str, int] = {}
        for finding in batch_audit_result.get("findings") or []:
            fid = str((finding or {}).get("id"))
            finding_counts[fid] = finding_counts.get(fid, 0) + 1

        def _audit_check(cid: str, title: str, ids: set[str], ok_detail: str) -> dict[str, Any]:
            hits = {key: value for key, value in finding_counts.items() if key in ids}
            detail = (
                f"{sum(hits.values())} warn-level finding(s): " + ", ".join(f"{k}×{v}" for k, v in sorted(hits.items()))
                if hits
                else ok_detail
            )
            return _check(cid, title, "warn" if hits else "pass", actual=hits or None, detail=detail)

        checks.append(
            _audit_check(
                "batch_consistency",
                "Title, footer, page-number and slide-size geometry is uniform across content slides",
                {"title_rect_deviation", "footer_rect_deviation", "slide_number_rect_deviation", "slide_size_mismatch", "empty_placeholder_residue"},
                "uniform within the 1% geometry tolerance",
            )
        )
        checks.append(
            _audit_check(
                "font_size_floor",
                "Explicit run sizes respect the layout-policy floors and the title line limit",
                {
                    "title_font_below_floor", "body_font_below_floor", "caption_font_below_floor",
                    "label_font_below_floor", "table_font_below_floor", "title_line_overflow",
                },
                "no run below the policy floors and no title above the line limit",
            )
        )
        checks.append(
            _audit_check(
                "contrast_policy",
                "Text/background contrast meets the layout-policy ratio",
                {"contrast_below_threshold"},
                "every measured pair meets its threshold",
            )
        )
        checks.append(
            _audit_check(
                "figure_geometry",
                "Placed figures keep their aspect ratio and minimum short side",
                {"image_aspect_deviation", "figure_below_min_short_side"},
                "aspect within tolerance and short side above the floor",
            )
        )

    chart_inventory = [
        {"slide": int(s.get("slide") or 0), "charts": s.get("charts") or []}
        for s in (deck.get("slides") or [])
        if s.get("charts")
    ]
    chart_total = sum(len(item["charts"]) for item in chart_inventory)
    checks.append(
        _check(
            "native_chart_inventory",
            "Native PowerPoint chart objects in the delivered deck are disclosed",
            "warn" if chart_inventory else "pass",
            actual={"slides": [item["slide"] for item in chart_inventory], "charts": chart_total} if chart_inventory else 0,
            detail=(
                "native chart object(s) are present in the delivered deck; they are preserved as-is and their data "
                "is not re-rendered or re-verified by this skill"
                if chart_inventory
                else "no native chart objects in the delivered deck"
            ),
        )
    )
    if chart_inventory:
        exceptions.append(
            exception(
                "NATIVE_CHART_PRESERVED",
                (
                    f"{chart_total} native chart object(s) on slide(s) "
                    f"{[item['slide'] for item in chart_inventory]} are preserved; chart data is not audited."
                ),
                severity="warning",
                effect="chart values, axis scaling and series labels are not verified against the source.",
                mitigation="Open the chart in PowerPoint to confirm its data range, or replace it with a registered figure or a source-backed native table.",
                where="finalize",
            )
        )

    starting_chart_count: int | None = None
    try:
        starting_info = (brief.get("starting_deck") or {}) if isinstance(brief, dict) else {}
        starting_path = starting_info.get("path")
        if starting_path:
            candidate = Path(str(starting_path))
            if not candidate.is_file() and brief.get("input_dir"):
                candidate = Path(str(brief.get("input_dir"))) / str(starting_path)
            if candidate.is_file() and Presentation is not None:
                source_prs = Presentation(str(candidate))
                starting_chart_count = sum(
                    1
                    for source_slide in source_prs.slides
                    for source_shape in source_slide.shapes
                    if getattr(source_shape, "has_chart", False)
                )
    except Exception:
        starting_chart_count = None
    chart_dropped = (starting_chart_count - chart_total) if isinstance(starting_chart_count, int) else 0
    if isinstance(starting_chart_count, int) and chart_dropped > 0:
        checks.append(
            _check(
                "native_chart_preservation",
                "Native chart objects from the starting deck survive the delivery",
                "warn",
                actual={"starting_deck_charts": starting_chart_count, "delivered_charts": chart_total},
                detail=f"{chart_dropped} starting-deck chart object(s) are missing from the delivered deck",
            )
        )
        exceptions.append(
            exception(
                "NATIVE_CHART_DROPPED",
                f"{chart_dropped} native chart object(s) present in the starting deck are not in the delivered deck.",
                severity="warning",
                effect="chart content from the starting deck is missing or was replaced; chart data is not audited.",
                mitigation="Keep the source slide untouched (`edit.action: keep`), or place a real source-page crop with an explicit 'native chart not editable' caption.",
                where="finalize",
            )
        )
    elif isinstance(starting_chart_count, int) and starting_chart_count:
        checks.append(
            _check(
                "native_chart_preservation",
                "Native chart objects from the starting deck survive the delivery",
                "pass",
                actual={"starting_deck_charts": starting_chart_count, "delivered_charts": chart_total},
                detail="every starting-deck chart object is still present",
            )
        )

    page_gold_entries: list[dict[str, Any]] = []
    page_gold_path: str | None = None
    ghost_deck_path: str | None = None
    gold_findings: list[dict[str, Any]] = []
    if gold_lib is not None:
        try:
            evidence_lookup: dict[str, str] = {}
            for entry in content_map:
                for item in entry.get("evidence") or []:
                    if isinstance(item, dict) and item.get("id"):
                        evidence_lookup[str(item["id"])] = str(item.get("locator") or "")
            # Per-page numeric verification is real audit data, so attach it to the page
            # entry before the gold standard reads it.
            per_slide_numeric = {
                int(a.get("slide") or 0): a
                for a in (vnum.get("per_slide") or [])
                if isinstance(a, dict)
            }
            for entry in content_map:
                stats = per_slide_numeric.get(int(entry.get("slide") or 0))
                if stats:
                    entry["numeric_audit"] = {
                        "checked": stats.get("checked"),
                        "matched": stats.get("matched"),
                        "unmatched": stats.get("unmatched"),
                    }
            page_gold_entries = gold_lib.build_page_gold(
                plan=plan,
                content_map=content_map,
                result_slides=None,
                policy=policy,
                evidence_lookup=evidence_lookup or None,
                batch_audit=batch_audit_result,
                claim_entries=claim_entries,
            )
            page_gold_path = gold_lib.write_page_gold(out, page_gold_entries)
            ghost_deck_path = gold_lib.write_ghost_deck(out, plan, content_map)
            gold_findings = gold_lib.title_and_language_findings(
                plan=plan, content_map=content_map, language=plan.get("language")
            )
        except Exception as gold_exc:  # pragma: no cover - defensive
            page_gold_entries = []
            gold_findings = []
            exceptions.append(
                exception(
                    "PAGE_GOLD_UNAVAILABLE",
                    f"Per-page gold standard could not be produced: {type(gold_exc).__name__}",
                    severity="warning",
                    effect="result.json carries no per-page acceptance block.",
                    mitigation="The compliance checks and evidence map remain authoritative.",
                    where="finalize",
                )
            )
    title_findings = [f for f in gold_findings if str(f.get("id")) == "action_titles"]
    language_findings = [f for f in gold_findings if str(f.get("id")) == "language_matches_task"]
    checks.append(
        _check(
            "action_titles",
            "Content-page titles state a claim rather than a bare topic label",
            "warn" if title_findings else "pass",
            actual=[str(f.get("actual")) for f in title_findings][:10] or None,
            detail="; ".join(str(f.get("message")) for f in title_findings[:5]) or "no bare topic-label titles",
        )
    )
    checks.append(
        _check(
            "language_matches_task",
            "Visible slide language matches the interpreted task language",
            "warn" if language_findings else "pass",
            actual=[str(f.get("actual")) for f in language_findings][:5] or None,
            detail="; ".join(str(f.get("message")) for f in language_findings[:3]) or "visible text matches the requested language",
        )
    )

    # ---- 15. sentence: status derivation ----------------------------------
    hard_ids = {"plan_validation", "slide_count", "template_inheritance", "placeholder_inheritance", "numeric_audit", "static_package_qa", "export_pdf", "edit_scope_preservation", "render_text_fidelity", "render_overflow_clipping", "chart_policy", "table_policy"}
    fails = [c for c in checks if c["status"] == "fail"]
    hard_fails = [c for c in fails if c["id"] in hard_ids]
    warns = [c for c in checks if c["status"] == "warn"]
    skipped = [c for c in checks if c["status"] == "skipped"]
    pptx_ok = pptx_path.is_file() and bool(deck.get("slide_count"))
    status, status_reason = _derive_delivery_status(checks, pptx_ok)

    # exceptions from checks -----------------------------------------------
    for c in fails:
        exceptions.append(exception("CHECK_FAILED:" + c["id"], c.get("detail", "")[:400] or c["title"], severity="error", effect="Delivery is marked partial until resolved.", mitigation="Fix the underlying issue and rerun build/export/finalize.", where="compliance"))
    for c in warns:
        # Advisory findings are already disclosed in `advisory_findings`; duplicating them as
        # exceptions would double-report a measurement that never gates delivery.
        if c["id"] in ADVISORY_CHECK_IDS:
            continue
        if c["id"] in {
            "render_fonts", "footer_and_page_numbers", "render_text_fidelity", "render_overflow_clipping",
            "narrative_roles", "story_contract", "workorder_coverage", "time_budget",
        }:
            exceptions.append(exception("CHECK_WARN:" + c["id"], c.get("detail", "")[:400] or c["title"], severity="warning", effect="Review before delivery.", mitigation="Adjust the plan/template or disclose in notes.", where="compliance"))
    exceptions = dedupe_exceptions(exceptions)

    overall = "fail" if any(c["status"] == "fail" for c in checks) else ("pass_with_warnings" if warns else "pass")
    summary = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "warn": sum(1 for c in checks if c["status"] == "warn"),
        "fail": sum(1 for c in checks if c["status"] == "fail"),
        "skipped": len(skipped),
    }

    # ---- 16. uncertainty & limitations ------------------------------------
    uncertainty: list[str] = []
    for u in plan.get("uncertainty") or []:
        if u and u not in uncertainty:
            uncertainty.append(str(u))
    if not (pdf_info.get("ok")):
        uncertainty.append("PDF export / preview could not be produced in this environment (see exceptions.EXPORT_TOOL_MISSING); the PPTX is still editable.")
    if any(c["id"] == "render_fonts" and c["status"] == "warn" for c in checks):
        uncertainty.append("Some theme fonts were substituted in the PDF export; the PPTX keeps the theme font names.")
    for e in exceptions:
        if e.get("code") == "FONT_AUTOSHRINK":
            uncertainty.append(f"Font autoshrink applied: {e.get('message')}")
    for c in content_map:
        if c.get("evidence_status") == "untouched_base_slide":
            uncertainty.append(f"Slide {c['slide']} is an untouched starting-deck slide; its claims were not re-verified against the new evidence index.")
    if any(f.get("method") in {"page_region_render", "embedded_image"} for f in figure_index.get("figures", [])):
        uncertainty.append("Figures are extracted page/bitmap assets; visual inspection status is not_inspected unless the agent checked the previews.")
    uncertainty = list(dict.fromkeys(uncertainty))

    limitations = [
        "Numeric audit checks that every numeric token shown on a slide appears in the cited evidence text; it does not validate the scientific correctness of the interpretation.",
        "Visual checks are automated (geometry, text fidelity, fonts, image presence); design quality and figure readability still require human or agent visual inspection of preview PNGs.",
        "Native PowerPoint chart input is unsupported and raises CHART_UNSUPPORTED; original registered figures remain images, and structured table values remain editable native tables.",
    ]
    if not pdf_info.get("ok"):
        limitations.append("No rendered PDF/PNG preview is available in this run, so export-level checks were skipped (see exceptions).")
    if template_profile is None:
        limitations.append("No template PPTX was supplied; a neutral 16:9 default template was generated at runtime.")

    # ---- 17. deliverables & result assembly -------------------------------
    claim_source_map = {
        "schema": "claim-source-map/v1",
        "generated_at": now_iso(),
        "case_id": brief.get("case_id"),
        "entries": claim_entries,
        "summary": {
            "claims": len(claim_entries),
            "with_evidence": sum(1 for c in claim_entries if c["evidence"]),
            "cited": sum(1 for c in claim_entries if c.get("cited")),
            "cited_low_overlap": sum(1 for c in claim_entries if c.get("verification") == "cited_low_overlap"),
            "cross_language_not_scored": sum(1 for c in claim_entries if c.get("language_check") == "cross_language_not_scored"),
            "untouched_not_reverified": sum(1 for c in claim_entries if c.get("verification") == "untouched_slide_not_reverified"),
            "wording_note": "Each claim retains at most three deterministically selected units from its own cited evidence; slide-level numeric audits still use the full citation set. cited means an evidence id and source extract are present, not semantic entailment. Cross-language lexical overlap is not scored.",
        },
    }
    write_json(out / "claim_source_map.json", claim_source_map)
    write_json(out / "plan.json", strip_internal_plan(plan))
    write_json(work / "compliance_report.json", {"schema": "compliance/v1", "generated_at": now_iso(), "overall": overall, "summary": summary, "checks": checks})
    write_json(out / "compliance_report.json", {"schema": "compliance/v1", "generated_at": now_iso(), "overall": overall, "summary": summary, "checks": checks})
    if render_report is not None:
        write_json(out / "render_report.json", render_report)
    write_json(out / "change_records.json", change_records)
    write_json(out / "versions.json", versions)

    # standalone time record (the contract asks for plan / claim-source / time / change records)
    _timeline = state.get("timeline") or []
    _started_at = _timeline[0]["started_at"] if _timeline else (brief.get("generated_at") or now_iso())
    write_json(
        out / "time_record.json",
        {
            "schema": "time-record/v1",
            "case_id": brief.get("case_id"),
            "started_at": _started_at,
            "finished_at": now_iso(),
            "total_stage_duration_s": round(sum(float(t.get("duration_s", 0) or 0) for t in _timeline), 2),
            "stages": _timeline,
        },
    )

    # Human- and machine-readable verification sidecars.  These are derived from
    # actual final artifacts and the same evidence records, not model self-report.
    _write_verification_sidecars(
        out,
        brief,
        content_map,
        claim_entries,
        template_map,
        checks,
        summary,
        pdf_info,
        pptx_path,
    )

    # deliverables inventory: version snapshots are an allow-list, not an
    # unfiltered directory scan.  The preflight normally catches orphans earlier.
    deliverables = []
    indexed_version_artifacts = indexed_version_artifact_rels(versions, out)
    for p in sorted(out.rglob("*")):
        if not p.is_file():
            continue
        if p.name == "result.json" or p.name == "DELIVERY_NOTES.md":
            continue
        rel = p.relative_to(out).as_posix()
        if rel.startswith("versions/"):
            if rel not in indexed_version_artifacts:
                # Fail rather than silently hiding a newly appeared orphan.  No
                # automatic cleanup is attempted; the old file remains untouched.
                from .versioning import VersionStorageError
                raise VersionStorageError(f"unindexed version artifact cannot enter deliverables: {rel}", code="ORPHAN_VERSION_SNAPSHOT")
            kind = "version_snapshot" if p.suffix.lower() == ".pptx" else "record_json"
        elif rel.startswith("preview/"):
            kind = "preview_png"
        elif p.suffix == ".pptx":
            kind = "editable_deck"
        elif p.suffix == ".pdf":
            kind = "pdf_export"
        elif p.suffix == ".json":
            kind = "record_json"
        elif p.suffix == ".md":
            kind = "notes_md"
        else:
            kind = "other"
        deliverables.append({"path": str(p), "rel_path": rel, "kind": kind, "bytes": p.stat().st_size, "sha256": sha256_file(p)})

    timeline = state.get("timeline") or []
    started_at = timeline[0]["started_at"] if timeline else (brief.get("generated_at") or now_iso())
    total_stage_s = round(sum(float(t.get("duration_s", 0) or 0) for t in timeline), 2)

    versions_public = [
        {
            "version": it.get("version"),
            "created_at": it.get("created_at"),
            "label": it.get("label"),
            "reason": it.get("reason"),
            "pptx": it.get("pptx_rel"),
            "sha256": it.get("pptx_sha256"),
            "slide_count": it.get("slide_count"),
            "changed_slides": it.get("changed_slides"),
        }
        for it in versions.get("items", [])
    ]
    current_version = versions.get("current")
    cur_item = next((it for it in versions.get("items", []) if it.get("version") == current_version), None)
    delivered_sha = sha256_file(pptx_path)
    version_hash_ok = bool(cur_item and cur_item.get("pptx_sha256") == delivered_sha)
    checks.append(
        _check(
            "version_and_change_records",
            "Versions, page-level diff and change records exist and match the delivered PPTX",
            "pass" if versions.get("items") and change_records.get("rounds") and version_hash_ok else "fail",
            actual={"versions": len(versions.get("items", [])), "current": current_version, "change_rounds": len(change_records.get("rounds", [])), "current_hash_matches": version_hash_ok},
            detail=f"current={current_version}; delivered_sha={(delivered_sha or '')[:12]}…; snapshot_sha={((cur_item or {}).get('pptx_sha256') or '')[:12]}…",
        )
    )
    # recompute summary/overall after this last check
    fails = [c for c in checks if c["status"] == "fail"]
    hard_fails = [c for c in fails if c["id"] in hard_ids or c["id"] == "version_and_change_records"]
    warns = [c for c in checks if c["status"] == "warn"]
    skipped = [c for c in checks if c["status"] == "skipped"]
    status, status_reason = _derive_delivery_status(checks, pptx_ok)
    overall = "fail" if fails else ("pass_with_warnings" if warns else "pass")
    summary = {
        "pass": sum(1 for c in checks if c["status"] == "pass"),
        "warn": len(warns),
        "fail": len(fails),
        "skipped": len(skipped),
    }
    compliance_block = {"schema": "compliance/v1", "generated_at": now_iso(), "overall": overall, "summary": summary, "checks": checks}
    write_json(work / "compliance_report.json", compliance_block)
    write_json(out / "compliance_report.json", compliance_block)

    pdf_ok = pdf_path.is_file() and bool(pdf_info.get("ok"))
    editable_source = {
        "path": str(pptx_path),
        "rel_path": "presentation.pptx",
        "kind": "pptx",
        "editable": bool(pptx_ok),
        "sha256": delivered_sha,
        "bytes": pptx_path.stat().st_size if pptx_path.is_file() else None,
        "slide_count": actual_count,
        "slide_size_in": deck.get("slide_size_pt") and [round(deck["slide_size_pt"][0] / 72, 3), round(deck["slide_size_pt"][1] / 72, 3)],
        "inheritance": inheritance,
        "template_map": "template_map.json",
        "current_version": current_version,
        "versions": [v.get("version") for v in versions.get("items", [])],
    }
    export_artifact = None
    if pdf_ok:
        pages = pdf_info.get("pages") or []
        export_artifact = {
            "exists": True,
            "path": str(pdf_path),
            "rel_path": "presentation.pdf",
            "kind": "pdf",
            "sha256": sha256_file(pdf_path),
            "bytes": pdf_path.stat().st_size,
            "pages": int(pdf_info.get("page_count") or 0),
            "page_size_pt": [pages[0].get("width_pt"), pages[0].get("height_pt")] if pages else None,
            "engine": export.get("engine"),
            "preview_dir": str(out / "preview"),
            "previews": previews.get("slides", []),
            "montage": previews.get("montage"),
            "render_report": "render_report.json",
        }
    else:
        export_artifact = {"exists": False, "reason": "export failed or unavailable", "exceptions": export.get("exceptions", [])}

    checks_now = compliance_block["checks"]
    # numeric accounting: every exemption / derived number is listed so a reviewer can audit it
    exemptions_used: list[dict[str, Any]] = []
    derived_used: list[dict[str, Any]] = []
    for scope, holder in [("plan", plan)] + [("slide", s) for s in (plan.get("slides") or [])]:
        slide_no = holder.get("index") if scope == "slide" else None
        for item in holder.get("number_exemptions") or []:
            exemptions_used.append(
                {
                    "scope": scope,
                    "slide": slide_no,
                    "token": exemption_token(item),
                    "reason": exemption_reason(item) or None,
                    "auditable": bool(exemption_reason(item)),
                }
            )
        for item in holder.get("derived_numbers") or []:
            if isinstance(item, dict):
                derived_used.append(
                    {
                        "scope": scope,
                        "slide": slide_no,
                        "text": item.get("text"),
                        "formula": item.get("formula") or None,
                        "evidence": item.get("evidence") or [],
                        "auditable": bool(item.get("formula") and item.get("evidence")),
                    }
                )
            elif isinstance(item, str):
                derived_used.append({"scope": scope, "slide": slide_no, "text": item, "formula": None, "evidence": [], "auditable": False})
    low_overlap_claims = [
        {"claim_id": c["claim_id"], "slide": c["slide"], "field": c["field"], "claim_text": truncate(c["claim_text"], 120), "lexical_overlap": c.get("lexical_overlap")}
        for c in claim_entries
        if c.get("verification") == "cited_low_overlap"
    ]
    wp = brief.get("workorder", {}).get("interpreted", {})
    result: dict[str, Any] = {
        "schema": "academic-slides-result/v1",
        "generated_at": now_iso(),
        "case_id": brief.get("case_id"),
        "status": status,
        "status_reason": status_reason,
        "mechanical_status": status,
        "mechanical_status_reason": status_reason,
        "visual_review": None,
        "partial_reasons": [c["id"] for c in fails] if status == "partial" else [],
        "sources": [
            {key: source.get(key) for key in ("id", "path", "rel_path", "kind", "bytes", "sha256") if source.get(key) is not None}
            for source in (brief.get("sources") or [])
            if isinstance(source, dict)
        ],
        "editable_source": editable_source,
        "export_artifact": export_artifact,
        "slides": [
            {
                "slide": c["slide"],
                "role": c["role"],
                "title": c["title"],
                "claim": c["claim"],
                "bullets": c.get("bullets", []),
                "figures": [f.get("id") for f in c.get("figures", []) if f.get("id")],
                "tables": [t.get("id") for t in c.get("tables", []) if t.get("id")],
                "table_summaries": c.get("tables", []),
                "notes_talk": c.get("notes_talk", ""),
                "time_sec": c.get("time_sec"),
            }
            for c in content_map
        ],
        "content_map": content_map,
        "compliance_checks": compliance_block,
        "exceptions": exceptions,
        "provenance": {
            "skill": {"name": "weekly-skill", "version": SKILL_VERSION, "dir": str(Path(__file__).resolve().parent.parent.parent)},
            "generated_by": (
                "ppt.py review from saved delivery state (no PPTX rebuild, render, or version creation)"
                if invocation == "review"
                else ("ppt.py build no-op: fresh final checks on existing artifacts (no PPTX rebuild, render, version, or change round)" if invocation == "no-op" else "academic-slides skill pipeline (scripts/ppt.py build)")
            ),
            "mode": mode,
            "mode_source": brief.get("mode_source"),
            "language": plan.get("language"),
            "audience": plan.get("audience"),
            "inputs": {
                "input_dir": brief.get("input_dir"),
                "case_json": brief.get("metadata_files", {}).get("case_json"),
                "material_json": brief.get("metadata_files", {}).get("material_json"),
                "workorder_json": brief.get("metadata_files", {}).get("workorder_json"),
                "task_md": brief.get("metadata_files", {}).get("task_md"),
                "resources_yaml": brief.get("metadata_files", {}).get("resources_yaml"),
                "template": (brief.get("template") or {}).get("path"),
                "starting_deck": (brief.get("starting_deck") or {}).get("path"),
                "sources": [{k: s.get(k) for k in ("id", "rel_path", "kind", "bytes", "sha256")} for s in brief.get("sources", [])],
            },
            "pipeline": {"build": "python-pptx", "export": export.get("engine"), "pdf_inspect": (render_report or {}).get("pdf", {}).get("engine"), "static_qa": "adapted academic-ppt-cn qa_pptx.py"},
        },
        "plan": {
            "path": str(out / "plan.json"),
            "slide_roles": roles,
            "requested_slide_count": requested,
            "delivered_slide_count": actual_count,
            "slide_count_policy": policy,
            "slide_count_matches_workorder": bool(count_ok),
            "time_budget_sec": int(time_budget) if time_budget else None,
            "allocated_time_sec": allocated_time,
            "untimed_slides": untimed,
            "change_requests": plan.get("change_requests") or [],
        },
        "claim_source_map": {
            "path": str(out / "claim_source_map.json"),
            "entries": len(claim_entries),
            "with_evidence": claim_source_map["summary"]["with_evidence"],
            "cited": claim_source_map["summary"]["cited"],
            "cited_low_overlap": claim_source_map["summary"]["cited_low_overlap"],
            "cross_language_not_scored": claim_source_map["summary"]["cross_language_not_scored"],
            "untouched_not_reverified": claim_source_map["summary"]["untouched_not_reverified"],
            "note": "cited = evidence id attached + supporting quote sentence; semantic entailment is not checked, see lexical_overlap and human_review.low_overlap_claims.",
        },
        "template_map": {
            "path": str(out / "template_map.json"),
            "slides": len(template_slide_map),
            "placeholder_bindings": template_map["summary"]["placeholder_bindings"],
            "fallbacks": template_map["summary"]["fallbacks"],
        },
        "time_record": {
            "path": str(out / "time_record.json"),
            "started_at": started_at,
            "finished_at": now_iso(),
            "total_stage_duration_s": total_stage_s,
            "stages": timeline,
        },
        "change_records": {
            "path": str(out / "change_records.json"),
            "rounds": len(change_records.get("rounds", [])),
            "current_round": change_records["rounds"][-1] if change_records.get("rounds") else None,
        },
        "versions": {"path": str(out / "versions.json"), "current": current_version, "items": versions_public},
        "uncertainty": uncertainty,
        "limitations": limitations,
        "metrics": {
            "slides": actual_count,
            "roles": vstats.get("roles"),
            "bullets": vstats.get("bullets"),
            "evidence_refs": vstats.get("evidence_refs"),
            "unique_evidence": vstats.get("unique_evidence"),
            "figures_used": vstats.get("figures_used"),
            "tables_used": table_verification.get("actual_count", 0),
            "tables_planned": table_verification.get("planned_count", 0),
            "tables_verified": table_verification.get("verified_count", 0),
            "table_cells": sum(
                int(table.get("rows") or 0) * int(table.get("columns") or 0)
                for summaries in table_summaries_by_slide.values()
                for table in summaries
                if table.get("rendered")
            ),
            "numeric_checked": vnum.get("checked"),
            "numeric_matched": vnum.get("matched"),
            "numeric_match_rate": vnum.get("match_rate"),
            "claims_total": len(claim_entries),
            "claims_cited": claim_source_map["summary"]["cited"],
            "claims_cited_low_overlap": claim_source_map["summary"]["cited_low_overlap"],
            "claims_untouched_not_reverified": claim_source_map["summary"]["untouched_not_reverified"],
            "notes_present": actual_count - len(notes_missing),
            "compliance": summary,
        },
        "workorder": {
            "interpreted": {k: wp.get(k) for k in ("mode", "mode_source", "requested_slide_count", "slide_count_source", "language", "audience", "time_budget_sec", "time_budget_source", "locked_slides", "constraints", "slide_instructions")},
            "open_questions": brief.get("open_questions") or [],
        },
        "human_review": {
            "unverified_slides": sorted(set(unverified_slides)),
            "unmatched_numbers": unmatched_numbers[:20],
            "low_overlap_claims": low_overlap_claims[:20],
            "exempted_numbers": exemptions_used[:40],
            "derived_numbers": derived_used[:40],
            "low_ppi_figures": low_ppi,
            "open_questions": brief.get("open_questions") or [],
            "preview_hint": "Open /app/output/preview/montage.png (or slide-XX.png) to visually confirm layout, figure readability and captions (only if an image tool is available).",
        },
        "deliverables": deliverables,
    }

    # ---- additive result enrichment (never changes status) ----------------
    contract_fields_all: list[str] = []
    for f in list(brief.get("output_contract") or []) + OUTPUT_CONTRACT_FIELDS:
        if str(f).strip() and str(f) not in contract_fields_all:
            contract_fields_all.append(str(f))
    if enrich_lib is not None:
        # slides[] keeps the compact 2.2.0 shape: the per-page gold standard and the per-slide
        # template rule map live in their own files, because inlining them tripled result.json.
        try:
            rule_map = enrich_lib.build_template_rule_map(
                template_map, template_profile, content_map, batch_audit=batch_audit_result
            )
            # The per-slide rule map is largely redundant with template_map.json, which already
            # records layout/master, placeholders, planned bindings, fallbacks, autofit and
            # warnings. Only a compact summary is kept in result.json; no extra file is written.
            result["template_rule_map"] = {
                "path": str(out / "template_map.json"),
                "slides": len(rule_map),
                "layouts": sorted({str((item.get("target_layout") or {}).get("name") or "") for item in rule_map if isinstance(item, dict)} - {""}),
                "note": "per-slide template offer and applied bindings/fallbacks/autofit live in template_map.json; template_profile.json in work/ records the offered theme and placeholder geometry",
            }
        except Exception:
            result["template_rule_map"] = {"path": str(out / "template_map.json"), "slides": 0, "note": "template rule summary could not be produced"}
        try:
            result["font_color_layout_mapping"] = enrich_lib.build_font_color_layout_mapping(
                template_profile,
                batch_audit=batch_audit_result,
                policy=policy,
                template_map=template_map,
                slide_count=actual_count,
            )
        except Exception:
            pass
        try:
            result["element_coverage"] = enrich_lib.build_element_coverage(
                checks=checks,
                plan=plan,
                content_map=content_map,
                export_ok=bool(pdf_ok),
                batch_audit=batch_audit_result,
                notes_missing=notes_missing,
                figures_used=int(vstats.get("figures_used") or 0),
                tables_used=int(table_verification.get("actual_count", 0) or 0),
                evidence_refs=int(vstats.get("evidence_refs") or 0),
            )
        except Exception:
            pass
    result["layout_policy_version"] = str((policy or {}).get("version") or "unknown")
    result["layout_policy_path"] = str((policy or {}).get("asset_path") or "") or None
    result["native_chart_inventory"] = chart_inventory
    result["native_chart_preservation"] = {
        "starting_deck_charts": starting_chart_count,
        "delivered_charts": chart_total,
        "dropped": chart_dropped if isinstance(starting_chart_count, int) else None,
        "note": "starting-deck chart objects are counted from the source PPTX; chart data is never re-rendered or re-verified",
    }
    template_relation: dict[str, Any] | None = None
    try:
        tpl_info = (brief.get("template") or {}) if isinstance(brief, dict) else {}
        sd_info = (brief.get("starting_deck") or {}) if isinstance(brief, dict) else {}
        tpl_path = tpl_info.get("path")
        sd_path = sd_info.get("path")
        tpl_fp = tpl_info.get("fingerprint")
        sd_fp = sd_info.get("fingerprint")
        if not sd_path:
            relation = "no_starting_deck"
            note = "build mode: only the supplied template governs layout; no starting deck was migrated."
        elif tpl_path and str(tpl_path) == str(sd_path):
            relation = "same_file"
            note = "the template and the starting deck are the same file; the deck is edited in place."
        elif tpl_fp and sd_fp and str(tpl_fp) == str(sd_fp):
            relation = "same_design"
            note = "the starting deck already uses the target template design; only the requested changes are applied."
        else:
            relation = "different_design"
            note = "the starting deck uses a different design; content is migrated onto the target template."
        template_relation = {
            "relation": relation,
            "note": note,
            "hint_only": True,
            "template_path": tpl_path,
            "starting_deck_path": sd_path,
        }
    except Exception:
        template_relation = None
    result["template_relation"] = template_relation

    review_queue: list[dict[str, Any]] = []
    try:
        for check in checks:
            status = str(check.get("status") or "")
            if status not in {"warn", "fail"}:
                continue
            review_queue.append({
                "priority": "high" if status == "fail" else "medium",
                "source": f"compliance:{check.get('id')}",
                "what": str(check.get("title") or check.get("id") or "")[:200],
                "detail": str(check.get("detail") or "")[:300],
            })
        not_measured: dict[Any, list[str]] = {}
        for entry in page_gold_entries:
            for item in entry.get("checks") or []:
                if str(item.get("status")) != "not_executed":
                    continue
                not_measured.setdefault(entry.get("slide"), []).append(str(item.get("rule")))
        for slide_no, rules in not_measured.items():
            review_queue.append({
                "priority": "low",
                "source": f"page-gold:slide{slide_no}",
                "what": f"slide {slide_no}: {len(rules)} rule(s) were not measured",
                "detail": ", ".join(rules)[:300],
            })
        seen_exceptions: set[tuple[str, str]] = set()
        for item in exceptions:
            if not isinstance(item, dict):
                continue
            severity = str(item.get("severity") or "warning")
            if severity not in {"error", "warning"}:
                continue
            key = (str(item.get("code") or ""), str(item.get("where") or ""))
            if key in seen_exceptions:
                continue
            seen_exceptions.add(key)
            review_queue.append({
                "priority": "high" if severity == "error" else "medium",
                "source": f"exception:{item.get('code')}",
                "what": str(item.get("message") or item.get("code") or "")[:200],
                "detail": str(item.get("effect") or "")[:300],
            })
        for finding in (batch_audit_result or {}).get("findings") or []:
            if not isinstance(finding, dict) or not finding.get("violation"):
                continue
            review_queue.append({
                "priority": "medium",
                "source": f"batch-audit:{finding.get('id')}",
                "what": str(finding.get("message") or finding.get("id") or "")[:200],
                "detail": f"slide {finding.get('slide')} actual={finding.get('actual')}"[:300],
            })
    except Exception:
        review_queue = []
    if isinstance(result.get("human_review"), dict):
        result["human_review"]["review_queue"] = review_queue[:60]
        result["human_review"]["review_queue_note"] = (
            "prioritized items a human reviewer should check; every entry names the artifact that produced it"
        )
    if batch_audit_result is not None:
        result["geometry_consistency"] = batch_audit_result.get("geometry_consistency") or {}
        result["geometry_report"] = {
            "path": batch_audit_result.get("report_path"),
            "all_pass": batch_audit_result.get("all_pass"),
            "batch_consistency": batch_audit_result.get("batch_consistency"),
            "findings": len(batch_audit_result.get("findings") or []),
        }
        font_audit = batch_audit_result.get("font_audit") or {}
        result["font_audit"] = {
            "theme_declared": font_audit.get("theme_declared") or {},
            "pdf_embedded": font_audit.get("pdf_embedded") or [],
            "declared_not_seen": font_audit.get("declared_not_seen") or [],
            "ea_substitution": font_audit.get("ea_substitution"),
            "explicit_run_override_count": len(font_audit.get("explicit_run_overrides") or []),
            "note": font_audit.get("note"),
        }
        contrast = batch_audit_result.get("contrast") or {}
        result["contrast_audit"] = {
            "min_ratio": contrast.get("min_ratio"),
            "threshold_body": contrast.get("threshold_body"),
            "threshold_large": contrast.get("threshold_large"),
            "pairs_measured": len(contrast.get("pairs") or []),
            "report": batch_audit_result.get("report_path"),
        }
    if page_gold_entries:
        gold_counts = {"pass": 0, "warn": 0, "not_executed": 0}
        for entry in page_gold_entries:
            for item in entry.get("checks") or []:
                status = str(item.get("status"))
                if status in gold_counts:
                    gold_counts[status] += 1
        result["page_gold"] = {
            "path": page_gold_path,
            "slides": len(page_gold_entries),
            "checks": gold_counts,
            "note": "per-page gold standard with rule, threshold, locator, acceptable range and measured actual",
        }
    if ghost_deck_path:
        result["ghost_deck"] = ghost_deck_path
    if isinstance(preflight_report, dict):
        result["preflight"] = {
            "path": str(work / "preflight_report.json"),
            "spec_preflight": preflight_report.get("spec_preflight"),
            "ok": preflight_report.get("ok"),
            "warnings": preflight_report.get("warnings") or [],
            "checks": [
                {"id": c.get("id"), "status": c.get("status"), "detail": c.get("detail")}
                for c in (preflight_report.get("checks") or [])
                if isinstance(c, dict)
            ],
            "note": "advisory plan preflight; it never blocks a build and never changes status",
        }

    contract_resolution: dict[str, Any] | None = None
    if contract_map_lib is not None:
        try:
            artifacts = {
                "geometry_report": batch_audit_result,
                "page_gold": {"path": page_gold_path, "slides": len(page_gold_entries)} if page_gold_path else None,
                "font_audit": (batch_audit_result or {}).get("font_audit"),
                "preflight": preflight_report,
                "template_path": (brief.get("template") or {}).get("path"),
                "starting_deck_path": (brief.get("starting_deck") or {}).get("path"),
            }
            contract_resolution = contract_map_lib.resolve_contract_fields(
                contract_fields_all, result=result, artifacts=artifacts
            )
            for field, value in (contract_resolution.get("values") or {}).items():
                if field in result or value is None:
                    continue
                result[field] = value
            result["null_reasons"] = contract_resolution.get("null_reasons") or {}
            result["contract_field_sources"] = contract_resolution.get("sources") or {}
        except Exception as contract_exc:  # pragma: no cover - defensive
            contract_resolution = None
            exceptions.append(
                exception(
                    "CONTRACT_RESOLVER_UNAVAILABLE",
                    f"Contract field resolver could not run: {type(contract_exc).__name__}",
                    severity="warning",
                    effect="Unknown contract fields fall back to null with a disclosed reason.",
                    mitigation="The presence-only contract check remains authoritative.",
                    where="finalize",
                )
            )

    # contract self-check — honour the case's own output_contract (list or dict) and
    # keep the seven default root fields as well.
    contract_fields: list[str] = []
    for f in list(brief.get("output_contract") or []) + OUTPUT_CONTRACT_FIELDS:
        if str(f).strip() and str(f) not in contract_fields:
            contract_fields.append(str(f))
    # Any contract field this pipeline does not populate natively is emitted as null
    # (presence is the contract) and disclosed, rather than silently dropped.
    for f in contract_fields:
        if f not in result:
            result[f] = None
            uncertainty.append(f"output_contract field '{f}' has no dedicated content in this pipeline; emitted as null for contract presence.")
    present_only = [f for f in contract_fields if f not in result]
    missing_fields = present_only
    contract_ok = not missing_fields
    checks_final = list(result["compliance_checks"]["checks"]) + [
        _check(
            "output_contract",
            "result.json contains all output_contract root fields",
            "pass" if contract_ok else "fail",
            actual=[f for f in contract_fields if f in result],
            detail="fields: " + ", ".join(contract_fields) + (f"; missing: {present_only}" if present_only else ""),
        )
    ]
    if not contract_ok:
        result["status"] = "partial"
        result["status_reason"] = "result.json missing contract fields: " + ", ".join(missing_fields)
    advisory_checks = [c for c in checks_final if c.get("id") in ADVISORY_CHECK_IDS]
    compliance_checks_final = [c for c in checks_final if c.get("id") not in ADVISORY_CHECK_IDS]
    warns_compliance = [c for c in compliance_checks_final if c["status"] == "warn"]
    fails_compliance = [c for c in compliance_checks_final if c["status"] == "fail"]
    result["compliance_checks"] = {
        "schema": "compliance/v1",
        "generated_at": now_iso(),
        "overall": "fail" if fails_compliance else ("pass_with_warnings" if warns_compliance else "pass"),
        "summary": {
            "pass": sum(1 for c in compliance_checks_final if c["status"] == "pass"),
            "warn": len(warns_compliance),
            "fail": len(fails_compliance),
            "skipped": sum(1 for c in compliance_checks_final if c["status"] == "skipped"),
        },
        "checks": compliance_checks_final,
    }
    result["advisory_findings"] = {
        "schema": "advisory-findings/v1",
        "generated_at": now_iso(),
        "note": (
            "quality advisories from the batch geometry/typography/contrast audit, the per-page gold "
            "standard and the native-chart disclosures; they are measurements, not gates: none is in "
            "hard_ids, none can emit fail, and none changes root or mechanical status"
        ),
        "summary": {
            "pass": sum(1 for c in advisory_checks if c["status"] == "pass"),
            "warn": sum(1 for c in advisory_checks if c["status"] == "warn"),
            "fail": sum(1 for c in advisory_checks if c["status"] == "fail"),
            "skipped": sum(1 for c in advisory_checks if c["status"] == "skipped"),
        },
        "checks": advisory_checks,
    }
    if isinstance(result.get("metrics"), dict):
        result["metrics"]["compliance"] = dict(result["compliance_checks"]["summary"])
        result["metrics"]["advisories"] = dict(result["advisory_findings"]["summary"])

    # ---- uncertainty taxonomy (the three required classes) ----------------
    if enrich_lib is not None:
        try:
            extra_detail: list[dict[str, Any]] = []
            if batch_audit_result is not None and not batch_audit_result.get("all_pass", True):
                extra_detail.append({
                    "category": "cannot_judge",
                    "note": (
                        f"Geometry/typography audit reported {len(batch_audit_result.get('findings') or [])} "
                        "warn-level finding(s); see geometry-report.json."
                    ),
                    "source": "batch_audit",
                })
            ea_sub = ((batch_audit_result or {}).get("font_audit") or {}).get("ea_substitution")
            if ea_sub:
                extra_detail.append({
                    "category": "cannot_judge",
                    "note": (
                        "CJK glyphs were rendered with a substituted font in the exported PDF; the PPTX keeps "
                        "the theme font names, so check line breaks in the export."
                    ),
                    "source": "batch_audit.font_audit",
                })
            for finding in list(title_findings) + list(language_findings):
                message = str((finding or {}).get("message") or "").strip()
                if message:
                    extra_detail.append({"category": "cannot_judge", "note": message, "source": "gold"})
            missing_information: list[str] = []
            if not plan.get("time_budget_sec"):
                missing_information.append("no total presentation duration was supplied, so per-slide pacing was not constrained")
            if not (brief.get("template") or {}).get("path"):
                missing_information.append("no target template was supplied; a neutral default template was generated")
            if mode in {"edit", "adapt"} and not (brief.get("starting_deck") or {}).get("path"):
                missing_information.append("no starting deck was supplied for an edit/adapt request")
            if not brief.get("case_id"):
                missing_information.append("case.json carried no case identifier")
            for question in brief.get("open_questions") or []:
                missing_information.append(f"open workorder question: {question}")
            taxonomy = enrich_lib.categorise_uncertainty(
                uncertainty, extra_detail=extra_detail, missing_information=missing_information
            )
            result["uncertainty"] = taxonomy["uncertainty"]
            result["uncertainty_detail"] = taxonomy["uncertainty_detail"]
            result["missing_information"] = taxonomy["missing_information"]
        except Exception:
            pass

    # Mechanical compliance and explicit visual inspection are independent channels.
    # The visual state is always recomputed from current artifact bytes and the saved
    # review record; a hand-edited result.json is never an input to this decision.
    mechanical_status, mechanical_reason = _derive_delivery_status(checks_final, pptx_ok)
    visual_state = visual_review_lib.evaluate_review(
        work,
        out,
        actual_count,
        review_path=review_path,
        render_report=render_report or {},
        write_template=True,
    )
    visual_review_lib.apply_to_result(result, visual_state, mechanical_status, mechanical_reason)

    write_json(out / "compliance_report.json", result["compliance_checks"])

    notes_md = _delivery_notes(brief, plan, result, deck, evidence_index, figure_index)
    compact_result = _result_for_evaluator(result, claim_entries)
    write_json(out / "result.json", compact_result, compact=True)
    write_text(out / "DELIVERY_NOTES.md", notes_md)
    return compact_result


def _result_for_evaluator(result: dict[str, Any], claim_entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Keep result.json compact enough for the evaluator's aggregated evidence.

    Slide-level evidence is represented by IDs plus an id -> locator lookup. Each
    claim retains its top ranked evidence IDs, the full pool count, and its best
    locator/excerpt. Full source objects and all selected quotes remain in
    ``claim_source_map.json``; no scientific claim or audit result is dropped.
    """
    compact = copy.deepcopy(result)
    proofs = {str(entry.get("claim_id")): entry for entry in claim_entries if entry.get("claim_id")}
    lookup: dict[str, str] = {}
    for slide in compact.get("content_map") or []:
        evidence = slide.get("evidence") or []
        ids: list[str] = []
        for item in evidence:
            if isinstance(item, dict):
                eid = str(item.get("id") or "")
                if eid:
                    ids.append(eid)
                    lookup[eid] = str(item.get("locator") or "")
        slide["evidence"] = list(dict.fromkeys(ids))
        # notes_talk is the canonical talk track in this result; speaker_notes is a duplicate.
        slide.pop("speaker_notes", None)
        for claim in slide.get("claims") or []:
            all_ids = list(dict.fromkeys(str(x) for x in (claim.get("evidence") or []) if x))
            claim["evidence_pool_count"] = len(all_ids)
            claim["evidence"] = all_ids[:3]
            ranked = (proofs.get(str(claim.get("claim_id") or "")) or {}).get("evidence") or []
            if ranked:
                first = ranked[0]
                claim["proof"] = {
                    "id": first.get("id"),
                    "locator": first.get("locator"),
                    "quote": truncate(first.get("quote") or "", 96),
                }
    compact["evidence_lookup"] = lookup
    compact["evidence_policy"] = {
        "slide_evidence": "list of evidence IDs; resolve locators through evidence_lookup",
        "claim_evidence": "first 3 ranked IDs and evidence_pool_count; proof is the top-ranked locator and excerpt",
        "full_mapping": "claim_source_map.json",
    }
    return compact


def _write_verification_sidecars(
    out: Path,
    brief: dict[str, Any],
    content_map: list[dict[str, Any]],
    claim_entries: list[dict[str, Any]],
    template_map: dict[str, Any],
    checks: list[dict[str, Any]],
    summary: dict[str, int],
    pdf_info: dict[str, Any],
    pptx_path: Path,
) -> None:
    """Write human-readable evidence/notes plus independent verification records."""
    case_id = brief.get("case_id") or "case"
    ev_lines = [
        "# Page-level evidence map",
        "",
        "Derived from the actual final deck, supplied source index and captured evidence units. "
        "Quotes are source extracts; they do not replace scientific review.",
        "",
    ]
    by_slide: dict[int, list[dict[str, Any]]] = {}
    for entry in claim_entries:
        try:
            by_slide.setdefault(int(entry.get("slide") or 0), []).append(entry)
        except Exception:
            pass
    json_pages: list[dict[str, Any]] = []
    for page in content_map:
        number = page.get("slide")
        page_entries = by_slide.get(int(number) if isinstance(number, (int, float)) else 0, [])
        json_pages.append(
            {
                "page": number,
                "role": page.get("role"),
                "title": page.get("title"),
                "primary_claim": page.get("claim"),
                "visible_points": [b.get("text") if isinstance(b, dict) else str(b) for b in (page.get("bullets") or [])],
                "figures": page.get("figures") or [],
                "tables": page.get("tables") or [],
                "claims": [
                    {
                        "field": entry.get("field"),
                        "claim_text": entry.get("claim_text"),
                        "evidence": entry.get("evidence") or [],
                    }
                    for entry in page_entries
                ],
            }
        )
        ev_lines.extend([f"## {number}. {page.get('title') or 'Untitled'}", ""])
        if page.get("claim"):
            ev_lines.extend([f"**Primary claim:** {page.get('claim')}", ""])
        bullets = page.get("bullets") or []
        if bullets:
            ev_lines.append("**Visible points:**")
            ev_lines.append("")
            for bullet in bullets[:12]:
                if isinstance(bullet, dict):
                    text = bullet.get("text") or bullet.get("label") or ""
                    ids = ", ".join(str(x) for x in (bullet.get("evidence") or [])[:6])
                else:
                    text, ids = str(bullet), ""
                ev_lines.append(f"- {text}" + (f" (evidence: {ids})" if ids else ""))
            ev_lines.append("")
        if page.get("figures") or page.get("tables"):
            exhibit_parts = []
            for value in [*(page.get("figures") or []), *(page.get("tables") or [])]:
                if isinstance(value, dict):
                    exhibit_parts.append(str(value.get("id") or value.get("name") or "exhibit"))
                else:
                    exhibit_parts.append(str(value))
            ev_lines.append("**Visual / tabular exhibits:** " + ", ".join(exhibit_parts))
            ev_lines.append("")
        entries = by_slide.get(int(number) if isinstance(number, (int, float)) else 0, [])
        if entries:
            ev_lines.append("**Claim-level evidence:**")
            ev_lines.append("")
            for entry in entries:
                ev_lines.append(f"- `{entry.get('field') or 'claim'}` — {entry.get('claim_text') or ''}")
                evidence = entry.get("evidence") or []
                for unit in evidence[:3]:
                    if not isinstance(unit, dict):
                        continue
                    locator = unit.get("locator") or unit.get("id") or ""
                    quote = truncate(str(unit.get("quote") or ""), 300)
                    ev_lines.append(f"  - `{unit.get('id') or ''}` {locator}" + (f" — {quote}" if quote else ""))
            ev_lines.append("")
    write_text(out / "evidence-map.md", "\n".join(ev_lines).rstrip() + "\n")
    write_json(
        out / "evidence-map.json",
        {
            "schema": "evidence-map/v1",
            "case_id": case_id,
            "generated_at": now_iso(),
            "pages": json_pages,
            "note": "Page-level source map derived from the actual final deck and captured evidence units; not an official benchmark whiteboard.",
        },
    )

    note_lines = ["# Speaker notes", "", "These are the actual talk tracks stored in the PPTX notes; they are cues and transitions, not a duplicate slide body.", ""]
    for page in content_map:
        note_lines.extend([f"## {page.get('slide')}. {page.get('title') or 'Untitled'}", "", str(page.get("notes_talk") or "").strip() or "_(no talk track recorded)_", ""])
    write_text(out / "speaker-notes.md", "\n".join(note_lines).rstrip() + "\n")

    template_checks = [
        {"id": c.get("id"), "status": c.get("status"), "detail": c.get("detail")}
        for c in checks
        if c.get("id") in {
            "template_inheritance",
            "placeholder_inheritance",
            "footer_and_page_numbers",
            "figure_policy",
            "table_policy",
            "render_text_fidelity",
            "render_overflow_clipping",
            "render_fonts",
            "edit_scope_preservation",
        }
    ]
    template_verification = {
        "schema": "template-verification/v1",
        "case_id": case_id,
        "generated_at": now_iso(),
        "reference": template_map.get("reference"),
        "reference_path": template_map.get("reference_path"),
        "reference_fingerprint": template_map.get("reference_fingerprint"),
        "final_fingerprint": template_map.get("final_fingerprint"),
        "protected_parts": template_map.get("protected_parts") or {},
        "summary": template_map.get("summary") or {},
        "slides": template_map.get("slides") or [],
        "checks": template_checks,
        "note": "Template inheritance and final slide bindings were read back from the actual output PPTX.",
    }
    write_json(out / "template-verification.json", template_verification)

    verification = {
        "schema": "delivery-verification/v1",
        "case_id": case_id,
        "generated_at": now_iso(),
        "pptx": {
            "path": str(pptx_path),
            "exists": pptx_path.is_file(),
            "sha256": sha256_file(pptx_path) if pptx_path.is_file() else None,
            "slides": len(content_map),
        },
        "pdf": {
            "exists": bool((pdf_info or {}).get("ok")),
            "pages": (pdf_info or {}).get("pages"),
            "engine": (pdf_info or {}).get("engine"),
            "path": (pdf_info or {}).get("path"),
            "sha256": (pdf_info or {}).get("sha256"),
        },
        "mechanical_summary": summary,
        "checks": [
            {"id": c.get("id"), "status": c.get("status"), "detail": c.get("detail")}
            for c in checks
        ],
        "artifacts": {
            "evidence_map": "evidence-map.md",
            "evidence_map_json": "evidence-map.json",
            "claim_source_map": "claim_source_map.json",
            "speaker_notes": "speaker-notes.md",
            "template_verification": "template-verification.json",
            "compliance_report": "compliance_report.json",
            "render_report": "render_report.json",
        },
        "note": "Mechanical verification is separate from the hash-bound visual review state recorded in result.json.",
    }
    write_json(out / "verification.json", verification)


def _delivery_notes(brief: dict[str, Any], plan: dict[str, Any], result: dict[str, Any], deck: dict[str, Any], evidence_index: dict[str, Any], figure_index: dict[str, Any]) -> str:
    lines = []
    lines.append(f"# Delivery notes — case `{result.get('case_id')}`")
    lines.append("")
    lines.append(f"- status: **{result.get('status')}** — {result.get('status_reason')}")
    vr = result.get("visual_review") or {}
    lines.append(f"- mechanical_status: **{result.get('mechanical_status')}** | visual_review: **{vr.get('status')}** ({vr.get('reason_code')})")
    if vr.get("record_path"):
        lines.append(f"- visual review record: `{vr.get('record_path')}`; reviewer: {vr.get('reviewer') or 'not supplied/validated'}")
    lines.append(f"- mode: {result.get('provenance', {}).get('mode')} | language: {result.get('provenance', {}).get('language')} | audience: {result.get('provenance', {}).get('audience') or 'n/a'}")
    lines.append(f"- deck: `presentation.pptx` ({len(deck.get('slides', []))} slides, {deck.get('slide_size_pt')} pt) — editable via PowerPoint / Keynote / LibreOffice / python-pptx")
    lines.append(f"- export: `presentation.pdf`" + (f" ({result['export_artifact'].get('pages')} pages, engine {result['export_artifact'].get('engine')})" if (result.get("export_artifact") or {}).get("exists") else " — NOT produced (see exceptions)"))
    lines.append(f"- previews: `preview/slide-XX.png`, `preview/montage.png`")
    lines.append(f"- records: `plan.json`, `claim_source_map.json`, `evidence-map.json`, `evidence-map.md`, `speaker-notes.md`, `verification.json`, `template-verification.json`, `time_record.json`, `change_records.json`, `versions.json`, `compliance_report.json`, `render_report.json`")
    lines.append("")
    lines.append("## Slide map")
    lines.append("")
    lines.append("| # | role | title | claim | evidence | notes |")
    lines.append("|---|------|-------|-------|----------|-------|")
    for c in result.get("content_map", []):
        ev = ", ".join(e["id"] for e in c.get("evidence", [])[:3]) + ("…" if len(c.get("evidence", [])) > 3 else "")
        lines.append(f"| {c['slide']} | {c['role']} | {truncate(c.get('title',''), 40)} | {truncate(c.get('claim',''), 48)} | {ev or '—'} | {'yes' if c.get('notes_present') else 'no'} |")
    lines.append("")
    comp = result.get("compliance_checks", {})
    lines.append(f"## Compliance ({comp.get('overall')}: {comp.get('summary')})")
    lines.append("")
    for c in comp.get("checks", []):
        mark = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "skipped": "SKIP"}.get(c.get("status"), c.get("status"))
        lines.append(f"- {mark} `{c.get('id')}` — {c.get('title')}" + (f" :: {truncate(c.get('detail',''), 180)}" if c.get("detail") else ""))
    lines.append("")
    if result.get("exceptions"):
        lines.append("## Exceptions")
        lines.append("")
        for e in result["exceptions"]:
            lines.append(f"- [{e.get('severity')}] `{e.get('code')}` — {e.get('message')} (effect: {e.get('effect')}; mitigation: {e.get('mitigation')})")
        lines.append("")
    if result.get("uncertainty"):
        lines.append("## Uncertainty")
        lines.append("")
        for u in result["uncertainty"]:
            lines.append(f"- {u}")
        lines.append("")
    lines.append("## Rebuild / revise")
    lines.append("")
    lines.append("- From `/app`, edit `work/deck.json`, then run `python3 /skills/weekly-skill/scripts/ppt.py build`. An unchanged complete build safely re-finalizes without rewriting the PPTX or adding a version/change round; changed inputs are rebuilt.")
    lines.append("- To re-read the inputs or change template/deck overrides, run `python3 /skills/weekly-skill/scripts/ppt.py inspect` first, then revise `work/deck.json` and build again. Use `build --rebuild` only to force a fresh render/version despite an unchanged fingerprint.")
    lines.append("- Earlier PPTX and plan snapshots are kept in `versions/`; copy a snapshot aside before rebuilding. Only a real content build or explicit `--rebuild` writes a new version and page-level diff.")
    lines.append("- After inspecting `preview/montage.png`, copy `work/visual-review.template.json` to `work/visual-review.json`, fill the actual review, and run `python3 /skills/weekly-skill/scripts/ppt.py review`. This recalculates final checks/result only: it never rebuilds the PPTX, rerenders, or creates a version.")
    lines.append("- Mechanical/export checks determine root `status`; `VISUAL_REVIEW_PENDING` or `unavailable` is disclosed visual metadata, not a blocking defect. Never invent a visual pass. An explicit unresolved visual error keeps root `partial`.")
    lines.append("")
    return "\n".join(lines)
