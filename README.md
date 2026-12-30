# weekly-skill — template-native academic PPT

A text-only Skill for `ppt-710fbc72`「学术 PPT 模板与格式适配」. It builds, edits, or adapts an editable academic presentation from `/input` while preserving the supplied template and maintaining page-level scientific provenance.

Current candidate: **2.5.0 (2026-12-30, local only — not published and not submitted)**. The published and submitted version is **2.3.0** (public commit `c5db742…`, Attempt 198606). Primary use is template-constrained migration/adaptation of an existing academic deck on a real master/layout-based template; paper-to-slides build and targeted edit share the same plan and audit path. It keeps the required baseline `sources`, compact evaluator-facing `result.json` (IDs plus locator lookup and per-claim best-excerpt proofs; full mapping remains in `claim_source_map.json`), deterministic review sidecars, structured talk-track support, visible per-page source footers, and byte-level checks for template-owned master/layout/theme parts. 2.3.0 added an advisory plan preflight, a layout policy asset with a contrast guard, a batch geometry/typography/contrast audit, a per-page gold standard with a ghost deck, a per-slide template rule map, six-element coverage, a three-class uncertainty taxonomy, and contract-field resolution with null reasons. 2.4.0 added an early print-only preflight inside `build`, a locked-slide preflight check, starting-deck native chart preservation reporting, and a `template_relation` hint. **2.5.0 reshapes the instruction surface into a protocol** (`SKILL.md` 27,506 → 13,925 B: hard rules, numbered workflow, content rules, a validation table keyed by real check ids, failure modes, budget), adds a machine-readable `assets/deck.schema.json` plus an `inspect`-generated `work/deck.template.json` scaffold, renders every source PDF page to `work/source_pages/` with a contact sheet so the model can read the pages it quotes and crops, writes explicit no-AutoFit text bodies with a `no_autofit` check, and runs an independent second export (`independent_rerender`, `output/independent_audit.json`) that compares delivered PDF text and preview pixels. Advisory findings are no longer duplicated into `exceptions`. Root status follows mechanical/export checks; visual review is separate disclosed metadata. Validation evidence is synthetic/local only, not an official Harness score.

The model reads the paper and writes one `work/deck.json`; deterministic Python handles source indexing, template/master/layout inheritance, native placeholders, figure/table layout, evidence mapping, numeric audit, PDF rendering, and final compliance.

## Runtime contract

The evaluator installs this directory at `/skills/weekly-skill`.

- Inputs: `/input/case.json`, `/input/task.md`, `material.json`, `artifacts/slide-workorder.json`, resources, target template, and a starting deck when required.
- Working directory: `/app/work`.
- Final artifacts: `/app/output`.
- `result.json` retains the original output-contract fields and records status, sources, uncertainty, exceptions, and changes. It additionally separates `mechanical_status` from the hash-bound `visual_review` record/state.

## Quick start

Run from `/app`:

```bash
python3 /skills/weekly-skill/scripts/ppt.py inspect
# Read work/reading_pack.md and the relevant pages in work/paper.txt.
# Open work/source_pages/contact-sheet.png, then the pages you quote or crop.
# If image inspection is available, view work/layout-gallery.png; else use the textual profile.
# It is a structural wireframe, NOT an Office render/template visual preview.
# Copy work/deck.template.json to work/deck.json and replace every _todo.
# Field contract: references/deck-schema.md; machine-readable: assets/deck.schema.json.
python3 /skills/weekly-skill/scripts/ppt.py preflight   # advisory, sub-second, always exits 0
python3 /skills/weekly-skill/scripts/ppt.py build
# Open output/preview/montage.png (and full-size slide PNGs), fill work/visual-review.json, then run review.
python3 /skills/weekly-skill/scripts/ppt.py review
```

A mechanically clean build is `status: ok` with `VISUAL_REVIEW_PENDING` as explicit non-blocking visual metadata; this is expected, not a reason to fabricate a pass or rebuild without changes. `review` reuses `work/delivery_state.json`, recalculates necessary final checks/result from the saved build state and current hashes, and never rebuilds the PPTX, rerenders, or creates a version. Use an honest `status: unavailable` plus `reason` when no image-capable reviewer exists; no visual pass is claimed, and mechanical delivery remains separately reported.

For local fixtures, equivalent explicit arguments are available:

```bash
python3 scripts/ppt.py inspect --input CASE_DIR --work WORK_DIR --output OUTPUT_DIR
python3 scripts/ppt.py build --input CASE_DIR --deck PLAN_JSON --work WORK_DIR --output OUTPUT_DIR
# After real montage inspection and filling WORK_DIR/visual-review.json:
python3 scripts/ppt.py review --work WORK_DIR --output OUTPUT_DIR
# Optional alternate record: python3 scripts/ppt.py review --work WORK_DIR --output OUTPUT_DIR --review REVIEW_JSON
# Force a real rerender/version only when the unchanged-build no-op is not intended:
python3 scripts/ppt.py build --input CASE_DIR --deck PLAN_JSON --work WORK_DIR --output OUTPUT_DIR --rebuild
```

## One work/output pair per case

Use sibling directories dedicated to one case: `/app/work` for mutable state and `/app/output` for delivered artifacts (or matching `WORK_DIR` and `OUTPUT_DIR` locally). Do not point a new work directory at an old output, or an old work directory at a new output. `inspect`/`build` establish a random pairing for a new, history-free pair; both directories contain `work_output_binding.json` with the same `pairing_id`, `case_id`, and normalized absolute `work_dir`/`output_dir` paths.

Every `build` and `review` validates both binding files and the version/snapshot indexes **before its first write**. A missing, one-sided, malformed, wrong-path, or wrong-case binding fails with `WORK_OUTPUT_MISMATCH`; no result or artifact is written to make the combination fit. An unbound legacy directory with generated history is never silently adopted. Keep its files intact and choose a new empty work/output pair, or keep only one side and choose a new empty counterpart. `--rebuild` does not override a pairing error. Split version indexes, missing indexed snapshots, and unindexed PPTX/plan/diff files under `output/versions/` are likewise rejected rather than automatically merged, listed as valid deliverables, or deleted.

## Unchanged build = safe no-op/re-finalize

When the plan bytes, code, current evidence/figure context, template and starting-deck bytes, source assets, and artifact-affecting render configuration are unchanged, a repeated `build` with a complete `delivery_state.json` and matching current artifacts does **not** rewrite the PPTX/PDF/PNGs and does **not** add a version, diff, or change round. `--label` and `--reason` are annotations only and cannot force a content version by themselves. The version index is authoritative in the same `output` directory as its snapshots and mirrored to `work`.

The no-op is not a cached success: it reopens the current PPTX, reruns final mechanical checks, regenerates the result/report records, and reads the current `work/visual-review.json`. A review created after the previous build therefore takes effect without rendering again. Missing review remains `VISUAL_REVIEW_PENDING` metadata while mechanical checks can keep root `ok`; a valid all-page pass adds `visual_review.status: pass`. If a matching fingerprint is found but the saved delivery/artifact state is incomplete, the command fails with `DELIVERY_STATE_INCOMPLETE` instead of trusting an old result; repair the state or explicitly use `build --rebuild` to render a new version. `review` retains its stricter invariant: it never rewrites PPTX/PDF/PNGs or creates a version/change round.

## Modes

| Mode | Author writes | Preservation contract |
|---|---|---|
| `build` | One entry per planned slide | Target template masters/layouts/theme/size and native placeholder relationships |
| `edit` | Only requested changes | Locked/untouched slides retain content, canonical XML/style, and relationships |
| `adapt` | Only requested changes | Unmodified source paragraphs, notes, captions, image hashes, and native table rows |

Unmentioned edit/adapt slides remain in source order by default. Explicitly removed slides are not re-appended.

## Main capabilities

- Global layout enumeration across multiple masters; exact name, global index, and `M<n>:name` selectors.
- `work/layout-gallery.png`: an inspect-time structural wireframe with actual slide/placeholder geometry, global selectors, master identity and profiled theme colours; `work/layout-gallery.json` records availability and fonts/pixel mapping. It is not an Office render, aesthetic score, final-slide preview, or scientific evidence.
- Per-slide verification against the actual layout and master parts, recorded in `template_map.json`.
- Aspect-fitted picture placeholders and independent multi-figure grids with per-image captions, source evidence, and final hash checks.
- Editable native tables, method/conclusion cards, claim bands, callouts, and clean newly generated speaker notes.
- Backward-compatible conversion of `cards` and cover `metrics` into native template content rather than silently dropping them.
- Human-readable source locators and claim/field-level evidence maps.
- Numeric audit over visible text and table cells; unsupported numbers fail instead of receiving automatic exemptions.
- PDF/PNG rendering, text-fidelity and clipping checks, visible zero-geometry detection, edit/adapt preservation checks, and versioned change records.
- Result-first degradation: a contract-shaped result exists from `inspect`, and unresolved hard requirements produce `status: partial` with reasons.
- Advisory plan preflight (`ppt.py preflight`): slide count, titles, talk tracks, per-slide and per-numeric-field locators, registered figure/table IDs, mixed-exhibit pages, layout selectors, locked slides, and complete `applied` workorder records — checked in under a second, never blocking. `build` also runs it print-only before plan conversion, so a plan defect is visible in the same turn without writing anything to the work tree.
- `compliance_checks` is the contract ledger; the audit measurements (`batch_consistency`, `font_size_floor`, `contrast_policy`, `figure_geometry`, `native_chart_inventory`, `native_chart_preservation`, `action_titles`, `language_matches_task`) live in `advisory_findings` with the same per-check shape. None of them is a gate, none can emit `fail`, and none changes root or mechanical status.
- Starting-deck native chart preservation: chart objects in the source deck are counted and compared with the delivered deck; a dropped chart is disclosed as a warn-level check plus a `NATIVE_CHART_DROPPED` exception with a concrete mitigation.
- `template_relation` hint (`no_starting_deck` / `same_file` / `same_design` / `different_design`, `hint_only: true`) makes the migration-versus-in-place decision auditable without overriding routing.
- Layout policy (`assets/layout-policy.json`) with an explicit precedence rule (`max(template base, policy floor)`), plus a contrast guard that darkens or lightens a text colour only to reach 4.5:1 (3.0:1 for large text) and never changes geometry.
- Batch audit over the final PPTX: title/footer/page-number rectangle uniformity, slide size, placeholder residue, image aspect and minimum short side, font ladder and floors, declared versus PDF-embedded fonts (including East-Asian substitution), and every measured contrast pair — written to `geometry-report.json`.
- Per-page gold standard (`page-gold.json`) with rule, threshold, locator, acceptable range, measured actual and status per page, plus `ghost_deck.md` for the title-only narrative test.
- Per-slide template rule map (offered layout/placeholders/theme → applied bindings, fallbacks, autofit, warnings, rationale) and a font/colour/layout mapping block.
- Six-element coverage (论文主线 / 页结构 / 图表引用 / 讲解逻辑 / 模板约束 / 导出渲染), a three-class uncertainty taxonomy (`[material_missing]` / `[cannot_judge]` / `[run_failed]`), contract-field resolution with `null_reasons`, and disclosure of native chart objects preserved from a starting deck.

## Outputs

`/app/output/` contains:

- `presentation.pptx` and, when LibreOffice is available, `presentation.pdf`;
- `preview/montage.png` and `preview/slide-NN.png`;
- `result.json`, `claim_source_map.json`, `plan.json`;
- `template_map.json`, `change_records.json`, `time_record.json`, and version records;
- `page-gold.json`, `ghost_deck.md`, `geometry-report.json` (2.3.0 per-page standard, title-only narrative, batch audit).

Work additionally contains `preflight_report.json`. All new result blocks and checks are warn-level; see `references/result-contract.md` for the full field contract.

A clean preview is not sufficient: inspect both `result.json` and `template_map.json`. Work also contains `visual-review.template.json` and `delivery_state.json` for the separate review stage. Both sides contain the matching `work_output_binding.json`; output's `deliverables` includes only indexed version PPTX snapshots.

At inspect time, if image inspection is available, you may view `work/layout-gallery.png`; otherwise use the textual layout list/profile. The gallery is one optional layout-selection input; it does not require layout diversity or provide automatic aesthetic scoring. Final acceptance still depends on actual slide→layout→master/placeholder bindings in `template_map.json` and the exported montage/full-size previews. The gallery is never added to the formal PPTX or the result's scientific evidence. If Pillow or drawing fails, inspect prints and writes `gallery unavailable` with a reason while preserving the textual layout list and the rest of inspect.

## Optional visual review metadata

If image inspection is available, the reviewer writes `work/visual-review.json` (or passes `--review PATH`) after actually viewing the current montage. Required fields are `pptx_sha256`, `montage_sha256`, `reviewer`, `status`, `reviewed_slides`, and `issues`.

| Record | Mechanical checks | Root result |
|---|---|---|
| Missing | All pass | `ok`, `mechanical_status: ok`, `VISUAL_REVIEW_PENDING` (non-blocking) |
| `pass`, all actual pages, current hashes, no unresolved error | All pass | `ok`, `visual_review.status: pass` |
| `issues` with an unresolved `error` | All pass | `partial`, `VISUAL_REVIEW_ISSUES_ERROR` |
| `unavailable` with non-empty reason | All pass | `ok`, `VISUAL_REVIEW_UNAVAILABLE`; no pass claimed |
| Stale hash, missing reviewer, malformed JSON, or missing-page `pass` | All pass | Rejected `VISUAL_REVIEW_INVALID` metadata, root `ok`, no pass claimed |
| Any visual state | Any hard failure | Mechanical failure remains `partial` with its failed check IDs (or `failed` when no readable PPTX exists) |

Issues use `{slide, severity: error|warning|info, code, message, resolved}`. For `pass`, all actual slide numbers must appear exactly once in `reviewed_slides`; unresolved errors are forbidden. `issues` with complete coverage and only non-errors are disclosed without blocking. `unavailable` requires an honest `reason` and still binds both current hashes.

The root `visual_review` includes the validated status, raw review record, current PPTX/montage hashes, actual and reviewed slide lists, normalized issues, and validation errors. `compliance_checks` remains the mechanical channel. Status reasons begin with `MECHANICAL_CHECKS_PASSED`/`MECHANICAL_CHECKS_FAILED`/`MECHANICAL_ARTIFACT_FAILED` and include the visual reason code. Neither command trusts a hand-edited prior `result.json`.

## Dependencies

Python 3.10+ with `python-pptx`, PyMuPDF, Pillow, and PyYAML for package validation. LibreOffice (`soffice`) is required for PDF/PNG rendering. Without LibreOffice, the PPTX is still produced and missing export/previews are reported honestly. Inspect treats Pillow as optional for the new gallery: absence is recorded explicitly and does not block textual inspection (other image-dependent build/render capabilities retain their existing requirements).

The submission itself contains only UTF-8 text: no PPTX/PDF fixtures, binary assets, credentials, symlinks, or prepared formal case answers.

## Package layout

```text
SKILL.md
scripts/ppt.py
scripts/sslib/                 core, intake, layout_gallery, evidence, plan, deck,
                               render, static_qa, pairing, versioning, visual_review, finalize,
                               policy, preflight, batch_audit, gold, contract_map, result_enrich,
                               source_pages, scaffold, independent_audit
assets/layout-policy.json      effective font/contrast/geometry thresholds (layout-policy/v1)
assets/deck.schema.json        machine-readable deck.json contract (JSON Schema 2020-12)
references/deck-schema.md
references/story-and-layout.md
references/failure-playbook.md
references/result-contract.md  every result.json field, the new checks, and how to re-check a claim
examples/                     marked schematic JSON examples
README.md  SUBMISSION.md  CHANGELOG.md  LICENSES.md
manifest.json  GITHUB_URL.txt
```

`inspect` additionally writes `work/source_pages/` (per-page PNGs plus a contact sheet), `work/source_pages.json`, and `work/deck.template.json`; `build` writes `output/independent_audit.json` for the second-export comparison.

## Validate the package

```bash
python3 scripts/ppt.py check-package
# In the development `next/` layout, tests live beside (not inside) submission:
python3 -m unittest discover -s ../tests -p "test_*.py" -v
# Focused P2 tests:
python3 -m unittest discover -s ../tests -p "test_p2_pairing_noop.py" -v
```

The package check covers UTF-8 text-only extensions, file/count/size limits, Python syntax, YAML frontmatter, required submission sections, `GITHUB_URL.txt`, and credential-literal screening. Tests generate binary fixtures only in temporary directories or a regression directory outside `submission`. P2 coverage includes repeat no-op hash/version/change-round invariance, changed-deck versioning, both cross-pair combinations, legacy-history refusal, newly added review settlement, explicit `--rebuild`, and orphan-snapshot rejection. The opt-in real LibreOffice integration additionally performs build → no-op/new review → edit. None of these state/schema tests permits an automated visual-pass claim.

## Scope and limits

One case and its supplied scientific sources; Chinese or English; template geometry determines what can be readable. Scanned/encrypted PDFs, missing extraction, unavailable rendering, and absent templates are explicit exceptions. The Skill does not redraw figures from pixels, infer unavailable values, or conceal incomplete adaptation.

See `SUBMISSION.md` for the task rationale and this version's actual local regression evidence.
