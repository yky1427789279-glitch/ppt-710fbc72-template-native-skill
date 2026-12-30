"""Independent re-render audit.

The delivered PDF and previews must be reproducible from the delivered PPTX. This module performs a
second, independent export into ``work/independent_audit/`` and compares it page by page with the
delivered artifacts: normalized visible text and, when Pillow is available, pixels within a
recorded tolerance. It never mutates the delivered files and never raises.
"""
from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from .core import exception, norm_text, now_iso, sha256_file, write_json
from . import render as render_mod

SCHEMA = "independent-audit/v1"
FILENAME = "independent_audit.json"
TEXT_RATIO_MIN = 0.99
PIXEL_DIFF_RATIO_MAX = 0.005
PIXEL_CHANNEL_TOLERANCE = 8


def _page_texts(pdf_path: Path) -> list[str]:
    info = render_mod.inspect_pdf(pdf_path)
    return [norm_text(page.get("text") or "") for page in (info.get("pages") or [])]


def _pixel_diff_ratio(first: Path, second: Path) -> dict[str, Any]:
    try:
        from PIL import Image, ImageChops
    except Exception as exc:  # pragma: no cover - optional dependency
        return {"status": "unavailable", "reason": f"Pillow unavailable: {exc}"}
    try:
        with Image.open(str(first)) as handle_a, Image.open(str(second)) as handle_b:
            if handle_a.size != handle_b.size:
                return {
                    "status": "size_mismatch",
                    "first_size": list(handle_a.size),
                    "second_size": list(handle_b.size),
                }
            diff = ImageChops.difference(handle_a.convert("RGB"), handle_b.convert("RGB"))
            channels = diff.split()
            merged = channels[0]
            for channel in channels[1:]:
                merged = ImageChops.lighter(merged, channel)
            mask = merged.point(lambda value: 255 if value > PIXEL_CHANNEL_TOLERANCE else 0)
            histogram = mask.histogram()
            differing = sum(histogram[1:])
            total = max(1, handle_a.size[0] * handle_a.size[1])
            return {
                "status": "compared",
                "diff_ratio": round(differing / total, 6),
                "differing_pixels": differing,
                "pixels": total,
            }
    except Exception as exc:  # noqa: BLE001
        return {"status": "unavailable", "reason": f"{type(exc).__name__}: {exc}"}


def run_independent_audit(
    *,
    pptx_path: str | Path,
    first_pdf: str | Path,
    first_preview_dir: str | Path,
    work_dir: str | Path,
    output_dir: str | Path,
    first_engine: str | None = None,
) -> dict[str, Any]:
    """Re-export the PPTX independently and compare it with the delivered PDF/previews."""
    pptx = Path(pptx_path)
    delivered_pdf = Path(first_pdf)
    delivered_previews = Path(first_preview_dir)
    work = Path(work_dir)
    out = Path(output_dir)
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "status": "unavailable",
        "reason": None,
        "thresholds": {
            "text_ratio_min": TEXT_RATIO_MIN,
            "pixel_diff_ratio_max": PIXEL_DIFF_RATIO_MAX,
            "pixel_channel_tolerance": PIXEL_CHANNEL_TOLERANCE,
        },
        "first": {"pdf": str(delivered_pdf), "engine": first_engine},
        "second": None,
        "pages": [],
        "summary": {},
        "exceptions": [],
    }
    if not pptx.is_file() or not delivered_pdf.is_file():
        payload["reason"] = "the delivered PPTX or PDF is missing"
        write_json(out / FILENAME, payload)
        return payload
    if first_engine and str(first_engine).startswith("external:"):
        payload["reason"] = "the delivered PDF came from an external renderer, so an independent LibreOffice export is not comparable"
        write_json(out / FILENAME, payload)
        return payload

    temp = work / "independent_audit"
    try:
        if temp.exists():
            import shutil

            shutil.rmtree(temp, ignore_errors=True)
        temp.mkdir(parents=True, exist_ok=True)
    except Exception as exc:  # noqa: BLE001
        payload["reason"] = f"could not prepare the audit directory: {exc}"
        write_json(out / FILENAME, payload)
        return payload

    second_pdf = temp / "presentation.pdf"
    export = render_mod.export_pdf(pptx, second_pdf, temp)
    if not export.get("ok"):
        payload["reason"] = "the independent export failed: " + "; ".join(
            str(item.get("code")) for item in (export.get("exceptions") or [])[:3]
        )
        payload["exceptions"].append(
            exception(
                "INDEPENDENT_EXPORT_FAILED",
                payload["reason"],
                severity="info",
                effect="No independent re-render comparison is available.",
                mitigation="Check the office renderer; the delivered artifacts are unchanged.",
                where="sslib.independent_audit",
            )
        )
        write_json(out / FILENAME, payload)
        return payload
    previews = render_mod.render_previews(second_pdf, temp / "preview")
    payload["second"] = {
        "pdf": str(second_pdf),
        "engine": export.get("engine"),
        "sha256": export.get("sha256"),
        "previews": previews.get("count"),
    }
    payload["first"]["sha256"] = sha256_file(delivered_pdf)
    payload["first"]["pptx_sha256"] = sha256_file(pptx)

    try:
        first_texts = _page_texts(delivered_pdf)
        second_texts = _page_texts(second_pdf)
    except Exception as exc:  # noqa: BLE001
        payload["reason"] = f"could not read the PDFs for comparison: {exc}"
        write_json(out / FILENAME, payload)
        return payload

    pages: list[dict[str, Any]] = []
    text_ok = 0
    pixel_ok = 0
    pixel_compared = 0
    worst_text = 1.0
    worst_pixel = 0.0
    count = max(len(first_texts), len(second_texts))
    for index in range(count):
        first_text = first_texts[index] if index < len(first_texts) else ""
        second_text = second_texts[index] if index < len(second_texts) else ""
        ratio = 1.0 if first_text == second_text else difflib.SequenceMatcher(None, first_text, second_text).ratio()
        worst_text = min(worst_text, ratio)
        text_status = "identical" if first_text == second_text else ("similar" if ratio >= TEXT_RATIO_MIN else "different")
        if text_status != "different":
            text_ok += 1
        entry: dict[str, Any] = {
            "page": index + 1,
            "text_status": text_status,
            "text_ratio": round(ratio, 6),
            "first_chars": len(first_text),
            "second_chars": len(second_text),
        }
        first_png = delivered_previews / f"slide-{index + 1:02d}.png"
        second_png = temp / "preview" / f"slide-{index + 1:02d}.png"
        if first_png.is_file() and second_png.is_file():
            pixel = _pixel_diff_ratio(first_png, second_png)
            entry["pixel"] = pixel
            if pixel.get("status") == "compared":
                pixel_compared += 1
                ratio_value = float(pixel.get("diff_ratio") or 0.0)
                worst_pixel = max(worst_pixel, ratio_value)
                if ratio_value <= PIXEL_DIFF_RATIO_MAX:
                    pixel_ok += 1
        else:
            entry["pixel"] = {"status": "unavailable", "reason": "preview PNG missing on one side"}
        pages.append(entry)

    payload["pages"] = pages
    payload["summary"] = {
        "pages": count,
        "text_ok": text_ok,
        "pixel_compared": pixel_compared,
        "pixel_ok": pixel_ok,
        "worst_text_ratio": round(worst_text, 6),
        "worst_pixel_diff_ratio": round(worst_pixel, 6),
    }
    text_all_ok = text_ok == count
    pixel_all_ok = pixel_ok == pixel_compared
    if text_all_ok and pixel_all_ok:
        payload["status"] = "pass"
    else:
        payload["status"] = "warn"
        payload["exceptions"].append(
            exception(
                "INDEPENDENT_RERENDER_MISMATCH",
                f"independent re-render differs: text_ok={text_ok}/{count}, pixel_ok={pixel_ok}/{pixel_compared}",
                severity="warning",
                effect="The delivered PDF/previews are not fully reproducible from the delivered PPTX.",
                mitigation="Inspect work/independent_audit/ and the delivered previews; rebuild if the difference is real.",
                where="sslib.independent_audit",
            )
        )
    payload["summary_note"] = (
        f"text {text_ok}/{count} pages, pixels {pixel_ok}/{pixel_compared} within tolerance"
        if pixel_compared
        else f"text {text_ok}/{count} pages"
    )
    write_json(out / FILENAME, payload)
    return payload
