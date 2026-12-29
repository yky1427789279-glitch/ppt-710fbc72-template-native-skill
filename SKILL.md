---
name: weekly-skill
description: >-
  Migrate, adapt, or build an evidence-traceable academic PPTX on a supplied
  template from /input/case.json, paper, slide-workorder.json, and a starting deck
  when present. Primary use: template-constrained migration/adaptation of an existing
  deck; also paper-to-slides build and targeted edit. Use for 论文转PPT, 学术PPT模板适配,
  presentation.pptx, build/edit/adapt. Workflow: scripts/ppt.py inspect, write deck.json
  + build, then optional hash-bound review via scripts/ppt.py review.
---

# Academic slides with template and evidence fidelity

Use this Skill when the deliverable is an editable academic deck governed by a workorder and a supplied PPTX template or starting deck. The primary problem is **template-constrained academic deck migration/adaptation with page-level scientific provenance**; paper-to-slides build and targeted edit use the same plan/audit path. Do not use it for a paper review, a poster, or an unconstrained marketing deck.

The model reads the evidence and writes one `work/deck.json`. The scripts handle source indexing, template inheritance, native placeholders, text fitting, figure/table placement, numeric audit, rendering, and compliance. Do not write a one-off PPT renderer.

## Execution protocol (read this first)

The harness runs a bounded budget (typically 64 model requests, 900 s wall clock, 16k tokens per response). Spend it in this order and bank a complete deliverable before polishing:

1. `inspect` once. Read `work/brief.md` and `work/reading_pack.md`; view `work/layout-gallery.png` when image inspection is available.
2. Read only the pages that carry the methods, results, captions and limitations you will cite, then write `work/deck.json` in one pass. This is the expensive step; do not rewrite the plan repeatedly.
3. `preflight` (advisory, sub-second, always exits 0) and fix what it lists in the same turn as the build.
4. `build`. A complete, mechanically final deliverable now exists. Never spend the remaining budget before this point.
5. If image inspection is available, look at `output/preview/montage.png`, fill `work/visual-review.json`, then `review`. Otherwise leave the visual state pending; it is already disclosed and does not block delivery.

Circuit breakers: stop refining at **48 model requests or 700 s elapsed**, whichever comes first, and deliver the current complete state. Do not start a second plan or a second render after a breaker trips. Every deliverable path keeps exit code 0 and still writes `result.json`; `status: partial` with a specific reason always beats an unfinished deck.

## Non-negotiable rules

1. The workorder controls mode, language, exact/ranged slide count, locked slides, and requested edits.
2. The supplied template is authoritative. Keep its masters, layouts, theme, slide size, and placeholder relationships; never replace it with a custom visual system.
3. Read the source before writing claims. Every quantitative claim needs a locator; never invent a value, condition, baseline, or conclusion.
4. Preserve every source figure and table required by the task. Images retain aspect ratio and source identity; tables remain editable.
5. `status: partial` with a specific reason is required when a hard requirement remains unresolved. Never edit `result.json` to hide a failure.
6. Mechanical success is not visual acceptance. If an image-capable tool is available, view the montage and record a hash-bound review; never invent `pass`, reviewed pages, or a reviewer. If image inspection is unavailable, record `unavailable` with a reason. Mechanical/export checks determine root `status`; visual review is separate disclosed metadata, and only an explicit unresolved visual `error` downgrades root.
7. Keep one case in one bound `work`/`output` pair. Never mix a new work directory with an old output or vice versa. Let an unchanged complete build re-finalize safely; use `--rebuild` only when a new render/version is intentional.

Native PowerPoint `chart` payloads are outside the implemented renderer. Any such input must produce `CHART_UNSUPPORTED` and a non-OK mechanical/root result; never silently drop it or pass an image off as a native chart. An original registered chart **figure** remains supported as an aspect-fitted image with its source caption. Structured source values may instead be rendered as a native table. Native chart objects that already exist in a starting deck are preserved and disclosed by the warn-level `native_chart_inventory` check: their data range, axis scaling and series labels are not re-rendered or re-verified by this Skill.

## 1. Inspect once

Run from `/app`:

```bash
python3 /skills/weekly-skill/scripts/ppt.py inspect
```

Use the dedicated sibling pair `/app/work` + `/app/output` for one case. A new history-free pair receives matching `work_output_binding.json` files on both sides, containing a random `pairing_id`, `case_id`, and normalized absolute paths. Build/review validate this two-way binding before writing. `WORK_OUTPUT_MISMATCH` is a zero-write refusal, not something to repair by overwriting bindings or deleting old artifacts. For an unbound legacy directory with generated history, choose a new empty pair (or a new empty counterpart); `--rebuild` cannot bypass this guard.

Inputs normally include:

- `/input/case.json`, `/input/task.md`, `/input/material.json`;
- `/input/artifacts/slide-workorder.json`;
- `/input/target-template.pptx`;
- `/input/editing/starting-deck.pptx` or `/input/adaptation/starting-deck.pptx` when applicable;
- `/input/resources/` for papers, tables, and supplied images.

Read the printed brief and `work/brief.md`. They report the mode, slide count, workorder instructions, locked slides, template layouts, starting-deck titles, figure/table IDs, source outline, and time budget. Layout indices are global across masters; `M<n>:name` is the qualified selector.

If an image-capable tool is available, you may open `work/layout-gallery.png`; otherwise use the textual layout list/profile from `work/brief.md` and `template_profile.json`. The current implementation is explicitly a **structural wireframe, not an Office render or template visual preview**. Read each candidate's global index, `M<n>:name`, master identity, and placeholder type/rectangle; the wireframe scales the actual inspect-profile slide and placeholder EMU geometry and uses profiled theme colours. It does not show template artwork or prove visual quality. If the brief says `gallery unavailable`, read the reason in `work/layout-gallery.json` and use the existing textual layout list/profile; never claim to have viewed an image that was not produced.

`inspect` also writes:

- `work/reading_pack.md`: deterministic source navigation, not a prepared deck;
- `work/paper.txt`: page-marked source text when text extraction is available;
- `work/layout-gallery.png` when available, plus `work/layout-gallery.json` recording its wireframe nature or an explanatory unavailable status;
- evidence/figure indices and a contract-shaped `/app/output/result.json` skeleton.

Generated plans and result files are excluded from scientific evidence. A number copied only from `deck.json` is not supported. For a local fixture, use the explicit `--input`, `--work`, and `--output` arguments shown in `README.md`; create the work directory before copying `deck.json` into it.

## 2. Read and plan

Read `work/reading_pack.md`, then the relevant method, results, caption, and limitation pages in `work/paper.txt`. If image inspection is available, view the layout gallery before planning; otherwise use the textual profile and its recorded degradation reason. For edit/adapt, also inspect the starting-deck slide list and keep every slide unless removal is authorized.

Before allocating pages, determine:

- the research question and defensible main claim;
- the key figures/tables and their baselines or evaluation conditions;
- the evidence boundary: dataset, configuration, assumptions, and unresolved results;
- the exact page allocation and workorder-instruction mapping.

An `instruction` tag or workorder page position only creates a mechanical `mapped` candidate; it never becomes `applied` automatically. You must explicitly assess every instruction in top-level `instructions`. Use `"instructions":{"1":{"status":"applied","slides":[2],"note":"Slide 2 adds the requested comparison and states its evaluation condition"}}` only after inspecting that slide. `applied` requires a non-empty `how`/`note` and target `slides`; this records your assessment, not automatic semantic proof. An explicit dictionary without `status` remains `mapped`.

For a required instruction, `missing`, `mapped`, `partial`, and `not_applicable` all fail `workorder_coverage` and make the root result `partial`. If an item is absent—for example, the workorder requests a formal publication venue but the material provides none—do not invent it. Record `"instructions":{"1":{"status":"partial","note":"No formal venue in the supplied material"}}` and add `uncertainty`. Use `not_applicable` only for your explicit applicability judgment; it does not silently waive a required instruction.

Use claim-style titles rather than labels such as “Results”. Before finalizing the plan, perform the **ghost-deck test**: read only the ordered titles and verify that they reconstruct the question, method, primary evidence, boundary, and conclusion; a generic label such as “Results” fails this test unless a meaningful key supplies the takeaway. Keep one main idea per slide, normally no more than three concise bullets or four cards. Put detail and transitions in `notes`, not in crowded body text. Match the requested language.

For newly authored content, the renderer does not auto-shrink ordinary bullets below 14 pt, titles below 20 pt, card/step labels below 10 pt, or native-table text below 10 pt. The effective thresholds live in `assets/layout-policy.json` (schema `layout-policy/v1`); the effective floor is `max(template base size, policy floor)`, and a text colour is darkened or lightened only to reach the policy contrast ratio (4.5:1 body, 3.0:1 large text) — geometry is never changed to fix contrast. Small inherited styles are not an excuse to alter untouched locked pages, but any remaining overflow, undersized source style, or dense table must be disclosed and visually reviewed; shorten, reallocate, or explicitly excerpt instead of hiding the problem through unlimited shrinking.

## 3. Write `work/deck.json`

The complete field reference is `references/deck-schema.md`. This schematic example shows the surface, not a prepared case answer:

```json
{
  "slides": [
    {
      "role": "cover",
      "title": "Paper title",
      "subtitle": "Authors · venue",
      "notes": "Open with the research question and preview the evidence.",
      "source": "p.1"
    },
    {
      "role": "method",
      "title": "State the mechanism as a takeaway",
      "key": "One sentence explaining why the mechanism addresses the question.",
      "steps": [
        {"text": "First operation and its essential parameter", "source": "§3, p.3"},
        {"text": "Second operation and its essential parameter", "source": "§3, p.4"}
      ],
      "notes": "Explain the operations, what to inspect, and the transition.",
      "source": "§3, p.3",
      "instruction": 1
    },
    {
      "role": "result",
      "title": "State the supported result and its comparison",
      "figure": {
        "id": "FIG-S1-1",
        "caption": "Fig. 1 | Explain the plotted comparison and evaluation condition.",
        "source": "Fig. 1, p.5",
        "placement": "right"
      },
      "bullets": [
        {"text": "Interpret the result without exceeding its evidence scope", "source": "§4, p.5"}
      ],
      "notes": "Point to the relevant visual feature, state the baseline, then transition.",
      "source": "§4, p.5",
      "instruction": 2
    }
  ]
}
```

### Source locators

Use `p.4`, `Fig. 2`, `Table 1`, `§3.2`, a source filename, or a verbatim quote of at least 14 characters. Put `source` on each quantitative bullet, card, metric, figure, table, and callout. `support_quote` can narrow a key claim to a source sentence.

The builder never attaches a missing number's first global token match. `work/deck_conversion.json` may contain `number_evidence_suggestions` with candidate `evidence`, `locator`, and `quote`, while `numbers_resolved` stays empty and the number remains unmatched. Review the subject, metric, method, dataset, conditions, and unit; if a candidate is semantically correct, explicitly put its locator in that field's `source` and rerun `build`. Explicit page, section, filename/CSV, and evidence-ID locators continue to resolve normally.

PDF-spaced digits are also only suggestions and stay explicitly unmatched; parsing ambiguity cannot prove meaning or create an exemption. A number without a model-confirmed source fails `numeric_audit` and requires correction or documented partial delivery. User-authored, reasoned `number_exemptions`/`derived_numbers` remain separate explicit declarations, never builder-created exemptions.

### Native content structures

- `steps`: 2–4 method operations, rendered as editable cards or complete native bullets.
- `cards`: 2–4 titled explanations for gaps, comparisons, or limitations. Additional cards fall back to complete bullets rather than disappearing.
- `metrics`: exact source-backed cover values; they become native cover meta lines.
- `table`: a `DATA-…`/structured `TAB-…` ID, `{"id":"DATA-…","caption":"Table 1 | …","source":"results.csv"}`, or inline `headers`/`rows` with `source`; every form renders as an editable native table. Full rows are the default—there is no implicit seven-row cutoff. Use explicit `row_indices: [1, 3]` for selected 1-based source data rows, or `max_rows: N` for an intentional first-N excerpt.
- `figure`: one registered ID or an object with `id`, `caption`, `source`, and `placement`.
- The builder uses each content page's `source_anchor` as a visible source footer when the plan does not supply global footer text; keep `source_anchor` concise and accurate.
- `figures`: two or more registered figures, each with its own caption and source. The builder uses independent aspect-fitted cells in a native grid.
- `callout`: one concise source-backed comparison or boundary.
- `notes`: the actual talk track, including what to point at and the transition. Evidence quotations belong in `claim_source_map.json`, not newly generated spoken notes. A string is accepted; a structured object is also accepted with `transition`, `emphasis`, `backup`, and `limits` fields, which are joined in that order for PPTX notes, `speaker-notes.md`, and `result.json`.

For a two-figure comparison:

```json
"figures": [
  {"id": "FIG-S1-1", "caption": "Fig. 1 | Method overview.", "source": "Fig. 1, p.3"},
  {"id": "IMG-S2", "caption": "Supplied result | Evaluation condition.", "source": "p.5"}
]
```

Do not combine a multi-figure grid and a table on one slide. Use another slide when the evidence cannot remain readable. Do not redraw an image from pixels or infer values from a curve.

Finalize reopens the actual PPTX and compares every planned native table's retained headers, rows and cells, then checks its caption separately. A changed cell, missing full-table row, or changed caption fails `table_policy` even if the plan and summary still look correct. Explicit `row_indices`/`max_rows` selections are recorded and compared only against the selected source rows; unrelated source rows are not demanded. This does not permit silent truncation of a complete required table.

Actual final tables are summarized with stable IDs (`inline-slide-N` for inline tables), captions, row/data-row/column counts, headers and selection records in `content_map[].tables` and `result.slides[].table_summaries`; `result.slides[].tables` lists their IDs. `metrics.tables_used` counts actual final native tables and `table_policy` reports actual/planned/verified counts. An actual inline table with `tables=[]` is a failure to repair in the pipeline, not something to patch by hand in `result.json`.

### Template selection

Prefer `"layout": "auto"`. Explicit selectors may be a global numeric index, an exact layout name, or `M<n>:name`. The builder records the actual layout/master part names and placeholder bindings in `template_map.json`.

The gallery is one selection input alongside the content flow and textual profile—not an automatic beauty score and not a reason to force meaningless layout diversity. A structural wireframe never substitutes for the final evidence: confirm every actual slide→layout→master relationship in `template_map.json` and inspect the exported montage/full-size previews after build. The gallery stays in `work/`; do not insert it into the formal PPTX or cite it as scientific evidence in `result.json`.

A picture-capable layout is used only when its geometry supports the content flow. If an explicit selector is missing or rejected, the selected replacement and reason appear in the slide warnings and `template_map.json`; do not assume the request was applied. Picture placeholders are resized to the aspect-fitted source rectangle before insertion to avoid cropping. Filled picture/table placeholders are not removed as empty placeholders.

## 4. Edit and adapt without scope creep

Write only requested changes. Unmentioned slides remain in their original order unless `drop_unreferenced: true` is explicitly authorized. A title-only update retains body, figures, tables, captions, and notes.

```json
{
  "slides": [
    {"edit": {"slide": 2, "action": "update", "reason": "workorder [2]"},
     "title": "Revised claim title", "source": "p.3"},
    {"edit": {"slide": 4, "action": "keep"}},
    {"edit": {"slide": 6, "action": "remove", "reason": "explicitly authorized removal"}},
    {"role": "conclusion", "title": "Answer the opening question",
     "takeaways": [{"text": "Source-backed takeaway", "source": "p.6"}],
     "notes": "Close with the claim and its boundary.",
     "edit": {"action": "new", "after": 3}}
  ]
}
```

- `edit`: modify the starting deck in place. Locked and untouched slides must match in content, canonical XML/style, and relationships.
- `adapt`: rebuild every retained slide on the target template. Unmodified titles, paragraphs, notes, captions, image hashes, and native table rows are checked.
- `remove`: remove only an explicitly authorized source slide; it must not reappear as an unreferenced slide.
- `ops`: `set_title`, `replace_text`, `set_bullets`, `set_callout`, `set_notes`, `delete_shape`, `replace_picture`; see the schema.

## 4b. Preflight the plan before building

```bash
python3 /skills/weekly-skill/scripts/ppt.py preflight
```

Preflight validates `work/deck.json` against the case brief, the figure index and the template profile in well under a second and writes `work/preflight_report.json`. It checks deck parse, the requested slide count (exact or ranged), a title on every slide, a usable talk track, at least one source locator per slide, a locator on every numeric field, referenced figure/table IDs registered in `work/figure_index.json`, no slide mixing a multi-figure grid with a table, explicit layout selectors that resolve, and a complete `applied` record for every workorder instruction.

It is **advisory only**: it prints fix hints, always exits 0, never blocks a build and never changes `result.json` status. `build` runs it automatically when no report exists, so `result.json` always carries a `preflight` block.

## 5. Build, look, then review (three stages)

The delivery loop is **inspect → preflight → build → optional visual review**. `build` performs plan conversion, PPTX construction, PDF/PNG rendering, and mechanical final checks. It also saves JSON-serializable `work/delivery_state.json`, so a later review never needs an in-memory deck object.

```bash
python3 /skills/weekly-skill/scripts/ppt.py build
```

The command writes to `/app/output`:

- `presentation.pptx` and, when LibreOffice is available, `presentation.pdf`;
- `preview/montage.png` and `preview/slide-NN.png`;
- `result.json`, `claim_source_map.json`, `plan.json`;
- `template_map.json`, `change_records.json`, `time_record.json`, and version records.

A repeated `build` is a safe **no-op/re-finalize** when the raw plan, code, template/starting-deck bytes, evidence/assets, and artifact-affecting configuration are unchanged and the saved delivery/artifacts are complete. It keeps the existing PPTX/PDF/PNG bytes, versions, diffs, and change rounds; `--label`/`--reason` alone do not force a version. It still reopens the current artifact and reruns final checks, including the newest `work/visual-review.json`: missing review stays pending metadata while mechanical checks may still make the result `ok`. If matching inputs have inconsistent saved state, `DELIVERY_STATE_INCOMPLETE` fails closed rather than reusing an old result. Use `python3 /skills/weekly-skill/scripts/ppt.py build --rebuild` to force a genuine rerender/new version despite an unchanged fingerprint. Unindexed PPTX/plan/diff artifacts under `output/versions/` are rejected, never silently listed or cleaned.

When a montage exists and no valid current review has been applied, `build` also writes `work/visual-review.template.json`. It contains the **actual** current `pptx_sha256` and `montage_sha256`, the actual `slides` list, per-slide preview paths, and empty fields for `reviewer`, `status`, `reviewed_slides`, and `issues`.

**Root `status` is determined by mechanical/export checks, not by whether image inspection was possible.** A clean build with `VISUAL_REVIEW_PENDING` is `ok` for mechanical delivery and explicitly states that no visual pass is claimed. Mechanical failures remain `partial` with `MECHANICAL_CHECKS_FAILED` and the failed check IDs. Never write a fake pass to remove the pending metadata.

If image inspection is available, open `preview/montage.png`. Check every actual page for clipping, empty pages, tiny figures, cropped axes/legends, missing captions, table readability, text wrapping, and overlap; open full-size slide PNGs where the montage is insufficient. Also inspect `result.json` and `template_map.json`. Then copy the template to `work/visual-review.json` and fill it from the inspection:

```json
{
  "schema": "visual-review/v1",
  "pptx_sha256": "<copy the actual template hash>",
  "montage_sha256": "<copy the actual template hash>",
  "reviewer": "actual person or image-capable agent/tool",
  "status": "pass",
  "reviewed_slides": [1, 2, 3],
  "issues": [
    {"slide": 2, "severity": "warning", "code": "small_axis_labels", "message": "Observed, but still legible at full size", "resolved": false}
  ],
  "reason": null,
  "reviewed_at": "optional ISO-8601 timestamp"
}
```

- `pass` is valid only with every actual page in `reviewed_slides`, both current hashes, a non-empty reviewer, and no unresolved `error` issue. Warnings may be disclosed without blocking.
- `issues` records observed problems. Any unresolved `error` records `VISUAL_REVIEW_ISSUES_ERROR` and keeps root `partial`; a non-error or resolved observation is disclosed without blocking.
- If image inspection is impossible, use `status: "unavailable"`, `reviewed_slides: []`, `issues: []`, a real reviewer/attester, and a non-empty `reason`. This produces `VISUAL_REVIEW_UNAVAILABLE` as honest metadata; it is not a pass and does not by itself downgrade mechanical delivery.
- Stale hashes, missing reviewer, malformed records, and a pass that omits pages or hides an unresolved error are rejected as `VISUAL_REVIEW_INVALID`; no visual pass is claimed and mechanical delivery remains separately judged.

Finally run the lightweight third command:

```bash
python3 /skills/weekly-skill/scripts/ppt.py review
# or: python3 /skills/weekly-skill/scripts/ppt.py review --review /path/to/visual-review.json
```

`review` reads `work/delivery_state.json`, the saved validation/render reports, and the review record; it reruns necessary final checks against current artifact bytes and regenerates `result.json`. It **does not rebuild or rewrite the PPTX, rerender PDF/PNGs, or add a version/change round**. Root `status`, `mechanical_status`, and `visual_review` are recomputed by this command—hand-editing `result.json` is neither a review nor a way to pass. Missing/invalid records are accepted as non-blocking metadata with a clear reason; an explicit unresolved visual error keeps root `partial`. If artifacts need changes, edit `deck.json` and run a new `build`, then inspect and review the new hashes.

Build also exports deterministic review sidecars under `/app/output`: `evidence-map.json` and `evidence-map.md` (page/claim locators and extracts), `speaker-notes.md`, `verification.json` (actual PPTX/PDF and mechanical checks), and `template-verification.json` (template inheritance and readback bindings). They are derived from the final artifacts and do not replace `result.json` or the visual review.

## 6. Honest degradation

- Missing LibreOffice: keep the editable PPTX and report missing PDF/previews as partial. Without a montage, do not claim visual approval.
- No image-capable reviewer: after a montage exists, submit a hash-bound `unavailable` record with a reason through `ppt.py review`; no visual pass is implied and mechanical delivery remains separately reported.
- Scanned/encrypted PDF or unavailable figure extraction: use only supplied evidence, state the gap, and do not invent or redraw content.
- Missing planned figure/table, native `chart` input (`CHART_UNSUPPORTED`), final table-cell/caption mismatch or undeclared truncation, unsupported number, broken placeholder inheritance, visible zero-sized content, edit-scope loss, or export/text-fidelity failure: correct the plan/artifact or deliver partial with the reported reason. Mechanical failure and `VISUAL_REVIEW_PENDING` are different states; never use a fabricated visual pass for either.
- The build records byte hashes for template-owned masters/layouts/theme/notesMaster and fails `template_inheritance` if any reference part is missing or changed; new notesMaster/theme parts created for output are allowed and listed separately.
- Missing template: the fallback is explicit and recorded; it is not represented as inheritance from a supplied template.
- Near the time limit: preserve the PPTX and honest result rather than starting another broad rewrite.
- Uncertainty is reported in three classes, prefixed in `uncertainty` and structured in `uncertainty_detail`: `[material_missing]` (the case did not supply it), `[cannot_judge]` (the evidence or the tool cannot settle it), `[run_failed]` (a step failed). `missing_information` lists what the case never supplied, such as a time budget or a starting deck.

## 7. What `result.json` carries (verifiability contract)

Beyond the case's own `output_contract` fields, the result is self-verifying: a reader who never opens the PPTX can still check it.

| Field | What it answers |
| --- | --- |
| `slides[]` | per page: role, layout/master part, source anchor, evidence ids, narrative role, `must_have`, and an `acceptance` list of rule / threshold / acceptable range / actual / status |
| `page_gold_standard` (+ `page-gold.json`) | the per-page gold standard: what must be on the page, which locator proves it, and the measured value with its acceptable range |
| `ghost_deck` (+ `ghost_deck.md`) | the ordered titles alone, for the ghost-deck test |
| `template_rule_map[]` | per slide: the template layout, placeholders and theme that were offered, what was applied (bindings, fallbacks, autofit, warnings), and why |
| `font_color_layout_mapping` | template fonts/colours/layout → applied fonts, floors, measured contrast minimum, geometry consistency, and the rationale |
| `geometry_report` (+ `geometry-report.json`) | batch consistency: title/footer/page-number rectangles, slide size, placeholder residue, image aspect, font ladder, contrast pairs |
| `font_audit`, `contrast_audit` | declared versus PDF-embedded fonts (including East-Asian substitution) and every measured contrast pair |
| `layout_policy`, `layout_policy_version` | the effective thresholds from `assets/layout-policy.json` |
| `element_coverage` | the six task elements (论文主线 / 页结构 / 图表引用 / 讲解逻辑 / 模板约束 / 导出渲染) with status and evidence pointers |
| `preflight` | the advisory plan-preflight summary |
| `uncertainty`, `uncertainty_detail`, `missing_information` | the three required uncertainty classes and what the case did not supply |
| `output_contract`, `null_reasons`, `contract_field_sources` | a mirror of every contract field with its source; a null always carries a reason |

Subjective judgments (title wording, narrative order, layout choice) are reported as judgments, with the reference answer, its locator, an acceptable range and the residual uncertainty. Numeric judgments (font sizes, contrast ratios, geometry deviation, numeric tokens) are re-checkable against a threshold, a log and a version. All of these checks are warn-level and never change root status.

## 8. The six exception classes

Report each as a named exception with effect and mitigation; never hide one in prose.

| Class | Trigger | Required behaviour |
| --- | --- | --- |
| 图表无法提取 | a figure cannot be extracted, or the extracted bitmap is blank/unreadable | do not redraw or invent; use another verified exhibit or a source-backed native table, and record the gap |
| 公式为图片 | a formula exists only as an image | keep the image with its source caption; never typeset a guessed formula; say that the formula is an image |
| PDF 加密 | the source PDF is encrypted or text extraction fails | use only supplied evidence, state the gap, and do not invent content |
| 模板占位符不足 | the template has no suitable placeholder for the content | use the recorded fallback inside the template geometry and disclose it in `template_rule_map`; never build a parallel visual system |
| 字体缺失 | a declared font is absent from the export, including East-Asian substitution | report the substitution in `font_audit` and check line breaks and pagination in the exported PDF |
| 页数超限 | the workorder page count cannot hold the required content | keep the exact count, compress by excerpting with an explicit label, and disclose the excerpt; never silently drop required content |

Read `references/story-and-layout.md` for narrative and CJK/layout judgment, `references/failure-playbook.md` for symptom-specific recovery, and `references/result-contract.md` for the full result field contract.
