# weekly-skill — template-native academic PPT

A text-only Skill for `ppt-710fbc72`「学术 PPT 模板与格式适配」. It builds, edits, or adapts an editable academic presentation from `/input` while preserving the supplied template and maintaining page-level scientific provenance.

The model reads the paper and writes one `work/deck.json`; deterministic Python handles source indexing, template/master/layout inheritance, native placeholders, figure/table layout, evidence mapping, numeric audit, PDF rendering, and final compliance.

## Runtime contract

The evaluator installs this directory at `/skills/weekly-skill`.

- Inputs: `/input/case.json`, `/input/task.md`, `material.json`, `artifacts/slide-workorder.json`, resources, target template, and a starting deck when required.
- Working directory: `/app/work`.
- Final artifacts: `/app/output`.
- `result.json` retains the original output-contract fields and records status, sources, uncertainty, exceptions, and changes.

## Quick start

Run from `/app`:

```bash
python3 /skills/weekly-skill/scripts/ppt.py inspect
# Read work/reading_pack.md and the relevant pages in work/paper.txt.
# Write work/deck.json using SKILL.md and references/deck-schema.md.
python3 /skills/weekly-skill/scripts/ppt.py build
```

For local fixtures, equivalent explicit arguments are available:

```bash
python3 scripts/ppt.py inspect --input CASE_DIR --work WORK_DIR --output OUTPUT_DIR
python3 scripts/ppt.py build --input CASE_DIR --deck PLAN_JSON --work WORK_DIR --output OUTPUT_DIR
```

## Modes

| Mode | Author writes | Preservation contract |
|---|---|---|
| `build` | One entry per planned slide | Target template masters/layouts/theme/size and native placeholder relationships |
| `edit` | Only requested changes | Locked/untouched slides retain content, canonical XML/style, and relationships |
| `adapt` | Only requested changes | Unmodified source paragraphs, notes, captions, image hashes, and native table rows |

Unmentioned edit/adapt slides remain in source order by default. Explicitly removed slides are not re-appended.

## Main capabilities

- Global layout enumeration across multiple masters; exact name, global index, and `M<n>:name` selectors.
- Per-slide verification against the actual layout and master parts, recorded in `template_map.json`.
- Aspect-fitted picture placeholders and independent multi-figure grids with per-image captions, source evidence, and final hash checks.
- Editable native tables, method/conclusion cards, claim bands, callouts, and clean newly generated speaker notes.
- Backward-compatible conversion of `cards` and cover `metrics` into native template content rather than silently dropping them.
- Human-readable source locators and claim/field-level evidence maps.
- Numeric audit over visible text and table cells; unsupported numbers fail instead of receiving automatic exemptions.
- PDF/PNG rendering, text-fidelity and clipping checks, visible zero-geometry detection, edit/adapt preservation checks, and versioned change records.
- Result-first degradation: a contract-shaped result exists from `inspect`, and unresolved hard requirements produce `status: partial` with reasons.

## Outputs

`/app/output/` contains:

- `presentation.pptx` and, when LibreOffice is available, `presentation.pdf`;
- `preview/montage.png` and `preview/slide-NN.png`;
- `result.json`, `claim_source_map.json`, `plan.json`;
- `template_map.json`, `change_records.json`, `time_record.json`, and version records.

A clean preview is not sufficient: inspect both `result.json` and `template_map.json`.

## Dependencies

Python 3.10+ with `python-pptx`, PyMuPDF, Pillow, and PyYAML for package validation. LibreOffice (`soffice`) is required for PDF/PNG rendering. Without LibreOffice, the PPTX is still produced and missing export/previews are reported honestly.

The submission itself contains only UTF-8 text: no PPTX/PDF fixtures, binary assets, credentials, symlinks, or prepared formal case answers.

## Package layout

```text
SKILL.md
scripts/ppt.py
scripts/sslib/                 core, intake, evidence, plan, deck,
                               render, static_qa, versioning, finalize
references/deck-schema.md
references/story-and-layout.md
references/failure-playbook.md
examples/                     marked schematic JSON examples
README.md  SUBMISSION.md  CHANGELOG.md  LICENSES.md
manifest.json  GITHUB_URL.txt
```

## Validate the package

```bash
python3 scripts/ppt.py check-package
```

This checks UTF-8 text-only constraints, file/count/size limits, YAML frontmatter, required submission sections, and referenced package files. It does not replace end-to-end fixture tests or visual review.

## Scope and limits

One case and its supplied scientific sources; Chinese or English; template geometry determines what can be readable. Scanned/encrypted PDFs, missing extraction, unavailable rendering, and absent templates are explicit exceptions. The Skill does not redraw figures from pixels, infer unavailable values, or conceal incomplete adaptation.

See `SUBMISSION.md` for the task rationale and this version's actual local regression evidence.
