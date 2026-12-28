# Changelog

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
