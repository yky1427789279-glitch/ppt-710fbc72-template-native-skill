# `deck.json` reference

`build` converts this JSON into the presentation. Unknown fields are not a rendering API. Common aliases are accepted: `key`/`claim`/`key_message`, `bullets`/`points`, `notes`/`speaker_notes`, and `figure`/`fig`/`image`.

The machine-readable contract is `assets/deck.schema.json` (JSON Schema 2020-12); this file remains the prose reference. `inspect` also writes `work/deck.template.json`, a scaffold with the mechanically known page count, role suggestions, workorder instruction markers, locked-page markers and figure/table candidates. Copy it to `work/deck.json` and replace every `_todo`; keys starting with `_` are ignored by the converter, so a leftover hint can never change the rendered deck.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `slides` | object[] **required** | Slides in delivery order. In edit/adapt, unmentioned source slides are retained unless explicitly dropped. |
| `mode` | `build` \| `edit` \| `adapt` | Defaults to the workorder. |
| `language` | `zh` \| `en` | Defaults to the workorder language. |
| `story` | object | Optional narrative contract: `question`, `main_claim`, `key_evidence[]`, `boundary`. Checked for completeness and exhibit anchors. |
| `title`, `subtitle`, `meta` | string/string[] | Optional cover defaults. Slide-level cover fields take precedence. |
| `drop_unreferenced` | bool | Remove source slides not listed in edit/adapt. Default `false`; use only when authorized. |
| `instructions` | object | Explicit model assessment per workorder instruction, keyed by its number in `brief.md`; see **Workorder assessments**. A dictionary without `status` is only `mapped`. |
| `time_budget_sec` | int | Optional override; normally inferred from the workorder/task. |
| `uncertainty` | string[] | Source gaps, failed extraction, unresolved scope, and other delivery limitations copied into `result.json`. |

`visual_engine` is not a selectable renderer. The package always uses the template-native renderer.

**Native PowerPoint `chart` input is not implemented.** Any non-null slide `chart` payload is preserved for diagnosis, produces `CHART_UNSUPPORTED` in plan validation and `result.exceptions`, fails `plan_validation`/`chart_policy`, and leaves mechanical/root delivery non-OK. Use `figure` for an original registered chart image: it remains an image with its own caption and is not represented as a native chart. Alternatively, use exact source-backed `table` values. No Studio renderer, picture-to-native-chart conversion, or silent chart dropping is provided.

## Slide fields

| Field | Type | Meaning |
|---|---|---|
| `role` | string | `cover`, `agenda`, `section`, `background`, `gap`, `question`, `objective`, `method`, `result`, `figure`, `table`, `comparison`, `discussion`, `limitation`, `conclusion`, `closing`, `references`, or `content`. |
| `layout` | string/int | Normally `"auto"`; otherwise the inspect global numeric index, exact name, or master-qualified `M<n>:name`. Check `work/layout-gallery.png` (a structural wireframe, not an Office render) before planning when available. |
| `title` | string **required for new slides** | Claim-style takeaway. Cover/divider/closing titles may be labels. |
| `subtitle` | string | Cover subtitle. |
| `meta` | string[] | Cover author, affiliation, venue, or date lines. |
| `key` | string | One-sentence claim band under the title. If absent, a new slide may use its title as the hidden claim. |
| `support_quote`, `key_source` | string | Verbatim source sentence and precise locator for the key claim. |
| `bullets` | (string \| object)[] | `{"text": "...", "source": "p.4", "level": 0}`. Normally ≤3; long or numerous bullets trigger fit/overflow checks. |
| `steps` | (string \| object)[] | 2–4 method operations. Object form supports `label`, `text`, and `source`. |
| `takeaways` | (string \| object)[] | Conclusion points with individual locators. |
| `cards` | object[] | 2–4 titled native explanations: `{"title", "text", "source"}`. Additional cards become complete bullets; they are not silently dropped. |
| `metrics` | object[] | Exact cover values: `{"value", "label", "source"}`. Rendered as native cover meta lines. |
| `chart` | any | **Unsupported** native PowerPoint chart request. A non-null value causes `CHART_UNSUPPORTED`; it is not a figure alias. |
| `figure` | string \| object | Registered figure ID, or `{"id", "caption", "source", "placement", "source_note"}`. Placement: `right`, `left`, `top`, `bottom`, `full`, or `auto`. |
| `figures` | (string \| object)[] | Multiple registered figures on one slide. Prefer object form so every image has an independent caption and source. |
| `caption` | string | Caption used with the single `figure` ID form. |
| `placement` | string | Placement used with the single `figure` ID form. |
| `table` | string \| object | A `DATA-…`/structured table ID, `{"id":"DATA-…", "caption":"Table 1 | …", "source":"results.csv"}`, or inline `{"headers": [...], "rows": [[...]], "caption", "source"}`. Produces an editable native table. Full registered/inline rows are the default. Optional `max_rows: N` explicitly selects the first N source data rows; `row_indices: [1, 3]` explicitly selects 1-based source data rows in the stated order. Do not combine the two selection forms. |
| `callout` | string \| object | Concise source-backed key comparison or boundary: `{"text", "source"}`. |
| `notes` | string | Talk track: what to say, where to look, and the transition. A missing talk track is defaulted and reported. |
| `time` | int | Planned seconds on this slide. |
| `source` | string \| string[] | Human-readable evidence locator(s) for the slide. |
| `instruction` | int \| int[] | Mechanical candidate mapping to workorder instruction number(s). Without an explicit top-level `instructions` assessment, the request stays `mapped`, not `applied`. |
| `edit` | object | Edit/adapt source mapping and operations; see below. |
| `uncertainty` | string[] | Slide-specific unresolved limitations. |

Do not combine `figures` and `table` on one slide. Use separate slides when the exhibits cannot remain readable.

For `layout`, the gallery and textual `template_profile.json` help judge content fit; neither mandates visual variety or supplies an automatic beauty score. If unavailable, `work/layout-gallery.json` records why. The final authority is the built slide's actual layout→master/placeholder bindings in `template_map.json` plus exported visual review, not the planning wireframe. Gallery files stay in `work/` and are not scientific evidence.

## Figure forms

Single figure with complete provenance:

```json
"figure": {
  "id": "FIG-S1-1",
  "caption": "Fig. 1 | What the comparison shows.",
  "source": "Fig. 1, p.5",
  "placement": "right"
}
```

Two figures with independent captions:

```json
"figures": [
  {"id": "FIG-S1-1", "caption": "Fig. 1 | Method overview.", "source": "Fig. 1, p.3"},
  {"id": "IMG-S2", "caption": "Supplied image | Evaluation condition.", "source": "p.5"}
]
```

String IDs are accepted, but an image without an extracted caption then needs a slide-level source and may trigger a caption warning. The builder records each final picture as `FIGURE_<id>`, verifies the source-image hash, checks crop/PPI, and checks every planned caption.

For a registered data table, use the same explicit object pattern: `{"id":"DATA-S2-1","caption":"Table 1 | Reported metrics.","source":"results.csv"}`. Inline `headers`/`rows` remain available when the workorder requires selected or restructured values. Do not infer table values from figure pixels; if an image and a data table appear inconsistent, preserve the discrepancy in `uncertainty` and cite each source separately.

### Native-table selection and final verification

There is no implicit seven-row limit. A table without `max_rows`/`row_indices` must retain every indexed source data row. If a complete required table loses a row in the final PPTX, `table_policy` fails with `TABLE_UNDECLARED_TRUNCATION`/`TABLE_ROWS_MISSING`; a changed retained cell fails with `TABLE_CELL_MISMATCH` (or `TABLE_HEADER_CELL_MISMATCH`). Captions are compared as separate visible shapes, never inferred from table cells.

For an intentional excerpt, make the row selection explicit:

```json
"table": {
  "id": "DATA-S2-1",
  "row_indices": [1, 3, 4],
  "caption": "Table 1 | Selected conditions reported in the source.",
  "source": "results.csv"
}
```

`row_indices` refers to source **data** rows, excluding the registered header. `max_rows: 3` is the equivalent explicit first-three-rows selection. The builder and finalizer share this selection record: unrelated unselected source rows are not required, but every selected header/row/cell must match exactly. Invalid, duplicate, out-of-range, or conflicting selectors fail plan/final validation.

Every actual final native table receives a stable summary in `content_map[].tables` and `result.slides[].table_summaries`; `result.slides[].tables` retains the corresponding stable IDs. Inline IDs use `inline-slide-N`. Summaries include caption, total rows including the header, data-row count, columns, headers, shape name, selection, and verification state. `metrics.tables_used` counts actual final native tables, while `tables_planned`/`tables_verified` and `table_policy.actual.native_tables` expose the matching counts. Therefore an actual inline table cannot be delivered with an empty table summary. Root output-contract fields are unchanged.

## Source locators

| Locator | Resolution |
|---|---|
| `"p.4"`, `"page 4"`, `"第4页"` | Text units on that source page |
| `"Fig. 2"`, `"Figure 2"`, `"图2"` | Figure caption unit and registered asset |
| `"Table 1"`, `"表1"` | Table caption unit |
| `"§3.2"`, `"Sec. 3"`, `"section 3"` | Units under the exact numbered section; `§1` does not include `§3.1` |
| `"Introduction"`, `"Methods"`, `"结论"` | Units under a matching heading |
| `"results.csv"`, `"paper"` | Units from that source |
| Verbatim quote of at least 14 characters | Unit containing the quote, with fuzzy fallback |
| `"§3, p.4, Table 1"` | Union of the component locators |

Unmatched locators are reported. Generated `deck.json`, plans, result files, evidence maps, and render reports are excluded from scientific evidence.

## Numeric and content audit

Titles, claims, bullets, card labels/text, cover meta/metrics, callouts, captions, and native table cells are audited for numeric-token presence in cited evidence. This is not a semantic-entailment proof. A same-valued token elsewhere produces only `number_evidence_suggestions` in `work/deck_conversion.json`: each suggestion retains `status: unmatched` and lists candidate `evidence`, `locator`, and `quote`. `numbers_resolved` remains empty because the builder does not attach candidates. Review the scientific context, explicitly update the relevant `source`, and rerun. Existing correct page/section/CSV locators are left unchanged.

A PDF match with spaces inserted between digits is likewise an unresolved candidate (`match_type: pdf_spaced_digits_unverified`), never an automatic exemption. Numbers without explicit supporting citations cause `numeric_audit` failure and root `status: partial`. Only model/user-authored reasoned exemptions or derived-number declarations can use those separate schema channels.

Planned figures and tables must exist in the final PPTX. Adaptation additionally checks source paragraphs, notes, captions, image hashes, and table rows. PDF text fidelity and visible clipping are checked after rendering when export is available.

## Optional visual review metadata (separate from `deck.json`)

The delivery loop is **inspect → build → optional visual review**. `build` performs the mechanical pipeline and saves `work/delivery_state.json`; when a montage exists it writes `work/visual-review.template.json` containing the actual current PPTX/montage SHA-256 hashes and actual slide list. A clean build with root `ok`, `mechanical_status: ok`, and `VISUAL_REVIEW_PENDING` is expected; visual inspection is not a prerequisite for mechanical delivery. Do not edit `result.json`, invent reviewed pages, or rerun build without artifact changes.

If image inspection is available, copy the template to `work/visual-review.json` after real inspection, or use `ppt.py review --review PATH`:

| Field | Type | Rule |
|---|---|---|
| `schema` | string | `visual-review/v1`. |
| `pptx_sha256` | string | Exact current `output/presentation.pptx` SHA-256 from the template. A stale/missing/invalid hash rejects the record. |
| `montage_sha256` | string | Exact current `output/preview/montage.png` SHA-256. A stale/missing/invalid hash rejects the record. |
| `reviewer` | string | Non-empty identity of the actual person or image-capable agent/tool. Required for every status, including `unavailable`. |
| `status` | string | `pass`, `issues`, or `unavailable`; the unmodified template's null status is invalid. |
| `reviewed_slides` | int[] | Actual 1-based pages inspected. `pass` requires exactly all pages from the final PPTX, without duplicates/unknown pages. `unavailable` normally uses `[]`. |
| `issues` | object[] | Observed issues; each has `slide` (or null), `severity` (`error`/`warning`/`info`), `code`, `message`, and boolean `resolved` (default false). |
| `reason` | string/null | Required and non-empty for `unavailable`; state why image inspection could not be performed. |
| `reviewed_at` | string/null | Optional ISO-8601 inspection timestamp. |

`pass` with a missing page or unresolved `error` is invalid. For `issues`, an explicit unresolved error makes root `partial` with `VISUAL_REVIEW_ISSUES_ERROR`; non-error observations are disclosed without blocking. `unavailable` yields `VISUAL_REVIEW_UNAVAILABLE` and never fabricates approval. Invalid/missing records are reported as non-blocking visual metadata; mechanical delivery remains independently `ok` or `partial`.

Run `python3 /skills/weekly-skill/scripts/ppt.py review` after writing the record. This command reloads the saved delivery state, checks current artifact hashes, reruns necessary final checks, and rewrites result/report outputs only. It does **not** rewrite the PPTX, rerender, or add version/change rounds. The resulting root `visual_review` stores the record, state, hashes, coverage, and validation errors; `mechanical_status` and `status_reason` distinguish mechanical failures, pending review, visual issues, and unavailable inspection. Existing `build`/`edit`/`adapt` deck fields and workorder assessments are unchanged.

## Workorder assessments

Use the top-level `instructions` object to record an explicit model judgment. `slides[].instruction`, workorder page positions, and edit actions only suggest a mechanical target; they cannot prove completion.

```json
"instructions": {
  "1": {"status": "applied", "slides": [3], "note": "Slide 3 contains the requested method comparison and its conditions."},
  "2": {"status": "partial", "slides": [5], "note": "The supplied source has no formal venue; slide 5 discloses that limitation."}
}
```

| `status` | Meaning | Final effect for a required instruction |
|---|---|---|
| `mapped` | Mechanical or model-provided target candidate without a completion judgment. This is also the result when an explicit dictionary omits `status`. | `workorder_coverage: fail`; root `partial`. |
| `applied` | Explicit model assessment with non-empty `how` or `note` and at least one target in `slides` (aliases `slide`, `target_slide(s)`, `target_page(s)` are accepted). | May pass record coverage; not automatic semantic proof. Incomplete records become `partial` during conversion and fail coverage. |
| `partial` | Explicit model assessment that only part of the request is supportable/complete; provide a specific reason. | `workorder_coverage: fail`; root `partial`. |
| `not_applicable` | Explicit model applicability judgment with a reason; never inferred from a missing mechanical match. | `workorder_coverage: fail`; root `partial`; it is not an automatic waiver. |

A missing instruction record or an unknown status also fails coverage. The final `unresolved` list identifies each affected instruction. Mechanical `keep`, `remove`, and `update` preservation checks remain independent: a valid applied assessment cannot hide final-artifact content loss or unauthorized edits.

## Edit / adapt entries

| Field | Meaning |
|---|---|
| `edit.slide` | 1-based source slide number; normalized internally to `source_slide`. |
| `edit.action` | `keep`, `update`, `new`, or `remove`. Defaults to `update` for a source slide and `new` otherwise. |
| `edit.after` | Insert a new slide after this source slide. |
| `edit.ops` | Ordered operations listed below. |
| `edit.reason` | Reason copied into change records. |

Fields supplied on an `update` replace only that content. Omitted fields retain source content. Unmentioned slides stay in source order by default. An explicit `remove` is not re-appended as an unreferenced slide.

- `edit`: locked and untouched slides are compared by content, canonical XML/style, and relationships.
- `adapt`: retained slides are rebuilt on the target template and compared for unmodified scientific content.

### Operations

| Operation | Arguments | Effect |
|---|---|---|
| `set_title` | `text` | Replace title in its existing placeholder/box. |
| `replace_text` | `find`, `replace`, optional `name` | Replace matching text while retaining surrounding formatting. |
| `set_bullets` | `bullets` | Replace body bullets. |
| `set_callout` | `text` | Set/update a callout; empty text removes it. |
| `set_notes` | `text` | Replace speaker notes verbatim. |
| `delete_shape` | `name` | Delete the exact named shape. |
| `replace_picture` | `figure`, `caption`, `source_note` | Replace/insert a registered figure. |

## Schematic examples

These fragments illustrate syntax only; they are not prepared case answers.

### Inline native table

```json
{
  "role": "table",
  "title": "State the supported comparison",
  "table": {
    "headers": ["Method", "Metric (unit)"],
    "rows": [["Baseline", "source value"], ["Proposed", "source value"]],
    "caption": "Table 1 | Excerpt with evaluation condition.",
    "source": "Table 1, p.6"
  },
  "notes": "Explain the comparison and its evaluation condition."
}
```

### Sparse edit with explicit removal and insertion

```json
{
  "slides": [
    {"edit": {"slide": 2, "action": "update", "reason": "workorder [2]"},
     "title": "Revised source-backed title", "source": "p.3"},
    {"edit": {"slide": 6, "action": "remove", "reason": "authorized by workorder"}},
    {"role": "conclusion", "title": "Answer the opening question",
     "takeaways": [{"text": "Source-backed takeaway", "source": "p.6"}],
     "notes": "Close with the claim and its evidence boundary.",
     "edit": {"action": "new", "after": 3}}
  ]
}
```
