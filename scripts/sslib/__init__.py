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
"""

__version__ = "2.2.0"
