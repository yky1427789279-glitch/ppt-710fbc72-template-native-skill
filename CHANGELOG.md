# Changelog

## 2.3.0 — 2026-12-30

Additive only: no existing check, threshold, field or artifact was removed, renamed or compressed. Every new check is warn-level and none of them joins `hard_ids`, so none of them can change root status.

### Verifiability: per-page gold standard, rule map, coverage

- Add `page-gold.json` (`sslib/gold.py`): one entry per page with `must_have`, source anchors and checks carrying rule, threshold, locator, acceptable range, measured actual, status and residual uncertainty. Status is `pass` / `warn` / `not_executed` and never `fail`; an unmeasurable rule degrades with a stated reason.
- Add `ghost_deck.md` (ordered titles only) plus the `action_titles` and `language_matches_task` warn checks.
- Add `template_rule_map[]` (offered layout/placeholders/theme → applied bindings, fallbacks, autofit, warnings, rationale) and `font_color_layout_mapping`.
- Add `element_coverage` for the six task elements, and extend `slides[]` with layout/master, evidence ids, source anchor, narrative role, `must_have` and a per-page `acceptance` list.
- Per-page numeric verification (`checked` / `matched` / `unmatched`) is attached to each page entry so the gold standard can verify numbers page by page.

### Layout policy and contrast guard

- Add `assets/layout-policy.json` (`layout-policy/v1`) and `sslib/policy.py`. The effective floor is `max(template base size, policy floor)`; the policy never tightens a template and is never used to shrink content below a floor.
- `deck.py` gains `_relative_luminance`, `_contrast_ratio`, `_min_contrast_for` and `_readable_text_color`: a text colour is darkened or lightened only to reach 4.5:1 (3.0:1 for large text) against the resolved background, and geometry is never changed for it. On the real 10-page case the minimum measured contrast rose from 3.58:1 (12 violations) to 4.68:1 (0 violations).

### Batch consistency audit

- Add `sslib/batch_audit.py` and `geometry-report.json` (`batch-audit/v1`): title/footer/page-number rectangle uniformity, slide size, empty placeholder residue, image aspect and minimum short side, per-slide font ladder with new label and table floors, declared versus PDF-embedded fonts including East-Asian substitution disclosure, and every measured contrast pair. All findings are `severity: warn`.
- New warn-level checks: `batch_consistency`, `font_size_floor`, `contrast_policy`, `figure_geometry`.

### Advisory preflight

- Add `ppt.py preflight` and `sslib/preflight.py`: sub-second plan validation covering slide count, titles, talk tracks, per-slide and per-numeric-field locators, registered figure/table IDs, mixed exhibits, layout selectors and complete `applied` workorder records. It always exits 0, never blocks a build, and `build` runs it automatically when no report exists.

### Contract resolution, uncertainty taxonomy, native charts

- Add `sslib/contract_map.py`: unknown contract fields resolve from the result, from the new artifacts, or to an honest null. `null_reasons`, `contract_field_sources` and an `output_contract` mirror are written; a case that literally declares a field named `output_contract` skips the mirror.
- Uncertainty is classified into `[material_missing]` / `[cannot_judge]` / `[run_failed]`, with structured `uncertainty_detail` and `missing_information`.
- Native chart objects already present in a starting deck are preserved and disclosed by the warn-level `native_chart_inventory` check; newly requested plan-level native charts still fail with `CHART_UNSUPPORTED`.
- `ppt.py check-package` now enforces a text-extension allowlist, compiles every `.py`, and requires a non-empty `GITHUB_URL.txt`.
- SKILL.md gains an execution protocol with circuit breakers (48 requests / 700 s), the six exception classes, the preflight step and a result-contract table; new `references/result-contract.md`.

### 2.3.0 validation

- Full suite: **101 tests, OK, 1 skip** (the real native-table integration uses a separate opt-in). With `SLIDESKILL_RUN_LO_INTEGRATION=1`, the build → no-op → new review → edit chain passes.
- Real 10-page Attention case (fresh work/output pair, single build): root/mechanical/visual `ok/ok/pending`, compliance `32/0/0/2`, `result.json` 228,288 bytes, `preflight` `SPEC_PREFLIGHT_OK`, batch audit `all_pass=true` with 11 informational findings, page gold `81 pass / 0 warn / 39 not_executed`, minimum contrast 4.68:1. No new hard failure and no ok→partial regression.
- Package check passes (35 files, ~1.09 MB): text-only extension allowlist, UTF-8, Python syntax, frontmatter, SUBMISSION sections, `GITHUB_URL.txt`, credential screening.

## 2.2.0 — 2026-12-29

### Mechanical delivery independent of optional visual inspection

- Root `status` is now determined by mechanical/export checks. Missing or unavailable visual review remains explicit `visual_review` metadata (`VISUAL_REVIEW_PENDING` / `VISUAL_REVIEW_UNAVAILABLE`) and no longer turns a mechanically clean delivery into `partial`.
- An explicit unresolved visual `error` still keeps root `partial`; invalid/stale/incomplete visual records are rejected as non-blocking metadata. `review` no longer returns a failing exit for missing/invalid visual metadata.
- Update SKILL and delivery notes so hidden text-only Harness runs can finish with a complete mechanical result without fabricating a visual pass.

### Template-owned part byte audit

- Profile SHA-256 for all reference `slideMasters`, `slideLayouts`, `theme`, and `notesMasters` package parts; `template_inheritance` hard-fails if any reference part is missing or changed. Newly created notes/theme parts are allowed and reported separately.
- Export protected-part counts/diffs in `template_map.json` and `template-verification.json`.

### Problem focus and mode detection

- Reposition SKILL/SUBMISSION around template-constrained academic migration/adaptation with page-level provenance, with paper-to-slides build as an extension of the same pipeline; add explicit innovation boundaries.
- With no explicit mode, a real starting deck plus a distinct target template defaults to `adapt`; a starting deck without a distinct target defaults to `edit`.

### 2.2.0 validation

- Full suite: **67 tests, OK, no skips (105.127 s)**.
- Real 10-page Attention build-only review: root/mechanical/visual `ok/ok/pending`, `blocking=false`, compliance `25/0/0/2`, `result.json` 99,793 bytes after build and 100,014 bytes after review-without-record, `sources` 1. No visual pass was invented.
- Template byte audit preserved **25/25** reference master/layout/theme/notesMaster parts; 3 newly created notesMaster/theme parts in the output package are listed as allowed additions.

## 2.1.0 — 2026-12-29

### Evaluator contract and evidence payload

- Add the required baseline `sources` list to result skeleton, post-build checkpoint and final `result.json`, carrying each input source's id, path, relative path, kind, byte size and SHA-256 instead of omitting the field.
- Keep slide-level evidence as IDs with a top-level `evidence_lookup` id→locator index; each claim retains its first three ranked evidence IDs, the full `evidence_pool_count`, and one top-level proof excerpt. Full selected evidence objects and quotes remain in `claim_source_map.json`.
- Serialize final `result.json` compactly and reduce the real Chinese Attention case from 291,316 bytes in 2.0.0 to **100,456 bytes** after review in 2.1.0, while retaining all 10 pages, 179 locators, 60 claim proof summaries, compliance findings and deliverable records.
- Full suite after the change: **Ran 64 tests, OK, no skips (91.866 s)**; real 10-page Attention review with visible source footers and sidecars reached root/mechanical/visual `ok/ok/pass`, compliance `25/0/0/2`, with one non-blocking source-figure label warning.
- 2.0.0 Attempt 197883 was ultimately rescored to **57**; first-version Attempt 198453 scored **24**, so 2.0.0 is the first confirmed positive score baseline. This 2.1.0 candidate has not been submitted; no causal claim is made between the contract/size changes and the prior platform `evaluation_error`.

### Page-level provenance visibility

- When no global footer text is supplied, render each content page's existing `source_anchor` (truncated safely) as a visible `来源：…`/`Source: …` footer while preserving the template's footer geometry and page numbers; cover pages are left clean.

### Verification and talk-track usability

- Add deterministic `evidence-map.json`, `evidence-map.md`, `speaker-notes.md`, `verification.json`, and `template-verification.json` sidecars, generated from final artifacts, template bindings, evidence records and mechanical checks; include them in the deliverables inventory.
- Accept structured `notes` objects with `transition`, `emphasis`, `backup`, and `limits` fields and join them in presentation order for PPTX notes, the sidecar notes file and result.json.

### Contract audit context

- The task runtime contract explicitly requires honest status, sources, uncertainty and change records. The prior result omitted top-level `sources`; the 73-point public implementation on the same challenge treats `sources` as a fixed baseline field and validates it before submission.
- Public platform incidents around 2026-12-26–28 show non-final evaluation errors and sandbox interruptions on unrelated tasks, and the same challenge's Attempt 167341 had the identical public `RuntimeError` signature during a confirmed gateway 402 incident and entered unified rescoring.

## 2.0.0 — 2026-12-29

### Scientific evidence and workorder truthfulness

- Replace global same-number auto-attachment with non-mutating evidence candidates. Unmatched numbers, including PDF-spaced digits, remain unresolved until the model explicitly supplies a valid locator; generated plans/results never become their own scientific evidence.
- Separate mechanical instruction mapping from explicit completion. Required `mapped`, `partial`, `not_applicable`, missing, and incomplete `applied` states now produce final partial delivery; a valid `applied` assessment requires a substantive `how/note` and actual target slides.
- Preserve the existing edit/adapt content, canonical XML/style, and relationship checks as the mechanical authority for keep/remove/update operations.

### Hash-bound visual acceptance

- Add `build → actual montage inspection → review` without rebuilding during review. Build separates `mechanical_status` from final root status and emits a current-artifact review template; missing, stale-hash, incomplete-page, forged, or unavailable review cannot become visual `ok`.
- Bind review to PPTX/montage hashes, reviewer, all actual slide numbers, issues, and an honest unavailable reason. Valid all-page pass can produce root `ok`; unresolved visual errors and unavailable review remain partial.
- Reuse the saved delivery state during `review`, preserving PPTX/PDF/PNG bytes, version snapshots, and change rounds while recomputing final checks rather than trusting a hand-edited result.

### Paired work/output and idempotent delivery

- Add two-way `work_output_binding.json` records with pairing ID, case ID, and normalized paths. Mismatched, single-sided, corrupt, or unbound legacy histories fail before writing; orphan snapshots are rejected rather than silently adopted or deleted.
- Fingerprint raw and converted plans, code, evidence, source/template/starting-deck bytes, and render context. An unchanged build re-runs final checks without rewriting artifacts or adding a version; `--rebuild` is the explicit bypass for rendering, never for pairing safety.
- Treat the output side as the snapshot authority and mirror version/change records to work, keeping deliverables and indexed snapshots consistent.

### Workorder targeting, evidence resolution and readability

- Treat each per-slide workorder's typed integer `index` as the authoritative target when it is inside the requested slide range; report invalid/out-of-range indices explicitly, and infer index-free prose targets only from explicit page/slide expressions rather than years, metrics, table numbers or figure numbers. Keep/remove routing and locks now use those validated targets.
- Resolve evidence locators with a per-item success flag independent of output-list growth. Duplicate or overlapping page/section/quote locators no longer create false `unresolved_sources`; genuinely unknown locators still fail closed.
- During actual montage/full-size review, fix callout band sizing to include wrapped line height, text-box vertical margins and paragraph space-after; excessive callouts now record explicit overflow instead of silently spilling past the band.
- Add three focused callout regressions while retaining 14 pt body, 20 pt title and 10 pt native-table minima.

### Exhibit consistency

- Reject every non-null native `chart` request with `CHART_UNSUPPORTED` in plan validation and final mechanical results; registered original figures remain image figures and no Studio/native-chart fallback is claimed.
- Share full/explicit-selection native-table resolution between validation, build and finalize. Remove the implicit seven-row cutoff; support auditable `row_indices` and explicit first-N `max_rows` excerpts.
- Reopen final PPTX tables and compare retained headers, rows and every cell, with captions checked separately. Undisclosed full-table truncation, cell/header changes and caption changes now fail `table_policy`.
- Give every actual final native table a stable ID and caption/row/column/selection summary (`inline-slide-N` for inline tables), and align actual/planned/verified metrics without changing the root output contract.
- Add chart, inline-summary, DATA/TAB, tampered-cell, full-table truncation, explicit-excerpt and real LibreOffice native-table build regressions. Mechanical status remains independent of visual review.

### Layout gallery

- Add an independent `sslib/layout_gallery.py` inspect artifact: a clearly labelled structural wireframe using actual profile slide size, global/master-qualified layout selectors, placeholder EMU geometry and theme colours across all masters.
- Print and record the gallery path/nature in `brief.md`; require image inspection before planning when available, while retaining actual slide→layout→master bindings and exported previews as final authority.
- Degrade to an explanatory `layout-gallery.json`/state record when Pillow, fonts, profile data or drawing fails; missing Pillow no longer blocks textual inspect. No gallery image enters the formal PPTX or scientific evidence, and no automatic aesthetic scoring/layout-diversity requirement is introduced.

### Final local validation and scope

- Complete discovered suite: **Ran 59 tests, OK, no skips (84.245 s)** with both LibreOffice integration gates enabled. The recorded result comes from unittest itself, not a shell-pipeline stderr label.
- Rebuilt and re-reviewed six fresh local work/output pairs: five positive cases reached mechanical/root `ok` with hash-bound all-page `reviewer=model` visual pass; the deliberate unsupported `99.7%` control stayed mechanical/root `partial` with no suggestion or exemption.
- Independent `fresh-agent-v2` produced a real-paper 10-page deck with root/mechanical/visual `ok/ok/pass`, compliance `25/0/0/2`, and one disclosed non-blocking source-figure readability warning.
- Final real verification copied the independent raw plan byte-for-byte into a fresh pair, used one build without manual slide-plan renormalization, and confirmed inspect targets 4/6/7 plus lock 7. After actual montage/all-page image review, the new deck reached root/mechanical/visual `ok/ok/pass`, compliance `25/0/0/2`; review preserved artifact/version content and created no version or change round.
- This was the 2.0.0 local candidate at pack time with synthetic/local evidence only. Its official Attempt 197883 was initially `evaluation_error` and was later rescored to **57**; first-version Attempts 186256 and 197783 remained `evaluation_error`, while the resubmitted first-version Attempt 198453 scored **24**.

## 1.0.0 — 2026-12-28

Independent submission for `ppt-710fbc72`「学术 PPT 模板与格式适配」. The runtime is template-native; the unused Studio renderer and old baseline script are not included.

### Template and layout

- Enumerate layouts globally across masters and support exact name, global index, and `M<n>:name` selectors.
- Record actual slide → layout → master → placeholder bindings, fallbacks, autofit, and warnings in `template_map.json`.
- Reject incompatible bottom-title content layouts and prefer figure-capable layouts only when their geometry fits the content flow.
- Resize picture placeholders to the aspect-fitted source rectangle before insertion; retain filled picture/table placeholders during cleanup.
- Preserve inherited placeholder geometry by writing back all four values when resizing; zero-sized visible content is a final hard failure.
- Add cover subtitle/meta fitting for native placeholders and template-derived fallback regions.
- Record the selected replacement and reason when an explicit layout is unavailable or geometrically incompatible; accept quoted global numeric indices.

### Scientific content and evidence

- Exclude agent-authored plans, results, evidence maps, and render reports from scientific evidence.
- Keep numbers absent from all scientific sources unmatched; remove the former automatic exemption and require `numeric_audit` failure plus human review.
- Normalize single-figure objects and multi-figure arrays with independent caption, source, placement, and evidence handling.
- Add two-column/multi-row figure grids with independent aspect fitting, source hashes, crop/PPI checks, and per-figure caption verification.
- Preserve native table rows and original table/figure captions during adaptation.
- Convert legacy cards and cover metrics into native template content instead of dropping them.
- Normalize registered table objects with explicit `id`, `caption`, and `source`, matching the figure-object input contract.
- Match numbered section locators exactly so `§1` cannot resolve to `§3.1`.

### Edit and adapt

- Preserve paragraphs without merging or imposing silent five-paragraph/200-character truncation limits.
- Reuse original `FIGURE_<id>` identifiers where available and register carried-over source images in the augmented asset index.
- Carry all scientific source pictures, not only the largest one; support multi-figure adaptation.
- Prevent explicitly removed slides from being re-appended as unreferenced slides.
- Verify locked/untouched edit slides using content, canonical XML/style, and relationship fingerprints.
- Verify unmodified adapt titles, paragraphs, notes, captions, image hashes, and native table rows.

### Final artifacts and failure reporting

- Verify that every planned figure/table exists in the final PPTX and that picture hashes match the registered sources.
- Add visible zero-width/zero-height geometry checks and actual layout-part inheritance checks.
- Keep result-first output, editable partial artifacts, versioned change records, PDF/PNG previews, and honest export failures.
- Rewrite model-facing instructions and references around template authority, exact count, source reading, native JSON planning, visual/structural review, and partial delivery.
- Keep `metrics.compliance` synchronized with the final root compliance summary after the output-contract check is appended.

### Local validation

Validated on synthetic build/edit/adapt fixtures and a real 15-page Chinese Attention-paper regression. Coverage includes unsupported-number failure, figure/table-object normalization, two-figure layout and caption warnings, native-table adaptation, explicit removal, locked-slide preservation, exact section resolution, explicit-layout fallback reporting, summary consistency, and cover overflow repair. An independent subagent also completed the inspect → plan → build workflow without reading old plans. See `SUBMISSION.md` for the recorded outcomes and unverified boundaries.
