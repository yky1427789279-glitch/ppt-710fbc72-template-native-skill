# Changelog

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
- This is a finalized local candidate with synthetic/local evidence only. No 2.0.0 submission, publication or official score is claimed; first-version Attempts 186256 and 197783 are known as `evaluation_error` without valid scores.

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
