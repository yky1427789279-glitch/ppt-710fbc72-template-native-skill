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
| `CHART_UNSUPPORTED` / `chart_policy` fail | A slide contains a native PowerPoint `chart` payload, which the template-native renderer does not implement | Replace it with a registered original `figure` (still an image, with caption) or exact evidence-backed native `table` rows. Do not restore Studio, rename a picture as a native chart, or mark visual review passed to hide the mechanical failure. |
| `plan.table_selection_invalid` | `row_indices`/`max_rows` is empty, malformed, duplicated, out of range, or conflicting | Select existing 1-based source data rows with one explicit method, or remove both selectors to require the full table. |
| `number_evidence_suggestions` | One or more source units share the unmatched numeric token; each candidate has `evidence`, `locator`, and `quote`, but no citation was attached | Read the full context and compare subject, metric, method, dataset, conditions, and unit. Set the field's `source` explicitly only if the candidate supports the claim, then rerun. Do not attach the first token match mechanically. |
| PDF-spaced digit suggestion | Extraction may have split the number, but neither exact numeric matching nor meaning is established | It remains `status: unmatched`; inspect the original PDF and use an explicit verified locator or correct the claim. The builder does not add `number_exemptions`. |
| `numeric_audit` unmatched number | The token is absent from the explicitly cited evidence, even if candidates exist elsewhere | Correct/remove it, explicitly cite the semantically correct source and rerun, or deliver partial with human review. Generated plans/results are not evidence. `numbers_resolved` should remain empty for automatic processing. |
| `workorder_coverage` fail with `mapped`/`missing` | No explicit model completion assessment exists; an instruction tag, page position, or keep/update/remove action is only mechanical routing | Inspect the named slide and write top-level `instructions`. For `applied`, include non-empty `how`/`note` and target `slides`; otherwise retain an honest `partial`/`not_applicable` with a reason. Required non-applied states make the root result partial. |
| `workorder_coverage` fail with `partial`/`not_applicable` | The model explicitly recorded incomplete or inapplicable required work | Do not relabel it to obtain `ok`. Supply the missing work if supportable, or keep root `partial` and the instruction-specific reason in `unresolved`. |
| `workorder_coverage` fail with incomplete `applied` | The record lacks explicit assessment provenance, a non-empty explanation, or target pages | Complete the model-authored `status`, `how`/`note`, and `slides`. Mechanical mapping text cannot substitute for the model's explanation. |
| Locked-slide modification | Unauthorized edit | Make the entry `keep` or remove its changes. |
| `title_generic`, `thin_slide`, `notes_short` | Weak academic/page-level expression | Write a takeaway, add necessary evidence, or write the actual talk track. |
| `figure_caption_missing` / `figure_policy` warning | One or more planned images lacks a rendered caption | Add an independent source-backed caption to every figure object. |
| Planned figure/table absent | Final artifact does not contain the requested exhibit | Fix the asset/layout and rebuild; do not accept a text-only substitute as completed. |
| `TABLE_CELL_MISMATCH` / `TABLE_HEADER_CELL_MISMATCH` | A retained final native-table value differs from the planned registered/inline cell | Restore the exact source-backed value and rebuild. Finalize inspects the PPTX itself, so fixing only the plan or summary cannot pass. |
| `TABLE_UNDECLARED_TRUNCATION` / `TABLE_ROWS_MISSING` | A full required table lost rows; no explicit excerpt authorizes the reduction | Restore all source data rows. If an excerpt is truly intended, declare `row_indices` (or explicit first-N `max_rows`) and rebuild so only those selected rows are compared. |
| `TABLE_CAPTION_MISSING` / `TABLE_CAPTION_MISMATCH` | The planned table caption is absent or differs as a visible non-cell shape | Restore the caption independently of table-cell repair. Figure/table source captions remain subject to the existing edit/adapt preservation checks. |
| Actual inline table but empty/missing summary | Final artifact and result accounting diverged | Rerun current build/finalize; do not hand-edit `tables=[]`. Current results use `inline-slide-N`, caption and row/column metadata in `content_map` and `slides[].table_summaries`. |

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

## Work/output pairing, no-op and forced rebuild

Use one case-specific sibling pair (`/app/work` and `/app/output`, or matching local `WORK_DIR`/`OUTPUT_DIR`). Both sides carry the same `work_output_binding.json` with a random pairing ID, case ID and normalized absolute paths. Build/review check the binding and snapshot indexes before their first write. Never “repair” a mismatch by editing a binding to point at another directory.

| Symptom | Meaning | Recovery |
|---|---|---|
| `WORK_OUTPUT_MISMATCH` | Binding is missing/one-sided/malformed, its absolute work/output path or `case_id` differs, or an unbound legacy directory contains generated history | The command has refused the combination before writing. Use a new empty work/output pair, or keep one side and select a new empty counterpart. Preserve old files; `--rebuild` does not bypass pairing. |
| Repeated build adds an unexpected version | Raw plan/code/template/starting-deck/context/render configuration changed, or no complete fingerprinted delivery exists | Compare `delivery_state.build.input_fingerprint_detail` and the edited inputs. Annotation-only `--label`/`--reason` changes do not force content; an unchanged complete repeat should log `no-op`. |
| `DELIVERY_STATE_INCOMPLETE` | The fingerprint matches, but current PPTX/PDF/preview, delivery state, result, version snapshot or plan snapshot is missing/inconsistent | No old result is accepted as a fresh check. Restore consistent artifacts, or deliberately run `build --rebuild` to create a fresh render/version. Do not fabricate `delivery_state.json`. |
| `ORPHAN_VERSION_SNAPSHOT` | `output/versions/` contains a PPTX, plan snapshot or diff absent from the authoritative output version index | The file is preserved and excluded from valid delivery; do not auto-delete it or merely hide it in JSON. Choose a clean pair or explicitly reconcile the intended version history, then rerun. |
| `VERSION_INDEX_MISMATCH`, `VERSION_SNAPSHOT_MISSING`, `VERSION_SNAPSHOT_MISMATCH` or `CHANGE_RECORD_INDEX_MISMATCH` | Work/output mirrors diverge, an indexed snapshot is absent, or bytes differ from the index | Stop and inspect both indexes/artifacts. The pipeline refuses to pick a side, merge histories, or clean snapshots automatically. |
| Need a new render despite unchanged inputs | The safe unchanged-build path would otherwise keep the existing PPTX/PDF/PNGs and version | Run `build --rebuild`. This explicitly bypasses only no-op eligibility, never binding/index validation. |

A no-op still executes final mechanical checks and evaluates the current visual-review record; it is not permission to reuse a cached `ok`. A newly supplied valid review can therefore settle after a no-op while artifact hashes, versions and change rounds remain unchanged. Missing review remains non-blocking `VISUAL_REVIEW_PENDING`; mechanical checks independently determine root status, while a valid pass adds visual metadata.

## Visual review and final status

The core sequence is `inspect → build`; `review` is optional visual metadata. A clean build with root `ok`, `mechanical_status: ok`, `VISUAL_REVIEW_PENDING` is a valid finished mechanical delivery, not a failure. If image inspection is available, the montage/template hash and actual slide list must describe the current PPTX/render. Never hand-edit `result.json`, claim a page was viewed when it was not, or invent a reviewer.

| Symptom / visual state | Meaning | Recovery |
|---|---|---|
| `VISUAL_REVIEW_PENDING` | No valid current review record was applied; mechanical checks may already be `ok` | Open `preview/montage.png` and needed slide PNGs. Copy `work/visual-review.template.json` to `work/visual-review.json`, fill the real review, then run `ppt.py review`. Rebuilding solely to clear this state is wrong. |
| `VISUAL_REVIEW_STALE_PPTX_HASH` / `VISUAL_REVIEW_STALE_MONTAGE_HASH` | The record belongs to different artifact bytes | Inspect the current montage and create a new record from the current template. Do not copy an old pass forward. If the deck changed intentionally, build → inspect → review the new artifacts. |
| `VISUAL_REVIEW_INCOMPLETE_PASS` | A `pass` omits one or more actual final-PPTX pages or includes invalid coverage | Actually inspect every page and list all actual 1-based slide numbers. Otherwise use `issues`/`unavailable` honestly; never mark unseen pages as reviewed. |
| `VISUAL_REVIEW_REVIEWER_MISSING` | No accountable reviewer/attester was supplied | Supply the actual person or image-capable agent/tool. A reviewer string alone does not prove inspection. |
| `VISUAL_REVIEW_PASS_WITH_ERROR` | `pass` conflicts with an unresolved error issue | Fix and rebuild if the artifact changed, then inspect again; or record `issues` and retain partial. Do not mark the error resolved without resolution and re-inspection. |
| `VISUAL_REVIEW_ISSUES_ERROR` | A valid review found unresolved visual errors | Root stays `partial` even when `mechanical_status: ok`. Correct the named pages and repeat build → montage inspection → review, or disclose the partial delivery. |
| `VISUAL_REVIEW_UNAVAILABLE` | Image inspection was genuinely unavailable and the record includes a reason | No visual pass is claimed; mechanical delivery remains independently `ok` or `partial`. Use an image-capable reviewer when possible; do not turn unavailable into pass. |
| `VISUAL_REVIEW_INVALID` / JSON/schema error | Record malformed, required fields missing, or internally contradictory | Correct the review JSON, not `result.json`. Review exits non-zero and regenerates an honest partial result. |
| `MECHANICAL_CHECKS_FAILED` plus any visual state | Hard mechanical checks remain unresolved | Address the failed IDs first. Visual pass cannot hide plan, chart, table-cell/truncation, numeric, export, preservation, version, or other mechanical failures. Mechanical `ok` with no review is valid finished delivery with pending visual metadata. |
| `MECHANICAL_ARTIFACT_FAILED` | No readable current PPTX exists | Restore/build a valid deck before visual review. |

`review --review PATH` can select an alternate record. Every review reuses `work/delivery_state.json` and saved validation/render reports, recalculates final checks against current bytes, and rewrites result/report outputs only. It does not rewrite PPTX, rerender, or create version/change rounds. Verify artifact/version hashes when diagnosing unexpected mutation. Missing/invalid visual records are accepted as non-blocking metadata (review still returns zero when root is ok/partial); an explicit unresolved visual `error` keeps root `partial`. Existing edit/adapt preservation behavior remains mechanical and independent of visual acceptance.

## The six exception classes

Report each as a named exception with effect and mitigation; never hide one in prose.

| Class | Trigger | Required behaviour |
| --- | --- | --- |
| 图表无法提取 | a figure cannot be extracted, or the extracted bitmap is blank/unreadable | do not redraw or invent; use another verified exhibit or a source-backed native table, and record the gap |
| 公式为图片 | a formula exists only as an image | keep the image with its source caption; never typeset a guessed formula; say that the formula is an image |
| PDF 加密 | the source PDF is encrypted or text extraction fails | use only supplied evidence, state the gap, and do not invent content |
| 模板占位符不足 | the template has no suitable placeholder for the content | use the recorded fallback inside the template geometry and disclose it in `template-rule-map.json`; never build a parallel visual system |
| 字体缺失 | a declared font is absent from the export, including East-Asian substitution | report the substitution in `font_audit` and check line breaks and pagination in the exported PDF |
| 页数超限 | the workorder page count cannot hold the required content | keep the exact count, compress by excerpting with an explicit label, and disclose the excerpt; never silently drop required content |

## Preflight and 2.3.0 audits

| Symptom | Meaning | Recovery |
|---|---|---|
| `preflight: SPEC_PREFLIGHT_WARN` | The plan has a structural problem that will not fail the build but will weaken the deck | Read `work/preflight_report.json` → `next_actions`, fix `deck.json` in the same turn as the build. Preflight is advisory: it never blocks and always exits 0. |
| `preflight` lists `evidence_locators` / `numeric_sources` | A page or a numeric field carries no locator | Add the real `source` (page, section, figure/table label, filename or ≥14-character quote). Never invent a locator to silence the check. |
| `preflight` lists `registered_assets` | A referenced figure/table ID is not in `work/figure_index.json` | Use an ID from the index, or an inline native table with its own source. Do not rename an asset to make it resolve. |
| `preflight` lists `instruction_records` | A workorder instruction has no complete `applied` record | Inspect the slide and write the real `status`, `how`/`note` and `slides`. A `mapped` or `partial` record that is honest is better than a fake `applied`. |
| `batch_consistency` / `figure_geometry` warn | Title, footer, page-number rectangles, slide size, image aspect or minimum short side deviate | Read `geometry-report.json`. Fix the plan (fewer/fitted elements, correct layout) rather than editing the template geometry. |
| `font_size_floor` warn | A run is below the policy floor or a title exceeds the line limit | Shorten or reallocate the content. Do not lower the floor and do not rely on autofit shrinking below `assets/layout-policy.json`. |
| `contrast_policy` warn | A measured text/background pair is below its threshold | The renderer already darkens/lightens text colour to the policy ratio; a remaining warning means the pair is inherited from the template or from an untouched slide. Disclose it, or change the fill rather than the geometry. |
| `ea_font_substituted` (informational) | CJK glyphs in the exported PDF were rendered by a substituted font | Check line breaks, glyph widths and pagination in the exported PDF. The PPTX keeps the theme font names; this is disclosed in `font_audit.ea_substitution`. |
| `native_chart_inventory` warn | Native PowerPoint chart objects exist in the delivered deck | They are preserved from the starting deck and their data is not re-verified. Open the chart to confirm its data range, or replace it with a registered figure or a source-backed native table. A newly requested plan-level `chart` is different: it fails with `CHART_UNSUPPORTED`. |
| A `page-gold.json` check is `not_executed` | The rule could not be measured for that page (no object, no measured pair, no per-page data) | Read the `uncertainty` field of that check. Do not treat it as a pass, and do not hand-edit the gold standard. |

## Delivery priorities under time pressure

1. Satisfy explicit workorder and locked-slide constraints.
2. Preserve source-backed numbers, figures, tables, captions, and scope qualifiers.
3. Produce a valid editable PPTX and honest `result.json`.
4. Export PDF/previews, inspect the montage, perform one focused revision if needed, then write the hash-bound review and run `review`.
5. Deliver partial with exact mechanical/visual reasons rather than concealing unresolved checks or fabricating visual approval.

Never fabricate a value/curve/condition, use a generated plan as scientific evidence, crop away figure content, modify the template master/theme, or claim that a clean preview proves structural compliance.
