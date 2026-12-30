"""Deterministic pipeline for the academic-slides skill.

Modules:
    core         shared utilities (IO, hashing, numbers, text metrics, issues)
    intake       input discovery, workorder interpretation, template profiling
    layout_gallery optional structural layout wireframe from the inspect profile
    evidence     PDF/text/table → evidence index, figure extraction, outline
    plan         deck plan normalization, evidence and numeric validation
    deck         template-native PPTX build/edit/adapt via python-pptx
    versioning   page-level fingerprints, diff, change records, rollback
    render       LibreOffice PDF export, PNG previews, PDF inspection
    finalize     compliance checks and result.json assembly
    static_qa    adapted static PPTX package QA (from academic-ppt-cn qa_pptx.py)
    policy       layout-policy asset loading (fonts, contrast, geometry tolerances)
    preflight    cheap advisory plan validation before any rendering
    batch_audit  batch geometry/typography/contrast audit over the final PPTX
    gold         per-page gold standard and ghost deck
    contract_map contract-field resolution and null reasons
    result_enrich additive result.json enrichment (rule map, coverage, taxonomy)
"""

__version__ = "2.4.0"
