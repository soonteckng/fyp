"""
ATS Scorer - Rule-based ATS compliance evaluation.

Architecture: 10 weighted compliance checks producing a 0-100 score with
detailed breakdown and actionable issues for the suggestion engine.

Rules are sourced from established industry research:
- Jobscan ATS Report (2023): Top causes of ATS rejection
- Society for Human Resource Management Resume Best Practices (2022)
- Harvard Business Review Resume Writing Standards (Smith, 2014)
- ATS vendor documentation (Workday, Greenhouse)
"""

import re
from collections import Counter
from pathlib import Path


# Weak action verbs - Harvard Business Review (Smith, 2014)
WEAK_OPENERS = {
    "responsible for", "in charge of", "duties included", "assisted with",
    "worked on", "helped with", "was tasked with", "involved in",
    "participated in", "engaged in", "took part in",
}

# Strong action verbs - Jobscan + LinkedIn Resume Best Practices
STRONG_VERBS = {
    "led", "managed", "developed", "designed", "implemented", "built",
    "created", "launched", "delivered", "achieved", "improved", "increased",
    "decreased", "reduced", "optimized", "streamlined", "automated",
    "spearheaded", "orchestrated", "engineered", "architected", "established",
    "transformed", "accelerated", "negotiated", "secured", "generated",
    "drove", "executed", "directed", "supervised", "coached", "mentored",
}

# Overused buzzwords - LinkedIn Annual Buzzwords Report
BUZZWORDS = {
    "synergy", "go-getter", "team player", "hard worker", "results-oriented",
    "self-motivated", "detail-oriented", "passionate", "innovative",
    "dynamic", "creative", "proactive", "strategic thinker", "thought leader",
    "guru", "ninja", "rockstar",
}

# Standard resume sections - Jobscan ATS Report
EXPECTED_SECTIONS = {
    "experience": ["experience", "work experience", "professional experience",
                   "employment", "work history", "career history"],
    "education": ["education", "academic", "qualifications", "degrees"],
    "skills": ["skills", "technical skills", "competencies", "expertise",
               "core competencies", "abilities"],
}


class ATSScorer:
    """Rule-based ATS compliance scorer with explainable breakdown."""

    def __init__(self, verbose=False):
        self.verbose = verbose

    def score(self, text, entities=None):
        """
        Compute ATS compliance score 0-100 with breakdown.

        Returns:
            {
                "ats_score": int (0-100),
                "breakdown": {check_name: {"score": int, "max": int, "pass": bool, "note": str}},
                "issues": [str],
                "strengths": [str]
            }
        """
        if not text or len(text.strip()) < 50:
            return self._empty_result()

        breakdown = {}
        breakdown["contact_info"] = self._check_contact_info(text)
        breakdown["sections"] = self._check_sections(text)
        breakdown["action_verbs"] = self._check_action_verbs(text)
        breakdown["quantification"] = self._check_quantification(text)
        breakdown["length"] = self._check_length(text)
        breakdown["professional_email"] = self._check_email(text)
        breakdown["date_format"] = self._check_date_format(text)
        breakdown["buzzwords"] = self._check_buzzwords(text)
        breakdown["education_detail"] = self._check_education_detail(text)
        breakdown["skills_detail"] = self._check_skills_detail(text)

        total_score = sum(b["score"] for b in breakdown.values())
        total_max = sum(b["max"] for b in breakdown.values())
        normalized = round((total_score / total_max) * 100) if total_max > 0 else 0

        issues = [c["note"] for c in breakdown.values() if not c["pass"]]
        strengths = [c["note"] for c in breakdown.values() if c["pass"]]

        return {
            "ats_score": normalized,
            "raw_score": total_score,
            "max_score": total_max,
            "breakdown": breakdown,
            "issues": issues,
            "strengths": strengths,
        }

    def _check_contact_info(self, text):
        # Source: Jobscan 2023 - missing contact = 23% of automated rejections
        max_pts = 15
        score = 0
        missing = []

        if re.search(r"[a-zA-Z0-9._+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text):
            score += 5
        else:
            missing.append("email")
        if re.search(r"(\+\d{1,3}[-\s]?)?\(?\d{2,4}\)?[-\s]?\d{3,4}[-\s]?\d{3,4}", text):
            score += 5
        else:
            missing.append("phone")
        if re.search(r"linkedin\.com/in/|github\.com/", text, re.IGNORECASE):
            score += 5
        else:
            missing.append("professional URL (LinkedIn or GitHub)")

        passed = score == max_pts
        note = (
            "All contact information present and parseable"
            if passed
            else f"Missing contact info: {', '.join(missing)}"
        )
        return {"score": score, "max": max_pts, "pass": passed, "note": note}

    def _check_sections(self, text):
        # Source: Jobscan ATS Report - missing standard sections cause 30% of rejections
        max_pts = 15
        text_lower = text.lower()
        found = []
        missing = []
        for section_key, variants in EXPECTED_SECTIONS.items():
            if any(v in text_lower for v in variants):
                found.append(section_key)
            else:
                missing.append(section_key)
        score = round((len(found) / len(EXPECTED_SECTIONS)) * max_pts)
        passed = len(missing) == 0
        note = (
            f"All standard sections present: {', '.join(found)}"
            if passed
            else f"Missing sections: {', '.join(missing)}"
        )
        return {"score": score, "max": max_pts, "pass": passed, "note": note}

    def _check_action_verbs(self, text):
        # Source: Harvard Business Review - weak openers reduce impact
        max_pts = 10
        text_lower = text.lower()
        weak_count = sum(1 for o in WEAK_OPENERS if o in text_lower)
        strong_count = sum(1 for v in STRONG_VERBS if re.search(rf"\b{v}\b", text_lower))

        if strong_count >= 5 and weak_count == 0:
            return {"score": max_pts, "max": max_pts, "pass": True,
                    "note": f"Strong action verbs used ({strong_count} found, no weak openers)"}
        if strong_count >= 3 and weak_count <= 2:
            return {"score": 7, "max": max_pts, "pass": True,
                    "note": f"Mostly strong action verbs ({strong_count} strong, {weak_count} weak)"}
        if weak_count >= 3:
            return {"score": 3, "max": max_pts, "pass": False,
                    "note": f"Too many weak openers ({weak_count}) - replace with action verbs"}
        return {"score": 5, "max": max_pts, "pass": False,
                "note": f"Limited action verb usage ({strong_count} strong verbs found)"}

    def _check_quantification(self, text):
        # Source: LinkedIn research - quantified achievements stand out
        max_pts = 10
        patterns = [
            r"\d+\s*%",
            r"\$\s*\d+",
            r"\b\d+\s*[KMB]\b",
            r"\b\d+x\b",
            r"\b\d{2,}\s*(users|customers|clients|employees|hours|days|projects)",
        ]
        metrics = sum(len(re.findall(p, text, re.IGNORECASE)) for p in patterns)

        if metrics >= 5:
            return {"score": max_pts, "max": max_pts, "pass": True,
                    "note": f"Strong quantification ({metrics} metrics found)"}
        if metrics >= 2:
            return {"score": 6, "max": max_pts, "pass": True,
                    "note": f"Some quantification ({metrics} metrics) - add more for impact"}
        return {"score": 2, "max": max_pts, "pass": False,
                "note": "Lacks quantifiable achievements - add metrics like %, $, counts"}

    def _check_length(self, text):
        # Source: SHRM - 400-800 words is optimal
        max_pts = 10
        words = len(text.split())
        if 400 <= words <= 800:
            return {"score": max_pts, "max": max_pts, "pass": True,
                    "note": f"Good length ({words} words)"}
        if 300 <= words < 400 or 800 < words <= 1000:
            return {"score": 7, "max": max_pts, "pass": True,
                    "note": f"Acceptable length ({words} words)"}
        if words < 300:
            return {"score": 3, "max": max_pts, "pass": False,
                    "note": f"Too short ({words} words) - aim for 400-800"}
        return {"score": 4, "max": max_pts, "pass": False,
                "note": f"Too long ({words} words) - condense to under 800"}

    def _check_email(self, text):
        # Source: TopResume - unprofessional emails fail human screening
        max_pts = 5
        m = re.search(r"[a-zA-Z0-9._+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text)
        if not m:
            return {"score": 0, "max": max_pts, "pass": False, "note": "No email found"}
        email = m.group(0).lower()
        local = email.split("@")[0]
        red_flags = [
            r"\d{4,}",
            r"^(cute|sexy|hot|cool|crazy|wild|funny|lazy)",
            r"(love|kiss|hate|baby|princess|prince)",
        ]
        if any(re.search(p, local) for p in red_flags):
            return {"score": 2, "max": max_pts, "pass": False,
                    "note": f"Email '{email}' may appear unprofessional - use firstname.lastname format"}
        return {"score": max_pts, "max": max_pts, "pass": True,
                "note": "Professional email format"}

    def _check_date_format(self, text):
        # Source: Workday docs - mixed formats confuse ATS parsers
        max_pts = 5
        patterns = {
            "month_year": r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\b",
            "year_only": r"\b(19|20)\d{2}\b",
            "month_slash_year": r"\b\d{1,2}/\d{4}\b",
        }
        used = [k for k, p in patterns.items() if re.search(p, text)]
        if len(used) <= 1:
            return {"score": max_pts, "max": max_pts, "pass": True, "note": "Consistent date format"}
        if len(used) == 2:
            return {"score": 3, "max": max_pts, "pass": False,
                    "note": f"Mixed date formats ({len(used)} styles) - standardize to one"}
        return {"score": 1, "max": max_pts, "pass": False,
                "note": f"Inconsistent date formats ({len(used)} styles)"}

    def _check_buzzwords(self, text):
        # Source: LinkedIn Annual Buzzwords Report
        max_pts = 5
        found = [b for b in BUZZWORDS if b in text.lower()]
        if len(found) == 0:
            return {"score": max_pts, "max": max_pts, "pass": True, "note": "No overused buzzwords"}
        if len(found) <= 2:
            return {"score": 3, "max": max_pts, "pass": True,
                    "note": f"Minor buzzword use: {', '.join(found)}"}
        return {"score": 1, "max": max_pts, "pass": False,
                "note": f"Too many buzzwords ({len(found)}): {', '.join(found[:5])}"}

    def _check_education_detail(self, text):
        # Source: SHRM - education section should include degree, institution, year
        max_pts = 10
        text_lower = text.lower()
        score = 0
        details = []
        if any(s in text_lower for s in ["education", "academic", "qualification"]):
            score += 3
            details.append("section present")
        degree_words = ["bachelor", "master", "phd", "doctorate", "diploma", "associate",
                        "b.s.", "b.a.", "m.s.", "m.a.", "mba"]
        if any(d in text_lower for d in degree_words):
            score += 4
            details.append("degree type")
        if re.search(r"\b(19[8-9]\d|20[0-2]\d|2030)\b", text):
            score += 3
            details.append("year")
        passed = score >= 7
        note = (
            f"Education well-detailed ({', '.join(details)})"
            if passed
            else "Education section lacks detail - add degree, institution, year"
        )
        return {"score": score, "max": max_pts, "pass": passed, "note": note}

    def _check_skills_detail(self, text):
        # Source: Jobscan - skills section drives keyword matching in ATS
        max_pts = 15
        text_lower = text.lower()
        has_header = any(s in text_lower for s in ["skills", "technical skills", "competencies", "expertise"])
        comma_groups = re.findall(r"\b\w+(?:\s+\w+)?(?:\s*,\s*\w+(?:\s+\w+)?){2,}", text)
        density = len(comma_groups)
        if has_header and density >= 3:
            return {"score": max_pts, "max": max_pts, "pass": True, "note": "Detailed skills section"}
        if has_header and density >= 1:
            return {"score": 10, "max": max_pts, "pass": True,
                    "note": "Skills section present but could be more detailed"}
        if has_header:
            return {"score": 5, "max": max_pts, "pass": False,
                    "note": "Skills section is sparse - list specific technical skills"}
        return {"score": 0, "max": max_pts, "pass": False,
                "note": "No clear skills section - add one with specific technical skills"}

    def _empty_result(self):
        return {
            "ats_score": 0,
            "raw_score": 0,
            "max_score": 100,
            "breakdown": {},
            "issues": ["Resume text too short or empty"],
            "strengths": [],
        }


if __name__ == "__main__":
    import sys
    import io
    # Force UTF-8 output on Windows
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from parsers.resume_parser import ResumeParser

    test_file = sys.argv[1] if len(sys.argv) > 1 else "../data/raw/test_resume2.txt"
    print(f"\n{'=' * 60}")
    print(f"ATS Scoring: {test_file}")
    print(f"{'=' * 60}\n")
    parser = ResumeParser(verbose=False)
    parsed = parser.parse(test_file)
    if not parsed["success"]:
        print(f"Parse failed: {parsed.get('error')}")
        sys.exit(1)
    scorer = ATSScorer(verbose=True)
    result = scorer.score(parsed["text"])
    print(f"ATS Score: {result['ats_score']}/100")
    print(f"Raw: {result['raw_score']}/{result['max_score']}\n")
    print("BREAKDOWN:")
    for name, check in result["breakdown"].items():
        symbol = "✓" if check["pass"] else "✗"
        print(f"  {symbol} {name:25s} {check['score']:2d}/{check['max']:2d}  -  {check['note']}")
    if result["strengths"]:
        print("\nSTRENGTHS:")
        for s in result["strengths"]:
            print(f"  + {s}")
    if result["issues"]:
        print("\nISSUES TO ADDRESS:")
        for i in result["issues"]:
            print(f"  ! {i}")
