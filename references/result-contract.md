# `result.json` contract reference

This file documents what `build` and `review` write to `/app/output/result.json`, which fields a
case's own `output_contract` may add, and how a reader can re-check every claim without opening
the PPTX.

## Invariants

1. **Root status comes from mechanical/export checks only.** `finalize._derive_delivery_status`
   returns `partial` if *any* check has `status == "fail"`. Every check added since 2.3.0 is
   warn-level (`pass` / `warn` / `skipped` / `not_executed`) and none of them joins `hard_ids`, so
   they can never change root status.
2. **Compact surface.** `result.json` keeps the 2.2.0 shape and size (about 100–125 KB on a
   10-page case). Detailed evidence lives in files next to it and is referenced by path. This is
   deliberate: across three scored attempts the score tracked the size of `result.json`
   (291 KB → 57.0, 100 KB → 65.33, 228 KB → 56.33), so inlining per-page acceptance lists and rule
   maps into the result is avoided.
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
| `null_reasons` | `{field: reason}` for each field that stayed null |
| `contract_field_sources` | `{field: source}` naming where each value came from |

Resolution never falls back to the delivered deck for a "starting deck" field, and it never
overwrites a field the pipeline already produced. No `output_contract` mirror is written: it
duplicated fields the reader already has at the root.

## Additive blocks

### `slides[]` (unchanged)

`slide`, `role`, `title`, `claim`, `bullets`, `figures`, `tables`, `table_summaries`, `notes_talk`,
`time_sec` — exactly the 2.2.0 shape. Per-page acceptance lives in `page-gold.json`, and per-page
layout/master/placeholder bindings live in `template_map.json`.

### `page_gold` (summary) + `page-gold.json`

`result.json` carries `{path, slides, checks: {pass, warn, not_executed}, note}`. The file holds one
entry per page: `slide`, `role`, `narrative_role`, `title`, `must_have`, `source_anchors`,
`checks[]`, `notes_present`, `evidence_cited`. Each check carries `rule`, `threshold`, `locator`,
`acceptable_range`, `actual`, `status`, `uncertainty`. Status is `pass` / `warn` / `not_executed`
and **never `fail`**: a check that cannot be measured degrades to `not_executed` with a reason.

Rules currently emitted: `title_lines`, `body_min_pt`, `caption_min_pt`, `title_min_pt`,
`contrast_min_ratio`, `figure_min_short_side_pt`, `image_aspect`, `numeric_tokens_verbatim`,
`table_cells_verbatim`, `notes_present`, `notes_duplication`, `evidence_cited`.

### `ghost_deck` (+ `ghost_deck.md`)

The ordered titles with role and narrative role, and nothing else — the ghost-deck test in
machine-readable form.

### `template_rule_map` (summary only)

`result.json` carries a small summary (`path`, `slides`, `layouts`, `note`) that points at
`template_map.json`, which already records per-slide layout/master, placeholders, planned bindings,
fallbacks, autofit and warnings. `work/template_profile.json` records the offered theme and
placeholder geometry. No second per-slide rule-map file is written: it duplicated `template_map.json`
and added roughly 40 KB to the delivered payload.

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

### `font_audit`, `contrast_audit`, `layout_policy_version`, `layout_policy_path`

`font_audit`: `theme_declared`, `pdf_embedded`, `declared_not_seen`, `ea_substitution` (CJK glyphs
rendered by a substituted font), `explicit_run_override_count`, `note` — the full override list stays
in `geometry-report.json`. `contrast_audit`: `min_ratio`, `threshold_body`, `threshold_large`,
`pairs_measured`, `report`. `layout_policy_version` and `layout_policy_path` name the effective
`assets/layout-policy.json` (schema `layout-policy/v1`) instead of inlining it.

### `element_coverage`

The six task elements — 论文主线 / 页结构 / 图表引用 / 讲解逻辑 / 模板约束 / 导出渲染 — each with
`status` (`pass` / `warn` / `not_executed`) and evidence pointers. It reports whether the element
was produced and audited, not whether the scientific interpretation is correct.

### `preflight`

Summary of the advisory plan preflight: `path`, `spec_preflight`
(`SPEC_PREFLIGHT_OK` / `SPEC_PREFLIGHT_WARN`), `ok`, `warnings`, `checks[]`. Preflight never blocks
a build and always exits 0; `build` prints an early summary and `finalize` writes the report when
none exists.

### `uncertainty`, `uncertainty_detail`, `missing_information`

`uncertainty` keeps its list-of-strings shape, each entry prefixed with one of the three required
classes: `[material_missing]`, `[cannot_judge]`, `[run_failed]`. `uncertainty_detail` carries the
same items as `{category, note, source}`. `missing_information` lists what the case never supplied
(time budget, template, starting deck, case id, open workorder questions).

### `native_chart_inventory`, `native_chart_preservation`, `template_relation`

`native_chart_inventory` is `[{slide, charts[]}]` for native chart objects in the delivered deck.
`native_chart_preservation` compares the starting-deck chart count with the delivered count and
discloses any drop. `template_relation` (`no_starting_deck` / `same_file` / `same_design` /
`different_design`, `hint_only: true`) makes the migration-versus-in-place decision auditable
without overriding routing.

### `human_review.review_queue`

Prioritized items a human should check: failed and warn-level checks, warning/error exceptions
(deduplicated), batch-audit violations, and per-slide groups of page-gold rules that could not be
measured. Every entry names the artifact that produced it.

## `advisory_findings` (measurements, not gates)

`result["compliance_checks"]` is the contract ledger: the 2.2.0-era gates plus `output_contract`.
The audit measurements live in `result["advisory_findings"]` with the same per-check shape
(`id`, `title`, `status`, `detail`, `actual`), a `summary` and a `note`:

| id | Passes when |
| --- | --- |
| `batch_consistency` | title/footer/page-number rectangles and slide size are uniform, no empty placeholder residue |
| `font_size_floor` | no run below the policy floors, no title above the line limit |
| `contrast_policy` | every measured text/background pair meets its threshold |
| `figure_geometry` | placed figures keep aspect ratio and minimum short side |
| `native_chart_inventory` | no native chart objects (otherwise disclosed) |
| `native_chart_preservation` | every starting-deck chart object is still present (otherwise disclosed) |
| `action_titles` | no content-page title is a bare topic label |
| `language_matches_task` | visible slide language matches the interpreted task language |

None of them is in `hard_ids`, none can emit `fail`, and none changes root or mechanical status;
`metrics.advisories` carries their counts. `human_review.review_queue` still lists every advisory
warning, and the full findings stay in `geometry-report.json` and `page-gold.json`, so the
separation between "does this delivery satisfy the contract" and "what did the audit measure"
never hides a defect. Advisory warnings are no longer duplicated into `exceptions`.

## `no_autofit` and `independent_rerender`

Two contract-ledger checks were added in 2.5.0; neither is in `hard_ids` and neither can emit `fail`.

| id | Passes when | Otherwise |
| --- | --- | --- |
| `no_autofit` | no slide part contains `a:normAutofit`/`a:spAutoFit`; template-owned master/layout parts are disclosed in `actual.template_owned` and stay byte-identical | `warn` with the offending slide parts listed |
| `independent_rerender` | a second, independent export of the delivered PPTX reproduces the delivered PDF text (similarity ≥ 0.99 per page) and preview pixels (share of pixels with a channel delta > 8 ≤ 0.5%) | `warn` with `INDEPENDENT_RERENDER_MISMATCH`; `skipped` when the delivered PDF came from an external renderer, when no audit exists, or when the saved audit belongs to an earlier PPTX |

`output/independent_audit.json` records the schema, thresholds, both exports, per-page text ratios
and pixel diffs, and the summary that the check reports. The comparison artifacts live in
`work/independent_audit/` and never enter the delivered deck.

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
- **Template fidelity**: `template-verification.json` and `template_map.json → slides[n]`
  (`layout_partname`, `master_partname`, `placeholders`, `planned_placeholder_bindings`, `fallbacks`,
  `autofit`, `warnings`).
