# `deck.json` reference

`build` converts this JSON into the presentation. Unknown fields are not a rendering API. Common aliases are accepted: `key`/`claim`/`key_message`, `bullets`/`points`, `notes`/`speaker_notes`, and `figure`/`fig`/`image`.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `slides` | object[] **required** | Slides in delivery order. In edit/adapt, unmentioned source slides are retained unless explicitly dropped. |
| `mode` | `build` \| `edit` \| `adapt` | Defaults to the workorder. |
| `language` | `zh` \| `en` | Defaults to the workorder language. |
| `story` | object | Optional narrative contract: `question`, `main_claim`, `key_evidence[]`, `boundary`. Checked for completeness and exhibit anchors. |
| `title`, `subtitle`, `meta` | string/string[] | Optional cover defaults. Slide-level cover fields take precedence. |
| `drop_unreferenced` | bool | Remove source slides not listed in edit/adapt. Default `false`; use only when authorized. |
| `instructions` | object | Optional explicit workorder mapping, keyed by the instruction number in `brief.md`. |
| `time_budget_sec` | int | Optional override; normally inferred from the workorder/task. |
| `uncertainty` | string[] | Source gaps, failed extraction, unresolved scope, and other delivery limitations copied into `result.json`. |

`visual_engine` is not a selectable renderer. The package always uses the template-native renderer.

## Slide fields

| Field | Type | Meaning |
|---|---|---|
| `role` | string | `cover`, `agenda`, `section`, `background`, `gap`, `question`, `objective`, `method`, `result`, `figure`, `table`, `comparison`, `discussion`, `limitation`, `conclusion`, `closing`, `references`, or `content`. |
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
| `figure` | string \| object | Registered figure ID, or `{"id", "caption", "source", "placement", "source_note"}`. Placement: `right`, `left`, `top`, `bottom`, `full`, or `auto`. |
| `figures` | (string \| object)[] | Multiple registered figures on one slide. Prefer object form so every image has an independent caption and source. |
| `caption` | string | Caption used with the single `figure` ID form. |
| `placement` | string | Placement used with the single `figure` ID form. |
| `table` | string \| object | A `DATA-…`/structured table ID, `{"id":"DATA-…", "caption":"Table 1 | …", "source":"results.csv"}`, or inline `{"headers": [...], "rows": [[...]], "caption", "source"}`. Produces an editable native table. |
| `callout` | string \| object | Concise source-backed key comparison or boundary: `{"text", "source"}`. |
| `notes` | string | Talk track: what to say, where to look, and the transition. A missing talk track is defaulted and reported. |
| `time` | int | Planned seconds on this slide. |
| `source` | string \| string[] | Human-readable evidence locator(s) for the slide. |
| `instruction` | int \| int[] | Workorder instruction number(s) fulfilled by this slide. |
| `edit` | object | Edit/adapt source mapping and operations; see below. |
| `uncertainty` | string[] | Slide-specific unresolved limitations. |

Do not combine `figures` and `table` on one slide. Use separate slides when the exhibits cannot remain readable.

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

Titles, claims, bullets, card labels/text, cover meta/metrics, callouts, captions, and native table cells are audited against cited evidence. A number found elsewhere in the scientific source may be auto-resolved and reported. A number absent from all scientific sources remains unmatched and causes `numeric_audit` failure plus human review; it is not automatically exempted.

Planned figures and tables must exist in the final PPTX. Adaptation additionally checks source paragraphs, notes, captions, image hashes, and table rows. PDF text fidelity and visible clipping are checked after rendering when export is available.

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
