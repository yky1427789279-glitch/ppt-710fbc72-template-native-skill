---
name: weekly-skill
description: >-
  Build, edit, or adapt an evidence-traceable academic PPTX on the supplied template
  from /input/case.json, a research paper, slide-workorder.json, and an optional starting
  deck. Use for paper-to-slides, 论文转PPT, 学术PPT模板适配, presentation.pptx, build/edit/adapt
  tasks. Two commands: scripts/ppt.py inspect, write work/deck.json, scripts/ppt.py build.
---

# Academic slides with template and evidence fidelity

Use this Skill when the deliverable is an editable academic deck governed by a workorder and a supplied PPTX template or starting deck. Do not use it for a paper review, a poster, or an unconstrained marketing deck.

The model reads the evidence and writes one `work/deck.json`. The scripts handle source indexing, template inheritance, native placeholders, text fitting, figure/table placement, numeric audit, rendering, and compliance. Do not write a one-off PPT renderer.

## Non-negotiable rules

1. The workorder controls mode, language, exact/ranged slide count, locked slides, and requested edits.
2. The supplied template is authoritative. Keep its masters, layouts, theme, slide size, and placeholder relationships; never replace it with a custom visual system.
3. Read the source before writing claims. Every quantitative claim needs a locator; never invent a value, condition, baseline, or conclusion.
4. Preserve every source figure and table required by the task. Images retain aspect ratio and source identity; tables remain editable.
5. `status: partial` with a specific reason is required when a hard requirement remains unresolved. Never edit `result.json` to hide a failure.

## 1. Inspect once

Run from `/app`:

```bash
python3 /skills/weekly-skill/scripts/ppt.py inspect
```

Inputs normally include:

- `/input/case.json`, `/input/task.md`, `/input/material.json`;
- `/input/artifacts/slide-workorder.json`;
- `/input/target-template.pptx`;
- `/input/editing/starting-deck.pptx` or `/input/adaptation/starting-deck.pptx` when applicable;
- `/input/resources/` for papers, tables, and supplied images.

Read the printed brief and `work/brief.md`. They report the mode, slide count, workorder instructions, locked slides, template layouts, starting-deck titles, figure/table IDs, source outline, and time budget. Layout indices are global across masters; `M<n>:name` is the qualified selector.

`inspect` also writes:

- `work/reading_pack.md`: deterministic source navigation, not a prepared deck;
- `work/paper.txt`: page-marked source text when text extraction is available;
- evidence/figure indices and a contract-shaped `/app/output/result.json` skeleton.

Generated plans and result files are excluded from scientific evidence. A number copied only from `deck.json` is not supported. For a local fixture, use the explicit `--input`, `--work`, and `--output` arguments shown in `README.md`; create the work directory before copying `deck.json` into it.

## 2. Read and plan

Read `work/reading_pack.md`, then the relevant method, results, caption, and limitation pages in `work/paper.txt`. For edit/adapt, also inspect the starting-deck slide list and keep every slide unless removal is authorized.

Before allocating pages, determine:

- the research question and defensible main claim;
- the key figures/tables and their baselines or evaluation conditions;
- the evidence boundary: dataset, configuration, assumptions, and unresolved results;
- the exact page allocation and workorder-instruction mapping.

An automatically recorded `applied` status proves instruction-to-slide mapping, not semantic sufficiency. If a required item is absent—for example, the workorder requests a formal publication venue but the material provides none—do not invent it. Record the gap with `"instructions":{"1":{"status":"partial","note":"No formal venue in the supplied material"}}` and add `uncertainty`; the final workorder check will then require honest partial delivery.

Use claim-style titles rather than labels such as “Results”. Keep one main idea per slide, normally no more than three concise bullets or four cards. Put detail and transitions in `notes`, not in crowded body text. Match the requested language.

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

The builder may find a missing number elsewhere in the source and add that evidence. A number absent from all scientific sources remains unmatched, fails `numeric_audit`, and requires correction or documented partial delivery; it is not automatically exempted.

### Native content structures

- `steps`: 2–4 method operations, rendered as editable cards or complete native bullets.
- `cards`: 2–4 titled explanations for gaps, comparisons, or limitations. Additional cards fall back to complete bullets rather than disappearing.
- `metrics`: exact source-backed cover values; they become native cover meta lines.
- `table`: a `DATA-…` ID, `{"id":"DATA-…","caption":"Table 1 | …","source":"results.csv"}`, or inline `headers`/`rows` with `source`; every form renders as an editable native table.
- `figure`: one registered ID or an object with `id`, `caption`, `source`, and `placement`.
- `figures`: two or more registered figures, each with its own caption and source. The builder uses independent aspect-fitted cells in a native grid.
- `callout`: one concise source-backed comparison or boundary.
- `notes`: the actual talk track, including what to point at and the transition. Evidence quotations belong in `claim_source_map.json`, not newly generated spoken notes.

For a two-figure comparison:

```json
"figures": [
  {"id": "FIG-S1-1", "caption": "Fig. 1 | Method overview.", "source": "Fig. 1, p.3"},
  {"id": "IMG-S2", "caption": "Supplied result | Evaluation condition.", "source": "p.5"}
]
```

Do not combine a multi-figure grid and a table on one slide. Use another slide when the evidence cannot remain readable. Do not redraw an image from pixels or infer values from a curve.

### Template selection

Prefer `"layout": "auto"`. Explicit selectors may be a global numeric index, an exact layout name, or `M<n>:name`. The builder records the actual layout/master part names and placeholder bindings in `template_map.json`.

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

## 5. Build and inspect the actual artifacts

```bash
python3 /skills/weekly-skill/scripts/ppt.py build
```

The command writes to `/app/output`:

- `presentation.pptx` and, when LibreOffice is available, `presentation.pdf`;
- `preview/montage.png` and `preview/slide-NN.png`;
- `result.json`, `claim_source_map.json`, `plan.json`;
- `template_map.json`, `change_records.json`, `time_record.json`, and version records.

Inspect the montage and the most important result pages. Check clipping, empty pages, tiny figures, cropped axes/legends, missing captions, table readability, and text wrapping. Then inspect `result.json` and `template_map.json`, not only the preview.

Make one focused revision when evidence or layout requires it. Repeating the same build without changing the plan is not a review.

## 6. Honest degradation

- Missing LibreOffice: keep the editable PPTX and report missing PDF/previews as partial.
- Scanned/encrypted PDF or unavailable figure extraction: use only supplied evidence, state the gap, and do not invent or redraw content.
- Missing planned figure/table, unsupported number, broken placeholder inheritance, visible zero-sized content, edit-scope loss, or export/text-fidelity failure: correct the plan or deliver partial with the reported reason.
- Missing template: the fallback is explicit and recorded; it is not represented as inheritance from a supplied template.
- Near the time limit: preserve the PPTX and honest result rather than starting another broad rewrite.

Read `references/story-and-layout.md` for narrative and CJK/layout judgment, and `references/failure-playbook.md` for symptom-specific recovery.
