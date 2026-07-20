"""
JSearch API client for Malaysian job search.

Features:
- Loads API key from .env (never hardcoded)
- File-based response caching (24-hour expiry) to respect rate limits
- Provider abstraction pattern for future multi-provider support
"""

import json
import os
import time
import hashlib
from pathlib import Path
from typing import List, Dict, Optional

import requests
from dotenv import load_dotenv

from utils.employment_type import normalize_employment_type


# Load .env on import
BASE_DIR = Path(__file__).parent.parent
load_dotenv(BASE_DIR / ".env")


class JSearchClient:
    """Client for the JSearch API on RapidAPI."""

    BASE_URL = "https://jsearch.p.rapidapi.com"
    HOST = "jsearch.p.rapidapi.com"
    ENDPOINT = "/search-v2"
    CACHE_DIR = BASE_DIR / "data" / "cache" / "jsearch"
    CACHE_TTL_SECONDS = 24 * 60 * 60  # 24 hours

    # Cold-start calls have been measured above 30 s; warm calls return in 5-8 s.
    # 30 s was tight enough that a cold call timed out and silently yielded [].
    TIMEOUT_SECONDS = 60

    def __init__(self, api_key: Optional[str] = None, use_cache: bool = True, verbose: bool = True):
        self.api_key = api_key or os.getenv("RAPIDAPI_KEY")
        self.use_cache = use_cache
        self.verbose = verbose
        # Set by search() when a call fails; None means "no failure" (a genuine
        # 0-result response leaves this None). Lets callers tell failed from empty.
        self.last_error: Optional[str] = None

        if not self.api_key or self.api_key == "your_rapidapi_key_here":
            raise ValueError(
                "RAPIDAPI_KEY not found. Add it to backend/.env"
            )

        self.CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self._log("JSearchClient ready.")

    def search(
        self,
        query: str,
        location: str = "Malaysia",
        num_pages: int = 1,
        date_posted: str = "month",
    ) -> List[Dict]:
        """
        Search for jobs.

        Args:
            query: Job title or keywords (e.g., "Python Developer")
            location: Country or city (e.g., "Malaysia", "Kuala Lumpur")
            num_pages: 1 page = ~10 jobs (default 1)
            date_posted: "all", "today", "3days", "week", "month"

        Returns:
            List of job dicts with keys: title, company, location, description,
            url, employment_type, salary, posted_date.
        """
        self.last_error = None

        # Build the actual search query (JSearch wants "{query} in {location}")
        full_query = f"{query} in {location}" if location else query

        # Check cache first
        cache_key = self._cache_key(full_query, num_pages, date_posted)
        cached = self._load_cache(cache_key)
        if cached is not None:
            self._log(f"Cache HIT for '{full_query}' ({len(cached)} jobs)")
            return cached

        # API call — one retry on transient 5xx/404; no retry on 403/429 (quota/auth).
        self._log(f"Cache MISS - calling JSearch API for '{full_query}'...")
        for attempt in range(2):
            try:
                response = requests.get(
                    f"{self.BASE_URL}{self.ENDPOINT}",
                    headers={
                        "Content-Type": "application/json",
                        "x-rapidapi-key": self.api_key,
                        "x-rapidapi-host": self.HOST,
                    },
                    params={
                        "query": full_query,
                        "num_pages": str(num_pages),
                        "country": "my",
                        "date_posted": date_posted,
                    },
                    timeout=self.TIMEOUT_SECONDS,
                )
                if response.status_code in (403, 429):
                    self.last_error = f"HTTP {response.status_code}"
                    self._log(
                        f"ERROR: HTTP {response.status_code} (quota/auth) — not retrying — "
                        f"returning [] (not cached)"
                    )
                    return []
                response.raise_for_status()
                break  # success
            except requests.exceptions.RequestException as e:
                if attempt == 0:
                    self._log(
                        f"Request failed (attempt 1/2): {type(e).__name__} — retrying in 2 s..."
                    )
                    time.sleep(2)
                    continue
                self.last_error = f"{type(e).__name__}: {e}"
                self._log(
                    f"ERROR: request failed after retry ({type(e).__name__}) — "
                    f"returning [] (not cached)"
                )
                return []

        try:
            data = response.json()
        except ValueError as e:
            self.last_error = f"invalid JSON: {e}"
            self._log("ERROR: response was not valid JSON — returning [] (not cached)")
            return []

        if data.get("status") != "OK":
            self.last_error = f"status={data.get('status')}"
            self._log(
                f"ERROR: API returned non-OK status '{data.get('status')}' — "
                f"returning [] (not cached)"
            )
            return []

        jobs = self._parse_jobs(data.get("data", {}).get("jobs", []))

        if not jobs:
            # A genuine zero-result response — not an error, so last_error stays None.
            # Still never cached: a 24 h empty entry would suppress this query for a
            # whole day, including for runs that would otherwise have succeeded.
            self._log("0 results returned (not an error) — not cached")
            return []

        self._log(f"Fetched {len(jobs)} jobs.")
        self._save_cache(cache_key, jobs)
        return jobs

    def _parse_jobs(self, raw_jobs: List[Dict]) -> List[Dict]:
        """Normalize JSearch's response into our internal format."""
        parsed = []
        for j in raw_jobs:
            parsed.append({
                "title": j.get("job_title", ""),
                "company": j.get("employer_name", ""),
                "location": self._format_location(j),
                "description": j.get("job_description", ""),
                "url": j.get("job_apply_link", ""),
                "employment_type": normalize_employment_type(j.get("job_employment_type")),
                "salary": self._format_salary(j),
                "posted_date": j.get("job_posted_at_datetime_utc", ""),
                "is_remote": j.get("job_is_remote", False),
                "source": "jsearch",
            })
        return parsed

    def _format_location(self, job: Dict) -> str:
        city = job.get("job_city") or ""
        state = job.get("job_state") or ""
        country = job.get("job_country") or ""
        parts = [p for p in [city, state, country] if p]
        return ", ".join(parts) if parts else "Not specified"

    def _format_salary(self, job: Dict) -> str:
        smin = job.get("job_min_salary")
        smax = job.get("job_max_salary")
        currency = job.get("job_salary_currency") or ""
        period = job.get("job_salary_period") or ""
        if smin and smax:
            return f"{currency} {smin:.0f} - {smax:.0f} per {period}".strip()
        if smin:
            return f"{currency} {smin:.0f}+ per {period}".strip()
        return "Not specified"

    def _cache_key(self, query: str, num_pages: int, date_posted: str) -> str:
        raw = f"{query}|{num_pages}|{date_posted}"
        return hashlib.md5(raw.encode()).hexdigest()

    def _cache_path(self, key: str) -> Path:
        return self.CACHE_DIR / f"{key}.json"

    def _load_cache(self, key: str) -> Optional[List[Dict]]:
        if not self.use_cache:
            return None
        path = self._cache_path(key)
        if not path.exists():
            return None
        if time.time() - path.stat().st_mtime > self.CACHE_TTL_SECONDS:
            return None  # expired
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
            print(f"[JSearchClient] {msg}")


# Quick test when run directly
if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("Testing JSearchClient")
    print("=" * 60 + "\n")

    client = JSearchClient(verbose=True)
    jobs = client.search("Python Developer", "Kuala Lumpur, Malaysia", num_pages=1)

    print(f"\nReturned {len(jobs)} jobs\n")
    for i, job in enumerate(jobs[:5], 1):
        print(f"{i}. {job['title']}")
        print(f"   Company: {job['company']}")
        print(f"   Location: {job['location']}")
        print(f"   Type: {job['employment_type']}")
        print(f"   Salary: {job['salary']}")
        print(f"   URL: {job['url'][:80]}...")
        print()
