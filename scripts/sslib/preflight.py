"""Cheap plan preflight: validate ``work/deck.json`` before any rendering.

This runs in well under a second and costs one model request instead of a full
build + export cycle. It is advisory: it writes ``work/preflight_report.json``,
prints fix hints and always exits 0. Nothing here can block a delivery or change
``result.json`` status.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "preflight/v1"
_DIGIT = re.compile(r"\d")
_SOURCE_KEYS = ("source", "source_anchor", "key_source", "support_quote")
_TEXT_KEYS = ("text", "title", "key", "claim", "caption", "label", "value")


def _read_json(path: Path) -> Any:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _has_source(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    for key in _SOURCE_KEYS:
        value = obj.get(key)
        if isinstance(value, str) and value.strip():
            return True
        if isinstance(value, list) and any(str(v).strip() for v in value):
            return True
    return False


def _text_of(obj: Any) -> str:
    if not isinstance(obj, dict):
        return ""
    parts: list[str] = []
    for key in _TEXT_KEYS:
        value = obj.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value)
    return " ".join(parts)


def _field_items(slide: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Named sub-objects that must carry their own locator."""
    items: list[tuple[str, dict[str, Any]]] = []
    for key in ("bullets", "cards", "steps", "metrics", "takeaways"):
        for index, item in enumerate(_as_list(slide.get(key))):
            if isinstance(item, dict):
                items.append((f"{key}[{index}]", item))
    for key in ("figure", "table", "callout"):
        item = slide.get(key)
        if isinstance(item, dict):
            items.append((key, item))
    for index, item in enumerate(_as_list(slide.get("figures"))):
        if isinstance(item, dict):
            items.append((f"figures[{index}]", item))
    return items


def _registered_ids(figure_index: Any) -> set[str]:
    ids: set[str] = set()
    if not isinstance(figure_index, dict):
        return ids
    for key in ("figures", "tables", "data_tables", "images"):
        for item in _as_list(figure_index.get(key)):
            if isinstance(item, dict) and item.get("id"):
                ids.add(str(item["id"]))
    return ids


def _layout_resolves(selector: Any, profile: Any) -> bool:
    if selector in (None, "", "auto"):
        return True
    layouts = _as_list((profile or {}).get("layouts")) if isinstance(profile, dict) else []
    if isinstance(selector, int) or (isinstance(selector, str) and selector.strip().isdigit()):
        try:
            index = int(selector)
        except Exception:
            return False
        return any(isinstance(l, dict) and int(l.get("index", -1)) == index for l in layouts)
    wanted = str(selector).strip()
    for layout in layouts:
        if not isinstance(layout, dict):
            continue
        if str(layout.get("name") or "") == wanted:
            return True
        if str(layout.get("qualified_name") or "") == wanted:
            return True
        if str(layout.get("qualified_name") or "").endswith(":" + wanted):
            return True
    return False


def _required_instruction_ids(brief: Any, deck: Any) -> set[int]:
    ids: set[int] = set()
    interpreted = {}
    if isinstance(brief, dict):
        workorder = brief.get("workorder")
        if isinstance(workorder, dict) and isinstance(workorder.get("interpreted"), dict):
            interpreted = workorder["interpreted"]
    for key in ("slide_instructions", "instructions"):
        value = interpreted.get(key)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    for candidate in ("index", "id", "instruction_id"):
                        try:
                            ids.add(int(item.get(candidate)))
                            break
                        except Exception:
                            continue
        elif isinstance(value, dict):
            for key_name in value:
                try:
                    ids.add(int(key_name))
                except Exception:
                    continue
    if isinstance(deck, dict) and isinstance(deck.get("instructions"), dict):
        for key_name in deck["instructions"]:
            try:
                ids.add(int(key_name))
            except Exception:
                continue
    return {i for i in ids if i > 0}


def run_preflight(*, work: Path | str, deck_path: Path | str | None = None, write: bool = True) -> dict[str, Any]:
    """Validate the plan and, unless ``write`` is false, write ``work/preflight_report.json``.

    ``write=False`` is used by ``build`` to print an early advisory summary without touching the
    work tree, so a rejected build still writes nothing. Never raises.
    """
    work_dir = Path(work)
    deck_file = Path(deck_path) if deck_path else work_dir / "deck.json"
    checks: list[dict[str, Any]] = []
    warnings: list[str] = []
    errors: list[str] = []
    next_actions: list[str] = []

    def add(cid: str, status: str, detail: str, items: list[Any] | None = None) -> None:
        entry: dict[str, Any] = {"id": cid, "status": status, "detail": detail}
        if items:
            entry["items"] = items[:40]
        checks.append(entry)
        if status != "pass":
            warnings.append(f"{cid}: {detail}")
            next_actions.append(f"fix {cid}: {detail}")

    deck = _read_json(deck_file)
    brief = _read_json(work_dir / "case_brief.json") or {}
    profile = _read_json(work_dir / "template_profile.json")
    figure_index = _read_json(work_dir / "figure_index.json")

    if not isinstance(deck, dict):
        add("deck_parse", "warn", f"{deck_file} is missing or is not a JSON object", [])
        report = _finish(work_dir, checks, warnings, errors, next_actions, deck_file, write)
        return report
    slides = _as_list(deck.get("slides"))
    if not slides:
        add("deck_parse", "warn", "deck.json has no slides", [])
    else:
        add("deck_parse", "pass", f"deck.json parsed with {len(slides)} slide entr(y/ies)")

    # slide count ------------------------------------------------------------
    requested = brief.get("requested_slide_count") if isinstance(brief, dict) else None
    count_range = brief.get("slide_count_range") if isinstance(brief, dict) else None
    if isinstance(requested, int) and requested > 0:
        if isinstance(count_range, list) and len(count_range) == 2 and all(isinstance(v, int) for v in count_range):
            ok = count_range[0] <= len(slides) <= count_range[1]
            add("slide_count", "pass" if ok else "warn",
                f"planned {len(slides)} slides; workorder range {count_range[0]}-{count_range[1]}",
                [] if ok else [{"planned": len(slides), "range": count_range}])
        else:
            ok = len(slides) == requested
            add("slide_count", "pass" if ok else "warn",
                f"planned {len(slides)} slides; workorder requires exactly {requested}",
                [] if ok else [{"planned": len(slides), "required": requested}])
    else:
        add("slide_count", "pass", "no explicit slide count in the brief; the plan count is accepted")

    # per-slide checks -------------------------------------------------------
    missing_title: list[Any] = []
    missing_notes: list[Any] = []
    missing_locator: list[Any] = []
    numeric_without_source: list[Any] = []
    unknown_assets: list[Any] = []
    mixed_exhibits: list[Any] = []
    bad_layouts: list[Any] = []
    registered = _registered_ids(figure_index)

    for index, slide in enumerate(slides, start=1):
        if not isinstance(slide, dict):
            missing_title.append({"slide": index, "reason": "entry is not an object"})
            continue
        edit = slide.get("edit") if isinstance(slide.get("edit"), dict) else None
        pure_edit = bool(edit) and not any(
            key in slide for key in ("role", "bullets", "cards", "steps", "figure", "figures", "table", "key", "claim")
        )
        title = str(slide.get("title") or "").strip()
        if not title and not pure_edit:
            missing_title.append({"slide": index, "role": slide.get("role")})
        notes = slide.get("notes")
        notes_text = ""
        if isinstance(notes, str):
            notes_text = notes.strip()
        elif isinstance(notes, dict):
            notes_text = " ".join(str(v) for v in notes.values() if isinstance(v, str)).strip()
        if len(notes_text) < 10 and not pure_edit:
            missing_notes.append({"slide": index, "chars": len(notes_text)})

        items = _field_items(slide)
        has_locator = _has_source(slide) or any(_has_source(item) for _name, item in items)
        if not has_locator and not pure_edit:
            missing_locator.append({"slide": index, "role": slide.get("role")})

        for name, item in items:
            text = _text_of(item)
            if text and _DIGIT.search(text) and not _has_source(item) and not _has_source(slide):
                numeric_without_source.append({"slide": index, "field": name})

        for key in ("figure", "table"):
            item = slide.get(key)
            if isinstance(item, dict) and item.get("id") and registered and str(item["id"]) not in registered:
                unknown_assets.append({"slide": index, "field": key, "id": str(item["id"])})
        for pos, item in enumerate(_as_list(slide.get("figures"))):
            if isinstance(item, dict) and item.get("id") and registered and str(item["id"]) not in registered:
                unknown_assets.append({"slide": index, "field": f"figures[{pos}]", "id": str(item["id"])})

        if len(_as_list(slide.get("figures"))) >= 2 and isinstance(slide.get("table"), dict):
            mixed_exhibits.append({"slide": index})

        selector = slide.get("layout")
        if not _layout_resolves(selector, profile):
            bad_layouts.append({"slide": index, "layout": selector})

    add("titles", "warn" if missing_title else "pass",
        f"{len(missing_title)} slide(s) without a title" if missing_title else "every slide carries a title",
        missing_title)
    add("notes", "warn" if missing_notes else "pass",
        f"{len(missing_notes)} slide(s) without a usable talk track" if missing_notes else "every slide carries a talk track",
        missing_notes)
    add("evidence_locators", "warn" if missing_locator else "pass",
        f"{len(missing_locator)} slide(s) without any source locator" if missing_locator else "every slide carries at least one locator",
        missing_locator)
    add("numeric_sources", "warn" if numeric_without_source else "pass",
        f"{len(numeric_without_source)} numeric field(s) without a locator" if numeric_without_source else "every numeric field carries a locator",
        numeric_without_source)
    add("registered_assets", "warn" if unknown_assets else "pass",
        f"{len(unknown_assets)} referenced asset id(s) are not in the figure index" if unknown_assets else "every referenced asset id is registered",
        unknown_assets)
    add("mixed_exhibits", "warn" if mixed_exhibits else "pass",
        f"{len(mixed_exhibits)} slide(s) combine a multi-figure grid and a table" if mixed_exhibits else "no slide mixes a figure grid with a table",
        mixed_exhibits)
    add("layout_selectors", "warn" if bad_layouts else "pass",
        f"{len(bad_layouts)} explicit layout selector(s) do not resolve" if bad_layouts else "explicit layout selectors resolve",
        bad_layouts)

    # locked slides ----------------------------------------------------------
    interpreted: dict[str, Any] = {}
    if isinstance(brief, dict):
        workorder = brief.get("workorder")
        if isinstance(workorder, dict) and isinstance(workorder.get("interpreted"), dict):
            interpreted = workorder["interpreted"]
    locked: list[int] = []
    for value in interpreted.get("locked_slides") or []:
        try:
            number = int(value)
        except Exception:
            continue
        if number > 0 and number not in locked:
            locked.append(number)
    if locked:
        violations: list[Any] = []
        for entry in slides:
            if not isinstance(entry, dict):
                continue
            edit = entry.get("edit") if isinstance(entry.get("edit"), dict) else None
            if not edit:
                continue
            try:
                target = int(edit.get("slide"))
            except Exception:
                continue
            action = str(edit.get("action") or "").strip().lower()
            if target in locked and action not in {"keep", ""}:
                violations.append({"slide": target, "action": action})
        add(
            "locked_slides",
            "warn" if violations else "pass",
            (
                f"{len(violations)} locked slide(s) are edited or removed"
                if violations
                else f"all {len(locked)} locked slide(s) stay untouched"
            ),
            violations,
        )

    # instruction records ----------------------------------------------------
    required = _required_instruction_ids(brief, deck)
    instructions = deck.get("instructions") if isinstance(deck.get("instructions"), dict) else {}
    bad_instructions: list[Any] = []
    for iid in sorted(required):
        record = instructions.get(str(iid)) or instructions.get(iid)
        if not isinstance(record, dict):
            bad_instructions.append({"instruction_id": iid, "reason": "no assessment record"})
            continue
        status = str(record.get("status") or "").strip().lower()
        if status != "applied":
            bad_instructions.append({"instruction_id": iid, "reason": f"status={status or 'missing'}"})
            continue
        if not str(record.get("how") or record.get("note") or "").strip():
            bad_instructions.append({"instruction_id": iid, "reason": "applied without how/note"})
        if not record.get("slides"):
            bad_instructions.append({"instruction_id": iid, "reason": "applied without target slides"})
    if required:
        add("instruction_records", "warn" if bad_instructions else "pass",
            f"{len(bad_instructions)} workorder instruction(s) lack a complete applied record" if bad_instructions
            else f"all {len(required)} workorder instruction(s) carry a complete applied record",
            bad_instructions)

    # language ---------------------------------------------------------------
    deck_language = str(deck.get("language") or "").strip().lower()
    brief_language = str((brief or {}).get("language") or "").strip().lower()
    if deck_language and brief_language and deck_language[:2] != brief_language[:2]:
        add("language", "warn", f"deck language '{deck_language}' differs from the workorder language '{brief_language}'")
    else:
        add("language", "pass", "deck language matches the interpreted task language")

    return _finish(work_dir, checks, warnings, errors, next_actions, deck_file, write)


def _finish(
    work_dir: Path,
    checks: list[dict[str, Any]],
    warnings: list[str],
    errors: list[str],
    next_actions: list[str],
    deck_file: Path,
    write: bool = True,
) -> dict[str, Any]:
    ok = not warnings and not errors
    report = {
        "schema": SCHEMA,
        "generated_at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
        "deck": str(deck_file),
        "ok": ok,
        "spec_preflight": "SPEC_PREFLIGHT_OK" if ok else "SPEC_PREFLIGHT_WARN",
        "checks": checks,
        "warnings": warnings,
        "errors": errors,
        "next_actions": next_actions[:20],
        "note": (
            "Advisory only: a warning here never blocks a build and never changes result.json status. "
            "Fix the listed items in deck.json and rerun build."
        ),
    }
    path = work_dir / "preflight_report.json"
    report["report_path"] = str(path)
    if not write:
        return report
    try:
        work_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception:
        report["report_path"] = None
    return report
