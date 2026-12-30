"""Write ``work/deck.template.json`` — a deck.json-shaped scaffold with the mechanically known slots.

The scaffold is never a deliverable: the model copies it to ``work/deck.json`` and replaces every
``_todo``. Keys starting with ``_`` (``_scaffold``, ``_guide``, ``_todo``, ``_locked``,
``_instructions``, ``_candidates``) are ignored by the converter, so a leftover hint can never
change the rendered deck. Writing the scaffold never overwrites an existing ``work/deck.json``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .core import now_iso, write_json
from .plan import suggest_roles

SCHEMA = "deck-scaffold/v1"
FILENAME = "deck.template.json"
MAX_CANDIDATES = 40
CAPTION_LIMIT = 120


def _slide_count(brief: dict[str, Any], figure_index: dict[str, Any]) -> int:
    count = brief.get("requested_slide_count")
    mode = brief.get("mode") or "build"
    if not count and mode in {"edit", "adapt"}:
        count = (brief.get("starting_deck") or {}).get("slide_count")
    if not count:
        stats = figure_index.get("stats") if isinstance(figure_index.get("stats"), dict) else {}
        n_fig = stats.get("figures", len(figure_index.get("figures") or []))
        count = max(8, min(14, 8 + min(4, int(n_fig or 0))))
    return int(count)


def _figure_candidate(entry: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"id": entry.get("id")}
    for key in ("label", "page", "source", "source_id", "method"):
        value = entry.get(key)
        if value not in (None, "", []):
            out[key] = value
    caption = str(entry.get("caption") or "").strip()
    if caption:
        out["caption"] = caption[:CAPTION_LIMIT]
    return out


def _table_candidate(entry: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"id": entry.get("id")}
    for key in ("label", "name", "source", "source_id", "page"):
        value = entry.get(key)
        if value not in (None, "", []):
            out[key] = value
    rows = entry.get("rows")
    if isinstance(rows, list):
        out["rows"] = len(rows)
    headers = entry.get("headers")
    if isinstance(headers, list):
        out["headers"] = [str(item)[:40] for item in headers[:8]]
    return out


def _candidates(figure_index: dict[str, Any]) -> dict[str, Any]:
    figures = [
        _figure_candidate(entry)
        for entry in (figure_index.get("figures") or [])
        if isinstance(entry, dict) and entry.get("id") and entry.get("file")
    ]
    tables = [
        _table_candidate(entry)
        for entry in (figure_index.get("tables") or [])
        if isinstance(entry, dict) and entry.get("id") and entry.get("structured")
    ]
    data_tables = [
        _table_candidate(entry)
        for entry in (figure_index.get("data_tables") or [])
        if isinstance(entry, dict) and entry.get("id")
    ]
    return {
        "figures": figures[:MAX_CANDIDATES],
        "pdf_tables": tables[:MAX_CANDIDATES],
        "data_tables": data_tables[:MAX_CANDIDATES],
    }


def build_scaffold(
    brief: dict[str, Any],
    evidence_index: dict[str, Any],
    figure_index: dict[str, Any],
) -> dict[str, Any]:
    mode = brief.get("mode") or "build"
    has_starting = mode in {"edit", "adapt"}
    count = _slide_count(brief, figure_index)
    roles = suggest_roles(count, has_starting)
    workorder = (brief.get("workorder") or {}).get("interpreted") or {}
    locked = {int(item) for item in (workorder.get("locked_slides") or []) if str(item).isdigit()}
    by_page: dict[int, list[int]] = {}
    instructions: list[dict[str, Any]] = []
    for item in workorder.get("slide_instructions") or []:
        if not isinstance(item, dict):
            continue
        ident = item.get("index")
        targets = [int(page) for page in (item.get("slides") or []) if str(page).isdigit()]
        instructions.append(
            {
                "id": ident,
                "instruction": str(item.get("instruction") or "")[:400],
                "candidate_slides": targets,
            }
        )
        for page in targets:
            by_page.setdefault(page, []).append(ident)

    slides: list[dict[str, Any]] = []
    for index, role in enumerate(roles, start=1):
        if has_starting:
            slot: dict[str, Any] = {
                "edit": {"slide": index, "action": "keep"},
                "_todo": "Change only what the workorder requests; leave every other field of this source slide untouched.",
            }
            if index in locked:
                slot["_locked"] = True
                slot["_todo"] = "Locked source slide: action stays 'keep' with no ops."
        else:
            slot = {
                "role": role,
                "title": "",
                "notes": "",
                "source": "",
                "_todo": "Write a claim-style title, the talk track and the locator; add key/bullets/steps/figure/table only where the cited evidence supports them.",
            }
            if index in locked:
                slot["_locked"] = True
                slot["_todo"] = "Locked page: keep the source content and record only authorized changes."
        if index in by_page:
            slot["instruction"] = by_page[index]
        slides.append(slot)

    return {
        "_scaffold": (
            "deck.json scaffold written by inspect. Copy it to work/deck.json, replace every _todo, "
            "then delete the _ keys you no longer need. _ keys are ignored by build."
        ),
        "mode": mode,
        "language": brief.get("language") or "zh",
        "slides": slides,
        "_guide": [
            "Fill every page: claim-style title, at most three bullets (or two to four steps/cards), a talk track that is not a copy of the bullets, and a locator.",
            "Every number on a page must occur in the evidence text that page cites; derived values go to derived_numbers with their formula and evidence.",
            "Use registered figure ids and table ids from work/figure_index.json and keep captions tied to the source label.",
            "Open the rendered source page (work/source_pages/...) before writing a quote, caption or figure bbox.",
            "Record an explicit status for every workorder instruction in instructions: mapped fails coverage, applied needs how/note plus target slides.",
            "Run ppt.py preflight (advisory) and then ppt.py build.",
        ],
        "_instructions": instructions,
        "_candidates": _candidates(figure_index),
        "_generated": {"schema": SCHEMA, "at": now_iso(), "evidence_units": len(evidence_index.get("units") or [])},
    }


def write_deck_scaffold(
    brief: dict[str, Any],
    evidence_index: dict[str, Any],
    figure_index: dict[str, Any],
    work_dir: str | Path,
) -> dict[str, Any]:
    """Write the scaffold unless ``work/deck.json`` already exists. Never raises."""
    work = Path(work_dir)
    target = work / FILENAME
    state: dict[str, Any] = {"status": "failed", "path": str(target), "reason": None, "slides": 0}
    if (work / "deck.json").is_file():
        state.update({"status": "skipped", "reason": "work/deck.json already exists"})
        return state
    try:
        payload = build_scaffold(brief, evidence_index, figure_index)
        write_json(target, payload)
        state.update({"status": "written", "slides": len(payload.get("slides") or [])})
    except Exception as exc:  # noqa: BLE001 - a scaffold must never abort inspect
        state["reason"] = f"{type(exc).__name__}: {exc}"
    return state


def brief_section(state: dict[str, Any]) -> list[str]:
    """Markdown lines appended to ``work/brief.md``."""
    if state.get("status") == "written":
        return [
            "## Deck scaffold",
            f"- `work/{FILENAME}` holds {state.get('slides')} page slot(s) with the mechanically known instruction and lock markers.",
            "- Copy it to `work/deck.json`, replace every `_todo`, and keep the `_` keys out of the delivered plan.",
        ]
    if state.get("status") == "skipped":
        return ["## Deck scaffold", f"- skipped: {state.get('reason')}"]
    return ["## Deck scaffold", f"- unavailable: {state.get('reason')}"]
