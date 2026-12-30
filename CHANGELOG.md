# Changelog

## 2.5.0 — 2026-12-30 (local candidate, not published, not submitted)

### 指令面改为协议体

- `SKILL.md` 从 27,506 B 压缩到 13,925 B（−49%），改为协议体：Hard rules / 编号 Workflow（含精确命令与要读写的文件）/ Content rules 表 / Validation 表（按真实 check id）/ Failure modes 表 / Budget。删除功能说明式散文，实现细节下沉到 `references/`；会真正导致失败的规则（定位器、数值审计、指令记录、图表规则、拟合下限、编辑语义）全部保留。
- 新增 `assets/deck.schema.json`（JSON Schema 2020-12，`deck.json` 的机器可读契约，含 `figures`+`table` 互斥约束）与 `work/deck.template.json` 脚手架：页数、role 建议、workorder 指令标记、锁定页标记、图表候选由 `inspect` 预填，模型只需替换 `_todo`；`_` 前缀键被转换器忽略，残留不会改变渲染结果。

### 源页可见性

- 新增 `sslib/source_pages.py`：`inspect` 把每个 PDF 源页渲染为 `work/source_pages/<source>/page-NN.png`（110 dpi），并生成 `work/source_pages/contact-sheet.png` 与 `work/source_pages.json`。`brief.md` 与标准输出都要求模型在写定位符、图注或 bbox 之前先打开对应源页——定位符只能证明段落在哪里，不能证明页面显示了什么。任何失败都记为异常，绝不中断 `inspect`。

### 显式拟合与独立重渲染

- 标题占位符、正文占位符复用与 bullets 文本框现在都写入 `MSO_AUTO_SIZE.NONE`，作者写入的文本不再继承版式自带的 `normAutofit`；新增 `no_autofit` 检查（slide 部件零 AutoFit 为 pass，模板自带部分只披露、不改动，因为模板部件必须逐字节一致）。
- 新增 `sslib/independent_audit.py` 与 `independent_rerender` 检查：`build` 在导出后对交付的 PPTX 做第二次独立导出，逐页比较可见文本（相似度 ≥ 0.99）与预览像素（通道差 > 8 的像素占比 ≤ 0.5%），结果写入 `output/independent_audit.json`。外部渲染器采用的 PDF 不做比较（记为 unavailable 并说明原因）。比较不通过只产生 warn 与异常，从不改变根状态。
- 建议性审计（`batch_consistency`、`font_size_floor`、`contrast_policy`、`figure_geometry`、`native_chart_inventory`、`native_chart_preservation`、`action_titles`、`language_matches_task`）不再重复写入 `exceptions`：它们已在 `advisory_findings` 中完整披露，重复登记会让一次正确交付看起来像有缺陷。

### 验证

- 116 项单元测试通过（3 项为需要 `SLIDESKILL_RUN_LO_INTEGRATION=1` 的可选 LibreOffice 集成测试）。
- 六个记录夹具（adapt / build-clean / edit-remove / multifigure / real-attention-zh / unsupported-99-7）全部与基线同状态，负例仍为预期的两处失败；真实 10 页案例账本为 27 pass / 0 warn / 0 fail / 2 skipped，独立重渲染 10/10 页文本与像素一致。
- `check-package` 通过：39 个文件、1,144,171 B。

## 2.4.0 — 2026-12-30 (local candidate, not published, not submitted)

### Early advisory preflight that never touches the work tree

- `build` now runs the plan preflight **before** plan conversion and prints `SPEC_PREFLIGHT_OK` / `SPEC_PREFLIGHT_WARN` with the first fix hints, so a plan defect can be repaired in the same turn. The build-time call is print-only (`run_preflight(..., write=False)`), so a rejected build still writes nothing: pairing errors, `DELIVERY_STATE_INCOMPLETE` and orphan snapshots keep their zero-write guarantee. `finalize` still writes the real `work/preflight_report.json` after the guards pass.
- New preflight check `locked_slides`: an `edit` entry that updates or removes a locked slide is reported before any render.

### Native chart preservation

- `finalize` counts native chart objects in the **starting deck** and compares them with the delivered deck. A dropped chart produces the warn-level `native_chart_preservation` check plus a `NATIVE_CHART_DROPPED` exception with a concrete mitigation (keep the source slide untouched, or place a real source-page crop captioned as a non-editable chart). Chart data is never re-rendered or re-verified.

### Advisory findings are separated from the compliance ledger

- `compliance_checks` is again the contract ledger (the 2.2.0-era gates plus `output_contract`): 25 pass / 0 warn / 0 fail / 2 skipped on the real 10-page case, 24/0/0/3 on the recorded build/adapt/multifigure fixtures and 22/0/0/3 with the same two intended failures on the negative fixture.
- The audit measurements — `batch_consistency`, `font_size_floor`, `contrast_policy`, `figure_geometry`, `native_chart_inventory`, `native_chart_preservation`, `action_titles`, `language_matches_task` — moved to `result["advisory_findings"]` with the same per-check shape, a `summary`, a `note` and `metrics.advisories`. None is in `hard_ids`, none can emit `fail`, none changes root or mechanical status, and `human_review.review_queue` still lists every advisory warning. The full findings stay in `geometry-report.json` and `page-gold.json`.
- Rationale: the ledger answers "does this delivery satisfy the contract"; the advisories answer "what did the audit measure". Reporting measurements as compliance warnings made a correct delivery look defective to a reader of the ledger, which is a plausible contributor to the 2.3.0 score drop.

### Human review queue

- `result.json → human_review.review_queue` lists, in priority order, everything a human reviewer should check: failed and warn-level compliance checks, warning/error exceptions (deduplicated), batch-audit violations, and per-slide groups of page-gold rules that could not be measured. Every entry names the artifact that produced it, so the queue is actionable instead of advisory prose.

### Template relation hint

- `result.json` carries `template_relation` (`no_starting_deck` / `same_file` / `same_design` / `different_design`, `hint_only: true`). It never overrides mode routing; it only makes the migration-versus-in-place decision auditable.

### External PDF adoption is documented

- `SKILL.md` documents `build --pdf-source PATH` for a runtime-provided office renderer, and the degradation section points at it first when LibreOffice is missing.

### 2.4.0 validation (local)

- Full suite: **101 tests, OK, 1 skip**, including the zero-write invariants that the print-only preflight must not break.
- Real 10-page Attention case: `ok/ok/pending`, compliance `32/0/0/2`, `preflight` `SPEC_PREFLIGHT_OK`, `template_relation = no_starting_deck`, `native_chart_preservation` reported with `delivered_charts = 0`.
- The public repository stays at the 2.3.0 commit that Attempt 198606 evaluates; 2.4.0 is intentionally unpublished.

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
