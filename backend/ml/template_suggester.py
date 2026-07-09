"""
Stage 5: Suggestion Engine

Transforms ATS Scorer issues into structured, user-friendly suggestions
with severity, fix advice, and concrete examples.

Sources for advice templates:
- TalentWorks (2018, 6,000+ applications): length and quantification evidence
- LinkedIn Annual Most Overused Buzzwords Report: buzzword list
- The Interview Guys (2026): email professionalism data
- ResumeAdapter (2026); Jobscan date-parsing guidance: date format advice
- Cultivated Culture (2021): buzzword prevalence data
- Resume Worded style criteria: action verb guidance
- Ayaz et al., "AI-Based Resume Parser with ATS Scoring" (CMR University):
  structural framework
"""

import re
from typing import List, Dict, Optional
from pathlib import Path

# LLM client — optional; falls back gracefully if unavailable
try:
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).parent.parent))
    from ml.llm_client import llm_client
except Exception:
    llm_client = None


# Severity levels
CRITICAL = "critical"
IMPORTANT = "important"
MINOR = "minor"


# Domain-aware example bank
# Each check has examples customized for different job categories
DOMAIN_EXAMPLES = {
    "action_verbs": {
        "default": [
            ("Was responsible for inventory management",
             "Managed inventory operations, reducing stockouts by 30%"),
            ("Helped with code reviews",
             "Led code review process for team of 5 engineers"),
            ("Worked on backend systems",
             "Built and maintained backend microservices serving 1M+ daily requests"),
        ],
        "tech": [
            ("Was responsible for the database",
             "Optimized PostgreSQL database, reducing query times by 65%"),
            ("Worked on a large project",
             "Developed full-stack feature shipped to 50K users with 99.9% uptime"),
        ],
        "accounting": [
            ("Was responsible for monthly reports",
             "Prepared monthly financial reports for $5M portfolio with 100% audit compliance"),
            ("Helped with reconciliation",
             "Led account reconciliation process, identifying $200K in discrepancies"),
        ],
        "sales": [
            ("Was responsible for client accounts",
             "Managed portfolio of 30+ client accounts, growing revenue by $200K annually"),
            ("Worked with the sales team",
             "Closed 45+ deals worth $1.2M in annual contract value"),
        ],
    },
    "quantification": {
        "default": [
            ("Improved system performance",
             "Improved system performance by 40%, reducing average response time from 800ms to 480ms"),
            ("Worked with a large dataset",
             "Analyzed dataset of 500,000+ records, identifying 3 key business insights"),
            ("Helped grow the team",
             "Onboarded and trained 8 new team members, reducing time-to-productivity by 50%"),
        ],
        "tech": [
            ("Built a web application",
             "Built React/Flask web application serving 10,000+ daily active users"),
            ("Reduced bugs",
             "Reduced production bugs by 75% through implementation of automated testing pipeline"),
        ],
    },
}


# Map ATS issue patterns to suggestion templates
SUGGESTION_TEMPLATES = {
    "missing_contact": {
        "severity": CRITICAL,
        "title": "MISSING CONTACT INFORMATION",
        "explanation": (
            "ATS systems require parseable contact information to forward your resume "
            "to recruiters. Missing contact info is a top cause of automated rejection."
        ),
        "fix_advice": (
            "Add a clearly formatted contact section at the top of your resume containing: "
            "email, phone number, and LinkedIn URL (optional: GitHub for technical roles)."
        ),
        "template": (
            "Recommended format:\n"
            "  Full Name\n"
            "  email@domain.com  |  +60 12-345 6789  |  linkedin.com/in/yourname"
        ),
        "source": "Jobscan 2023 ATS Report - 23% of automated rejections",
    },
    "missing_sections": {
        "severity": CRITICAL,
        "title": "MISSING STANDARD SECTIONS",
        "explanation": (
            "ATS systems scan for standard section labels (Experience, Education, Skills) "
            "to organize your information. Missing these labels causes parsing failures."
        ),
        "fix_advice": (
            "Add clearly-labeled sections using standard names. Avoid creative alternatives "
            "like 'My Journey' or 'What I Bring'. ATS systems look for exact keywords."
        ),
        "template": (
            "Standard section names:\n"
            "  EXPERIENCE  (or WORK EXPERIENCE, PROFESSIONAL EXPERIENCE)\n"
            "  EDUCATION\n"
            "  SKILLS  (or TECHNICAL SKILLS)\n"
            "  CERTIFICATIONS\n"
            "  ACHIEVEMENTS"
        ),
        "source": "Jobscan 2023 + SHRM Resume Best Practices",
    },
    "weak_action_verbs": {
        "severity": IMPORTANT,
        "title": "WEAK ACTION VERBS DETECTED",
        "explanation": (
            "Weak openers like 'responsible for', 'helped with', 'worked on' suggest passive "
            "contribution. Recruiters and ATS systems favor strong action verbs that "
            "demonstrate impact and ownership."
        ),
        "fix_advice": (
            "Replace passive openers with strong action verbs: Led, Managed, Built, "
            "Designed, Optimized, Spearheaded, Delivered, Implemented, Achieved, Streamlined."
        ),
        "source": "Resume Worded style criteria; general resume-writing guidance",
    },
    "missing_quantification": {
        "severity": IMPORTANT,
        "title": "NO QUANTIFIABLE ACHIEVEMENTS",
        "explanation": (
            "Recruiters spend ~11 seconds scanning each resume. Numbers and percentages "
            "stand out and demonstrate concrete impact. Resumes without metrics get "
            "40% less recruiter engagement."
        ),
        "fix_advice": (
            "Add specific numbers, percentages, dollar amounts, or counts to your bullet "
            "points. Even rough estimates are better than nothing."
        ),
        "source": "TalentWorks (2018) — quantified achievements correlated with ~40% higher interview rates",
    },
    "length_too_short": {
        "severity": IMPORTANT,
        "title": "RESUME TOO SHORT",
        "explanation": (
            "Resumes shorter than the 475–600 word sweet spot appear underdeveloped. "
            "TalentWorks (2018, 6,000+ applications) found resumes in this range achieved "
            "roughly double the interview rate versus shorter resumes."
        ),
        "fix_advice": (
            "Expand sections that lack detail:\n"
            "  • Add 3-5 bullet points per work experience\n"
            "  • Include projects, certifications, achievements\n"
            "  • Detail your technical skills with specific tools/frameworks"
        ),
        "source": "TalentWorks (2018) — 475–600 word sweet spot for interview rate",
    },
    "length_too_long": {
        "severity": MINOR,
        "title": "RESUME TOO LONG",
        "explanation": (
            "Resumes beyond 600 words risk diluting recruiter focus. TalentWorks (2018) "
            "found that exceeding this range correlated with a ~43% drop in perceived "
            "hireability. Aim for the 475–600 word sweet spot."
        ),
        "fix_advice": (
            "Trim by:\n"
            "  • Removing old positions (over 10 years ago)\n"
            "  • Cutting generic bullet points without metrics\n"
            "  • Removing personal interests unless relevant"
        ),
        "source": "TalentWorks (2018) — 475–600 word sweet spot for interview rate",
    },
    "unprofessional_email": {
        "severity": MINOR,
        "title": "EMAIL APPEARS UNPROFESSIONAL",
        "explanation": (
            "Emails containing numbers, nicknames, or playful words can appear "
            "unprofessional to recruiters and may signal less attention to detail."
        ),
        "fix_advice": (
            "Create a professional email using firstname.lastname format. "
            "Free options: Gmail, Outlook."
        ),
        "template": (
            "Preferred formats:\n"
            "  firstname.lastname@gmail.com\n"
            "  firstname.lastname@outlook.com\n"
            "  flastname@gmail.com (if name is taken)"
        ),
        "source": "The Interview Guys (2026) — 76% of hiring managers dismiss unprofessional emails",
    },
    "mixed_dates": {
        "severity": MINOR,
        "title": "INCONSISTENT DATE FORMATS",
        "explanation": (
            "Mixed date formats confuse ATS parsers and look inconsistent to readers. "
            "Some ATS systems reject resumes with parseable dates."
        ),
        "fix_advice": (
            "Pick ONE date format and use it everywhere. Recommended: 'Mmm YYYY' format."
        ),
        "template": (
            "Recommended: Jan 2022 - Present\n"
            "Also acceptable: 01/2022 - Present\n"
            "Avoid mixing: 'Jan 2022 - 12/2023' (inconsistent)"
        ),
        "source": "ResumeAdapter (2026); Jobscan date-parsing guidance",
    },
    "too_many_buzzwords": {
        "severity": MINOR,
        "title": "OVERUSED BUZZWORDS",
        "explanation": (
            "Words like 'synergy', 'go-getter', 'team player', 'hard worker' are so common "
            "they've lost meaning. LinkedIn publishes these as the most overused terms annually."
        ),
        "fix_advice": (
            "Replace generic buzzwords with concrete demonstrations of those traits through "
            "specific accomplishments."
        ),
        "template": (
            "General example — weak: 'team player with strong communication skills'\n"
            "→ stronger: 'Collaborated with cross-functional teams of 8+ to deliver 4 product launches'\n\n"
            "General example — weak: 'results-oriented hard worker'\n"
            "→ stronger: 'Exceeded quarterly targets by 25% for 3 consecutive quarters'"
        ),
        "source": "LinkedIn Annual Most Overused Buzzwords Report; Cultivated Culture (2021) — 51% of resumes contain clichés",
    },
    "weak_education": {
        "severity": IMPORTANT,
        "title": "EDUCATION SECTION LACKS DETAIL",
        "explanation": (
            "ATS systems and recruiters look for: degree type, institution, graduation year, "
            "and (for fresh grads) GPA if 3.5+."
        ),
        "fix_advice": (
            "Include all 4 elements: degree, institution, year, GPA (if strong)."
        ),
        "template": (
            "General example of a well-detailed entry:\n"
            "  [Degree] | [University] | [Graduation Year]\n"
            "  CGPA: [X.XX] / 4.00  (include if 3.5+)"
        ),
        "source": "Ayaz et al.; industry ATS guidance",
    },
    "weak_skills": {
        "severity": IMPORTANT,
        "title": "SKILLS SECTION TOO SPARSE",
        "explanation": (
            "The Skills section drives ATS keyword matching. A weak skills section means "
            "your resume won't match job descriptions for relevant roles."
        ),
        "fix_advice": (
            "Categorize and list specific tools, languages, and frameworks you know."
        ),
        "template": (
            "Recommended format:\n"
            "  Programming: Python, Java, JavaScript, SQL\n"
            "  Frameworks: React, Flask, Spring Boot\n"
            "  Tools: Git, Docker, AWS, Postman\n"
            "  Soft Skills: Communication, Teamwork, Problem Solving"
        ),
        "source": "Jobscan 2023 - ATS Keyword Matching",
    },
    "ats_formatting": {
        "severity": CRITICAL,
        "title": "ATS-UNFRIENDLY FORMATTING DETECTED",
        "explanation": (
            "Modern ATS systems read text linearly (left-to-right, top-to-bottom). "
            "Tables, columns, embedded images, text boxes, and graphics can scramble "
            "or skip content during parsing. Jobscan (2026) describes this as a "
            "'catastrophic data collision', and Enhancv's 2025 study of 25 recruiters "
            "across 10+ ATS platforms found that 23% of all parsing failures come from "
            "formatting issues."
        ),
        "fix_advice": (
            "Restructure your resume to use a single-column layout with no tables or "
            "embedded images. Use bullet points (•) and tabs/spacing for alignment "
            "instead of tables. Keep contact info in the main document body, not in "
            "headers/footers."
        ),
        "template": (
            "Recommended: Plain single-column layout with text-based bullet points.\n"
            "Avoid: Tables (visible or invisible), multi-column layouts, embedded images, "
            "text boxes, headers/footers.\n"
            "Tip: Re-export your resume as plain text to see what an ATS sees."
        ),
        "source": "Jobscan 2026 ATS Guide; Enhancv 2025 Study (25 recruiters, 10+ ATS platforms)",
    },
}


def _detect_domain(predicted_category: Optional[str]) -> str:
    """Classify predicted category into a broad domain for example selection."""
    if not predicted_category:
        return "default"
    cat = predicted_category.lower()
    if any(w in cat for w in ["developer", "engineer", "data", "devops", "blockchain", "testing"]):
        return "tech"
    if any(w in cat for w in ["accountant", "finance", "banking", "audit"]):
        return "accounting"
    if any(w in cat for w in ["sales", "marketing", "public relations"]):
        return "sales"
    return "default"


def _get_examples(check_name: str, domain: str) -> List:
    """Get domain-appropriate examples for a check."""
    if check_name not in DOMAIN_EXAMPLES:
        return []
    pool = DOMAIN_EXAMPLES[check_name]
    return pool.get(domain, pool.get("default", []))


def _classify_issue(issue_text: str) -> Optional[str]:
    """Map a raw issue text from ATSScorer into a template key."""
    issue_lower = issue_text.lower()

    # Check formatting FIRST so it doesn't get caught by other matches
    if "ats-unfriendly" in issue_lower or "tables" in issue_lower or "embedded image" in issue_lower:
        return "ats_formatting"
    if "missing contact info" in issue_lower:
        return "missing_contact"
    if "missing sections" in issue_lower:
        return "missing_sections"
    if "weak openers" in issue_lower or "limited action verb" in issue_lower:
        return "weak_action_verbs"
    if "quantif" in issue_lower or "metric" in issue_lower:
        return "missing_quantification"
    if "too short" in issue_lower:
        return "length_too_short"
    if "too long" in issue_lower:
        return "length_too_long"
    if "no email found" in issue_lower:
        return "missing_contact"  # Missing email → missing contact suggestion
    if "unprofessional" in issue_lower:
        return "unprofessional_email"
    if "date format" in issue_lower or "mixed date" in issue_lower or "inconsistent date" in issue_lower or "vague duration" in issue_lower:
        return "mixed_dates"
    if "buzzword" in issue_lower:
        return "too_many_buzzwords"
    if "education" in issue_lower:
        return "weak_education"
    if "skills section" in issue_lower:
        return "weak_skills"
    return None


# Pre-context patterns that signal the LLM is making a CLAIM about content
# that it asserts is already present in the resume.  A quoted phrase that
# follows one of these markers is validated against the resume text.
# These are checked FIRST so that "phrases like" (claim) takes priority over
# the generic "like" entry in _REC_PRE below.
_CLAIM_PRE = re.compile(
    r"""(?:
        \bphrases?\s+like\s*$                        # "phrases like 'X'" → existing weakness
        | \bopeners?\s+like\s*$                      # "openers like 'X'" → existing weakness
        | \bexpressions?\s+like\s*$                  # "expressions like 'X'"
        | \b(?:weak|passive|poor)\s+\w+\s+like\s*$  # "weak verbs like 'X'"
        | \buses\s*$                                  # "your resume uses 'X'"
        | \bcontains?\s*$                             # "contains 'X'"
        | \bshows?\s*$                                # "shows 'X'"
        | \bfound\s*$                                 # "found 'X'"
        | \bdetected\s*$                              # "detected 'X'"
        | \bnoticed\s*$                               # "noticed 'X'"
        | \bwrote\s*$                                 # "you wrote 'X'"
        | \bsays?\s*$                                 # "it says 'X'"
        | \byou\s+(?:wrote|used|have|currently)\s*$  # "you wrote/used 'X'"
        | \bcurrently\s+(?:has|have|uses|shows|reads?|states?|writes?)\s*$  # "currently uses/reads 'X'"
        # Before-example markers: the LLM presents a quote AS IF it came from
        # the resume in a before/after pattern.  These must be validated.
        | \binstead\s+of\s*:?\s*$                    # "Instead of: 'X'" → must be real resume text
        | \bbefore\s*:?\s*$                          # "Before: 'X'" → must be real resume text
        | \bcurrent(?:ly)?\s*:?\s*$                  # "Currently: 'X'" → same
        | \byour\s+(?:current|existing)\s+\w+\s*$   # "your current bullet 'X'"
    )""",
    re.IGNORECASE | re.VERBOSE,
)



def _validate_against_resume(text: str, resume_lower: str) -> bool:
    """
    Return False only when the LLM text makes a concrete CLAIM about resume
    content — a phrase it presents as being IN the resume — that cannot be
    found there.

    Logic:
      • Quoted phrases after CLAIM markers ("uses", "phrases like", "found",
        "detected", etc.) are validated: if the phrase is absent from the
        resume the suggestion is rejected.
      • Everything else passes by default — including quoted phrases after
        recommendation markers ("e.g.", "replace with", "add", "like", …)
        which are the suggested fix, not a quote from the resume.
      • _CLAIM_PRE is checked before _REC_PRE so that "phrases like 'X'"
        (existing weakness = claim) is validated even though it ends in "like".
      • The former blanket capitalized-token check (check 3) is removed; it
        false-positived on ordinary recommendation words like "Expand" and
        "Managed".
    """
    for m in re.finditer(r'"([^"]{2,})"', text):
        pre = text[max(0, m.start() - 80):m.start()]
        if _CLAIM_PRE.search(pre) and m.group(1).lower() not in resume_lower:
            return False

    for m in re.finditer(r"(?<!\w)'([^']{3,})'(?!\w)", text):
        pre = text[max(0, m.start() - 80):m.start()]
        if _CLAIM_PRE.search(pre) and m.group(1).lower() not in resume_lower:
            return False

    return True


def _find_rejection_reason(text: str, resume_lower: str) -> str:
    """
    Mirror of _validate_against_resume that returns the first failing
    token/phrase for diagnostic logging.  Only called in the reject path.
    """
    for m in re.finditer(r'"([^"]{2,})"', text):
        pre = text[max(0, m.start() - 80):m.start()]
        if _CLAIM_PRE.search(pre) and m.group(1).lower() not in resume_lower:
            return f'claim-context quoted phrase not in resume: "{m.group(1)}"'

    for m in re.finditer(r"(?<!\w)'([^']{3,})'(?!\w)", text):
        pre = text[max(0, m.start() - 80):m.start()]
        if _CLAIM_PRE.search(pre) and m.group(1).lower() not in resume_lower:
            return f"claim-context single-quoted phrase not in resume: '{m.group(1)}'"

    return "(reason undetermined)"


class SuggestionEngine:
    """Generate user-facing suggestions from ATS Scorer issues."""

    SEVERITY_ORDER = {CRITICAL: 0, IMPORTANT: 1, MINOR: 2}

    def __init__(self, verbose: bool = False):
        self.verbose = verbose

    def generate(
        self,
        ats_result: Dict,
        predicted_category: Optional[str] = None,
        resume_text: Optional[str] = None,
    ) -> Dict:
        """
        Generate suggestions from ATS Scorer output.

        Args:
            ats_result: dict from ATSScorer.score() containing 'issues' and 'breakdown'
            predicted_category: optional category from Stage 4a for domain-aware examples
            resume_text: full parsed resume text; enables LLM-personalised suggestions

        Returns:
            {
                "total_suggestions": int,
                "by_severity": {"critical": [..], "important": [..], "minor": [..]},
                "suggestions": [structured suggestion dicts, sorted by severity],
                "llm_enhanced": bool  (True if any suggestion was personalised by LLM)
            }
        """
        domain = _detect_domain(predicted_category)
        suggestions = []
        seen_keys = set()

        for issue_text in ats_result.get("issues", []):
            template_key = _classify_issue(issue_text)
            if not template_key or template_key in seen_keys:
                continue
            seen_keys.add(template_key)

            template = SUGGESTION_TEMPLATES[template_key]
            examples = _get_examples(template_key, domain)

            suggestion = {
                "id": template_key,
                "severity": template["severity"],
                "title": template["title"],
                "issue_detected": issue_text,
                "explanation": template["explanation"],
                "fix_advice": template["fix_advice"],
                "template": template.get("template"),
                "examples": [{"before": b, "after": a} for b, a in examples],
                "source": template["source"],
                "llm_enhanced": False,
            }
            suggestions.append(suggestion)

        # Sort by severity
        suggestions.sort(key=lambda s: self.SEVERITY_ORDER[s["severity"]])

        # ── LLM personalisation pass ─────────────────────────────────────────
        any_enhanced = False
        if resume_text and llm_client is not None and llm_client.is_available() and suggestions:
            enhanced = self._llm_enhance(suggestions, resume_text)
            if enhanced:
                any_enhanced = True
                suggestions = enhanced
        # ─────────────────────────────────────────────────────────────────────

        by_severity = {CRITICAL: [], IMPORTANT: [], MINOR: []}
        for s in suggestions:
            by_severity[s["severity"]].append(s)

        return {
            "total_suggestions": len(suggestions),
            "by_severity": {
                "critical": by_severity[CRITICAL],
                "important": by_severity[IMPORTANT],
                "minor": by_severity[MINOR],
            },
            "suggestions": suggestions,
            "domain_used": domain,
            "llm_enhanced": any_enhanced,
        }

    # ------------------------------------------------------------------
    # LLM enhancement (private)
    # ------------------------------------------------------------------

    def _llm_enhance(self, suggestions: List[Dict], resume_text: str) -> Optional[List[Dict]]:
        """
        Send ONE Groq call to personalise explanation/fix_advice for every suggestion.

        Returns the updated suggestions list, or None if the LLM call failed
        (caller keeps the original list unchanged).
        """
        # Layer 2: grounding constraints baked into the system prompt
        system_prompt = (
            "You are a professional resume reviewer. "
            "You will receive the FULL TEXT of a resume and a list of issues detected by an ATS scanner. "
            "For each issue, write a personalised explanation and fix_advice.\n\n"
            "GROUNDING RULES — follow all of these strictly:\n"
            "(1) Only reference skills, companies, job titles, dates, and phrases that appear "
            "VERBATIM in the resume text provided.\n"
            "(2) Do NOT invent, assume, or infer any information that is not explicitly present "
            "in the resume text.\n"
            "(3) When you reference something from the resume, quote the exact text as it appears.\n"
            "(4) If you cannot find a concrete example in the resume to support a suggestion, "
            "give general advice for that issue instead of inventing specifics.\n"
            "(5) Each explanation must be under 50 words.\n"
            "(6) Each fix_advice must be under 60 words.\n"
            "(7) For date issues, quote the actual conflicting formats you see in the resume.\n"
            "(8) For weak verb issues, quote the actual weak phrases found in the resume.\n"
            "(9) BEFORE/AFTER examples: if your fix_advice contains a before/after or "
            "'Instead of: X — Try: Y' pattern, the BEFORE / 'Instead of' part MUST be "
            "copied VERBATIM from the resume text above. Do NOT invent or paraphrase a "
            "'before' example. If no exact matching phrase exists in the resume, either "
            "(a) omit the before/after example entirely, or (b) give the improvement "
            "advice WITHOUT quotation marks so it is not presented as a resume quote. "
            "The AFTER / 'Try' part is a recommendation and may be new text.\n"
            "(10) Return ONLY a JSON array — no prose, no markdown.\n"
            "(11) For formatting/ATS-compatibility findings (tables, images, multi-column "
            "layouts), the result is based on deterministic file-structure analysis and is "
            "authoritative. NEVER state that the resume has no tables or images. NEVER "
            "suggest that the formatting finding might be a false positive."
        )

        issues_summary = "\n".join(
            f'- id: "{s["id"]}" | issue: {s["issue_detected"]}'
            for s in suggestions
        )

        # Layer 2: resume text clearly delineated as the sole source of truth
        user_prompt = (
            "RESUME TEXT (the only source of truth — do not reference anything not found here):\n"
            "=== BEGIN RESUME ===\n"
            f"{resume_text}\n"
            "=== END RESUME ===\n\n"
            f"DETECTED ISSUES:\n{issues_summary}\n\n"
            "Return a JSON array where each element has exactly these keys:\n"
            '  {"id": "<template id from the list above>", '
            '"explanation": "<personalised, ≤50 words, only reference content from the resume above>", '
            '"fix_advice": "<actionable fix referencing ACTUAL content from the resume above, ≤60 words>"}'
        )

        if self.verbose:
            print("[SuggestionEngine] Calling LLM for personalised suggestions...")

        # Layer 1: temperature=0 for deterministic, factually grounded output
        llm_result = llm_client.json_complete(
            system_prompt, user_prompt, max_tokens=1500, temperature=0
        )
        if not isinstance(llm_result, list):
            if self.verbose:
                print("[SuggestionEngine] LLM returned invalid/None result — using templates.")
            return None

        # Index LLM output by id for O(1) lookup
        llm_by_id = {}
        for item in llm_result:
            if isinstance(item, dict) and "id" in item:
                llm_by_id[item["id"]] = item

        updated = []
        for sug in suggestions:
            llm_item = llm_by_id.get(sug["id"])
            if (
                llm_item
                and isinstance(llm_item.get("explanation"), str)
                and isinstance(llm_item.get("fix_advice"), str)
                and llm_item["explanation"].strip()
                and llm_item["fix_advice"].strip()
            ):
                sug = {
                    **sug,
                    "explanation": llm_item["explanation"].strip(),
                    "fix_advice": llm_item["fix_advice"].strip(),
                    "llm_enhanced": True,
                }
            updated.append(sug)

        # Layer 3: validate each LLM-enhanced suggestion against the resume text;
        # revert any that reference content not present in the resume.
        resume_lower = resume_text.lower()
        validated = []
        for sug in updated:
            if not sug.get("llm_enhanced"):
                validated.append(sug)
                continue
            combined = f"{sug['explanation']} {sug['fix_advice']}"
            if _validate_against_resume(combined, resume_lower):
                validated.append(sug)
            else:
                template = SUGGESTION_TEMPLATES[sug["id"]]
                reason = _find_rejection_reason(combined, resume_lower)
                print(
                    f"[SuggestionEngine] VALIDATION REJECT ({sug['id']}): "
                    "LLM referenced content not found in resume — reverting to template."
                )
                print(f"[SuggestionEngine] REJECTED LLM TEXT: {combined}")
                print(f"[SuggestionEngine] MISSING TOKEN: {reason}")
                validated.append({
                    **sug,
                    "explanation": template["explanation"],
                    "fix_advice": template["fix_advice"],
                    "llm_enhanced": False,
                })

        if self.verbose:
            n_kept = sum(1 for s in validated if s["llm_enhanced"])
            n_rejected = sum(1 for s in updated if s["llm_enhanced"]) - n_kept
            print(
                f"[SuggestionEngine] LLM enhanced {n_kept}/{len(validated)} suggestions "
                f"({n_rejected} rejected by hallucination validator)."
            )

        return validated


# === Test harness ===
if __name__ == "__main__":
    import sys
    # Force UTF-8 output on Windows
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from parsers.resume_parser import ResumeParser
    from ml.ats_scorer import ATSScorer

    test_file = sys.argv[1] if len(
        sys.argv) > 1 else "../data/raw/test_resume2.txt"

    print(f"\n{'=' * 60}")
    print(f"Suggestion Engine Test: {test_file}")
    print(f"{'=' * 60}\n")

    parser = ResumeParser(verbose=False)
    parsed = parser.parse(test_file)
    if not parsed["success"]:
        print(f"Parse failed: {parsed.get('error')}")
        sys.exit(1)

    # Get ATS issues
    scorer = ATSScorer(verbose=False)
    ats_result = scorer.score(parsed["text"])
    print(f"ATS Score: {ats_result['ats_score']}/100\n")

    # Get predicted category for domain-aware suggestions if classifier is available
    predicted = None
    try:
        from ml.category_classifier import JobCategoryClassifier
        classifier = JobCategoryClassifier(verbose=False)
        predictions = classifier.predict(parsed["text"], top_k=1)
        predicted = predictions[0]["category"] if predictions else None
    except Exception as e:
        print(
            f"Warning: category classifier unavailable ({e}). Using default suggestion domain.\n")

    print(f"Predicted category: {predicted}\n")

    # Generate suggestions (pass resume_text to enable LLM enhancement)
    engine = SuggestionEngine(verbose=True)
    result = engine.generate(
        ats_result,
        predicted_category=predicted,
        resume_text=parsed["text"],
    )

    llm_tag = " [LLM-enhanced]" if result.get("llm_enhanced") else " [template-only]"
    print(f"{'=' * 60}")
    print(
        f"GENERATED {result['total_suggestions']} SUGGESTIONS  "
        f"(domain: {result['domain_used']}){llm_tag}")
    print(f"{'=' * 60}\n")

    severity_emoji = {"critical": "🔴", "important": "🟡", "minor": "🟢"}

    for sev in ["critical", "important", "minor"]:
        items = result["by_severity"][sev]
        if not items:
            continue
        print(f"\n{severity_emoji[sev]} {sev.upper()} ({len(items)})\n")
        for i, sug in enumerate(items, start=1):
            enhanced_tag = " ✨LLM" if sug.get("llm_enhanced") else " [template]"
            print(f"  {i}. {sug['title']}{enhanced_tag}")
            print(f"     Detected: {sug['issue_detected']}")
            print(f"     Why: {sug['explanation']}")
            print(f"     Fix: {sug['fix_advice']}")
            if sug.get("template"):
                print(f"     Template:")
                for line in sug["template"].split("\n"):
                    print(f"       {line}")
            if sug["examples"]:
                print(f"     Examples:")
                for ex in sug["examples"][:2]:
                    print(f"       BEFORE: {ex['before']}")
                    print(f"       AFTER:  {ex['after']}")
            print(f"     Source: {sug['source']}")
            print()
