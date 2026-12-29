"""Per-page gold standard (金标准) block and ghost deck.

`build_page_gold` emits one entry per delivered slide that a judge can read from
`result.json` without opening the PPTX: what the page must carry, where its
evidence lives, and — for every subjective/numeric judgement — the 参考答案
(threshold), 来源定位 (locator), 可接受范围 (acceptable range), measured value
and 不确定性 (what the check cannot prove).

`write_page_gold` stores that block as `page-gold.json`; `write_ghost_deck`
stores `ghost_deck.md`, the narrative main line read from titles alone.

The module is warn-only: it never emits a `fail` status and never changes
delivery status.  It is stdlib-only, free of import-time side effects, and
tolerant of `None`/partial inputs (public functions return instead of raising).
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = "page-gold/v1"

DEFAULT_POLICY: dict[str, Any] = {
    "title_max_lines": 2,
    "hard_min_body_pt": 14,
    "hard_min_caption_pt": 10,
    "hard_min_title_pt": 20,
    "contrast_min_ratio": 4.5,
    "figure_min_short_side_pt": 144,
    "aspect_tolerance": 0.03,
    "notes_min_chars": 10,
    "notes_duplicate_ratio": 0.8,
}

ADMIN_ROLES = {"cover", "agenda", "section", "closing", "references"}

NARRATIVE_ROLES = {
    "cover": "opens the talk and states the paper", "agenda": "maps the talk structure",
    "section": "opens a new section", "background": "sets the context",
    "gap": "states what is still missing", "question": "states the research question",
    "objective": "states what the work aims to do", "method": "explains the mechanism",
    "result": "presents the primary evidence", "figure": "shows the primary exhibit",
    "table": "presents structured evidence", "comparison": "compares against a baseline",
    "discussion": "interprets the evidence", "limitation": "states the evidence boundary",
    "conclusion": "answers the opening question", "closing": "closes the talk",
    "references": "lists the sources",
}

BARE_TOPIC_LABELS = {
    "结果", "结果与分析", "方法", "背景", "结论", "讨论", "实验", "相关工作", "引言",
    "results", "method", "methods", "background", "conclusion", "discussion",
    "experiments", "introduction", "related work",
}

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9._%-]+|[\u4e00-\u9fff]|\d+(?:\.\d+)?%?")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]")
_FULLWIDTH_RE = re.compile(r"[\u3000-\u303f\uff00-\uffef]")
_NOTES_MARKERS = ("—— 证据与定位 ——", "-- 证据与定位 --")
_COMPARISON_MARKERS = (
    "vs", "vs.", "versus", "compared", "than", "对比", "相比", "相较", "相对", "高于", "低于", "优于", "差于", "超过", "不如",
)
_VERB_MARKERS = (
    "is", "are", "was", "were", "has", "have", "can", "may", "shows", "showed", "improves", "improved",
    "reduces", "reduced", "increases", "increased", "outperforms", "achieves", "achieved", "enables",
    "requires", "remains", "提升", "提高", "降低", "减少", "增加", "表明", "显示", "说明", "提出", "构建",
    "实现", "达到", "保持", "避免", "支持", "验证", "替代", "依赖", "使用",
)
_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "has", "have", "not", "but",
    "its", "our", "their", "than", "into", "also", "can", "may", "which", "these", "those", "been", "being",
    "more", "most", "such", "using", "used", "based", "study", "paper", "we", "by", "on", "of", "in", "to",
    "as", "at", "an", "is", "it", "or", "be", "a", "only", "when", "where", "while", "over", "under", "about",
}

# rule, batch_audit keys, policy key, direction, measured subject, unit, locator suffix, uncertainty
_SIMPLE_RULES = (
    ("title_lines", ("title_lines", "title_line_count"), "title_max_lines", "max", "title occupies", " line(s)", "title placeholder",
     "line count comes from the geometry report; it does not prove the title states a takeaway"),
    ("body_min_pt", ("body_pt", "min_body_pt", "body_min_pt", "body_font_pt"), "hard_min_body_pt", "min", "body text", " pt", "body placeholders",
     "font size is read from the rendered run properties; it does not prove readability at projection distance"),
    ("caption_min_pt", ("caption_pt", "min_caption_pt", "caption_min_pt", "caption_font_pt"), "hard_min_caption_pt", "min", "caption text", " pt", "CAPTION_* shapes",
     "caption size is measured on the caption shape only; it does not prove the caption names the source"),
    ("title_min_pt", ("title_pt", "min_title_pt", "title_min_pt", "title_font_pt"), "hard_min_title_pt", "min", "title text", " pt", "title placeholder",
     "title size is measured on the title placeholder only; it does not prove visual hierarchy"),
)


# ---------------------------------------------------------------------------
# Tolerant helpers
# ---------------------------------------------------------------------------

def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", _text(value).replace("\u00a0", " ")).strip()


def _compact(value: Any) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", _text(value))).lower()


def _cjk_ratio(text: Any) -> float:
    chars = [c for c in _text(text) if not c.isspace()]
    if not chars:
        return 0.0
    return sum(1 for c in chars if _CJK_RE.match(c) or _FULLWIDTH_RE.match(c)) / len(chars)


def _content_tokens(text: Any) -> set[str]:
    out: set[str] = set()
    for token in _TOKEN_RE.findall(_text(text)):
        low = token.lower()
        if ("\u4e00" <= low <= "\u9fff" or len(low) > 1) and low not in _STOPWORDS:
            out.add(low)
    return out


def _dict_items(value: Any) -> list[dict[str, Any]]:
    return [v for v in (value or []) if isinstance(v, dict)]


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    number = _num(value)
    return int(number) if number is not None else None


def _first_int(*values: Any) -> int | None:
    for value in values:
        number = _int(value)
        if number is not None:
            return number
    return None


def _pick(item: Any, *keys: str) -> Any:
    if isinstance(item, dict):
        for key in keys:
            if item.get(key) is not None:
                return item[key]
    return None


def _talk(notes: Any) -> str:
    """Talk track of speaker notes (mirrors plan.notes_talk without importing it)."""
    if isinstance(notes, dict):
        text = " ".join(
            str(notes.get(key)).strip() for key in ("transition", "emphasis", "backup", "limits", "note", "text")
            if notes.get(key) is not None and str(notes.get(key)).strip()
        )
    else:
        text = _norm(notes)
    for marker in _NOTES_MARKERS:
        if marker in text:
            text = text.split(marker)[0]
    return text.strip()


def _visible_strings(*sources: Any) -> list[str]:
    """Visible (non-notes) text of a slide, from content_map / result / plan shapes."""
    out: list[str] = []
    for src in sources:
        if not isinstance(src, dict):
            continue
        out.extend(_norm(src.get(key)) for key in ("title", "subtitle", "claim"))
        bullets = src.get("bullets") or []
        out.extend(_norm(b.get("label") if isinstance(b, dict) else b) for b in bullets)
        out.extend(_norm(b.get("text")) for b in bullets if isinstance(b, dict))
        out.append(_norm(_pick(src.get("callout"), "text")))
        out.extend(_norm(_pick(item, "caption")) for item in [src.get("figure"), src.get("table")] + list(src.get("extra_figures") or []))
    return [value for value in out if value]


def _evidence_ids(*sources: Any) -> list[str]:
    ids: list[str] = []
    for src in sources:
        if not isinstance(src, dict):
            continue
        holders = [src, src.get("callout"), src.get("figure"), src.get("table")] + list(src.get("extra_figures") or [])
        holders += [b for b in src.get("bullets") or [] if isinstance(b, dict)]
        for holder in holders:
            if not isinstance(holder, dict):
                continue
            for value in list(holder.get("evidence") or []) + list(holder.get("claim_evidence") or []):
                text = _text(value.get("id") if isinstance(value, dict) else value).strip()
                if text and text not in ids:
                    ids.append(text)
    return ids


def _locator(lookup: Any, evidence_id: str) -> str:
    try:
        if callable(lookup):
            return _norm(lookup(evidence_id))
        if isinstance(lookup, dict):
            value = lookup.get(evidence_id)
            return _norm(value.get("locator") or value.get("page")) if isinstance(value, dict) else _norm(value)
        for item in lookup or []:
            if isinstance(item, dict) and _text(item.get("id")) == evidence_id:
                return _norm(item.get("locator"))
    except Exception:
        return ""
    return ""


def _report_slide(report: dict[str, Any], number: int) -> dict[str, Any]:
    """Normalise a `geometry-report.json` (batch-audit/v1) payload into per-slide measurements.

    Worst case wins: the smallest font size per role, the smallest placed figure,
    the largest aspect deviation and the contrast pair furthest below its own
    WCAG threshold.  Anything the report does not carry for this slide is left out,
    so the corresponding check degrades to `not_executed`.
    """
    metrics = report.get("metrics") if isinstance(report.get("metrics"), dict) else {}
    out: dict[str, Any] = {}
    for estimate in metrics.get("title_line_estimates") or []:
        if isinstance(estimate, dict) and _int(estimate.get("slide")) == number:
            out["title_lines"] = estimate.get("lines")
            out.setdefault("title_pt", estimate.get("size_pt"))
    by_slide = metrics.get("font_size_by_slide")
    roles = by_slide.get(number) or by_slide.get(str(number)) if isinstance(by_slide, dict) else None
    if isinstance(roles, dict):
        for role, key in (("title", "title_pt"), ("body", "body_pt"), ("caption", "caption_pt")):
            sizes = [s for s in (_num(v) for v in roles.get(role) or []) if s is not None]
            if sizes:
                out[key] = min(sizes)
    pictures = [p for p in list(metrics.get("pictures") or []) + list(metrics.get("image_aspect_worst") or [])
                if isinstance(p, dict) and _int(p.get("slide")) == number]
    if pictures:
        sides = [s for s in (_num(p.get("short_side_pt")) for p in pictures) if s is not None]
        if sides:
            out["figure_short_side_pt"] = min(sides)
        worst = max(pictures, key=lambda p: _num(p.get("deviation")) or 0.0)
        out["aspect"] = {"actual": worst.get("placed_ratio"), "expected": worst.get("source_ratio"),
                         "delta": worst.get("deviation")}
    contrast = report.get("contrast") if isinstance(report.get("contrast"), dict) else {}
    pairs = [p for p in contrast.get("pairs") or [] if isinstance(p, dict) and _int(p.get("slide")) == number]
    if pairs:
        floor = _num(contrast.get("threshold_body")) or 0.0
        out["contrast"] = min(pairs, key=lambda p: (_num(p.get("ratio")) or 0.0) - (_num(p.get("threshold")) or floor))
    return out


def _batch_slide(batch_audit: Any, number: int) -> dict[str, Any]:
    """Per-slide measurements from a per-slide mapping/list or a geometry report."""
    try:
        if isinstance(batch_audit, dict) and any(key in batch_audit for key in ("metrics", "contrast", "findings")):
            return _report_slide(batch_audit, number)
        items = batch_audit.get("slides", batch_audit) if isinstance(batch_audit, dict) else batch_audit
        if isinstance(items, list):
            return next((i for i in items if isinstance(i, dict) and _int(i.get("slide")) == number), {})
        found = _pick(items, number, str(number)) if isinstance(items, dict) else None
        return found if isinstance(found, dict) else {}
    except Exception:
        return {}


def _plan_slide_for(entry: dict[str, Any], plan_slides: list[dict[str, Any]], number: int) -> dict[str, Any]:
    ref = entry.get("plan_ref")
    if isinstance(ref, str) and "/slides/" in ref:
        try:
            idx = int(ref.rsplit("/slides/", 1)[1])
            if 0 <= idx < len(plan_slides):
                return plan_slides[idx]
        except (TypeError, ValueError):
            pass
    for slide in plan_slides:
        if _first_int(slide.get("_deck_index"), slide.get("index")) == number:
            return slide
    return plan_slides[number - 1] if 0 <= number - 1 < len(plan_slides) else {}


def _short_side(value: Any) -> float | None:
    number = _num(value)
    if number is not None:
        return number
    if isinstance(value, (list, tuple)) and len(value) == 2:
        sides = [_num(v) for v in value]
    elif isinstance(value, dict):
        number = _num(_pick(value, "short_side_pt", "min_side_pt"))
        if number is not None:
            return number
        sides = [_num(_pick(value, "width_pt", "w")), _num(_pick(value, "height_pt", "h"))]
    else:
        return None
    known = [s for s in sides if s is not None]
    return min(known) if known else None


def _numeric_audit(*sources: Any) -> dict[str, Any] | None:
    for src in sources:
        for key in ("numeric_audit", "numeric", "audit"):
            if isinstance(src, dict) and isinstance(src.get(key), dict):
                return src[key]
    return None


def _duplicate_ratio(notes: str, visible: str) -> float:
    notes_key, visible_key = _compact(notes), _compact(visible)
    if not notes_key or not visible_key:
        return 0.0
    if notes_key in visible_key:
        return 1.0
    tokens = _content_tokens(notes)
    return round(len(tokens & _content_tokens(visible)) / len(tokens), 3) if tokens else 0.0


# ---------------------------------------------------------------------------
# Check construction (warn-only: "fail" is never emitted)
# ---------------------------------------------------------------------------

def _check(rule: str, threshold: str, locator: str, acceptable_range: str, actual: Any, status: str, uncertainty: str | None) -> dict[str, Any]:
    return {
        "rule": rule,
        "threshold": threshold,
        "locator": locator,
        "acceptable_range": acceptable_range,
        "actual": actual,
        "status": "warn" if status == "fail" else status,
        "uncertainty": uncertainty,
    }


def _state_check(rule, threshold, locator, acceptable_range, executed, ok, actual, uncertainty) -> dict[str, Any]:
    status = "not_executed" if not executed else ("pass" if ok else "warn")
    return _check(rule, threshold, locator, acceptable_range, actual, status, uncertainty)


def _must_have(role: str, claim: str, has_evidence: bool, has_figure: bool, has_table: bool) -> list[str]:
    items = ["title"]
    if role not in ADMIN_ROLES or claim:
        items.append("claim")
    if has_evidence:
        items.append("evidence locator")
    items.append("speaker notes")
    return items + (["figure"] if has_figure else []) + (["table"] if has_table else [])


def _slide_checks(number: int, *, pol: dict[str, Any], batch: dict[str, Any], notes: str, visible: str,
                  has_figure: bool, numeric: dict[str, Any] | None,
                  table_summaries: list[dict[str, Any]], cited_state: tuple[str, Any]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for rule, keys, policy_key, direction, subject, unit, shape, uncertainty in _SIMPLE_RULES:
        limit = _num(pol.get(policy_key)) or 0
        value = _num(_pick(batch, *keys))
        bound, sign = ("at most", "<=") if direction == "max" else ("at least", ">=")
        ok = value is not None and (value <= limit if direction == "max" else value >= limit)
        checks.append(_state_check(
            rule, f"{subject} {bound} {limit:g}{unit}", f"presentation.pptx slide {number} {shape}",
            f"{sign} {limit:g}{unit}", value is not None, ok,
            f"{value:g}{unit}" if value is not None else "not measured in this run", uncertainty,
        ))

    contrast = _pick(batch, "contrast", "contrast_ratio", "contrast_pair")
    ratio = _num(_pick(contrast, "ratio", "value", "measured", "min_ratio")) if isinstance(contrast, dict) else _num(contrast)
    min_ratio = _num(pol.get("contrast_min_ratio")) or 4.5
    # A measured pair may carry its own WCAG threshold (large text is 3:1, body text 4.5:1).
    applicable = (_num(_pick(contrast, "threshold")) if isinstance(contrast, dict) else None) or min_ratio
    pair = ""
    if isinstance(contrast, dict):
        pair = f" (fg {_text(_pick(contrast, 'fg', 'foreground') or '?')} on bg {_text(_pick(contrast, 'bg', 'background') or '?')})"
    checks.append(_state_check(
        "contrast_min_ratio", f"text/background contrast at least {applicable:g}:1",
        f"geometry-report.json contrast[slide={number}]", f">= {applicable:g}:1",
        ratio is not None, ratio is not None and ratio >= applicable,
        f"{ratio:g}:1{pair}" if ratio is not None else "no measured contrast pair for this slide",
        "measured on the sampled foreground/background pair only; other shapes on the slide are not covered",
    ))

    figure_size = _pick(batch, "figure_short_side_pt", "figure_size_pt", "figure")
    if figure_size is None and isinstance(batch.get("figures"), list):
        sides = [s for s in (_short_side(item) for item in batch["figures"]) if s is not None]
        figure_size = min(sides) if sides else None
    side = _short_side(figure_size) if has_figure else None
    min_side = _num(pol.get("figure_min_short_side_pt")) or 144
    checks.append(_state_check(
        "figure_min_short_side_pt", f"placed figure short side at least {min_side:g} pt",
        f"geometry-report.json figure[slide={number}]", f">= {min_side:g} pt",
        side is not None, side is not None and side >= min_side,
        f"{side:g} pt" if side is not None else "no figure size available for this slide",
        "placed size does not prove the figure is legible; inspect the preview PNG",
    ))

    aspect = _pick(batch, "aspect", "image_aspect", "aspect_ratio")
    tolerance = _num(pol.get("aspect_tolerance")) or 0.03
    actual_aspect = _num(_pick(aspect, "actual", "measured", "rendered")) if isinstance(aspect, dict) else _num(aspect)
    source_aspect = _num(_pick(aspect, "expected", "source", "target")) if isinstance(aspect, dict) else None
    delta = _num(_pick(aspect, "delta", "deviation")) if isinstance(aspect, dict) else None
    if delta is None and actual_aspect is not None and source_aspect:
        delta = abs(actual_aspect - source_aspect) / source_aspect  # relative, as batch_audit measures it
    if delta is None:
        aspect_actual = "no measured aspect pair for this slide"
    elif actual_aspect is not None and source_aspect is not None:
        aspect_actual = f"placed {actual_aspect:g} vs source {source_aspect:g} (deviation {delta:g})"
    else:
        aspect_actual = f"relative deviation {delta:g}"
    checks.append(_state_check(
        "image_aspect", f"placed/source aspect relative deviation at most {tolerance:g}",
        f"geometry-report.json aspect[slide={number}]", f"<= {tolerance:g} relative deviation",
        delta is not None, delta is not None and delta <= tolerance, aspect_actual,
        "aspect equality does not prove the figure was not cropped inside its frame",
    ))

    claim_locator = f"claim_source_map.json S{number:02d}-C*"
    numeric_note = "numeric audit proves the token appears in cited evidence, not that the interpretation is scientifically correct"
    if numeric is None:
        checks.append(_state_check(
            "numeric_tokens_verbatim", "every audited numeric token appears verbatim in the cited evidence",
            claim_locator, "0 unmatched tokens", False, False, "no per-slide numeric audit supplied", numeric_note))
    else:
        unmatched = numeric.get("unmatched")
        bad = len(unmatched) if isinstance(unmatched, list) else (_int(unmatched) or 0)
        checked, matched = _int(numeric.get("checked")) or 0, _int(numeric.get("matched")) or 0
        audited = bool(checked or matched or bad)
        checks.append(_state_check(
            "numeric_tokens_verbatim", "every audited numeric token appears verbatim in the cited evidence",
            claim_locator, "0 unmatched tokens", audited, bad == 0,
            f"checked={checked} matched={matched} unmatched={bad}" if audited else "no numeric token was audited on this page",
            numeric_note))

    verified = [t.get("verified") for t in table_summaries if t.get("verified") is not None]
    good = sum(1 for value in verified if value is True)
    checks.append(_state_check(
        "table_cells_verbatim", "every planned native table cell and caption matches the final PPTX verbatim",
        f"result.json content_map[slide={number}].tables", "all planned tables verified",
        bool(verified), good == len(verified),
        f"{good}/{len(verified)} table(s) verified" if verified else "no table verification data for this slide",
        "cell equality does not prove the table was transcribed from the right source region",
    ))

    min_notes = _int(pol.get("notes_min_chars")) or 10
    notes_locator = f"result.json content_map[slide={number}].notes_talk"
    checks.append(_state_check(
        "notes_present", f"non-empty talk track of at least {min_notes} characters", notes_locator,
        f">= {min_notes} characters", True, len(notes) >= min_notes, f"{len(notes)} characters",
        "a non-empty talk track does not prove the notes add value beyond the slide text",
    ))

    dup_limit = _num(pol.get("notes_duplicate_ratio")) or 0.8
    overlap = _duplicate_ratio(notes, visible)
    checks.append(_state_check(
        "notes_duplication", f"notes share less than {dup_limit:.0%} of their content with the visible slide text",
        f"result.json content_map[slide={number}] visible text vs notes_talk", f"< {dup_limit:.0%} overlap",
        bool(notes and visible), overlap < dup_limit,
        f"overlap {overlap:.3f}" if notes and visible else "notes or visible text missing",
        "token overlap is a lexical proxy; it does not judge whether the notes add spoken value",
    ))

    state, cited_actual = cited_state
    checks.append(_check(
        "evidence_cited", "at least one cited evidence id with a resolvable locator on this slide",
        claim_locator, ">= 1 cited field", cited_actual, state,
        "cited means an evidence id and locator are attached, not semantic entailment",
    ))
    return checks


# ---------------------------------------------------------------------------
# build_page_gold
# ---------------------------------------------------------------------------

def _slide_entry(number: int, item: dict[str, Any], plan_slides: list[dict[str, Any]], results: list[dict[str, Any]],
                 pol: dict[str, Any], evidence_lookup: Any, batch_audit: Any,
                 slide_claims: list[dict[str, Any]], delivered: bool) -> dict[str, Any]:
    plan_slide = _plan_slide_for(item, plan_slides, number) if delivered else item
    result_slide = next((s for s in results if _first_int(s.get("slide")) == number), {})
    role = _norm(item.get("role") or plan_slide.get("role")).lower() or "content"
    title = _norm(item.get("title") or plan_slide.get("title") or result_slide.get("title"))
    claim = _norm(item.get("claim") or plan_slide.get("claim") or result_slide.get("claim"))

    notes = _talk(item.get("notes_talk") or item.get("speaker_notes") or result_slide.get("notes_talk") or plan_slide.get("speaker_notes"))
    notes_present = item.get("notes_present") if isinstance(item.get("notes_present"), bool) else bool(notes)

    # Visible text comes from the delivered artifacts when they exist; the plan is only a fallback.
    visible = " ".join(_visible_strings(item, result_slide) if delivered else _visible_strings(item, plan_slide))
    ids = _evidence_ids(item, plan_slide)
    anchors: list[str] = []
    for evidence_id in ids:
        locator = _locator(evidence_lookup, evidence_id)
        if locator and locator not in anchors:
            anchors.append(locator)
    anchor = _norm(item.get("source_anchor") or plan_slide.get("source_anchor"))
    if anchor and anchor not in anchors:
        anchors.append(anchor)

    has_figure = bool(_dict_items(item.get("figures")) or item.get("figure") or plan_slide.get("figure")
                      or plan_slide.get("extra_figures") or result_slide.get("figures"))
    table_summaries = _dict_items(item.get("tables")) or _dict_items(result_slide.get("table_summaries"))
    has_table = bool(table_summaries or plan_slide.get("table") or result_slide.get("tables"))

    cited_flags = [c.get("cited") for c in _dict_items(item.get("claims")) + slide_claims if isinstance(c.get("cited"), bool)]
    if cited_flags:
        cited = any(cited_flags)
        cited_state = ("pass" if cited else "warn", f"{sum(1 for c in cited_flags if c)}/{len(cited_flags)} field(s) cited")
    elif _norm(item.get("evidence_status")) == "untouched_base_slide":
        cited = bool(ids)
        cited_state = ("not_executed", "untouched starting slide; citation not re-verified")
    else:
        cited = bool(ids)
        cited_state = ("pass" if cited else "warn", f"{len(ids)} evidence id(s) on this slide")

    checks = _slide_checks(
        number, pol=pol, batch=_batch_slide(batch_audit, number), notes=notes, visible=visible,
        has_figure=has_figure, numeric=_numeric_audit(item, plan_slide, *slide_claims),
        table_summaries=table_summaries, cited_state=cited_state,
    )
    return {
        "slide": number,
        "role": role,
        "narrative_role": NARRATIVE_ROLES.get(role, "carries supporting content"),
        "title": title,
        "must_have": _must_have(role, claim, bool(anchors or ids), has_figure, has_table),
        "source_anchors": anchors,
        "checks": checks,
        "notes_present": bool(notes_present),
        "evidence_cited": bool(cited),
    }


def build_page_gold(*, plan=None, content_map=None, result_slides=None, policy=None,
                    evidence_lookup=None, batch_audit=None, claim_entries=None) -> list[dict[str, Any]]:
    """One gold-standard entry per delivered slide, in slide order."""
    entries: list[dict[str, Any]] = []
    try:
        pol = dict(DEFAULT_POLICY)
        if isinstance(policy, dict):
            pol.update({k: v for k, v in policy.items() if v is not None})
        plan = plan if isinstance(plan, dict) else {}
        plan_slides = _dict_items(plan.get("slides"))
        cmap, results = _dict_items(content_map), _dict_items(result_slides)
        claims_by_slide: dict[int, list[dict[str, Any]]] = {}
        for item in _dict_items(claim_entries):
            number = _int(item.get("slide"))
            if number is not None:
                claims_by_slide.setdefault(number, []).append(item)
        delivered = bool(cmap or results)
        for position, item in enumerate(cmap or results or plan_slides, start=1):
            number = _first_int(item.get("slide"), item.get("index")) or position
            try:
                entries.append(_slide_entry(
                    number, item, plan_slides, results, pol, evidence_lookup, batch_audit,
                    claims_by_slide.get(number, []), delivered,
                ))
            except Exception:
                role = _norm(item.get("role")).lower() or "content"
                entries.append({
                    "slide": number, "role": role,
                    "narrative_role": NARRATIVE_ROLES.get(role, "carries supporting content"),
                    "title": _norm(item.get("title")), "must_have": ["title", "speaker notes"],
                    "source_anchors": [], "checks": [], "notes_present": False, "evidence_cited": False,
                })
    except Exception:
        return entries
    return entries


# ---------------------------------------------------------------------------
# Writers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def write_page_gold(out_dir, entries) -> str:
    """Write `out_dir/page-gold.json` and return its path."""
    path = Path(_text(out_dir) or ".") / "page-gold.json"
    try:
        slides = [e for e in entries if isinstance(e, dict)] if isinstance(entries, (list, tuple)) else []
        counts = {"pass": 0, "warn": 0, "not_executed": 0}
        for entry in slides:
            for check in entry.get("checks") or []:
                if isinstance(check, dict) and check.get("status") in counts:
                    counts[check["status"]] += 1
        payload = {
            "schema": SCHEMA,
            "generated_at": _now_iso(),
            "slides": slides,
            "summary": {"slides": len(slides), **counts},
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    except Exception:
        pass
    return str(path)


def write_ghost_deck(out_dir, plan, content_map) -> str:
    """Write `out_dir/ghost_deck.md` (narrative main line from titles alone)."""
    path = Path(_text(out_dir) or ".") / "ghost_deck.md"
    try:
        plan = plan if isinstance(plan, dict) else {}
        plan_slides = _dict_items(plan.get("slides"))
        cmap = _dict_items(content_map)
        slides = cmap or plan_slides
        title = _norm(plan.get("title")) or (_norm(slides[0].get("title")) if slides else "") or "Ghost deck"
        lines = [f"# {title}", "", "Narrative main line read from the delivered titles and claims.", ""]
        story = plan.get("story") if isinstance(plan.get("story"), dict) else {}
        story_lines = []
        for key in ("question", "main_claim", "key_evidence", "boundary"):
            value = story.get(key)
            if isinstance(value, list):
                value = ", ".join(_text(v) for v in value if _text(v).strip())
            if _norm(value):
                story_lines.append(f"- {key}: {_norm(value)}")
        if story_lines:
            lines.extend(["## Story", ""] + story_lines + [""])
        for position, item in enumerate(slides, start=1):
            number = _first_int(item.get("slide"), item.get("index")) or position
            plan_slide = _plan_slide_for(item, plan_slides, number) if cmap else item
            role = _norm(item.get("role") or plan_slide.get("role")) or "content"
            slide_title = _norm(item.get("title") or plan_slide.get("title")) or "(untitled)"
            claim = _norm(item.get("claim") or plan_slide.get("claim"))
            if not claim:
                bullets = item.get("bullets") or plan_slide.get("bullets") or []
                first = bullets[0] if bullets else None
                claim = _norm(first.get("text") if isinstance(first, dict) else first)
            lines.append(f"{position}. [{role}] {slide_title} — {claim}" if claim else f"{position}. [{role}] {slide_title}")
        lines.extend(["", "This file is derived from the final deck and is not a substitute for the rendered previews."])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    except Exception:
        pass
    return str(path)


# ---------------------------------------------------------------------------
# title_and_language_findings
# ---------------------------------------------------------------------------

def _bare_label(title: str) -> tuple[str, str] | None:
    """(label, remainder) when the title is, or starts with, a bare topic label."""
    norm = re.sub(r"\s+", " ", _norm(title)).lower().rstrip(" :：.。、|-—")
    if norm in BARE_TOPIC_LABELS:
        return norm, ""
    for label in sorted(BARE_TOPIC_LABELS, key=len, reverse=True):
        if norm.startswith(label):
            rest = norm[len(label):].lstrip(" :：-—–|.,、")
            if rest:
                return label, rest
    return None


def _has_qualifier(title: str, remainder: str) -> bool:
    low = _norm(title).lower()
    if re.search(r"\d", low) or any(marker in low for marker in _COMPARISON_MARKERS):
        return True
    tokens = _content_tokens(remainder)
    return any(token in _VERB_MARKERS for token in tokens) or len(tokens) >= 2


def _plan_language_warning(plan: dict[str, Any]) -> str:
    direct = plan.get("language_mismatch")
    if isinstance(direct, str) and direct.strip():
        return _norm(direct)
    if isinstance(direct, dict) and direct.get("message"):
        return _norm(direct["message"])
    for key in ("warnings", "plan_warnings", "validation_warnings", "validation", "validation_report"):
        container = plan.get(key)
        items = container if isinstance(container, list) else ([container] if isinstance(container, dict) else [])
        for item in items:
            if not isinstance(item, dict):
                continue
            label = _text(item.get("code") or item.get("id") or item.get("metric"))
            if "language_mismatch" in label and _norm(item.get("message") or item.get("detail")):
                return _norm(item.get("message") or item.get("detail"))
    return ""


def title_and_language_findings(*, plan=None, content_map=None, language=None) -> list[dict[str, Any]]:
    """Warn-level findings for bare-label titles and language/task mismatch."""
    findings: list[dict[str, Any]] = []
    try:
        plan = plan if isinstance(plan, dict) else {}
        plan_slides = _dict_items(plan.get("slides"))
        cmap = _dict_items(content_map)
        ratios: list[tuple[int, float, str]] = []
        for position, item in enumerate(cmap or plan_slides, start=1):
            number = _first_int(item.get("slide"), item.get("index")) or position
            plan_slide = _plan_slide_for(item, plan_slides, number) if cmap else item
            role = _norm(item.get("role") or plan_slide.get("role")).lower() or "content"
            title = _norm(item.get("title") or plan_slide.get("title"))
            if role not in {"cover", "section"} and title:
                bare = _bare_label(title)
                if bare and not _has_qualifier(title, bare[1]):
                    findings.append({
                        "id": "action_titles",
                        "severity": "warn",
                        "slide": number,
                        "metric": "title_is_bare_topic_label",
                        "expected": "claim-style title (a number, a comparison, a verb phrase or >= 2 extra content tokens)",
                        "actual": title,
                        "message": f"slide {number} title '{title}' is a bare topic label; state the takeaway of the page instead of naming the section.",
                    })
            visible = " ".join(_visible_strings(item) if cmap else _visible_strings(item, plan_slide))
            if visible:
                ratios.append((number, _cjk_ratio(visible), visible))

        lang = _text(language if language not in (None, "") else plan.get("language")).strip().lower()
        deck_text = " ".join(text for _, _, text in ratios)
        if deck_text and (lang.startswith("zh") or lang.startswith("en")):
            ratio = _cjk_ratio(deck_text)
            want_zh = lang.startswith("zh")
            if (want_zh and ratio < 0.2) or (not want_zh and ratio > 0.2):
                worst = min(ratios, key=lambda r: r[1]) if want_zh else max(ratios, key=lambda r: r[1])
                findings.append({
                    "id": "language_matches_task",
                    "severity": "warn",
                    "slide": worst[0],
                    "metric": "cjk_ratio",
                    "expected": "cjk_ratio >= 0.2" if want_zh else "cjk_ratio <= 0.2",
                    "actual": round(ratio, 3),
                    "message": _plan_language_warning(plan) or (
                        f"interpreted language '{lang}' does not match the visible slide text "
                        f"(CJK ratio {ratio:.3f} over {len(ratios)} slide(s)); write the visible text in the requested language."
                    ),
                })
    except Exception:
        return findings
    return findings
