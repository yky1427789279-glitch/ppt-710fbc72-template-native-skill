"""Render source PDF pages to PNG so the model can read the pages it quotes and crops.

`inspect` writes one PNG per source page plus a contact sheet under ``work/source_pages/``.
This is read-only navigation material: it never enters the evidence index, the plan, the deck
or ``result.json``. Every failure is recorded as an exception and never aborts ``inspect``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .core import exception, now_iso, write_json

try:  # PyMuPDF >= 1.24 first, legacy module name second
    try:
        import pymupdf as fitz  # type: ignore
    except Exception:  # pragma: no cover - depends on the installed distribution
        import fitz  # type: ignore
except Exception:  # pragma: no cover - optional dependency
    fitz = None  # type: ignore

SCHEMA = "source-pages/v1"
DEFAULT_DPI = 110
MAX_PAGES_PER_SOURCE = 80
MAX_TOTAL_PAGES = 160
CONTACT_SHEET_MAX = 24
CONTACT_COLUMNS = 4
THUMB_WIDTH = 300


def _safe_name(value: str) -> str:
    keep = [ch if (ch.isalnum() or ch in "-_.") else "-" for ch in str(value or "source")]
    return "".join(keep).strip("-") or "source"


def _contact_sheet(entries: list[dict[str, Any]], target: Path) -> dict[str, Any]:
    try:
        from PIL import Image, ImageDraw
    except Exception as exc:  # pragma: no cover - optional dependency
        return {"status": "unavailable", "reason": f"Pillow unavailable: {exc}", "path": None, "pages": 0}
    chosen = entries[:CONTACT_SHEET_MAX]
    if not chosen:
        return {"status": "unavailable", "reason": "no rendered pages", "path": None, "pages": 0}
    thumbs: list[tuple[dict[str, Any], Any]] = []
    for entry in chosen:
        try:
            with Image.open(entry["path"]) as handle:
                ratio = THUMB_WIDTH / max(1, handle.width)
                thumb = handle.convert("RGB").resize((THUMB_WIDTH, max(1, int(handle.height * ratio))))
            thumbs.append((entry, thumb))
        except Exception:
            continue
    if not thumbs:
        return {"status": "unavailable", "reason": "rendered pages could not be reopened", "path": None, "pages": 0}
    pad, label_h = 8, 18
    cell_w = THUMB_WIDTH + pad
    cell_h = max(thumb.height for _, thumb in thumbs) + label_h + pad
    rows = (len(thumbs) + CONTACT_COLUMNS - 1) // CONTACT_COLUMNS
    sheet = Image.new("RGB", (cell_w * CONTACT_COLUMNS + pad, cell_h * rows + pad), "white")
    draw = ImageDraw.Draw(sheet)
    for idx, (entry, thumb) in enumerate(thumbs):
        col, row = idx % CONTACT_COLUMNS, idx // CONTACT_COLUMNS
        x = pad + col * cell_w
        y = pad + row * cell_h
        draw.text((x, y), f"{entry['source_id']} p.{entry['page']}", fill="black")
        sheet.paste(thumb, (x, y + label_h))
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(target))
    return {"status": "available", "reason": None, "path": str(target), "pages": len(thumbs)}


def render_source_pages(brief: dict[str, Any], work_dir: str | Path, *, dpi: int = DEFAULT_DPI) -> dict[str, Any]:
    """Render every source PDF page and record the result. Never raises."""
    work = Path(work_dir)
    root = work / "source_pages"
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "generated_at": now_iso(),
        "dpi": dpi,
        "status": "unavailable",
        "reason": None,
        "sources": [],
        "pages": [],
        "contact_sheet": None,
        "exceptions": [],
    }
    pdf_sources = [
        source
        for source in (brief.get("sources") or [])
        if isinstance(source, dict) and source.get("kind") == "pdf"
    ]
    if not pdf_sources:
        payload["status"] = "not_applicable"
        payload["reason"] = "this case has no PDF source"
        write_json(work / "source_pages.json", payload)
        return payload
    if fitz is None:
        payload["reason"] = "PyMuPDF is unavailable, so source pages were not rendered"
        payload["exceptions"].append(
            exception(
                "SOURCE_PAGES_UNAVAILABLE",
                payload["reason"],
                severity="info",
                effect="The model cannot view rendered source pages; work/paper.txt and the extracted figure crops remain usable.",
                mitigation="Install PyMuPDF (pip install pymupdf) and rerun inspect.",
                where="sslib.source_pages.render_source_pages",
            )
        )
        write_json(work / "source_pages.json", payload)
        return payload

    entries: list[dict[str, Any]] = []
    total = 0
    for source in pdf_sources:
        sid = str(source.get("id") or "source")
        path = Path(str(source.get("path") or ""))
        record: dict[str, Any] = {
            "id": sid,
            "path": str(path),
            "pages": 0,
            "rendered": 0,
            "dir": None,
            "error": None,
        }
        try:
            if not path.is_file():
                raise FileNotFoundError(str(path))
            document = fitz.open(str(path))
            try:
                record["pages"] = int(document.page_count)
                target_dir = root / _safe_name(sid)
                target_dir.mkdir(parents=True, exist_ok=True)
                record["dir"] = str(target_dir)
                for index in range(record["pages"]):
                    if total >= MAX_TOTAL_PAGES or index >= MAX_PAGES_PER_SOURCE:
                        break
                    page = document.load_page(index)
                    pixmap = page.get_pixmap(dpi=dpi, alpha=False)
                    out = target_dir / f"page-{index + 1:02d}.png"
                    pixmap.save(str(out))
                    entries.append(
                        {
                            "source_id": sid,
                            "page": index + 1,
                            "path": str(out),
                            "width": int(pixmap.width),
                            "height": int(pixmap.height),
                        }
                    )
                    record["rendered"] += 1
                    total += 1
            finally:
                document.close()
        except Exception as exc:  # noqa: BLE001 - a source must never abort inspect
            record["error"] = f"{type(exc).__name__}: {exc}"
            payload["exceptions"].append(
                exception(
                    "SOURCE_PAGES_FAILED",
                    f"Could not render source pages for {path.name}: {record['error']}",
                    severity="warning",
                    effect="Source pages for this file are unavailable; use work/paper.txt and the extracted figure crops.",
                    mitigation="Check that the PDF is readable and rerun inspect.",
                    where=f"sslib.source_pages:{path.name}",
                )
            )
        payload["sources"].append(record)

    payload["pages"] = entries
    if entries:
        payload["status"] = "available"
        payload["contact_sheet"] = _contact_sheet(entries, root / "contact-sheet.png")
    else:
        payload["reason"] = "no source page could be rendered"
    write_json(work / "source_pages.json", payload)
    return payload


def brief_section(payload: dict[str, Any]) -> list[str]:
    """Markdown lines appended to ``work/brief.md``."""
    status = payload.get("status")
    if status != "available":
        return [
            "## Source page renders",
            f"- status: {status} ({payload.get('reason')}); read `work/paper.txt` and the figure crops instead.",
        ]
    lines = [
        "## Source page renders",
        f"- {len(payload.get('pages') or [])} page PNG(s) at {payload.get('dpi')} dpi in `work/source_pages/<source>/page-NN.png`; the index is `work/source_pages.json`.",
    ]
    sheet = payload.get("contact_sheet") or {}
    if sheet.get("status") == "available":
        lines.append(f"- contact sheet: `work/source_pages/contact-sheet.png` ({sheet.get('pages')} pages).")
    lines.append(
        "- Open the pages you quote or crop from before writing a locator, caption or bbox: a locator alone does not prove what the page shows."
    )
    return lines
