"""
LinkedIn Job Search API client (linkedin-job-search-api.p.rapidapi.com).

Same public interface as jsearch_client.JSearchClient — search() returns the
same normalised schema so job_matcher.py can treat both sources identically.

QUOTA NOTE: Plan allows 25 requests/month.  Cache TTL is therefore 7 days
(vs JSearch's 24 h) to maximise cache hits.  Do NOT reduce TIME_FRAME or
add pagination without recalculating the monthly budget.
"""

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent.parent
load_dotenv(BASE_DIR / ".env")

_ET_MAP = {
    "FULL_TIME": "Full-time",
    "PART_TIME": "Part-time",
    "CONTRACTOR": "Contract",
    "INTERN": "Internship",
    "TEMPORARY": "Temporary",
    "VOLUNTEER": "Volunteer",
}


class LinkedInJobsClient:
    """Client for the LinkedIn Job Search API on RapidAPI."""

    BASE_URL = "https://linkedin-job-search-api.p.rapidapi.com"
    HOST = "linkedin-job-search-api.p.rapidapi.com"
    ENDPOINT = "/active-jb"

    # Fixed at 6 months — maximises jobs returned per API call.
    # Changing this invalidates all existing cache entries.
    TIME_FRAME = "6m"

    CACHE_DIR = BASE_DIR / "data" / "cache" / "linkedin"

    # 7 days (604 800 s).  JSearch uses 24 h; LinkedIn uses 7 days because
    # each request consumes ~4 % of the 25 req/month plan.
    CACHE_TTL_SECONDS = 7 * 24 * 60 * 60

    # ── TEMPORARY SURVEY FUSE (remove after the usability survey) ─────────
    # Caps *actual outgoing* LinkedIn calls (cache hits never count) to reserve
    # monthly quota for the viva demo. On trip, search() skips the network call
    # and returns [] — identical to any empty/failed source, so job_matcher
    # serves JSearch-only with no user-facing error.
    #   • Disable the fuse entirely:  FUSE_ENABLED = False
    #   • Change the budget:          FUSE_CEILING = <n>
    #   • Reset the counter:          delete FUSE_FILE (see _reset_fuse below)
    FUSE_ENABLED = True
    FUSE_CEILING = 5
    FUSE_FILE = CACHE_DIR / "_linkedin_call_fuse.json"

    def __init__(
        self,
        api_key: Optional[str] = None,
        use_cache: bool = True,
        verbose: bool = True,
    ):
        self.api_key = api_key or os.getenv("RAPIDAPI_KEY")
        self.use_cache = use_cache
        self.verbose = verbose
        # Set by search() when a call fails; None means "no failure" (a genuine
        # 0-result response leaves this None). Lets callers tell failed from empty.
        self.last_error: Optional[str] = None

        if not self.api_key or self.api_key == "your_rapidapi_key_here":
            raise ValueError("RAPIDAPI_KEY not set — add it to backend/.env")

        self.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._log("LinkedInJobsClient ready.")

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        location: str = "Malaysia",
        num_pages: int = 1,  # parameter accepted for interface parity; ignored —
                              # the LinkedIn API returns all matching jobs in one call
    ) -> List[Dict]:
        """
        Search LinkedIn for active job postings.

        Returns a list of job dicts with the same normalised keys as
        JSearchClient: title, company, location, description, url,
        employment_type, salary, posted_date, is_remote, source.
        """
        self.last_error = None

        cache_key = self._cache_key(query, location)
        cached = self._load_cache(cache_key)
        if cached is not None:
            self._log(f"Cache HIT for '{query}' in '{location}' ({len(cached)} jobs)")
            return cached

        # Survey fuse — checked only on a real cache MISS, so cache hits above are
        # never blocked and never counted. Once the ceiling is reached, skip the
        # outgoing call and degrade to JSearch-only.
        if self._fuse_tripped():
            used = self._fuse_count()
            self.last_error = f"fuse: LinkedIn call budget reached ({used}/{self.FUSE_CEILING})"
            self._log(
                f"FUSE: LinkedIn outgoing-call ceiling reached ({used}/{self.FUSE_CEILING}) "
                f"— skipping API call; continuing JSearch-only."
            )
            return []

        self._log(f"Cache MISS — calling LinkedIn API for '{query}' in '{location}'...")
        self._fuse_increment()  # count this actual outgoing call (cache hits never reach here)
        try:
            response = requests.get(
                f"{self.BASE_URL}{self.ENDPOINT}",
                headers={
                    "Content-Type": "application/json",
                    "x-rapidapi-host": self.HOST,
                    "x-rapidapi-key": self.api_key,
                },
                params={
                    "title": query,
                    "location": f'"{location}"',   # API requires quoted-string format
                    "time_frame": self.TIME_FRAME,
                },
                timeout=30,
            )
        except requests.exceptions.RequestException as e:
            self.last_error = f"{type(e).__name__}: {e}"
            self._log(
                f"ERROR: request failed ({type(e).__name__}) — returning [] (not cached)"
            )
            return []

        if response.status_code == 429:
            self.last_error = "HTTP 429 (quota exhausted)"
            self._log(
                "ERROR: QUOTA EXHAUSTED (HTTP 429) — LinkedIn monthly request limit reached. "
                "Returning [] (not cached); system will continue with JSearch only."
            )
            return []

        if response.status_code != 200:
            self.last_error = f"HTTP {response.status_code}"
            self._log(
                f"ERROR: non-200 response ({response.status_code}) — returning [] "
                f"(not cached): {response.text[:300]}"
            )
            return []

        try:
            raw = response.json()
        except Exception as e:
            self.last_error = f"invalid JSON: {e}"
            self._log("ERROR: JSON parse failed — returning [] (not cached)")
            return []

        if not isinstance(raw, list):
            self.last_error = f"unexpected shape: {type(raw).__name__}"
            self._log(
                f"ERROR: unexpected response shape (expected list, got {type(raw).__name__}) "
                "— returning [] (not cached)"
            )
            return []

        jobs = self._parse_jobs(raw)

        if not jobs:
            # A genuine zero-result response — not an error, so last_error stays None.
            # Never cached: a 7-day empty entry would suppress this query for a week.
            self._log("0 results returned (not an error) — not cached")
            return []

        self._log(f"Fetched {len(jobs)} jobs.")
        self._save_cache(cache_key, jobs)
        return jobs

    # ------------------------------------------------------------------
    # Normalisation helpers
    # ------------------------------------------------------------------

    def _parse_jobs(self, raw_jobs: List[Dict]) -> List[Dict]:
        """Normalise LinkedIn API response into the shared internal schema."""
        parsed = []
        for j in raw_jobs:
            parsed.append({
                "title":           j.get("title") or "",
                "company":         j.get("organization") or "",
                "location":        self._format_location(j),
                "description":     self._format_description(j),
                "url":             j.get("url") or "",
                "employment_type": self._format_employment_type(j),
                "salary":          self._format_salary(j),
                "posted_date":     j.get("date_posted") or "",
                "is_remote":       (j.get("ai_work_arrangement") or "").lower() == "remote",
                "source":          "linkedin",
            })
        return parsed

    def _format_location(self, j: Dict) -> str:
        derived = j.get("locations_derived")
        if derived and isinstance(derived, list) and derived[0]:
            return derived[0]
        locs = j.get("locations")
        if locs and isinstance(locs, list) and isinstance(locs[0], dict):
            addr = locs[0].get("address") or {}
            parts = [
                addr.get("addressLocality") or "",
                addr.get("addressRegion") or "",
                addr.get("addressCountry") or "",
            ]
            joined = ", ".join(p for p in parts if p)
            if joined:
                return joined
        return "Not specified"

    def _format_description(self, j: Dict) -> str:
        """Combine AI-extracted fields into an embeddable description string."""
        parts = []
        if j.get("ai_core_responsibilities"):
            parts.append(j["ai_core_responsibilities"])
        if j.get("ai_requirements_summary"):
            parts.append(j["ai_requirements_summary"])
        skills = j.get("ai_key_skills")
        if skills and isinstance(skills, list):
            parts.append("Skills: " + ", ".join(skills))
        return " ".join(parts)

    def _format_employment_type(self, j: Dict) -> str:
        types = j.get("employment_type") or j.get("ai_employment_type") or []
        if not isinstance(types, list):
            types = [types]
        if not types:
            return ""
        raw = (types[0] or "").upper()
        return _ET_MAP.get(raw, raw.replace("_", " ").title())

    def _format_salary(self, j: Dict) -> str:
        cur  = j.get("ai_salary_currency") or ""
        smin = j.get("ai_salary_min_value")
        smax = j.get("ai_salary_max_value")
        unit = j.get("ai_salary_unit_text") or ""
        if smin and smax:
            return f"{cur} {smin:,.0f} - {smax:,.0f} per {unit}".strip()
        if smin:
            return f"{cur} {smin:,.0f}+ per {unit}".strip()
        return "Not specified"

    # ------------------------------------------------------------------
    # Cache
    # ------------------------------------------------------------------

    # ── Survey fuse (temporary — see FUSE_* constants above) ─────────────
    def _fuse_count(self) -> int:
        """Actual outgoing LinkedIn calls counted so far (0 if no file yet)."""
        try:
            with open(self.FUSE_FILE, "r", encoding="utf-8") as f:
                return int(json.load(f).get("count", 0))
        except Exception:
            return 0

    def _fuse_tripped(self) -> bool:
        return self.FUSE_ENABLED and self._fuse_count() >= self.FUSE_CEILING

    def _fuse_increment(self) -> int:
        n = self._fuse_count() + 1
        try:
            with open(self.FUSE_FILE, "w", encoding="utf-8") as f:
                json.dump({"count": n}, f)
        except Exception as e:
            self._log(f"FUSE: could not persist counter: {e}")
        return n

    def _reset_fuse(self) -> None:
        """Zero the counter. Call, or just delete FUSE_FILE, to reset."""
        try:
            self.FUSE_FILE.unlink()
        except FileNotFoundError:
            pass

    def _cache_key(self, query: str, location: str) -> str:
        # Include TIME_FRAME so a change to TIME_FRAME busts the cache
        raw = f'{query}|"{location}"|{self.TIME_FRAME}'
        return hashlib.md5(raw.encode()).hexdigest()

    def _cache_path(self, key: str) -> Path:
        return self.CACHE_DIR / f"{key}.json"

    def _load_cache(self, key: str) -> Optional[List[Dict]]:
        if not self.use_cache:
            return None
        path = self._cache_path(key)
        if not path.exists():
            return None
        age = time.time() - path.stat().st_mtime
        if age > self.CACHE_TTL_SECONDS:
            self._log("Cache entry expired (>7 days).")
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def _save_cache(self, key: str, data: List[Dict]):
        if not self.use_cache:
            return
        if not data:
            return  # never cache an empty result — see search()
        try:
            with open(self._cache_path(key), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self._log(f"Cache save failed: {e}")

    def _log(self, msg: str):
        if self.verbose:
            print(f"[LinkedInJobsClient] {msg}")
