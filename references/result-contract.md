# `result.json` contract reference

This file documents what `build` and `review` write to `/app/output/result.json`, which fields a
case's own `output_contract` may add, and how a reader can re-check every claim without opening
the PPTX.

## Invariants

1. **Root status comes from mechanical/export checks only.** `finalize._derive_delivery_status`
   returns `partial` if *any* check has `status == "fail"`. Every check added in 2.3.0 is
   warn-level (`pass` / `warn` / `skipped` / `not_executed`) and none of them joins `hard_ids`, so
   they can never change root status.
2. **Additive only.** Nothing in 2.3.0 removes, renames or compresses an existing field. `slides[]`
   keeps every key it had and gains new ones.
3. **Every deliverable path exits 0** and still writes `result.json`, including `partial` and
   degraded paths.
4. **A null always carries a reason** (`null_reasons`), and an unresolved field is disclosed in
   `uncertainty`.

## Root contract fields

Default contract (always present): `case_id`, `status`, `editable_source`, `export_artifact`,
`content_map`, `compliance_checks`, `exceptions`.

A case may declare its own `output_contract` (list or dict). `sslib/contract_map.py` resolves every
declared field from the result, from the additive artifacts (`page_gold`, `geometry_report`,
`font_audit`, `preflight`, template/starting-deck paths) or from the honest `null`. The result then
carries:

| Field | Meaning |
| --- | --- |
| `output_contract` | mirror of every declared contract field with its resolved value |
| `null_reasons` | `{field: reason}` for each field that stayed null |
| `contract_field_sources` | `{field: source}` naming where each value came from |

Resolution never falls back to the delivered deck for a "starting deck" field, and it never
overwrites a field the pipeline already produced. If a case literally declares a field named
`output_contract`, the mirror is skipped.

## Additive blocks (2.3.0)

### `slides[]` (extended, not replaced)

Existing keys stay: `slide`, `role`, `title`, `claim`, `bullets`, `figures`, `tables`,
`table_summaries`, `notes_talk`, `time_sec`. Added per page:

`layout`, `layout_partname`, `master_partname`, `source_anchor`, `evidence` (ids),
`evidence_status`, `notes_present`, `edit`, `narrative_role`, `must_have`, and `acceptance[]`
(`rule`, `threshold`, `acceptable_range`, `actual`, `status`, `locator`).

### `page_gold_standard` (+ `page-gold.json`)

One entry per page: `slide`, `role`, `narrative_role`, `title`, `must_have`, `source_anchors`,
`checks[]`, `notes_present`, `evidence_cited`. Each check carries `rule`, `threshold`, `locator`,
`acceptable_range`, `actual`, `status`, `uncertainty`. Status is `pass` / `warn` / `not_executed`
and **never `fail`**: a check that cannot be measured degrades to `not_executed` with a reason.

Rules currently emitted: `title_lines`, `body_min_pt`, `caption_min_pt`, `title_min_pt`,
`contrast_min_ratio`, `figure_min_short_side_pt`, `image_aspect`, `numeric_tokens_verbatim`,
`table_cells_verbatim`, `notes_present`, `notes_duplication`, `evidence_cited`.

### `ghost_deck` (+ `ghost_deck.md`)

The ordered titles with role and narrative role, and nothing else — the ghost-deck test in
machine-readable form.

### `template_rule_map[]`

Per slide: `source_slide`, `role`, `target_layout` (`name`, `partname`, `master_partname`,
`reference_layout_partname`), `placeholders`, `template_original` (layout placeholders, theme
fonts/colours, title/body sizes, chrome rectangles, layout flags), `applied` (placeholder
bindings, fallbacks, autofit, warnings, explicit run sizes), `rationale`, `inheritance`.

### `font_color_layout_mapping`

`fonts` / `colors` / `layout`, each with `template_original`, `applied` and `rationale`, plus
`policy_version`. `fonts.applied` includes the observed size ladder, the PDF-embedded font list,
declared-but-unseen fonts and East-Asian substitution; `colors.applied` includes the policy ratios
and the measured minimum; `layout.applied` includes the layouts used and the geometry consistency
summary.

### `geometry_report` (+ `geometry-report.json`)

`{path, all_pass, batch_consistency, findings}` plus the full report on disk. The report
(`batch-audit/v1`) contains `geometry_consistency`, `findings[]` (all `severity: "warn"`),
`metrics` (rectangle modality/deviation, title line estimates, font ladder per slide, floors,
empty placeholders, picture aspect, contrast pairs), `font_audit` and `contrast`.

### `font_audit`, `contrast_audit`, `layout_policy`, `layout_policy_version`

`font_audit`: `theme_declared`, `explicit_run_overrides`, `pdf_embedded`, `declared_not_seen`,
`ea_substitution` (CJK glyphs rendered by a substituted font), `not_executed`, `note`.
`contrast_audit`: `min_ratio`, `pairs`, `threshold_body`, `threshold_large`, `not_executed`.
`layout_policy`: the effective `assets/layout-policy.json` (schema `layout-policy/v1`).

### `element_coverage`

The six task elements — 论文主线 / 页结构 / 图表引用 / 讲解逻辑 / 模板约束 / 导出渲染 — each with
`status` (`pass` / `warn` / `not_executed`) and evidence pointers. It reports whether the element
was produced and audited, not whether the scientific interpretation is correct.

### `preflight`

Summary of the advisory plan preflight: `path`, `spec_preflight`
(`SPEC_PREFLIGHT_OK` / `SPEC_PREFLIGHT_WARN`), `ok`, `warnings`, `checks[]`. Preflight never blocks
a build and always exits 0; `build` runs it automatically when no report exists.

### `uncertainty`, `uncertainty_detail`, `missing_information`

`uncertainty` keeps its list-of-strings shape, each entry prefixed with one of the three required
classes: `[material_missing]`, `[cannot_judge]`, `[run_failed]`. `uncertainty_detail` carries the
same items as `{category, note, source}`. `missing_information` lists what the case never supplied
(time budget, template, starting deck, case id, open workorder questions).

### `native_chart_inventory`

`[{slide, charts[]}]` for native PowerPoint chart objects present in the delivered deck. They are
preserved, disclosed as a warn-level finding, and their data is not re-verified.

## New compliance checks (all warn-level)

| id | Passes when |
| --- | --- |
| `batch_consistency` | title/footer/page-number rectangles and slide size are uniform, no empty placeholder residue |
| `font_size_floor` | no run below the policy floors, no title above the line limit |
| `contrast_policy` | every measured text/background pair meets its threshold |
| `figure_geometry` | placed figures keep aspect ratio and minimum short side |
| `native_chart_inventory` | no native chart objects (otherwise disclosed) |
| `action_titles` | no content-page title is a bare topic label |
| `language_matches_task` | visible slide language matches the interpreted task language |

## Layout policy (`assets/layout-policy.json`)

`hard_min_body_pt` 14, `hard_min_title_pt` 20, `hard_min_caption_pt` 10, `hard_min_label_pt` 10,
`hard_min_table_pt` 10, `title_max_lines` 2, `contrast_min_ratio` 4.5, `contrast_min_ratio_large`
3.0, `figure_min_short_side_pt` 144, `aspect_tolerance` 0.03, `geometry_tolerance_ratio` 0.01,
`notes_min_chars` 10, `notes_duplicate_ratio` 0.8, plus `font_ladder_pt`, `precedence` and
`not_enforced`.

Precedence: the effective floor is `max(template base size, policy floor)`. The policy never
tightens a template that already declares a larger size, and it is never used to shrink content
below a floor. `not_enforced` lists what the policy deliberately does not judge (for example
aesthetic scoring).

## How to re-check a claim

- **A font size**: `geometry-report.json → metrics.font_size_by_slide[slide][role]` against
  `layout_policy.hard_min_*_pt`.
- **A contrast pair**: `geometry-report.json → contrast.pairs[]` (`fg`, `bg`, `ratio`,
  `threshold`, `size_pt`, `bold`).
- **A page's acceptance**: `page-gold.json → slides[n].checks[]` — each entry names the locator in
  the artifact that proves it.
- **A number on a page**: `claim_source_map.json` plus `content_map[n].numeric_audit`
  (`checked` / `matched` / `unmatched`).
- **Template fidelity**: `template-verification.json` and `template_rule_map[n].inheritance`.
