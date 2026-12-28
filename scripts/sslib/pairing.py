"""Bidirectional work/output pairing and safe unchanged-build detection.

Pairing is deliberately established only for two directories without generated
history.  Existing bindings are never rewritten to make a new combination fit.
The build fingerprint excludes presentation-only labels/reasons and includes the
actual plan bytes, code, source/template/deck bytes, extracted context and render
configuration that can change the products.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path
from typing import Any

from .core import now_iso, read_json, sha256_file, sha256_text, write_json

BINDING_NAME = "work_output_binding.json"
BINDING_SCHEMA = "work-output-binding/v1"
MISMATCH_CODE = "WORK_OUTPUT_MISMATCH"
NOOP_STATE_CODE = "DELIVERY_STATE_INCOMPLETE"
REPAIR_HINT = (
    "Use a new empty work/output pair, or keep one side and choose a new empty "
    "counterpart; do not overwrite or delete the old files. --rebuild bypasses "
    "only a valid no-op, never a pairing mismatch."
)


class PairingError(ValueError):
    """A read-only preflight failure; no result file is written for this error."""

    def __init__(self, message: str, *, code: str = MISMATCH_CODE):
        super().__init__(message)
        self.code = code


def normalized_path(path: str | Path) -> str:
    """Absolute, resolved, platform-case-normalized path stored in bindings."""
    value = Path(path).expanduser().resolve(strict=False)
    return os.path.normcase(str(value))


def binding_path(directory: str | Path) -> Path:
    return Path(directory) / BINDING_NAME


def infer_case_id(input_dir: str | Path) -> str:
    """Read-only equivalent of intake's case-id precedence (no directory writes)."""
    from . import intake  # local import keeps this small module independent at import time

    root = Path(input_dir).expanduser().resolve(strict=False)
    case_path = intake._find_case_file(root) if root.is_dir() else None
    workorder_path = intake._find_workorder_file(root) if root.is_dir() else None
    material_path = intake._find_file(root, ["material.json", "artifacts/material.json"]) if root.is_dir() else None
    for path in (case_path, workorder_path, material_path):
        payload = read_json(path, default=None) if path else None
        if not isinstance(payload, dict):
            continue
        for key in ("case_id", "caseId", "id", "task_id"):
            if payload.get(key):
                return str(payload[key])
    return root.name or "case"


def case_id_for_build(input_dir: str | Path, work_dir: str | Path) -> str:
    brief = read_json(Path(work_dir) / "case_brief.json", default=None)
    if isinstance(brief, dict) and brief.get("case_id"):
        return str(brief["case_id"])
    return infer_case_id(input_dir)


def _history(directory: Path) -> list[str]:
    """Generated markers that make an unbound directory a legacy directory."""
    markers = (
        "case_brief.json",
        "state.json",
        "evidence_index.json",
        "figure_index.json",
        "slide_plan.json",
        "delivery_state.json",
        "versions.json",
        "change_records.json",
        "presentation.pptx",
        "presentation.pdf",
        "result.json",
        "plan.json",
        "claim_source_map.json",
        "render_report.json",
        "compliance_report.json",
    )
    found = [name for name in markers if (directory / name).exists()]
    versions = directory / "versions"
    if versions.is_dir() and any(path.is_file() for path in versions.rglob("*")):
        found.append("versions/")
    preview = directory / "preview"
    if preview.is_dir() and any(path.is_file() for path in preview.rglob("*")):
        found.append("preview/")
    return found


def _valid_binding(data: Any) -> bool:
    return bool(
        isinstance(data, dict)
        and data.get("schema") == BINDING_SCHEMA
        and isinstance(data.get("pairing_id"), str)
        and data.get("pairing_id")
        and isinstance(data.get("case_id"), str)
        and data.get("case_id")
        and isinstance(data.get("work_dir"), str)
        and isinstance(data.get("output_dir"), str)
    )


def ensure_pairing(
    work_dir: str | Path,
    output_dir: str | Path,
    case_id: str | None,
    *,
    create: bool,
) -> dict[str, Any]:
    """Validate both binding files before any build/review write.

    Only a completely new, history-free pair may be created.  Every mismatch
    raises before mkdir/write, including malformed or one-sided bindings.
    """
    work = Path(work_dir)
    out = Path(output_dir)
    work_norm = normalized_path(work)
    out_norm = normalized_path(out)
    if work_norm == out_norm:
        raise PairingError(f"work and output must be different directories: {work_norm}. {REPAIR_HINT}")

    work_path = binding_path(work)
    out_path = binding_path(out)
    work_exists = work_path.exists()
    out_exists = out_path.exists()

    if not work_exists and not out_exists:
        if not create:
            raise PairingError(
                f"no bidirectional binding exists for work={work_norm} and output={out_norm}; "
                f"run inspect/build on a new pair before review. {REPAIR_HINT}"
            )
        history = {str(work): _history(work), str(out): _history(out)}
        history = {key: value for key, value in history.items() if value}
        if history:
            raise PairingError(
                "refusing to adopt unbound directories with generated history: "
                + "; ".join(f"{path}: {', '.join(items)}" for path, items in history.items())
                + f". {REPAIR_HINT}"
            )
        record = {
            "schema": BINDING_SCHEMA,
            "pairing_id": uuid.uuid4().hex,
            "case_id": str(case_id or "case"),
            "work_dir": work_norm,
            "output_dir": out_norm,
            "created_at": now_iso(),
        }
        wrote_work = False
        try:
            write_json(work_path, record)
            wrote_work = True
            write_json(out_path, record)
        except Exception:
            # Roll back only the file created by this failed transaction.  Existing
            # user files are never removed or used as an implicit repair mechanism.
            if wrote_work:
                try:
                    work_path.unlink()
                except OSError:
                    pass
            raise
        return record

    if work_exists != out_exists:
        raise PairingError(
            f"one-sided work/output binding (work binding={work_exists}, output binding={out_exists}); "
            f"work={work_norm}; output={out_norm}. {REPAIR_HINT}"
        )

    work_binding = read_json(work_path, default=None)
    out_binding = read_json(out_path, default=None)
    if not _valid_binding(work_binding) or not _valid_binding(out_binding):
        raise PairingError(
            f"binding file is missing required valid fields or is unreadable; expected {BINDING_NAME} "
            f"with schema, pairing_id, case_id, work_dir and output_dir in both directories. {REPAIR_HINT}"
        )
    expected_case = str(case_id) if case_id else None
    problems: list[str] = []
    for side, record in (("work", work_binding), ("output", out_binding)):
        if record.get("work_dir") != work_norm:
            problems.append(f"{side} binding work_dir={record.get('work_dir')!r}, actual={work_norm!r}")
        if record.get("output_dir") != out_norm:
            problems.append(f"{side} binding output_dir={record.get('output_dir')!r}, actual={out_norm!r}")
        if expected_case is not None and record.get("case_id") != expected_case:
            problems.append(f"{side} binding case_id={record.get('case_id')!r}, actual={expected_case!r}")
    if work_binding.get("pairing_id") != out_binding.get("pairing_id"):
        problems.append("pairing_id differs between work and output")
    if work_binding.get("case_id") != out_binding.get("case_id"):
        problems.append("case_id differs between work and output")
    if problems:
        raise PairingError("; ".join(problems) + f". {REPAIR_HINT}")
    return work_binding


# ---------------------------------------------------------------------------
# Build input fingerprint / no-op eligibility
# ---------------------------------------------------------------------------

_VOLATILE_JSON_KEYS = {"generated_at", "saved_at", "updated_at"}


def _stable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _stable(item) for key, item in value.items() if key not in _VOLATILE_JSON_KEYS}
    if isinstance(value, list):
        return [_stable(item) for item in value]
    return value


def _stable_hash(value: Any) -> str:
    import json

    return sha256_text(json.dumps(_stable(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def plan_fingerprint(plan: dict[str, Any]) -> str:
    """Capture the freshly converted plan, including profile-dependent edit mapping."""
    return _stable_hash(plan)


def _file_record(path: str | Path | None) -> dict[str, Any]:
    if not path:
        return {"path": None, "exists": False, "sha256": None}
    return {
        "path": normalized_path(path),
        "exists": Path(path).is_file(),
        "sha256": sha256_file(path),
    }


def build_fingerprint(
    *,
    deck_path: str | Path,
    brief: dict[str, Any],
    evidence_index: dict[str, Any],
    figure_index: dict[str, Any],
    script_dir: str | Path,
    pdf_source: str | Path | None,
    plan_sha256: str | None = None,
) -> dict[str, Any]:
    """Hash every current input channel used to decide a content rebuild.

    ``label`` and ``reason`` intentionally have no parameter here: changing only
    either annotation cannot force a content version.
    """
    scripts = Path(script_dir)
    code = [
        {"path": path.relative_to(scripts).as_posix(), "sha256": sha256_file(path)}
        for path in sorted(scripts.rglob("*.py"), key=lambda item: item.relative_to(scripts).as_posix())
        if path.is_file()
    ]
    sources = []
    for item in brief.get("sources") or []:
        if isinstance(item, dict) and item.get("path"):
            sources.append({"id": item.get("id"), "rel_path": item.get("rel_path"), **_file_record(item.get("path"))})
    figure_assets = []
    for item in figure_index.get("figures") or []:
        if isinstance(item, dict) and item.get("file"):
            figure_assets.append({"id": item.get("id"), **_file_record(item.get("file"))})
    # Resolver availability is an artifact-affecting configuration: installing or
    # removing LibreOffice must not be hidden by an unchanged-plan no-op.
    from . import core

    office = core.find_soffice()
    payload = {
        "schema": "build-input-fingerprint/v1",
        "deck": _file_record(deck_path),
        "converted_plan_sha256": plan_sha256,
        "brief_sha256": _stable_hash(brief),
        "evidence_index_sha256": _stable_hash(evidence_index),
        "figure_index_sha256": _stable_hash(figure_index),
        "code": code,
        "template": _file_record((brief.get("template") or {}).get("path")),
        "starting_deck": _file_record((brief.get("starting_deck") or {}).get("path")),
        "source_files": sources,
        "figure_assets": figure_assets,
        "configuration": {
            "pdf_source": _file_record(pdf_source),
            "budget_seconds": str(os.environ.get("SLIDESKILL_BUDGET_SECONDS") or 900),
            "office_bin": os.environ.get("OFFICE_BIN") or None,
            "soffice_bin": os.environ.get("SOFFICE_BIN") or None,
            "resolved_soffice": normalized_path(office) if office else None,
        },
        "runtime": {"python": list(sys.version_info[:3])},
    }
    fingerprint = _stable_hash(payload)
    return {"sha256": fingerprint, "payload": payload}


def stored_fingerprint(delivery: Any) -> str | None:
    if not isinstance(delivery, dict) or not isinstance(delivery.get("build"), dict):
        return None
    value = delivery["build"].get("input_fingerprint")
    return str(value) if value else None


def noop_eligibility(
    delivery: dict[str, Any],
    *,
    fingerprint: str,
    brief: dict[str, Any],
    work_dir: str | Path,
    output_dir: str | Path,
) -> tuple[bool, list[str]]:
    """Fail closed when the fingerprint matches but saved products are incomplete."""
    work = Path(work_dir)
    out = Path(output_dir)
    problems: list[str] = []
    if delivery.get("schema") != "delivery-state/v1":
        problems.append("delivery_state schema is missing or unsupported")
    if delivery.get("case_id") != brief.get("case_id"):
        problems.append("delivery_state case_id differs from the current brief")
    if stored_fingerprint(delivery) != fingerprint:
        return False, ["fingerprint differs; a content build is required"]

    paths = delivery.get("paths") or {}
    if not paths.get("work_dir") or normalized_path(paths["work_dir"]) != normalized_path(work):
        problems.append("delivery_state work_dir is absent or does not match this work directory")
    if not paths.get("output_dir") or normalized_path(paths["output_dir"]) != normalized_path(out):
        problems.append("delivery_state output_dir is absent or does not match this output directory")
    for field in ("brief", "plan", "validation_report", "render_report"):
        if not isinstance(delivery.get(field), dict):
            problems.append(f"delivery_state.{field} is missing or invalid")
    if isinstance(delivery.get("brief"), dict) and delivery.get("brief") != brief:
        problems.append("delivery_state.brief differs from the current case_brief.json")
    if not isinstance(delivery.get("finalized"), dict):
        problems.append("delivery_state.finalized is missing")

    pptx = out / "presentation.pptx"
    montage = out / "preview" / "montage.png"
    pptx_hash = sha256_file(pptx)
    montage_hash = sha256_file(montage)
    build = delivery.get("build") or {}
    finalized = delivery.get("finalized") or {}
    if not pptx_hash:
        problems.append("presentation.pptx is missing")
    if build.get("pptx_sha256") != pptx_hash:
        problems.append("delivery_state.build.pptx_sha256 does not match current bytes")
    if finalized.get("pptx_sha256") != pptx_hash:
        problems.append("delivery_state.finalized.pptx_sha256 does not match current bytes")
    if finalized.get("montage_sha256") != montage_hash:
        problems.append("delivery_state.finalized.montage_sha256 does not match current preview bytes")
    if not (out / "result.json").is_file() or not isinstance(read_json(out / "result.json", default=None), dict):
        problems.append("result.json is missing or unreadable")

    versions = read_json(out / "versions.json", default=None)
    items = versions.get("items") if isinstance(versions, dict) else None
    version = build.get("version")
    current = next((item for item in items or [] if item.get("version") == version), None)
    if not version or not isinstance(versions, dict) or versions.get("current") != version or current is None:
        problems.append("the delivery version is not the current indexed version")
    else:
        if current.get("pptx_sha256") != pptx_hash:
            problems.append("the current version snapshot hash differs from presentation.pptx")
        snapshot = out / str(current.get("pptx_rel") or "")
        if not snapshot.is_file() or sha256_file(snapshot) != pptx_hash:
            problems.append("the current version PPTX snapshot is missing or has different bytes")
        plan_snapshot = out / str(current.get("plan_file") or "")
        if not plan_snapshot.is_file() or sha256_file(plan_snapshot) != current.get("plan_sha256"):
            problems.append("the current version plan snapshot is missing or has different bytes")
    changes = read_json(out / "change_records.json", default=None)
    if not isinstance(changes, dict) or not changes.get("rounds"):
        problems.append("change_records.json has no completed build round")

    render = delivery.get("render_report") or {}
    export = render.get("export") or {}
    if export.get("ok"):
        pdf_info = render.get("pdf") or {}
        pdf_hash = sha256_file(out / "presentation.pdf")
        if not pdf_hash or pdf_hash != pdf_info.get("sha256"):
            problems.append("the recorded PDF export is missing or has different bytes")
        if build.get("montage_sha256") != montage_hash:
            problems.append("delivery_state.build.montage_sha256 does not match current preview bytes")
    return not problems, problems
