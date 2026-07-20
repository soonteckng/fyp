"""
Shared employment-type normalisation.

Both job sources report employment type differently:
  - JSearch (job_employment_type): "Full-time", "Contractor", "Internship",
    "Part-time", combos like "Full-time and Contractor", or null.
  - LinkedIn: "Full-time", "Contract", "Part-time" (and raw API codes such as
    FULL_TIME / CONTRACTOR / INTERN / TEMPORARY / VOLUNTEER upstream).

normalize_employment_type() collapses all of those to one shared set so the
client-side filter has consistent values to work with.
"""

import re
from typing import Optional

# The canonical set the UI filter and job cards use.
EMPLOYMENT_TYPES = ["Internship", "Full-time", "Part-time", "Contract", "Other"]


def normalize_employment_type(raw: Optional[str]) -> str:
    """Map any source's employment-type string to one of EMPLOYMENT_TYPES.

    Mapping (case/format insensitive):
        FULLTIME / FULL_TIME / "Full-time"        -> "Full-time"
        PARTTIME / PART_TIME / "Part-time"        -> "Part-time"
        CONTRACT / CONTRACTOR / "Contract"        -> "Contract"
        INTERN / INTERNSHIP / "Internship"        -> "Internship"
        TEMPORARY / VOLUNTEER / unknown / null    -> "Other"
        combos ("Full-time and Contractor")       -> classified by the primary
                                                     (first) type -> "Full-time"
    """
    if not raw:
        return "Other"
    s = str(raw).strip().lower()
    if not s:
        return "Other"

    # For combos like "Full-time and Contractor" or "Full-time, Part-time",
    # classify by the primary (first-listed) type.
    primary = re.split(r"\s+and\s+|[,/&]", s)[0].strip()

    if "intern" in primary:                       # intern / internship
        return "Internship"
    if "part" in primary and "time" in primary:   # part-time / part_time / parttime
        return "Part-time"
    if "contract" in primary:                     # contract / contractor
        return "Contract"
    if "full" in primary and "time" in primary:   # full-time / full_time / fulltime
        return "Full-time"
    return "Other"
