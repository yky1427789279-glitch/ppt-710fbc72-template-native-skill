---
name: weekly-skill
description: >-
  Adapt or build an editable academic PPTX on a supplied template from /input/case.json, a paper,
  slide-workorder.json and an optional starting deck: template-native masters/layouts/placeholders,
  page-level evidence locators, real source figures, editable native tables, speaker notes, PDF/PNG
  export and a hash-bound visual review. Use for 论文转PPT, 学术PPT模板适配, presentation.pptx,
  build/edit/adapt. Not for a paper review, a poster, or a deck with no template to honour.
---

# Template-native academic deck

The scripts do the mechanical work — source indexing, template inheritance, native placeholders,
explicit text fitting, figure/table placement, numeric audit, export and the compliance ledger.
You do the reading, the storyline, the claim-style pages and the talk track.

```text
inspect  ──▶ brief.md · reading_pack.md · paper.txt · source_pages/ · deck.template.json
   │  you write work/deck.json
preflight ──▶ preflight_report.json                      (advisory, never blocks)
build    ──▶ presentation.pptx · presentation.pdf · preview/*.png · result.json + sidecars
   │  you open every preview page
review   ──▶ hash-bound visual review + recomputed result.json
```

## Hard rules

1. One case per bound `/app/work` + `/app/output` pair; never write to `/input`. `WORK_OUTPUT_MISMATCH` is a zero-write refusal — use a new empty pair instead of repairing bindings.
2. The supplied template is the package base. Masters, layouts, theme, slide size and placeholder relationships stay byte-identical; never rebuild on a default presentation and never paste a background image as a "template".
3. The fixed brief wins: slide count, language, audience, duration, locked slides and requested edits come from the workorder. Never add or drop slides to fit text; fix density by trimming prose, splitting content or choosing another real layout.
4. No fabricated science. Every quantitative claim carries a locator that resolves to real source text, and every displayed number occurs in the evidence that page cites. Figures come from a registered source figure or a real PDF page region; tables stay editable.
5. No silent shrinkage. Text is fitted explicitly down to the policy floors; unresolved overflow is disclosed, never hidden behind AutoFit.
6. Honest status. `partial` with a specific reason always beats an unfinished deck. Never hand-edit `result.json`, never invent a reviewed page, a reviewer or a pass.
7. Native PowerPoint `chart` payloads are unsupported: a non-null `chart` yields `CHART_UNSUPPORTED` and a non-OK delivery. Use a registered chart figure (an image with its own caption) or exact source-backed table values.
8. In `edit`/`adapt`, write only what the workorder requests. Unmentioned slides stay in source order; locked slides stay identical in content, style and relationships.

## Workflow

1. **Inspect once.**

   ```bash
   python3 /skills/weekly-skill/scripts/ppt.py inspect
   ```

   Read `work/brief.md`: mode, slide count, workorder instructions, locked slides, layouts, figure/table ids, source outline, time budget. Then read `work/reading_pack.md` and the method, results, caption and limitation pages of `work/paper.txt`. Open `work/source_pages/contact-sheet.png`, then the individual `work/source_pages/<source>/page-NN.png` for every page you quote or crop — a locator proves where a passage is, not what the page shows. `work/layout-gallery.png` is a structural wireframe, not an Office render: use it with the textual profile, then confirm the real bindings in `template_map.json` after build.

2. **Plan the story.** Fix the research question, the defensible main claim, the key exhibits with their baselines or conditions, and the evidence boundary. Titles are claim-style takeaways: reading only the ordered titles must reconstruct question → method → primary evidence → boundary → conclusion.

3. **Write `work/deck.json` in one pass.** Start from `work/deck.template.json` (page slots, instruction markers, lock markers, figure/table candidates) and replace every `_todo`. Field contract: `references/deck-schema.md`; machine-readable: `assets/deck.schema.json`. The rules that actually fail builds are in **Content rules**.

4. **Preflight (advisory, sub-second).**

   ```bash
   python3 /skills/weekly-skill/scripts/ppt.py preflight
   ```

   It prints fix hints for slide count, titles, talk tracks, per-field locators, unknown figure/table ids, mixed exhibits, layout selectors, locked slides and incomplete instruction records. It never blocks a build and never changes status.

5. **Build.**

   ```bash
   python3 /skills/weekly-skill/scripts/ppt.py build
   ```

   One pass converts the plan, renders the PPTX on the real template, exports PDF plus `preview/montage.png` and `preview/slide-NN.png`, runs an independent second export to confirm the delivered PDF and previews are reproducible from the delivered PPTX, and writes `result.json` with the evidence sidecars. An unchanged complete build is a safe no-op that re-finalizes; use `--rebuild` only for an intentional new render and `--pdf-source PATH` to adopt a PDF from the runtime's own office renderer when LibreOffice is missing. A complete, mechanically final deliverable now exists — polish only after that.

6. **Open every page.** Inspect `preview/montage.png` and, where it is insufficient, the full-size slide PNGs: clipping, blank pages, tiny or cropped figures, missing captions, table readability, wrapping, overlap, footer and page numbers, CJK/math glyphs. Also read `result.json` and `template_map.json`.

7. **Review.** Copy `work/visual-review.template.json` to `work/visual-review.json`, fill it from the inspection with the current hashes, then

   ```bash
   python3 /skills/weekly-skill/scripts/ppt.py review
   ```

   `review` reruns the final checks against current artifact bytes and rewrites `result.json`; it never rebuilds, rerenders or adds a version. If artifacts must change, edit `deck.json`, build again, and review the new hashes.

## Content rules

| Rule | Requirement |
|---|---|
| Locators | `p.4`, `Fig. 2`, `Table 1`, `§3.2`, a source filename, or a verbatim quote of at least 14 characters. Put a locator on every quantitative bullet, card, metric, figure, table, callout and slide. |
| Numbers | Every displayed number must occur in the cited evidence text. A same-valued token elsewhere produces only `number_evidence_suggestions` in `work/deck_conversion.json`, and the number stays unmatched until you confirm the right locator and rebuild. Reasoned `number_exemptions` and `derived_numbers` (with formula plus evidence) are separate explicit declarations. |
| Instruction records | Every workorder instruction needs an explicit status in top-level `instructions`. `mapped` — also the result of a record without `status` — fails coverage for a required instruction. `applied` needs a non-empty `how` or `note` and target `slides`; `partial` and `not_applicable` need a reason and keep the root `partial`. |
| Exhibits | Use registered ids from `work/figure_index.json`; each figure keeps its own caption and source. Never combine `figures` and `table` on one slide. Never redraw an image from pixels or infer values from a curve. |
| Tables | Full source rows are the default. An excerpt must be explicit (`row_indices` or `max_rows`, never both); a changed cell, a missing row or a changed caption fails `table_policy`. |
| Layout | Prefer `"auto"`. An explicit selector is the inspect global index, an exact layout name, or `M<n>:name`. A rejected selector is replaced by a real layout and recorded in `template_map.json` and the slide warnings. |
| Fit | Floors: body 14 pt, title 20 pt, caption/label/table 10 pt; the effective floor is `max(template base size, policy floor)`. Text colour is darkened or lightened only to reach the policy contrast ratio — geometry never moves to hide overflow. |
| Talk track | `notes` is what you say, where to look and the transition — not a copy of the bullets. Evidence quotations belong in `claim_source_map.json`, not in newly written spoken notes. |
| Edit / adapt | `edit.action` is `keep`, `update`, `new` or `remove`; `ops` cover title, text, bullets, callout, notes, shape deletion and picture replacement. An update replaces only the fields you supply; a removal must be authorized. |

## Validation

| Check | What it enforces |
|---|---|
| `inputs_and_contract` | Mode, language and the mirrored output contract are consistent with the case. |
| `slide_count` | Deck slides equal the effective plan count and the workorder policy. |
| `narrative_roles`, `story_contract` | A real role sequence, and question / main claim / key exhibits / boundary that the deck actually answers. |
| `plan_validation` | Layout selectors, registered ids, exhibit combinations and instruction records resolve. |
| `chart_policy` | No unsupported native chart payload is requested. |
| `content_map_completeness` | Every planned text unit is found on the final slides. |
| `evidence_integrity` | Every evidence reference resolves to a real unit. |
| `numeric_audit` | Every audited numeric token occurs in the cited evidence; exemptions and derived numbers are declared. |
| `template_inheritance`, `placeholder_inheritance` | Template masters/layouts/theme are byte-identical and every slide binds real placeholders. |
| `footer_and_page_numbers`, `speaker_notes` | Native footers, page numbers and a real talk track on the delivered slides. |
| `figure_policy`, `table_policy` | Planned exhibits exist, keep aspect ratio and source identity, and final tables match planned headers, rows, cells and captions. |
| `static_package_qa` | No static package defect (zero-sized shapes, stray placeholders, broken relationships). |
| `no_autofit` | No slide text body relies on `normAutofit`/`spAutoFit`; authored text carries explicit sizes and template-owned AutoFit is disclosed. |
| `independent_rerender` | A second, independent export of the delivered PPTX reproduces the delivered PDF text and, within tolerance, the preview pixels. |
| `export_pdf`, `render_text_fidelity`, `render_overflow_clipping`, `render_fonts`, `render_previews` | The PDF exists with the right page count, contains the planned visible text, has no edge overflow or blank page, embeds the expected fonts and renders previews. |
| `time_budget` | Planned seconds match the fixed talk budget (skipped when no duration is supplied). |
| `edit_scope_preservation` | In edit/adapt, untouched and locked slides keep their content, style and relationships. |
| `workorder_coverage` | Every required instruction has an explicit, complete assessment. |
| `visible_text_filter`, `version_and_change_records`, `output_contract` | No leaked internal text, a consistent version/change record, and every contract field present. |

Root `status` is decided by the mechanical and export checks. A clean build with a pending visual review is `ok` and says so; an unresolved visual `error` downgrades it; `partial` always names the reason. `advisory_findings` carries audit measurements (`batch_consistency`, `font_size_floor`, `contrast_policy`, `figure_geometry`, `native_chart_inventory`, `action_titles`, `language_matches_task`) that never gate and never report `fail`.

## Failure modes

| Symptom | Required action |
|---|---|
| Missing or unreadable source, template or contract | Record `missing_information`; deliver partial or blocked. Never fabricate. |
| Sparse or scanned PDF | Read the rendered source pages, restrict claims to what is visible, record the gap in `uncertainty`. |
| Number without a confirmed locator | Fix the locator, or declare an exemption or derived number with its formula. Never accept a suggestion as proof. |
| Text still overflows at the floor | Shorten, split across pages or choose another real layout. Never enable AutoFit. |
| Ambiguous crop or missing figure | Omit the exhibit and record the gap. Never synthesize a figure. |
| Layout or placeholder absent | Select a real alternative; the replacement and reason appear in `template_map.json` and the slide warnings. |
| Required instruction not supportable | Record `partial` or `not_applicable` with the reason; do not invent the missing content. |
| Keep-mode content differs | Restore it, or change the action to `update` with evidence-backed final text. |
| LibreOffice missing | Convert the built PPTX with the runtime renderer and pass `build --pdf-source PATH`; otherwise keep the editable PPTX and report the missing PDF and previews. |
| No image-capable reviewer | Submit a hash-bound `unavailable` record with a reason through `review`. No visual pass is implied. |
| Near the time limit | Keep the current complete deliverable and its honest result instead of starting another rewrite. |

## Budget

64 model requests and 900 s per case. Inspect once, curate once, build once, review once. Stop starting new work by 700 s and keep at least 180 s for export, opening every preview page and `review`. A complete deliverable with an honest partial status always beats an unfinished rewrite.

## Where the evidence lives

`result.json` stays compact and points at the detail next to it: `claim_source_map.json` (claim → evidence id, locator, extract), `evidence-map.md`, `template_map.json` (per-slide layout/master, placeholders, bindings, fallbacks, fit events), `template-verification.json` (inheritance and readback), `verification.json` (actual PPTX/PDF checks), `independent_audit.json` (second-export text and pixel comparison), `geometry-report.json`, `page-gold.json`, `change_records.json`, `time_record.json`, `speaker-notes.md`. Field-by-field contract: `references/result-contract.md`; symptom-specific recovery: `references/failure-playbook.md`; narrative and CJK layout judgment: `references/story-and-layout.md`.
