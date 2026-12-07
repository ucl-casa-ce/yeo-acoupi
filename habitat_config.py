"""
Habitat & Site Configuration for Yeo Valley Bioacoustic Monitoring
Centralizes the 15-site / 5-habitat deployment structure (3 nodes per habitat)
so devices are consistently labeled and grouped alongside each other across all
dashboard views.
"""

import re
from typing import Dict, List, Optional, Tuple

HABITAT_ORDER: List[str] = [
    "Dairy pasture",
    "Permanent pasture",
    "Wood pasture",
    "Ancient woodland",
    "Arable",
]

HABITAT_COLORS: Dict[str, str] = {
    "Dairy pasture": "#16a34a",
    "Permanent pasture": "#65a30d",
    "Wood pasture": "#0d9488",
    "Ancient woodland": "#166534",
    "Arable": "#d97706",
}

# Full 15-site plan (3 sites per habitat; unoq=None indicates pending deployment)
SITE_ASSIGNMENTS: List[Dict] = [
    {"site": 1,  "unoq": 31,   "habitat": "Dairy pasture"},
    {"site": 2,  "unoq": 17,   "habitat": "Dairy pasture"},
    {"site": 3,  "unoq": 19,   "habitat": "Dairy pasture"},
    {"site": 4,  "unoq": 18,   "habitat": "Permanent pasture"},
    {"site": 5,  "unoq": 14,   "habitat": "Permanent pasture"},
    {"site": 6,  "unoq": None, "habitat": "Permanent pasture"},
    {"site": 7,  "unoq": 30,   "habitat": "Wood pasture"},
    {"site": 8,  "unoq": 22,   "habitat": "Wood pasture"},
    {"site": 9,  "unoq": 29,   "habitat": "Wood pasture"},
    {"site": 10, "unoq": 20,   "habitat": "Ancient woodland"},
    {"site": 11, "unoq": None, "habitat": "Ancient woodland"},
    {"site": 12, "unoq": None, "habitat": "Ancient woodland"},
    {"site": 13, "unoq": 15,   "habitat": "Arable"},
    {"site": 14, "unoq": 21,   "habitat": "Arable"},
    {"site": 15, "unoq": 24,   "habitat": "Arable"},
]

# Legacy UNOQ numbering aliases -> current deployed UNOQ number
LEGACY_UNOQ_ALIAS: Dict[int, int] = {
    10: 29,  # UNOQ-10-YV -> UNOQ-29-YV (Site 9, Wood pasture)
    11: 30,  # UNOQ-11-YV -> UNOQ-30-YV (Site 7, Wood pasture)
    12: 31,  # UNOQ-12-YV -> UNOQ-31-YV (Site 1, Dairy pasture)
}

UNOQ_TO_SITE_INFO: Dict[int, Dict] = {}
for _entry in SITE_ASSIGNMENTS:
    if _entry["unoq"] is not None:
        _info = {
            "site": _entry["site"],
            "unoq": _entry["unoq"],
            "habitat": _entry["habitat"],
            "canonical_name": f"UNOQ-{_entry['unoq']}-YV",
        }
        UNOQ_TO_SITE_INFO[_entry["unoq"]] = _info

_UNOQ_NUM_RE = re.compile(r"(?:yeo[-_])?t?unoq[-_]?(\d+)", re.IGNORECASE)
_YV_NUM_RE = re.compile(r"^yv(\d+)(?:[-_]recordings)?$", re.IGNORECASE)


def _natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


def extract_unoq_number(identifier: str) -> Optional[int]:
    """Extracts the numeric UNOQ ID from device names like UNOQ-31-YV, yeo-unoq-14, UNOQ-10-YV."""
    if not identifier:
        return None
    clean = str(identifier).strip()
    m = _UNOQ_NUM_RE.search(clean)
    if m:
        return int(m.group(1))
    m = _YV_NUM_RE.match(clean)
    if m:
        return int(m.group(1))
    return None


def get_site_info(device_identifier: str) -> Optional[Dict]:
    """
    Returns {"site": int, "unoq": int, "habitat": str, "canonical_name": str}
    for any assigned UNOQ device (including legacy UNOQ-10/11/12 aliases),
    or None if unassigned / test node.
    """
    num = extract_unoq_number(device_identifier)
    if num is None:
        return None
    resolved_num = LEGACY_UNOQ_ALIAS.get(num, num)
    return UNOQ_TO_SITE_INFO.get(resolved_num)


def get_habitat(device_identifier: str, default: str = "Unassigned") -> str:
    """Returns the habitat zone name for a device, or `default` if unassigned."""
    info = get_site_info(device_identifier)
    return info["habitat"] if info else default


def get_site_number(device_identifier: str) -> Optional[int]:
    """Returns the 1..15 site number for a device, or None if unassigned."""
    info = get_site_info(device_identifier)
    return info["site"] if info else None


def format_device_with_habitat(device_name: str, include_site: bool = False) -> str:
    """
    Formats a device label with its habitat, e.g.:
      'UNOQ-31-YV · Dairy pasture' or 'Site 1 · UNOQ-31-YV · Dairy pasture'
    """
    info = get_site_info(device_name)
    if not info:
        return device_name
    if include_site:
        return f"Site {info['site']} · {device_name} · {info['habitat']}"
    return f"{device_name} · {info['habitat']}"


def habitat_sort_key(device_name: str) -> Tuple:
    """
    Sort key that places devices from the same Habitat alongside each other
    in exact Site 1 -> 15 order, with unassigned/test devices naturally sorted at the end.
    """
    info = get_site_info(device_name)
    if info:
        hab_idx = HABITAT_ORDER.index(info["habitat"])
        return (0, hab_idx, info["site"], _natural_key(device_name))
    return (1, len(HABITAT_ORDER), 999, _natural_key(device_name))
