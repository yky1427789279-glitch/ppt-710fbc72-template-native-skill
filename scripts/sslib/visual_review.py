"""Optional hash-bound visual review for an already rendered delivery.

Mechanical/export checks determine whether the delivery itself is ok.  A visual
review record is independent honest metadata: a valid pass can be reported, an
unresolved visual error can still downgrade the delivery, but the absence of
image inspection never turns an otherwise valid delivery into partial.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .core import dedupe_exceptions, exception, now_iso, sha256_file, write_json

SCHEMA = "visual-review/v1"
STATE_SCHEMA = "visual-review-state/v1"
REVIEW_STATUSES = {"pass", "issues", "unavailable"}
VISUAL_EXCEPTION_PREFIX = "VISUAL_REVIEW_"
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _error(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _normalise_issues(raw: Any, actual_slides: list[int], errors: list[dict[str, str]]) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        errors.append(_error("VISUAL_REVIEW_ISSUES_INVALID", "issues must be a JSON array."))
        return []
    normalized: list[dict[str, Any]] = []
    for pos, item in enumerate(raw):
        if not isinstance(item, dict):
            errors.append(_error("VISUAL_REVIEW_ISSUE_INVALID", f"issues[{pos}] must be an object."))
            continue
        severity = str(item.get("severity") or "error").strip().lower()
        if severity == "warn":
            severity = "warning"
        if severity not in {"error", "warning", "info"}:
            errors.append(_error("VISUAL_REVIEW_ISSUE_INVALID", f"issues[{pos}].severity must be error, warning, or info."))
            continue
        resolved = item.get("resolved", False)
        if not isinstance(resolved, bool):
            errors.append(_error("VISUAL_REVIEW_ISSUE_INVALID", f"issues[{pos}].resolved must be true or false when supplied."))
            continue
        slide = item.get("slide")
        if slide is not None and (isinstance(slide, bool) or not isinstance(slide, int) or slide not in actual_slides):
            errors.append(_error("VISUAL_REVIEW_ISSUE_INVALID", f"issues[{pos}].slide must be an actual 1-based slide number or null."))
            continue
        message = str(item.get("message") or item.get("detail") or "").strip()
        code = str(item.get("code") or "visual_issue").strip()
        if not message:
            errors.append(_error("VISUAL_REVIEW_ISSUE_INVALID", f"issues[{pos}] needs a non-empty message/detail."))
            continue
        normalized.append(
            {
                "slide": slide,
                "severity": severity,
                "code": code,
                "message": message,
                "resolved": resolved,
            }
        )
    return normalized


def _normalise_reviewed_slides(raw: Any, actual_slides: list[int], errors: list[dict[str, str]]) -> list[int]:
    if not isinstance(raw, list):
        errors.append(_error("VISUAL_REVIEW_SLIDES_INVALID", "reviewed_slides must be a JSON array of 1-based integers."))
        return []
    if any(isinstance(v, bool) or not isinstance(v, int) for v in raw):
        errors.append(_error("VISUAL_REVIEW_SLIDES_INVALID", "reviewed_slides accepts integers only, not strings or booleans."))
        return []
    if len(set(raw)) != len(raw):
        errors.append(_error("VISUAL_REVIEW_SLIDES_INVALID", "reviewed_slides must not contain duplicates."))
    unexpected = sorted(set(raw) - set(actual_slides))
    if unexpected:
        errors.append(_error("VISUAL_REVIEW_SLIDES_INVALID", f"reviewed_slides contains non-existent pages: {unexpected}."))
    return sorted(set(v for v in raw if v in actual_slides))


def _write_template(
    work: Path,
    pptx: Path,
    montage: Path,
    pptx_sha256: str | None,
    montage_sha256: str | None,
    actual_slides: list[int],
    render_report: dict[str, Any],
) -> Path:
    preview_paths = list(((render_report or {}).get("previews") or {}).get("slides") or [])
    slide_previews = []
    for number in actual_slides:
        saved = preview_paths[number - 1] if number - 1 < len(preview_paths) else None
        expected = montage.parent / f"slide-{number:02d}.png"
        preview = Path(saved) if saved else expected
        slide_previews.append({"slide": number, "path": str(preview), "exists": preview.is_file()})
    template = {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "instructions": [
            "Copy this file to work/visual-review.json (or pass another path with review --review).",
            "Actually open and inspect preview/montage.png plus any pages needing closer inspection; this template is not evidence of inspection.",
            "Fill reviewer, status (pass/issues/unavailable), reviewed_slides, and issues. Keep both artifact hashes unchanged.",
            "pass requires every page listed in slides and no unresolved error. Use unavailable with a non-empty reason when no image-capable reviewer is available.",
            "Run scripts/ppt.py review; never hand-edit result.json to claim visual acceptance.",
        ],
        "pptx_path": str(pptx),
        "montage_path": str(montage),
        "pptx_sha256": pptx_sha256,
        "montage_sha256": montage_sha256,
        "slides": actual_slides,
        "slide_previews": slide_previews,
        "reviewer": None,
        "status": None,
        "reviewed_slides": [],
        "issues": [],
        "issue_shape": {
            "slide": "1-based slide number or null",
            "severity": "error | warning | info",
            "code": "short issue code",
            "message": "observed problem",
            "resolved": False,
        },
        "reason": None,
        "reviewed_at": None,
    }
    return write_json(work / "visual-review.template.json", template)


def evaluate_review(
    work_dir: str | Path,
    output_dir: str | Path,
    slide_count: int,
    *,
    review_path: str | Path | None = None,
    render_report: dict[str, Any] | None = None,
    write_template: bool = True,
) -> dict[str, Any]:
    """Validate a review against current bytes; do not infer inspection from images.

    ``slide_count`` must come from the final PPTX inspection, not from the review
    record. Missing records are pending; malformed/stale/incomplete-pass records
    are invalid. These are non-blocking metadata: only an explicit unresolved
    error issue downgrades mechanical delivery.
    """
    work = Path(work_dir)
    out = Path(output_dir)
    pptx = out / "presentation.pptx"
    montage = out / "preview" / "montage.png"
    record_path = Path(review_path) if review_path else work / "visual-review.json"
    actual_slides = list(range(1, max(0, int(slide_count)) + 1))
    pptx_hash = sha256_file(pptx)
    montage_hash = sha256_file(montage)
    state: dict[str, Any] = {
        "schema": STATE_SCHEMA,
        "generated_at": now_iso(),
        "status": "pending",
        "reason_code": "VISUAL_REVIEW_PENDING",
        "message": "No current visual-review record has been applied. Mechanical delivery is judged independently; inspect the montage and run the review command if image inspection is available.",
        "valid": False,
        "blocking": False,
        "required": False,
        "pptx_path": str(pptx),
        "montage_path": str(montage),
        "pptx_sha256": pptx_hash,
        "montage_sha256": montage_hash,
        "slide_count": len(actual_slides),
        "slides": actual_slides,
        "record_path": str(record_path),
        "record_sha256": sha256_file(record_path),
        "template_path": str(work / "visual-review.template.json"),
        "reviewer": None,
        "reviewed_slides": [],
        "issues": [],
        "unresolved_errors": [],
        "validation_errors": [],
        "record": None,
    }
    if montage_hash and write_template:
        _write_template(work, pptx, montage, pptx_hash, montage_hash, actual_slides, render_report or {})
    if not pptx_hash:
        state["message"] = "presentation.pptx is missing; visual review cannot be bound to a current deliverable."
    elif not montage_hash:
        state["message"] = "preview/montage.png is missing; visual review is pending and cannot be inferred from mechanical checks."

    if not record_path.is_file():
        return state

    try:
        with record_path.open("r", encoding="utf-8-sig") as handle:
            record = json.load(handle)
    except Exception as exc:
        state.update(
            status="invalid",
            reason_code="VISUAL_REVIEW_INVALID",
            message=f"Visual review JSON is unreadable: {type(exc).__name__}: {exc}",
            validation_errors=[_error("VISUAL_REVIEW_JSON_INVALID", str(exc))],
        )
        return state
    if not isinstance(record, dict):
        state.update(
            status="invalid",
            reason_code="VISUAL_REVIEW_INVALID",
            message="Visual review must be a JSON object.",
            validation_errors=[_error("VISUAL_REVIEW_SCHEMA_INVALID", "Root must be an object.")],
        )
        return state

    state["record"] = record
    state["record_sha256"] = sha256_file(record_path)
    errors: list[dict[str, str]] = []
    required_fields = ("pptx_sha256", "montage_sha256", "reviewer", "status", "reviewed_slides", "issues")
    for field in required_fields:
        if field not in record:
            errors.append(_error("VISUAL_REVIEW_FIELD_MISSING", f"Required field '{field}' is absent."))

    reviewer = record.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip():
        errors.append(_error("VISUAL_REVIEW_REVIEWER_MISSING", "reviewer must be a non-empty string identifying the actual reviewer/tool."))
        reviewer_text = None
    else:
        reviewer_text = reviewer.strip()
    state["reviewer"] = reviewer_text

    review_status = str(record.get("status") or "").strip().lower()
    if review_status not in REVIEW_STATUSES:
        errors.append(_error("VISUAL_REVIEW_STATUS_INVALID", "status must be exactly pass, issues, or unavailable."))

    supplied_pptx_hash = record.get("pptx_sha256")
    supplied_montage_hash = record.get("montage_sha256")
    if not isinstance(supplied_pptx_hash, str) or not _SHA256_RE.fullmatch(supplied_pptx_hash):
        errors.append(_error("VISUAL_REVIEW_PPTX_HASH_INVALID", "pptx_sha256 must be a 64-character SHA-256 hex string."))
    elif not pptx_hash or supplied_pptx_hash.lower() != pptx_hash:
        errors.append(_error("VISUAL_REVIEW_STALE_PPTX_HASH", "Review pptx_sha256 does not match the current presentation.pptx."))
    if not isinstance(supplied_montage_hash, str) or not _SHA256_RE.fullmatch(supplied_montage_hash):
        errors.append(_error("VISUAL_REVIEW_MONTAGE_HASH_INVALID", "montage_sha256 must be a 64-character SHA-256 hex string."))
    elif not montage_hash or supplied_montage_hash.lower() != montage_hash:
        errors.append(_error("VISUAL_REVIEW_STALE_MONTAGE_HASH", "Review montage_sha256 does not match the current preview/montage.png."))

    reviewed = _normalise_reviewed_slides(record.get("reviewed_slides"), actual_slides, errors)
    issues = _normalise_issues(record.get("issues"), actual_slides, errors)
    unresolved_errors = [item for item in issues if item["severity"] == "error" and not item["resolved"]]
    state["reviewed_slides"] = reviewed
    state["issues"] = issues
    state["unresolved_errors"] = unresolved_errors

    missing = sorted(set(actual_slides) - set(reviewed))
    if review_status == "pass":
        if missing or set(reviewed) != set(actual_slides):
            errors.append(
                _error(
                    "VISUAL_REVIEW_INCOMPLETE_PASS",
                    f"pass is forbidden unless every actual page was reviewed; missing={missing}, actual={actual_slides}, reviewed={reviewed}.",
                )
            )
        if unresolved_errors:
            errors.append(_error("VISUAL_REVIEW_PASS_WITH_ERROR", "pass is forbidden while an unresolved error issue remains."))
    if review_status == "unavailable":
        reason = str(record.get("reason") or "").strip()
        if not reason:
            errors.append(_error("VISUAL_REVIEW_REASON_MISSING", "unavailable requires a non-empty honest reason."))

    if errors:
        codes = [item["code"] for item in errors]
        state.update(
            status="invalid",
            reason_code="VISUAL_REVIEW_INVALID",
            message="Visual review rejected: " + "; ".join(f"{item['code']}: {item['message']}" for item in errors),
            valid=False,
            blocking=False,
            required=False,
            validation_errors=errors,
            error_codes=codes,
        )
        return state

    state["valid"] = True
    state["status"] = review_status
    state["error_codes"] = []
    if review_status == "pass":
        state.update(
            reason_code="VISUAL_REVIEW_PASS",
            message=f"Reviewer '{reviewer_text}' explicitly recorded pass for all {len(actual_slides)} actual slides with no unresolved error.",
            blocking=False,
        )
    elif review_status == "issues":
        if unresolved_errors:
            state.update(
                reason_code="VISUAL_REVIEW_ISSUES_ERROR",
                message=f"Visual review found {len(unresolved_errors)} unresolved error issue(s); delivery remains partial.",
                blocking=True,
            )
        elif missing:
            state.update(
                reason_code="VISUAL_REVIEW_INCOMPLETE",
                message=f"Visual review has no unresolved error but is incomplete; missing pages={missing}.",
                blocking=True,
            )
        else:
            unresolved = [item for item in issues if not item["resolved"]]
            state.update(
                reason_code="VISUAL_REVIEW_ISSUES",
                message=f"All pages reviewed; {len(unresolved)} non-error/resolved issue(s) are disclosed without blocking delivery.",
                blocking=False,
            )
    else:
        state.update(
            reason_code="VISUAL_REVIEW_UNAVAILABLE",
            message=f"{str(record.get('reason')).strip()} No visual pass is claimed.",
            blocking=False,
        )
    return state


def apply_to_result(
    result: dict[str, Any],
    visual: dict[str, Any],
    mechanical_status: str,
    mechanical_reason: str,
) -> dict[str, Any]:
    """Recompute root status from mechanical checks; visual review is optional metadata."""
    mechanical_status = str(mechanical_status or "partial")
    visual_blocking = bool(visual.get("blocking", False))
    if mechanical_status == "failed":
        root_status = "failed"
        mechanical_label = "MECHANICAL_ARTIFACT_FAILED"
    elif mechanical_status == "partial":
        root_status = "partial"
        mechanical_label = "MECHANICAL_CHECKS_FAILED"
    elif visual_blocking:
        root_status = "partial"
        mechanical_label = "MECHANICAL_CHECKS_PASSED"
    else:
        root_status = "ok"
        mechanical_label = "MECHANICAL_CHECKS_PASSED"

    visual_code = str(visual.get("reason_code") or "VISUAL_REVIEW_PENDING")
    result["mechanical_status"] = mechanical_status
    result["mechanical_status_reason"] = mechanical_reason
    result["visual_review"] = visual
    result["status"] = root_status
    result["status_reason"] = f"{mechanical_label}: {mechanical_reason}; {visual_code}: {visual.get('message') or ''}"

    mechanical_reasons = [
        str(c.get("id"))
        for c in (result.get("compliance_checks") or {}).get("checks", [])
        if c.get("status") == "fail" and c.get("id")
    ]
    visual_reasons = [visual_code] if visual_blocking and root_status == "partial" else []
    if visual_blocking and visual.get("error_codes") and root_status == "partial":
        visual_reasons.extend(str(code) for code in visual["error_codes"])
    result["partial_reasons"] = list(dict.fromkeys(mechanical_reasons + visual_reasons)) if root_status == "partial" else []

    # This result is always rebuilt by build/review. Remove any previously managed
    # visual exceptions before appending the freshly validated channel state.
    retained = [
        item for item in (result.get("exceptions") or [])
        if isinstance(item, dict) and not str(item.get("code") or "").startswith(VISUAL_EXCEPTION_PREFIX)
    ]
    if visual_code == "VISUAL_REVIEW_PENDING":
        retained.append(
            exception(
                "VISUAL_REVIEW_PENDING",
                str(visual.get("message") or "Visual review is pending."),
                severity="info",
                effect="Mechanical delivery can remain ok; no visual acceptance is claimed.",
                mitigation="If image inspection is available, inspect preview/montage.png, fill work/visual-review.json from the generated template, then run `ppt.py review`; otherwise retain this disclosed pending state.",
                where="visual_review",
            )
        )
    elif visual_code == "VISUAL_REVIEW_UNAVAILABLE":
        retained.append(
            exception(
                "VISUAL_REVIEW_UNAVAILABLE",
                str(visual.get("message") or "Visual inspection is unavailable."),
                severity="warning",
                effect="No visual acceptance is claimed; mechanical delivery remains separately judged.",
                mitigation="Have an image-capable reviewer inspect every page, or retain this honest unavailable state.",
                where="visual_review",
            )
        )
    elif visual.get("status") == "invalid":
        retained.append(
            exception(
                "VISUAL_REVIEW_INVALID",
                str(visual.get("message") or "Visual review is invalid."),
                severity="warning",
                effect="The review record is rejected; no visual pass is claimed, while mechanical delivery remains separate.",
                mitigation="Correct the review record using the current template hashes and complete page coverage, then rerun `ppt.py review`. Do not edit result.json.",
                where="visual_review",
            )
        )
    elif visual.get("status") == "issues":
        unresolved_errors = visual.get("unresolved_errors") or []
        retained.append(
            exception(
                "VISUAL_REVIEW_ISSUES",
                str(visual.get("message") or "Visual review recorded issues."),
                severity="error" if unresolved_errors else "warning",
                effect="Unresolved visual errors keep root status partial." if unresolved_errors else "Non-blocking/resolved observations are disclosed.",
                mitigation="Resolve the cited pages in deck.json and rebuild when needed; a resolved issue must reflect an actual subsequent inspection.",
                where="visual_review",
            )
        )
    result["exceptions"] = dedupe_exceptions(retained)

    human = result.get("human_review")
    if isinstance(human, dict):
        human["preview_hint"] = "Inspect preview/montage.png and slide PNGs, fill work/visual-review.json, then run `ppt.py review`; the hint itself is not visual approval."
        human["visual_review_status"] = visual.get("status")
        human["visual_review_reason_code"] = visual_code
    return result
