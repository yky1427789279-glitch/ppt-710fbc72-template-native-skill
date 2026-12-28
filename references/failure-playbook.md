# Failure playbook

A parseable plan is built even when advisory validation finds problems, so an editable artifact and honest report remain available. Invalid JSON, missing required libraries, or an unreadable PPTX can still prevent construction. Never hide a hard failure by editing `result.json`.

## Inputs and environment

| Symptom | Cause | Recovery |
|---|---|---|
| `PDF_TEXT_EMPTY` or very few evidence units | Scanned/image-only PDF | Use supplied OCR text, tables, images, and notes when available. State the gap in `uncertainty`; do not invent paper content. |
| No extracted `FIG-…` assets | Vector/unsupported graphics or caption detection failed | Cite the source page and use verified text/table evidence. Do not redraw from memory or pixels. |
| Figure ID exists but file is missing/blank | Extraction failure or near-uniform raster | Omit that image, use another verified asset or source-backed text/table, and record the exception. |
| No starting deck for edit/adapt | Required input absent | Check `editing/` and `adaptation/`; pass `--starting-deck PATH` when appropriate. Otherwise report the blocker rather than claiming an edit. |
| No workorder | Optional artifact absent | Follow `case.json` and `task.md`; record inferred mode/count in `uncertainty`. |
| Wrong template/deck selected | Ambiguous candidates | Re-run `inspect --template PATH` or `--starting-deck PATH`. |
| `python-pptx`, PyMuPDF, or Pillow missing | Dependency unavailable | Install the documented dependency when authorized, or report that PPTX construction is blocked. |
| LibreOffice missing | PDF renderer unavailable | Deliver the PPTX with `status: partial` and `EXPORT_TOOL_MISSING`; do not hand-write a PDF and call it an export. |
| LibreOffice profile lock/conversion failure | Renderer/process issue | Retry only after checking the render error. Preserve the PPTX and report persistent failure. |
| CJK font substitution | Runtime font unavailable | Keep the template theme, inspect the render, and disclose material substitution. |

## Plan and evidence

| Message/check | Meaning | Recovery |
|---|---|---|
| Invalid JSON / no `slides` list | Plan cannot be parsed | Fix the JSON and rerun. |
| `slide_count_mismatch` / out of range | Effective retained/new/removed count violates the workorder | Change the actual page allocation; do not pad with empty slides. |
| Unmatched source locator | Locator did not resolve to scientific evidence | Use `p.N`, `Fig. N`, `Table N`, `§N`, a filename, or a verbatim source quote. |
| Unknown figure/table ID | ID absent from the inspected asset index | Use an ID from `brief.md`; do not invent an asset. |
| Evidence auto-resolved | A number was found elsewhere in the scientific source | Prefer correcting the explicit locator; inspect the added source before delivery. |
| `numeric_audit` unmatched number | Number absent from all scientific sources | Correct/remove it or deliver partial with human review. Generated plans/results are not evidence. |
| `workorder_coverage` partial/fail | Instruction unmapped or inadequately addressed | Modify the named slide or record a specific applicable limitation. |
| Locked-slide modification | Unauthorized edit | Make the entry `keep` or remove its changes. |
| `title_generic`, `thin_slide`, `notes_short` | Weak academic/page-level expression | Write a takeaway, add necessary evidence, or write the actual talk track. |
| `figure_caption_missing` / `figure_policy` warning | One or more planned images lacks a rendered caption | Add an independent source-backed caption to every figure object. |
| Planned figure/table absent | Final artifact does not contain the requested exhibit | Fix the asset/layout and rebuild; do not accept a text-only substitute as completed. |

## Template and layout

| Check | Meaning | Recovery |
|---|---|---|
| `template_inheritance` fail | Final master/theme/slide size differs from the reference | Rebuild from the supplied template; do not restyle it. |
| `placeholder_inheritance` fail | Placeholder type/index is absent from the slide's actual layout | Select the correct global/qualified layout and rebuild. |
| Visible shape has zero width/height | Inherited geometry was partially materialized or corrupted | Write back all four geometry values when resizing a placeholder; the final check blocks silent delivery. |
| Fallback recorded in `template_map.json` | Layout lacked a required native placeholder | Inspect the page and choose a compatible layout when possible; retain the recorded fallback otherwise. |
| Text autofit/overflow warning | Content exceeds the usable region | Remove repetition, shorten prose, rebalance figure/text, or split only within the authorized page count. |
| Cropped picture | Picture insertion or retained crop changed the source view | Use aspect-fitted insertion and zero crop; verify axes and legends in the PNG. |
| Small figure/low PPI | Exhibit is not legible at its placed size | Give it a dedicated page or a larger cell; do not stretch it out of aspect ratio. |
| `render_text_fidelity` / `render_overflow_clipping` | Exported PDF lost text or contains clipped/blank content | Inspect the named PNG, correct the plan/geometry, and rerender. |

## Edit and adapt

| Check | Meaning | Recovery |
|---|---|---|
| `edit_scope_preservation` fail in edit | Locked/untouched content, XML/style, or relationships changed | Start again from the source deck and apply only authorized operations. |
| `edit_scope_preservation` fail in adapt | Source title, paragraph, notes, caption, image, or native table row was lost | Restore the unmodified content or mark the affected change explicitly and explain it. |
| Removed slide reappears | Plan/retention logic conflict | Keep the explicit `remove` entry and verify the final source-slide mapping; it must report `srcN:removed`. |
| Source contains figure and table | Current native layout supports one exhibit flow | Put them on separate authorized pages or retain partial with a specific review item; do not silently drop the table. |

## Delivery priorities under time pressure

1. Satisfy explicit workorder and locked-slide constraints.
2. Preserve source-backed numbers, figures, tables, captions, and scope qualifiers.
3. Produce a valid editable PPTX and honest `result.json`.
4. Export PDF/previews and perform one focused visual/structural revision.
5. Deliver partial with exact reasons rather than concealing unresolved hard checks.

Never fabricate a value/curve/condition, use a generated plan as scientific evidence, crop away figure content, modify the template master/theme, or claim that a clean preview proves structural compliance.
