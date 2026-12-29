"""Versioned layout policy loader.

The policy is a real asset (``assets/layout-policy.json``) so that the builder, the
independent audits and the delivered ``result.json`` all cite the same versioned
thresholds. Nothing here changes delivery status; it only supplies numbers.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

POLICY_SCHEMA = "layout-policy/v1"

DEFAULT_POLICY: dict[str, Any] = {
    "schema": POLICY_SCHEMA,
    "version": "2.3.0",
    "hard_min_body_pt": 14,
    "hard_min_title_pt": 20,
    "hard_min_caption_pt": 10,
    "hard_min_label_pt": 10,
    "hard_min_table_pt": 10,
    "title_max_lines": 2,
    "contrast_min_ratio": 4.5,
    "contrast_min_ratio_large": 3.0,
    "figure_min_short_side_pt": 144,
    "aspect_tolerance": 0.03,
    "geometry_tolerance_ratio": 0.01,
    "notes_min_chars": 10,
    "notes_duplicate_ratio": 0.8,
}


def policy_path(skill_root: Path | str | None = None) -> Path:
    root = Path(skill_root) if skill_root else Path(__file__).resolve().parents[2]
    return root / "assets" / "layout-policy.json"


def load_policy(skill_root: Path | str | None = None) -> dict[str, Any]:
    """Return the effective policy: asset values merged over the built-in defaults.

    Never raises. ``source`` records whether the asset was actually read so the
    delivered result can disclose which numbers were in force.
    """
    policy = dict(DEFAULT_POLICY)
    policy["source"] = "builtin-defaults"
    path = policy_path(skill_root)
    try:
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for key, value in data.items():
                    if value is not None:
                        policy[key] = value
                policy["source"] = str(path)
                policy["asset_path"] = str(path)
    except Exception:
        # A malformed or unreadable asset must never break a delivery; the
        # built-in defaults stay in force and the source records the fallback.
        policy["source"] = "builtin-defaults (asset unreadable)"
    return policy


def policy_version(policy: dict[str, Any] | None) -> str:
    if isinstance(policy, dict):
        value = policy.get("version")
        if value:
            return str(value)
    return str(DEFAULT_POLICY["version"])
