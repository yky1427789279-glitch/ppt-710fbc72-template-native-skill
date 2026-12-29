"""Resolve hidden ``output_contract`` field names onto real produced artifacts.

The case's own ``output_contract`` names are not public.  Instead of emitting
``null`` for every field the pipeline does not natively produce, this module maps
each requested name onto a value that actually exists in ``result`` (or in the
caller-supplied ``artifacts``) and records where the value came from.  When
nothing defensible exists the field stays ``None`` with a specific reason.

Pure and side-effect free: no filesystem, no network, no mutation of the inputs,
and it never raises on odd input.  It never influences delivery status.
"""
from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable

MAX_VALUE_CHARS = 4000
MAX_DESCRIPTOR_KEYS = 20

# canonical key -> aliases / keyword fragments (matched after normalisation)
ALIASES: dict[str, tuple[str, ...]] = {
    "editable_source": ("editable_deck", "editable_pptx", "editable", "pptx", "pptx_file", "presentation",
                        "presentation_file", "slides", "slide_deck", "deck", "可编辑源", "源文件", "演示文稿"),
    "export_artifact": ("export", "exported_artifact", "exported_artifacts", "pdf", "pdf_export", "render",
                        "rendered_pdf", "导出", "导出件"),
    "previews": ("preview", "previews", "preview_images", "png", "png_previews", "thumbnail", "thumbnails",
                 "montage", "预览", "缩略图"),
    "slide_count": ("slide_count", "slides_count", "page_count", "pages", "target_slide_count",
                    "number_of_slides", "slide_number", "页数", "幻灯片数"),
    "content_map": ("content_map", "page_evidence_map", "page_evidence_mapping", "evidence_map",
                    "evidence_mapping", "entity_relation_table", "entity_relation", "内容映射", "证据映射"),
    "claim_source_map": ("claim_source_map", "claim_evidence", "claim_evidence_map", "citation_audit",
                         "citation_map", "引用审计", "主张证据"),
    "compliance_checks": ("verification", "verification_report", "checks", "compliance", "compliance_report",
                          "audit", "quality_checks", "校验", "合规", "检查"),
    "geometry_report": ("format_audit", "format_report", "consistency_scan", "layout_audit",
                        "geometry_consistency", "batch_consistency", "版式审计"),
    "template_map": ("preservation", "template_inheritance", "template_manifest", "layout_mapping",
                     "template_map", "模板映射", "模板继承"),
    "template_path": ("template", "target_template", "template_path", "模板", "目标模板"),
    "starting_deck": ("starting_deck", "starting_deck_path", "source_deck", "起始稿"),
    "speaker_notes": ("speaker_notes", "notes", "talk_track", "notes_talk", "讲稿", "备注", "演讲稿"),
    "change_records": ("change_records", "change_log", "changes", "变更记录", "修改记录"),
    "versions": ("versions", "version_history", "diff", "comparison", "版本", "差异"),
    "time_record": ("run_log", "execution_log", "timing", "time_record", "日志", "耗时"),
    "sources": ("sources", "source_list", "input_sources", "来源"),
    "provenance": ("provenance", "input_provenance", "溯源"),
    "missing_information": ("missing_information", "missing_info", "gaps", "缺失信息"),
    "uncertainty": ("uncertainty", "uncertainties", "caveats", "不确定性"),
    "font_audit": ("font", "fonts", "font_audit", "字体"),
    "theme": ("theme", "color", "colour", "colors", "colours", "theme_colors", "主题", "配色"),
    "preflight": ("preflight", "preflight_report", "预检"),
    "page_gold": ("page_gold", "gold_pages", "金标准页"),
    "metrics": ("metrics", "slide_metrics", "指标"),
    "plan": ("plan", "slide_plan", "deck_plan", "计划"),
    "deliverables": ("deliverables", "delivered_files", "交付物"),
    "exceptions": ("exceptions", "issues", "异常"),
    "limitations": ("limitations", "limits", "局限"),
    "status": ("status", "delivery_status", "状态"),
    "case_id": ("case_id", "case", "案例编号"),
    "result_document": ("result", "result_json", "result_document", "结果"),
}

_SEP_RE = re.compile(r"[^0-9a-z\u4e00-\u9fff]+")
_NAME_KEYS = ("name", "field", "key", "id", "title")
_NESTED_LIST_KEYS = ("fields", "required_fields", "required", "properties")
_PLAIN_KEYS = ("claim_source_map", "template_map", "change_records", "versions", "time_record", "sources",
               "provenance", "uncertainty", "metrics", "plan", "exceptions", "limitations", "status",
               "case_id", "preflight", "page_gold")
_Builder = Callable[[dict, dict], "tuple[Any, str, str]"]


def _norm(text: Any) -> str:
    return _SEP_RE.sub("", str(text if text is not None else "").lower())


def _tokens(text: Any) -> tuple[str, ...]:
    return tuple(t for t in _SEP_RE.split(str(text if text is not None else "").lower()) if t)


def _has(norm: str, *fragments: str) -> bool:
    return any(f and f in norm for f in fragments)


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _inputs(result: dict) -> dict:
    return _dict(_dict(result.get("provenance")).get("inputs"))


def _inheritance(result: dict) -> dict:
    return _dict(_dict(result.get("editable_source")).get("inheritance"))


def _theme_subset(result: dict) -> dict:
    inheritance = _inheritance(result)
    return {k: inheritance[k] for k in ("theme_fonts", "theme_colors") if inheritance.get(k)}


def _iter_field_names(field_names: Any) -> list[str]:
    """Accept a string, a list/tuple/set of names, a dict-shaped contract, or junk."""
    out: list[str] = []

    def add(value: Any) -> None:
        if isinstance(value, dict):
            for key in _NAME_KEYS:
                candidate = value.get(key)
                if isinstance(candidate, str) and candidate.strip():
                    add(candidate)
                    return
            for key in value:
                add(key)
            return
        if value is None or isinstance(value, bool):
            return
        name = value.strip() if isinstance(value, str) else str(value).strip()
        if name and name not in out:
            out.append(name)

    if isinstance(field_names, dict):
        for nested in _NESTED_LIST_KEYS:
            if isinstance(field_names.get(nested), list):
                for item in field_names[nested]:
                    add(item)
                if out:
                    return out
        for key in field_names:
            add(key)
    elif isinstance(field_names, (list, tuple, set, frozenset)):
        for item in field_names:
            add(item)
    else:
        add(field_names)
    return out


def _compact(value: Any, source: str) -> tuple[Any, str, str]:
    """Return ``(value, source, reason)``; oversized payloads become a compact descriptor."""
    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return None, "", f"{source} holds a value that is not JSON-serialisable"
    if len(text) <= MAX_VALUE_CHARS:
        try:
            return copy.deepcopy(value), source, ""
        except Exception:  # pragma: no cover - defensive
            return None, "", f"{source} could not be copied safely"
    if isinstance(value, list):
        desc: dict[str, Any] = {"path": source, "kind": "list", "entries": len(value)}
    elif isinstance(value, dict):
        desc = {"path": source, "kind": "object", "key_count": len(value),
                "keys": sorted(str(k) for k in value)[:MAX_DESCRIPTOR_KEYS]}
    else:
        desc = {"path": source, "kind": type(value).__name__}
    desc["json_chars"] = len(text)
    desc["note"] = f"compact descriptor; the full payload is at {source}"
    return desc, f"{source} (compact descriptor of a {desc['kind']} payload)", ""


def _from_result(result: dict, key: str) -> tuple[Any, str, str]:
    if key not in result:
        return None, "", f"result.{key} is absent from this run"
    if result[key] is None:
        return None, "", f"result.{key} is null in this run"
    return _compact(result[key], f"result.{key}")


def _key_or_artifact(key: str) -> _Builder:
    def build(result: dict, artifacts: dict) -> tuple[Any, str, str]:
        if result.get(key) is not None:
            return _compact(result[key], f"result.{key}")
        if artifacts.get(key) is not None:
            return _compact(artifacts[key], f"artifacts.{key}")
        return None, "", f"result.{key} is absent in this run and no artifacts.{key} was supplied"

    return build


def _chain(missing: str, *pairs: tuple[Callable[[dict, dict], Any], str]) -> _Builder:
    """Resolver that returns the first non-empty ``(value, source)`` pair, else ``missing``."""

    def build(result: dict, artifacts: dict) -> tuple[Any, str, str]:
        for getter, source in pairs:
            value = getter(result, artifacts)
            if value:
                return _compact(value, source)
        return None, "", missing

    return build


def _b_slide_count(result: dict, artifacts: dict) -> tuple[Any, str, str]:
    for value, source in (
        (_dict(result.get("metrics")).get("slides"), "result.metrics.slides"),
        (_dict(result.get("plan")).get("delivered_slide_count"), "result.plan.delivered_slide_count"),
        (_dict(result.get("editable_source")).get("slide_count"), "result.editable_source.slide_count"),
        (artifacts.get("slide_count"), "artifacts.slide_count"),
    ):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return _compact(value, source)
    return None, "", ("no slide count was recorded in this run (result.metrics.slides, "
                      "result.plan.delivered_slide_count and result.editable_source.slide_count are absent)")


def _b_content_map(result: dict, artifacts: dict) -> tuple[Any, str, str]:
    entries = [e for e in _list(result.get("content_map")) if isinstance(e, dict)]
    if not entries:
        return None, "", ("result.content_map is absent or empty in this run, so no page-level evidence "
                          "mapping was produced")
    desc = {
        "path": "result.content_map",
        "slides": len(entries),
        "claims": sum(len(_list(e.get("claims"))) for e in entries),
        "evidence_refs": sum(len(_list(e.get("evidence"))) for e in entries),
        "slide_numbers": [e.get("slide") for e in entries][:MAX_DESCRIPTOR_KEYS],
        "note": "compact descriptor; full per-slide mapping at result.content_map and claim_source_map.json",
    }
    return _compact(desc, "result.content_map (compact descriptor: slide/claim/evidence counts)")


def _b_compliance(result: dict, artifacts: dict) -> tuple[Any, str, str]:
    block = _dict(result.get("compliance_checks"))
    if not block:
        return None, "", "result.compliance_checks is absent in this run, so no verification report exists"
    summary = {
        "path": "result.compliance_checks",
        "overall": block.get("overall"),
        "summary": _dict(block.get("summary")),
        "checks": [{"id": c.get("id"), "title": c.get("title"), "status": c.get("status")}
                   for c in _list(block.get("checks")) if isinstance(c, dict)],
    }
    return _compact(summary, "result.compliance_checks (id/status summary; detail in compliance_report.json)")


def _b_speaker_notes(result: dict, artifacts: dict) -> tuple[Any, str, str]:
    for key in ("content_map", "slides"):
        rows = []
        for entry in _list(result.get(key)):
            if not isinstance(entry, dict):
                continue
            text = entry.get("notes_talk") or entry.get("speaker_notes") or entry.get("notes")
            if isinstance(text, str) and text.strip():
                rows.append({"slide": entry.get("slide"), "notes_talk": text})
        if rows:
            value = {"path": f"result.{key}[*].notes_talk", "slides": len(rows), "notes": rows}
            return _compact(value, f"result.{key}[*].notes_talk")
    return None, "", ("no speaker notes were recorded in this run (no notes_talk text in "
                      "result.content_map or result.slides)")


def _b_deliverables(result: dict, artifacts: dict) -> tuple[Any, str, str]:
    items = [i for i in _list(result.get("deliverables")) if isinstance(i, dict)]
    rels = [str(i.get("rel_path") or i.get("path")) for i in items if i.get("rel_path") or i.get("path")]
    if not rels:
        return None, "", "result.deliverables is absent or empty in this run"
    return _compact(rels, "result.deliverables[*].rel_path")


def _b_missing_information(result: dict, artifacts: dict) -> tuple[Any, str, str]:
    if result.get("missing_information") is not None:
        return _compact(result["missing_information"], "result.missing_information")
    if result.get("uncertainty") is not None:
        return _compact(result["uncertainty"],
                        "result.uncertainty (no dedicated missing_information block exists in this run)")
    return None, "", "no missing-information or uncertainty record was produced in this run"


def _b_result_document(result: dict, artifacts: dict) -> tuple[Any, str, str]:
    if not result:
        return None, "", "no result document was supplied to the resolver"
    desc = {"document": "result.json", "key_count": len(result),
            "top_level_keys": sorted(str(k) for k in result)[:MAX_DESCRIPTOR_KEYS],
            "note": "compact descriptor of the delivered result document"}
    return _compact(desc, "result document (compact descriptor of result.json top-level keys)")


def _build_alias_index() -> dict[str, str]:
    index: dict[str, str] = {}
    for canonical, aliases in ALIASES.items():
        for alias in aliases:
            index.setdefault(_norm(alias), canonical)
    return index


def _build_builders() -> dict[str, _Builder]:
    builders: dict[str, _Builder] = {
        "editable_source": _chain(
            "no editable deck was produced in this run (result.editable_source is absent)",
            (lambda r, a: r.get("editable_source"), "result.editable_source"),
            (lambda r, a: a.get("editable_source"), "artifacts.editable_source"),
            (lambda r, a: a.get("pptx_path"), "artifacts.pptx_path")),
        "export_artifact": _chain(
            "no export artifact was produced in this run (result.export_artifact and "
            "artifacts.presentation_pdf are both absent)",
            (lambda r, a: r.get("export_artifact"), "result.export_artifact"),
            (lambda r, a: a.get("presentation_pdf"), "artifacts.presentation_pdf"),
            (lambda r, a: a.get("export_artifact"), "artifacts.export_artifact")),
        "previews": _chain(
            "no rendered preview was produced in this run (result.export_artifact.previews and "
            "artifacts.previews are both absent)",
            (lambda r, a: _dict(r.get("export_artifact")).get("previews"), "result.export_artifact.previews"),
            (lambda r, a: _dict(r.get("export_artifact")).get("montage"), "result.export_artifact.montage"),
            (lambda r, a: a.get("previews"), "artifacts.previews"),
            (lambda r, a: a.get("preview_dir"), "artifacts.preview_dir")),
        "geometry_report": _chain(
            "no geometry or format report was produced in this run (artifacts.geometry_report and "
            "result.template_map are both absent)",
            (lambda r, a: a.get("geometry_report"), "artifacts.geometry_report"),
            (lambda r, a: r.get("template_map"),
             "result.template_map (fallback: no geometry/format report was produced in this run)")),
        "template_path": _chain(
            "no template path was recorded in this run (result.provenance.inputs.template, "
            "artifacts.template_path and result.editable_source.inheritance.reference_path are absent)",
            (lambda r, a: _inputs(r).get("template"), "result.provenance.inputs.template"),
            (lambda r, a: a.get("template_path"), "artifacts.template_path"),
            (lambda r, a: _inheritance(r).get("reference_path"),
             "result.editable_source.inheritance.reference_path")),
        "starting_deck": _chain(
            "no starting deck was supplied for this run",
            (lambda r, a: _inputs(r).get("starting_deck"), "result.provenance.inputs.starting_deck"),
            (lambda r, a: a.get("starting_deck_path"), "artifacts.starting_deck_path")),
        "font_audit": _chain(
            "no dedicated font audit was produced in this run and no theme fonts are recorded at "
            "result.editable_source.inheritance.theme_fonts",
            (lambda r, a: a.get("font_audit"), "artifacts.font_audit"),
            (lambda r, a: _inheritance(r).get("theme_fonts"),
             "result.editable_source.inheritance.theme_fonts (no dedicated font audit exists)")),
        "theme": _chain(
            "no theme font/colour record was produced in this run",
            (lambda r, a: a.get("font_audit"), "artifacts.font_audit"),
            (lambda r, a: _theme_subset(r), "result.editable_source.inheritance.theme_fonts/theme_colors")),
        "slide_count": _b_slide_count,
        "content_map": _b_content_map,
        "compliance_checks": _b_compliance,
        "speaker_notes": _b_speaker_notes,
        "deliverables": _b_deliverables,
        "missing_information": _b_missing_information,
        "result_document": _b_result_document,
    }
    for key in _PLAIN_KEYS:
        builders[key] = _key_or_artifact(key)
    return builders


_ALIAS_INDEX = _build_alias_index()
_BUILDERS = _build_builders()

# ordered keyword families over the normalised name: (canonical key, predicate).
# Specific families run first; the two broad deck/export families only run when no
# specific alias or family matched, so "starting deck" stays null instead of
# silently borrowing the final editable deck.
_FAMILIES: tuple[tuple[str, Callable[[str], bool]], ...] = (
    ("slide_count", lambda n: _has(n, "count", "number", "数") and _has(n, "slide", "page", "页", "张")),
    ("speaker_notes", lambda n: _has(n, "notes", "speaker", "talktrack", "讲稿", "备注", "演讲稿", "发言稿")),
    ("previews", lambda n: _has(n, "preview", "thumbnail", "montage", "png", "预览", "缩略图")),
    ("preflight", lambda n: _has(n, "preflight", "预检")),
    ("page_gold", lambda n: _has(n, "pagegold", "goldpage", "金标准")),
    ("font_audit", lambda n: _has(n, "font", "字体")),
    ("theme", lambda n: _has(n, "theme", "color", "colour", "主题", "配色", "颜色")),
    ("geometry_report", lambda n: _has(n, "format", "consistency", "geometry", "版式")
     or (_has(n, "layout") and _has(n, "audit", "report", "scan", "consistency", "check", "审计"))),
    ("claim_source_map", lambda n: _has(n, "claim", "citation", "引用", "主张")),
    ("content_map", lambda n: _has(n, "content", "evidence", "entity", "relation", "内容", "证据", "实体")),
    ("template_map", lambda n: _has(n, "template", "layout", "模板", "版式")
     and _has(n, "map", "manifest", "preservation", "inheritance", "保留", "继承", "清单")),
    ("starting_deck", lambda n: _has(n, "startingdeck", "sourcedeck", "起始")),
    ("template_path", lambda n: _has(n, "template", "模板")),
    ("compliance_checks", lambda n: _has(n, "verification", "verify", "compliance", "checks", "check",
                                         "audit", "qa", "校验", "检查", "合规", "审计")),
    ("change_records", lambda n: _has(n, "change", "changelog", "变更", "修改记录")),
    ("versions", lambda n: _has(n, "version", "diff", "comparison", "compare", "revision", "版本", "差异")),
    ("time_record", lambda n: _has(n, "runlog", "executionlog", "timing", "timerecord", "log", "duration",
                                   "elapsed", "time", "日志", "耗时", "用时")),
    ("provenance", lambda n: _has(n, "provenance", "溯源")),
    ("sources", lambda n: _has(n, "source", "来源")),
    ("missing_information", lambda n: _has(n, "missing", "gap", "缺失", "遗漏")),
    ("uncertainty", lambda n: _has(n, "uncertain", "caveat", "不确定", "存疑")),
    ("deliverables", lambda n: _has(n, "deliver", "交付物")),
    ("result_document", lambda n: n in {"result", "resultjson", "resultdocument", "结果"}),
)
_BROAD_FAMILIES: tuple[tuple[str, Callable[[str], bool]], ...] = (
    ("export_artifact", lambda n: _has(n, "export", "pdf", "render", "导出")),
    ("editable_source", lambda n: _has(n, "editable", "pptx", "presentation", "slides", "slide", "deck",
                                       "可编辑", "演示文稿", "幻灯片")),
)


def _exact_result_key(result: dict, name: str, norm: str) -> str | None:
    if name in result:
        return name
    for key in result:
        if isinstance(key, str) and _norm(key) == norm:
            return key
    return None


def _result_key_by_tokens(result: dict, tokens: tuple[str, ...]) -> str | None:
    """Match a result key against a run of consecutive name tokens (never a bare substring)."""
    best: str | None = None
    best_len = 0
    for key in result:
        if not isinstance(key, str):
            continue
        norm_key = _norm(key)
        if not norm_key:
            continue
        for i in range(len(tokens)):
            acc = ""
            for j in range(i, len(tokens)):
                acc += tokens[j]
                if acc == norm_key and len(norm_key) > best_len:
                    best, best_len = key, len(norm_key)
                if len(acc) > len(norm_key):
                    break
    return best


def _derived(canonical: str, result: dict, artifacts: dict) -> tuple[Any, str, str]:
    builder = _BUILDERS.get(canonical)
    if builder is None:
        return None, "", f"no builder is registered for canonical key '{canonical}'"
    try:
        return builder(result, artifacts)
    except Exception as exc:  # pragma: no cover - defensive
        return None, "", f"resolver could not read {canonical} from this run ({type(exc).__name__})"


def _resolve_one(name: str, result: dict, artifacts: dict) -> tuple[Any, str, str]:
    norm = _norm(name)
    if not norm:
        return None, "unresolved", (f"field name '{name}' normalises to an empty string, so no result key, "
                                    "alias or artifact can be matched")
    attempts: list[tuple[Any, str, str]] = []
    key = _exact_result_key(result, name, norm)
    if key is not None:
        attempts.append(_from_result(result, key))
    canonical = _ALIAS_INDEX.get(norm)
    if canonical:
        attempts.append(_derived(canonical, result, artifacts))
    matched_specific = bool(canonical)
    for family, predicate in _FAMILIES:
        if predicate(norm):
            matched_specific = True
            attempts.append(_derived(family, result, artifacts))
    if not matched_specific:
        tokens = _tokens(name)
        sub_key = _result_key_by_tokens(result, tokens) if tokens else None
        if sub_key is not None:
            attempts.append(_from_result(result, sub_key))
        for family, predicate in _BROAD_FAMILIES:
            if predicate(norm):
                attempts.append(_derived(family, result, artifacts))
    for value, source, _reason in attempts:
        if value is not None:
            return value, source, ""
    reasons = [r for _v, _s, r in attempts if r]
    reason = "; ".join(dict.fromkeys(reasons)) or (
        f"field '{name}' matches no result key, alias family or artifact in this run")
    return None, "unresolved", reason


def resolve_contract_fields(field_names: Any, *, result: Any, artifacts: Any = None) -> dict:
    """Resolve requested contract field names onto real values from ``result``/``artifacts``.

    Returns exactly ``values``, ``sources``, ``null_reasons``, ``unanswered``, ``mirror`` and
    ``resolved``.  Never mutates its inputs, never raises, never touches delivery status.
    """
    res = _dict(result)
    art = _dict(artifacts)
    names = _iter_field_names(field_names)
    values: dict[str, Any] = {}
    sources: dict[str, str] = {}
    null_reasons: dict[str, str] = {}
    for name in names:
        try:
            value, source, reason = _resolve_one(name, res, art)
        except Exception as exc:  # pragma: no cover - defensive
            value, source, reason = None, "unresolved", (
                f"resolver could not map field '{name}' ({type(exc).__name__})")
        values[name] = value
        sources[name] = source or "unresolved"
        if value is None:
            null_reasons[name] = reason or f"field '{name}' could not be resolved from this run"
    mirror = {name: {"value": values[name], "source": sources[name], "null_reason": null_reasons.get(name)}
              for name in names}
    return {
        "values": values,
        "sources": sources,
        "null_reasons": null_reasons,
        "unanswered": sorted(null_reasons),
        "mirror": mirror,
        "resolved": sorted(n for n in names if values[n] is not None),
    }
