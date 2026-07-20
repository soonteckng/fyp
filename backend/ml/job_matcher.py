"""
Job Matcher - Stage 4c
Recommends Malaysian jobs ranked by semantic similarity to the resume.

Pipeline:
1. Predict resume's job category (uses Stage 4a classifier)
2. Build search query from category + resume keywords
3. Fetch jobs from JSearch + LinkedIn Job Search (equal sources, merged)
4. Deduplicate by normalised (title, company) — first occurrence kept
5. Encode resume + each job with Sentence Transformer
6. Cosine similarity ranking
7. Return top 10 matches with similarity scores and per-source metadata
"""

import re
import sys
from pathlib import Path
from typing import List, Dict, Optional

import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

# Allow imports from sibling directories
sys.path.insert(0, str(Path(__file__).parent.parent))

from ml.category_classifier import JobCategoryClassifier
from utils.jsearch_client import JSearchClient
from utils.linkedin_jobs_client import LinkedInJobsClient
from utils.employment_type import normalize_employment_type


def _normalize_str(s: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace — used for dedup keys."""
    s = (s or "").lower()
    s = re.sub(r"[^\w\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


class JobMatcher:
    """Matches resumes to Malaysian job postings via JSearch + LinkedIn."""

    # ── Post-ranking limits ──────────────────────────────────────────────
    # FLOOR (server-side): minimum match score (0-100 cosine similarity) to be
    # returned at all. match() returns the FULL floored pool (all jobs >= floor),
    # NOT a capped 30, so the client has material to filter by employment type.
    # DISPLAY CAP (client-side, dashboard.js JOBS_DISPLAY_CAP): the "top 30"
    # display cap is applied in the browser AFTER the employment-type filter, so
    # the logical order is rank -> floor -> [client: filter -> cap 30].
    MATCH_SCORE_FLOOR = 30   # drop jobs scoring below this (minimum relevance)

    def __init__(self, verbose: bool = True):
        self.verbose = verbose

        self._log("Loading job category classifier...")
        self.classifier = JobCategoryClassifier(verbose=False)

        self._log("Initializing JSearch client...")
        self.jsearch = JSearchClient(verbose=False)

        self._log("Initializing LinkedIn Jobs client...")
        try:
            self.linkedin: Optional[LinkedInJobsClient] = LinkedInJobsClient(verbose=False)
        except Exception as e:
            self._log(f"LinkedIn client unavailable (continuing JSearch-only): {e}")
            self.linkedin = None

        self._log("Loading Sentence Transformer (all-MiniLM-L6-v2)...")
        self.encoder = SentenceTransformer("all-MiniLM-L6-v2")
        self._log("JobMatcher ready.")

    def match(
        self,
        resume_text: str,
        location: str = "Malaysia",
        top_k: Optional[int] = None,
        num_pages: int = 4,   # JSearch bills per page (~10 jobs/page); 4 => ~40-job
                              # deep pool per fresh query, costing 4 requests of the
                              # 200/month quota (24h cache means repeats are free).
        classification: Optional[Dict] = None,  # precomputed classifier.classify()
                              # result; if None it is computed here. Lets the caller
                              # share one classification (and its single LLM call).
    ) -> Dict:
        """
        Match a resume to top-K Malaysian jobs.

        Returns:
            {
                "predicted_category": str,
                "predicted_confidence": float,
                "top_3_categories": [{"category", "probability"}],
                "search_query": str,
                "total_jobs_fetched": int,
                "top_matches": [
                    {
                        "rank": int,
                        "similarity": float,   # 0-1
                        "match_score": int,    # 0-100
                        "title": str,
                        "company": str,
                        "location": str,
                        "url": str,
                        "salary": str,
                        "source": str,         # "jsearch" | "linkedin"
                        "description_snippet": str,
                    }
                ],
                "sources_queried": List[str],
                "per_source_counts": {"jsearch": int, "linkedin": int},
                "duplicates_removed": int,
                "source_errors": {str: str},   # source -> reason; absent = no failure.
                                               # Distinguishes a failed call from a
                                               # genuine 0-result response.
            }
        """
        if not resume_text or len(resume_text.strip()) < 50:
            return self._empty_result()

        # Step 1: Classify job category (classifier primary; LLM only if uncertain).
        # Reuse a caller-supplied classification to avoid a duplicate LLM call.
        self._log("Step 1: Classifying job category from resume...")
        if classification is None:
            classification = self.classifier.classify(resume_text, top_k=3)
        if not classification or not classification.get("predicted_category"):
            return self._empty_result()
        top_category   = classification["predicted_category"]
        top_confidence = classification["predicted_confidence"]
        predictions    = classification["top_3"]
        category_source = classification.get("source", "classifier")
        category_reason = classification.get("llm_reason")
        self._log(
            f"  Category: {top_category} "
            f"(source={category_source}, classifier-confidence {top_confidence:.1%})"
        )

        # Step 2: Build search query
        search_query = self._build_query(top_category)
        self._log(f"Step 2: Search query: '{search_query}'")

        # Step 3: Fetch from JSearch + LinkedIn independently; one failing never
        #         blocks the other.
        self._log(f"Step 3: Fetching jobs (location='{location}')...")

        # Records why a source returned nothing, so "failed" is distinguishable
        # from "genuinely 0 results" (a source absent here simply had no failure).
        source_errors: Dict[str, str] = {}

        try:
            jsearch_jobs = self.jsearch.search(
                query=search_query, location=location, num_pages=num_pages
            )
            if getattr(self.jsearch, "last_error", None):
                source_errors["jsearch"] = self.jsearch.last_error
        except Exception as e:
            self._log(f"  JSearch error (continuing): {e}")
            jsearch_jobs = []
            source_errors["jsearch"] = f"{type(e).__name__}: {e}"

        linkedin_jobs: List[Dict] = []
        if self.linkedin is not None:
            try:
                linkedin_jobs = self.linkedin.search(
                    query=search_query, location=location
                )
                if getattr(self.linkedin, "last_error", None):
                    source_errors["linkedin"] = self.linkedin.last_error
            except Exception as e:
                self._log(f"  LinkedIn error (continuing): {e}")
                linkedin_jobs = []
                source_errors["linkedin"] = f"{type(e).__name__}: {e}"

        self._log(
            f"  JSearch: {len(jsearch_jobs)} jobs, "
            f"LinkedIn: {len(linkedin_jobs)} jobs, "
            f"combined: {len(jsearch_jobs) + len(linkedin_jobs)}"
        )

        # Step 3b: Merge and deduplicate by normalised (title, company).
        #          JSearch jobs come first so they win any tie.
        seen: set = set()
        merged: List[Dict] = []
        n_dropped = 0
        for job in jsearch_jobs + linkedin_jobs:
            key = (_normalize_str(job["title"]), _normalize_str(job["company"]))
            if key in seen:
                n_dropped += 1
                self._log(
                    f"  Dedup: dropped '{job['title']}' @ '{job['company']}' "
                    f"(source={job.get('source', '?')})"
                )
            else:
                seen.add(key)
                merged.append(job)

        if n_dropped:
            self._log(f"  Deduplication removed {n_dropped} duplicate(s)")

        sources_queried = ["jsearch"] + (["linkedin"] if self.linkedin else [])
        per_source = {"jsearch": len(jsearch_jobs), "linkedin": len(linkedin_jobs)}

        if not merged:
            return {
                "predicted_category": top_category,
                "predicted_confidence": top_confidence,
                "category_source": category_source,
                "category_reason": category_reason,
                "top_3_categories": predictions,
                "search_query": search_query,
                "total_jobs_fetched": 0,
                "top_matches": [],
                "sources_queried": sources_queried,
                "per_source_counts": per_source,
                "duplicates_removed": n_dropped,
                "source_errors": source_errors,
            }

        # Step 4: Encode resume + all merged jobs with the same model
        self._log("Step 4: Computing semantic embeddings...")
        resume_emb = self.encoder.encode([resume_text], convert_to_numpy=True)
        job_texts = [self._build_job_text(j) for j in merged]
        job_embs = self.encoder.encode(job_texts, convert_to_numpy=True)

        # Step 5: Cosine similarity — single ranking across all sources
        self._log("Step 5: Computing cosine similarities...")
        similarities = cosine_similarity(resume_emb, job_embs)[0]

        # Step 6: Rank all, then apply the floor (>= MATCH_SCORE_FLOOR). Return the
        #         FULL floored pool (no cap here) so the client can filter it by
        #         employment type; the top-30 display cap is applied client-side
        #         AFTER filtering. Indices are sorted by descending similarity and
        #         match_score is monotonic with it, so the first below-floor entry
        #         means the rest are too.
        ranked_indices = np.argsort(similarities)[::-1]
        if top_k is not None:                       # optional explicit pre-limit
            ranked_indices = ranked_indices[:top_k]

        top_matches = []
        n_below_floor = 0
        for idx in ranked_indices:
            sim = float(similarities[idx])
            match_score = round(sim * 100)
            if match_score < self.MATCH_SCORE_FLOOR:
                n_below_floor = len(ranked_indices) - len(top_matches)
                break                               # sorted desc -> nothing below qualifies
            job = merged[idx]
            top_matches.append({
                "rank": len(top_matches) + 1,       # renumbered over the floored pool
                "similarity": round(sim, 4),
                "match_score": match_score,
                "title": job["title"],
                "company": job["company"],
                "location": job["location"],
                "url": job["url"],
                "salary": job["salary"],
                # Normalise defensively: covers pools served from older cache
                # entries written before client-side normalisation existed.
                "employment_type": normalize_employment_type(job.get("employment_type")),
                "is_remote": job["is_remote"],
                "source": job.get("source", "unknown"),
                "description_snippet": (
                    job["description"][:250] + "..."
                    if len(job["description"]) > 250
                    else job["description"]
                ),
            })

        self._log(
            f"Step 6: ranked {len(merged)} -> {len(top_matches)} in floored pool "
            f"(floor>={self.MATCH_SCORE_FLOOR}, {n_below_floor} dropped below floor; "
            f"top-30 display cap + type filter applied client-side)"
        )

        return {
            "predicted_category": top_category,
            "predicted_confidence": top_confidence,
            "category_source": category_source,
            "category_reason": category_reason,
            "top_3_categories": predictions,
            "search_query": search_query,
            "total_jobs_fetched": len(merged),
            "top_matches": top_matches,
            "sources_queried": sources_queried,
            "per_source_counts": per_source,
            "duplicates_removed": n_dropped,
            "source_errors": source_errors,
        }

    def _build_query(self, category: str) -> str:
        """
        Build a JSearch-friendly query from the predicted category.
        Some category names need cleanup (e.g., "DotNet Developer" -> ".NET Developer")
        """
        # Cleanup mappings for better job search results
        cleanup = {
            "DotNet Developer": ".NET Developer",
            "SQL Developer": "SQL Developer Database",
            "ETL Developer": "ETL Data Engineer",
            "SAP Developer": "SAP Consultant",
            "Information Technology": "IT Support",
            "PMO": "Project Management Office",
            "BPO": "Business Process Outsourcing",
        }
        return cleanup.get(category, category)

    def _build_job_text(self, job: Dict) -> str:
        """Combine job fields into one text blob for embedding."""
        parts = [
            job.get("title", ""),
            job.get("company", ""),
            job.get("description", "")[:2000],  # Cap to avoid huge embeddings
        ]
        return " ".join(p for p in parts if p)

    def _empty_result(self) -> Dict:
        return {
            "predicted_category": None,
            "predicted_confidence": 0,
            "category_source": "classifier",
            "category_reason": None,
            "top_3_categories": [],
            "search_query": "",
            "total_jobs_fetched": 0,
            "top_matches": [],
            "sources_queried": [],
            "per_source_counts": {"jsearch": 0, "linkedin": 0},
            "duplicates_removed": 0,
            "source_errors": {},
        }

    def _log(self, msg: str):
        if self.verbose:
            print(f"[JobMatcher] {msg}")


# Test harness
if __name__ == "__main__":
    import io
    # Force UTF-8 output on Windows
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from parsers.resume_parser import ResumeParser

    test_file = sys.argv[1] if len(sys.argv) > 1 else "../data/raw/test_resume2.txt"

    print(f"\n{'=' * 60}")
    print(f"Job Matching: {test_file}")
    print(f"{'=' * 60}\n")

    parser = ResumeParser(verbose=False)
    parsed = parser.parse(test_file)
    if not parsed["success"]:
        print(f"Parse failed: {parsed.get('error')}")
        sys.exit(1)

    matcher = JobMatcher(verbose=True)
    result = matcher.match(parsed["text"], location="Malaysia", top_k=10)

    print(f"\n{'=' * 60}")
    print(f"JOB MATCHING RESULTS")
    print(f"{'=' * 60}\n")

    print(f"Predicted category: {result['predicted_category']} ({result['predicted_confidence']:.1%})")
    print(f"Top-3 categories considered:")
    for p in result["top_3_categories"]:
        print(f"  {p['rank']}. {p['category']:30s} {p['probability'] * 100:5.2f}%")

    print(f"\nSearch query used: '{result['search_query']}'")
    print(f"Total jobs fetched: {result['total_jobs_fetched']}")

    if not result["top_matches"]:
        print("\nNo jobs returned. Possible reasons:")
        print("  - JSearch returned 0 results for this category in Malaysia")
        print("  - API call failed (check .env key)")
        sys.exit(0)

    print(f"\n{'=' * 60}")
    print(f"TOP {len(result['top_matches'])} MATCHED JOBS")
    print(f"{'=' * 60}\n")

    for match in result["top_matches"]:
        bar = "█" * int(match["match_score"] / 5)
        print(f"#{match['rank']}  Match: {match['match_score']:3d}/100  {bar}")
        print(f"     {match['title']}")
        print(f"     Company:  {match['company']}")
        print(f"     Location: {match['location']}")
        print(f"     Type:     {match['employment_type']}  |  Salary: {match['salary']}")
        if match["url"]:
            print(f"     URL:      {match['url'][:80]}...")
        print()
