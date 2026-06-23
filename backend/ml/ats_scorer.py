"""
ATS Scorer - Industry-aligned 4-category compliance evaluation.

Architecture: 11 weighted compliance checks organized into 4 industry-standard
categories, producing a 0-100 score with detailed breakdown and actionable
issues for the suggestion engine.

CATEGORY WEIGHTS (aligned with published industry frameworks):
- Keywords (30%): Skill matching and section completeness
- Formatting (25%): File parseability, structure, date consistency
- Structure (25%): Contact info, standard sections, education detail
- Content Quality (20%): Action verbs, quantification, length, style

Industry references for category weights:
- HiringMessage (2026) ATS Resume Checker - publishes explicit 4-category
  weights: Keywords 40%, Formatting 30%, Structure 20%, Content Quality 10%
- Scale.jobs (2026) ATS Score Guide - publishes weight ranges: Keyword
  Relevance 30-40%, Formatting Compatibility 25-35%, Section Completeness
  20-30%
- Enhancv (2026) Resume Checker - 16 criteria across 5 categories (content
  quality, design, ATS compatibility, impact, completeness)

Note: A 15-20 percentage-point spread across commercial ATS scoring tools
on identical resumes is documented (Resumly.ai 2025 cross-tool study),
indicating no single "correct" weighting exists. Weights in this
implementation prioritize universal resume quality factors as this system
does not require job description input (unlike Jobscan/Resume Worded which
require JD for keyword matching).

Individual check rules sourced from:
- Jobscan Match Rate documentation (2025): hard skills, education, job
  title, soft skills factors
- Resume Worded Score My Resume (2025): impact, brevity, style criteria
- HiringMessage (2026): formatting and structure factors
- Harvard Business Review (Smith, 2014): weak vs strong action verbs
- LinkedIn Annual Buzzwords Report: overused terms to avoid
- SHRM Resume Best Practices (2022): length guidelines
"""

import re
from collections import Counter
from pathlib import Path


# ====================================================================
# CATEGORY WEIGHTS (must sum to 100)
# Sourced from HiringMessage 2026 + Scale.jobs 2026 published frameworks
# ====================================================================
CATEGORY_WEIGHTS = {
    "keywords": 30,        # Scale.jobs: 30-40%; HiringMessage: 40%
    "formatting": 25,      # Scale.jobs: 25-35%; HiringMessage: 30%
    "structure": 25,       # Scale.jobs: 20-30%; HiringMessage: 20%
    "content_quality": 20,  # HiringMessage: 10%; Resume Worded categories
}

# ====================================================================
# CHECK-TO-CATEGORY MAPPING
# Each check belongs to exactly one category
# ====================================================================
CHECK_CATEGORIES = {
    # Keywords category (30%) - hard skills are #1 ATS factor (Jobscan)
    "skills_detail": "keywords",

    # Formatting category (25%) - parseability factors
    "formatting": "formatting",
    "date_format": "formatting",

    # Structure category (25%) - completeness of standard sections
    "contact_info": "structure",
    "sections": "structure",
    "education_detail": "structure",

    # Content Quality category (20%) - Resume Worded "impact/brevity/style"
    "action_verbs": "content_quality",
    "quantification": "content_quality",
    "length": "content_quality",
    "professional_email": "content_quality",
    "buzzwords": "content_quality",
}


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

# Standard resume sections - Jobscan ATS documentation
EXPECTED_SECTIONS = {
    "experience": ["experience", "work experience", "professional experience",
                   "employment", "work history", "career history"],
    "education": ["education", "academic", "qualifications", "degrees"],
    "skills": ["skills", "technical skills", "competencies", "expertise",
               "core competencies", "abilities"],
}


class ATSScorer:
    """Industry-aligned 4-category ATS compliance scorer."""

    def __init__(self, verbose=False):
        self.verbose = verbose

    def score(self, text, entities=None, file_path=None):
        """
        Compute ATS compliance score 0-100 using 4-category framework.

        Returns:
            {
                "ats_score": int (0-100),
                "category_scores": {
                    "keywords": {"score": float, "weight": int, "weighted": float, "checks": [...]},
                    "formatting": {...},
                    "structure": {...},
                    "content_quality": {...}
                },
                "breakdown": {check_name: {...}},
                "issues": [str],
                "strengths": [str]
            }
        """
        if not text or len(text.strip()) < 50:
            return self._empty_result()

        # Run all 11 checks (same as before)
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
        breakdown["formatting"] = self._check_formatting(file_path)

        # Group checks by category and calculate category scores
        category_scores = self._calculate_category_scores(breakdown)

        # Final ATS score = weighted sum of category percentages
        final_score = round(sum(
            cat["weighted_contribution"] for cat in category_scores.values()
        ))
        final_score = max(0, min(100, final_score))

        issues = [c["note"] for c in breakdown.values() if not c["pass"]]
        strengths = [c["note"] for c in breakdown.values() if c["pass"]]

        return {
            "ats_score": final_score,
            "category_scores": category_scores,
            "breakdown": breakdown,
            "issues": issues,
            "strengths": strengths,
        }

    def _calculate_category_scores(self, breakdown):
        """Group checks by category and calculate weighted contributions.

        For each category:
        - Sum raw scores of all checks in category
        - Sum max possible scores of all checks in category
        - Calculate percentage achieved (0-100 within category)
        - Multiply by category weight to get final contribution
        """
        categories = {
            "keywords": {"weight": CATEGORY_WEIGHTS["keywords"], "checks": []},
            "formatting": {"weight": CATEGORY_WEIGHTS["formatting"], "checks": []},
            "structure": {"weight": CATEGORY_WEIGHTS["structure"], "checks": []},
            "content_quality": {"weight": CATEGORY_WEIGHTS["content_quality"], "checks": []},
        }

        # Group checks into categories
        for check_name, check_result in breakdown.items():
            category = CHECK_CATEGORIES.get(check_name)
            if category and category in categories:
                categories[category]["checks"].append({
                    "name": check_name,
                    "score": check_result["score"],
                    "max": check_result["max"],
                    "pass": check_result["pass"],
                    "note": check_result["note"],
                })

        # Calculate category percentages and weighted contributions
        for cat_name, cat_data in categories.items():
            total_score = sum(c["score"] for c in cat_data["checks"])
            total_max = sum(c["max"] for c in cat_data["checks"])

            if total_max > 0:
                cat_percentage = (total_score / total_max) * 100
            else:
                cat_percentage = 0

            cat_data["raw_score"] = total_score
            cat_data["raw_max"] = total_max
            cat_data["percentage"] = round(cat_percentage, 1)
            cat_data["weighted_contribution"] = (
                cat_percentage / 100) * cat_data["weight"]
            cat_data["display_score"] = round(
                cat_data["weighted_contribution"])

        return categories

    # =================================================================
    # KEYWORDS CATEGORY CHECKS
    # =================================================================

    def _check_skills_detail(self, text):
        """Hard skills detection - the #1 ATS scoring factor per Jobscan.

        Source: Jobscan Match Rate documentation - "Your match rate is based
        on your hard skills, education level, job title, soft skills, and
        other keywords."
        """
        max_pts = 15
        text_lower = text.lower()
        has_header = any(s in text_lower for s in [
                         "skills", "technical skills", "competencies", "expertise"])
        comma_groups = re.findall(
            r"\b\w+(?:\s+\w+)?(?:\s*,\s*\w+(?:\s+\w+)?){2,}", text)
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

    # =================================================================
    # FORMATTING CATEGORY CHECKS
    # =================================================================

    def _check_formatting(self, file_path):
        """Check file formatting for ATS-unfriendly elements.

        Source: HiringMessage 2026 - "Formatting (30%): Whether ATS can parse
        your resume correctly (file type, fonts, tables, columns, headers)"
        Jobscan 2025: text boxes misread by 72% of ATS systems
        ResumeWorded 2024: multi-column layouts reduce ATS readability by 41%
        """
        if not file_path:
            return {
                "score": 10,
                "max": 10,
                "pass": True,
                "note": "Formatting check skipped (no file path provided)",
            }

        from pathlib import Path
        ext = Path(file_path).suffix.lower()

        if ext == ".txt":
            return {
                "score": 10,
                "max": 10,
                "pass": True,
                "note": "Plain text format (ATS-friendly)",
            }

        issues = []
        score = 10

        try:
            if ext == ".docx":
                from docx import Document
                doc = Document(file_path)

                if len(doc.tables) > 0:
                    issues.append(f"{len(doc.tables)} table(s)")
                    score -= 6  # Tables are major ATS issue

                image_count = 0
                for rel in doc.part.rels.values():
                    if "image" in rel.target_ref:
                        image_count += 1
                if image_count > 0:
                    issues.append(f"{image_count} image(s)")
                    score -= 4

            elif ext == ".pdf":
                import pdfplumber
                with pdfplumber.open(file_path) as pdf:
                    total_tables = 0
                    total_images = 0
                    for page in pdf.pages:
                        try:
                            total_tables += len(page.find_tables())
                        except Exception:
                            pass
                        total_images += len(page.images)

                    if total_tables > 0:
                        issues.append(f"{total_tables} table(s)")
                        score -= 6
                    if total_images > 0:
                        issues.append(f"{total_images} image(s)")
                        score -= 4

            else:
                return {
                    "score": 10,
                    "max": 10,
                    "pass": True,
                    "note": f"Format check not applicable for {ext}",
                }

        except Exception as e:
            return {
                "score": 7,
                "max": 10,
                "pass": True,
                "note": f"Formatting check unavailable ({type(e).__name__})",
            }

        score = max(0, score)

        if not issues:
            return {
                "score": 10,
                "max": 10,
                "pass": True,
                "note": "Clean formatting (no tables or images detected)",
            }

        return {
            "score": score,
            "max": 10,
            "pass": False,
            "note": "ATS-unfriendly elements detected: " + ", ".join(issues),
        }

    def _check_date_format(self, text):
        """Date format consistency check.

        Source: HiringMessage 2026 - formatting category includes parseability.
        Workday ATS Documentation - non-standard date formats hinder parsing.
        """
        # Date format patterns - tightened to avoid false positives from phone numbers,
        # zip codes, and other numeric sequences that contain digit-dash-digit patterns
        date_styles = {
            # Text month + 4-digit year starting with 19 or 20 (e.g., "Sep 2024")
            "text_month": r"\b(?:Jan|January|Feb|February|Mar|March|Apr|April|May|Jun|June|Jul|July|Aug|August|Sep|September|Sept|Oct|October|Nov|November|Dec|December)[a-z]*\s+(?:19|20)\d{2}\b",

            # Numeric MM/YYYY - requires date-context markers (parens, "to", "until", end of line)
            # to avoid matching phone numbers or other digit sequences
            "numeric_slash": r"(?:\(|\s|^)(?:0?[1-9]|1[0-2])/(?:19|20)\d{2}(?:\s*(?:to|until|-|\u2013)\s|\s*\)|\s*$|\s*,)",

            # Numeric MM-YYYY - same context requirement
            "numeric_dash": r"(?:\(|\s)(?:0?[1-9]|1[0-2])-(?:19|20)\d{2}(?:\s*(?:to|until|-|\u2013)\s|\s*\)|\s*$|\s*,)",

            # ISO format YYYY-MM-DD - tight validation
            "iso_format": r"(?<!\d)(?:19|20)\d{2}-(?:0?[1-9]|1[0-2])-(?:0?[1-9]|[12]\d|3[01])(?!\d)",
        }

        styles_found = []
        for style_name, pattern in date_styles.items():
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                styles_found.append(style_name)

        vague_duration_phrases = [
            r"\bfor\s+(?:a\s+few|several|many|some)\s+years?\b",
            r"\bworked\s+there\s+for\b",
            r"\b(?:long|short)\s+time\b",
            r"\bquite\s+(?:a\s+while|some\s+time)\b",
        ]
        vague_count = 0
        for pattern in vague_duration_phrases:
            vague_count += len(re.findall(pattern, text, re.IGNORECASE))

        text_lower = text.lower()
        has_experience_section = any(
            k in text_lower for k in ["experience", "employment", "work history"])

        if vague_count > 0:
            return {
                "score": 1,
                "max": 5,
                "pass": False,
                "note": f"Found {vague_count} vague duration phrase(s) - use specific dates",
            }

        if len(styles_found) == 0:
            if has_experience_section:
                return {
                    "score": 0,
                    "max": 5,
                    "pass": False,
                    "note": "No dates found despite having work experience section",
                }
            return {
                "score": 3,
                "max": 5,
                "pass": True,
                "note": "No dates required",
            }

        if len(styles_found) > 1:
            return {
                "score": 3,
                "max": 5,
                "pass": False,
                "note": f"Mixed date formats - standardize to one style",
            }

        return {
            "score": 5,
            "max": 5,
            "pass": True,
            "note": f"Consistent date format",
        }

    # =================================================================
    # STRUCTURE CATEGORY CHECKS
    # =================================================================

    def _check_contact_info(self, text):
        """Contact information detection.

        Source: HiringMessage 2026 - "Structure (20%): Presence and
        organization of key sections (Experience, Education, Skills,
        Contact Info)"
        """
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
        # LinkedIn/GitHub detection - handles hyperlinks in PDFs
        has_linkedin = bool(re.search(
            r"linkedin\.com/in/|linkedin\.com/pub/|linkedin\s*[:\-]\s*\S|\blinkedin\b",
            text, re.IGNORECASE
        ))
        has_github = bool(re.search(
            r"github\.com/|github\s*[:\-]\s*\S|\bgithub\b",
            text, re.IGNORECASE
        ))
        if has_linkedin or has_github:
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
        """Standard resume sections check.

        Source: Indeed Hiring Lab 2024 - "Resumes using standard section
        headings (e.g., 'Work Experience', 'Education', 'Skills') have a 58%
        higher parse rate than those with creative alternatives."
        """
        max_pts = 10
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

    def _check_education_detail(self, text):
        """Education section completeness check.

        Source: Jobscan Match Rate documentation - "education level (when
        an advanced degree is included in the job description)" is one of
        the core matching factors.
        """
        text_lower = text.lower()

        edu_section = ""
        # Find section header: standalone "EDUCATION" line, not substring in paragraph
        header_pattern = re.compile(
            r"^\s*(education|academic background|qualifications)\s*:?\s*$",
            re.IGNORECASE | re.MULTILINE
        )
        match = header_pattern.search(text)
        if match:
            edu_section = text[match.start():match.start() + 500]

        if not edu_section:
            return {
                "score": 0,
                "max": 10,
                "pass": False,
                "note": "No education section found",
            }

        score = 10
        issues = []

        vague_patterns = [
            r"\bsome\s+(university|college|school|institute)\b",
            r"\ba\s+(university|college|school|institute)\b",
            r"\b(my|the)\s+(university|college|school|institute)\b",
        ]
        edu_lower = edu_section.lower()
        for pattern in vague_patterns:
            if re.search(pattern, edu_lower):
                score -= 5
                issues.append("vague institution name")
                break

        degree_keywords = ["bachelor", "master", "phd", "doctorate", "diploma",
                           "degree", "bsc", "ba", "ma", "msc", "mba"]
        if not any(d in edu_lower for d in degree_keywords):
            score -= 3
            issues.append("no degree type")

        year_match = re.search(r"\b(19[89]\d|20[0-3]\d)\b", edu_section)
        if not year_match:
            score -= 4
            issues.append("no graduation year")

        vague_dates = ["graduated", "completed", "finished"]
        for phrase in vague_dates:
            if phrase in edu_lower and not year_match:
                score -= 2
                issues.append("vague graduation date")
                break

        score = max(0, score)

        if not issues:
            note = "Education well-detailed (institution, degree, year present)"
        else:
            note = f"Education issues: {', '.join(issues)}"

        return {
            "score": score,
            "max": 10,
            "pass": score >= 7,
            "note": note,
        }

    # =================================================================
    # CONTENT QUALITY CATEGORY CHECKS
    # =================================================================

    def _check_action_verbs(self, text):
        """Action verb strength check.

        Source: Resume Worded "Score My Resume" - Style category includes
        action verb usage. HBR (Smith, 2014) - weak openers reduce impact.
        """
        max_pts = 10
        text_lower = text.lower()
        weak_count = sum(1 for o in WEAK_OPENERS if o in text_lower)
        strong_count = sum(
            1 for v in STRONG_VERBS if re.search(rf"\b{v}\b", text_lower))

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
        """Quantified achievements check.

        Source: Resume Worded "Score My Resume" - Impact category measures
        quantified accomplishments. Jobscan tutorial recommends "5 or more
        measurable results" for strong resumes.
        """
        max_pts = 10
        patterns = [
            r"\d+\s*%",                                         # 30%, 50 %
            r"\$\s*[\d,]+",                                     # $500, $1,000
            r"\b\d+\s*[KMB]\b",                                 # 10K, 5M
            r"\b\d+x\b",                                        # 5x, 10x
            # N + optional adjective + noun (catches "250,000 daily users")
            # Negative lookbehind prevents matching decimals like "4.00 PROJECTS"
            r"(?<!\.)\b\d[\d,]+\s+(?:\w+\s+)?(?:users|customers|clients|employees|hours|days|projects|engineers|developers|features|launches|deals|reports|countries|teams)\b",
        ]
        metrics = sum(len(re.findall(p, text, re.IGNORECASE))
                      for p in patterns)

        if metrics >= 5:
            return {"score": max_pts, "max": max_pts, "pass": True,
                    "note": f"Strong quantification ({metrics} metrics found)"}
        if metrics >= 2:
            return {"score": 6, "max": max_pts, "pass": True,
                    "note": f"Some quantification ({metrics} metrics) - add more for impact"}
        return {"score": 2, "max": max_pts, "pass": False,
                "note": "Lacks quantifiable achievements - add metrics like %, $, counts"}

    def _check_length(self, text):
        """Resume length check.

        Source: TalentWorks (2018, 6,000+ applications) - resumes of 475-600 words achieve
        roughly double the interview rate, with only 23% of resumes in this range; over 600
        words shows a ~43% drop in perceived hireability (Forbes reporting on TalentWorks
        data). ResumeGo (482 hiring professionals, ~7,700 resumes) - recruiters 2.3x more
        likely to prefer two-page resumes. NOTE: resume length is a human-reviewer factor,
        not an ATS-parsing factor (major ATS such as Workday, Greenhouse, Lever, iCIMS,
        Taleo parse regardless of length); hence length sits in the Content Quality category
        at the lowest weight (20%).
        """
        max_pts = 10
        words = len(text.split())
        if 475 <= words <= 600:
            return {"score": 10, "max": max_pts, "pass": True,
                    "note": f"Good length ({words} words)"}
        if (400 <= words < 475) or (600 < words <= 700):
            return {"score": 8, "max": max_pts, "pass": True,
                    "note": f"Near-optimal length ({words} words) - aim for 475-600"}
        if (300 <= words < 400) or (700 < words <= 900):
            return {"score": 6, "max": max_pts, "pass": True,
                    "note": f"Acceptable length ({words} words) - aim for 475-600"}
        if (200 <= words < 300) or (900 < words <= 1100):
            side = "short" if words < 300 else "long"
            return {"score": 4, "max": max_pts, "pass": False,
                    "note": f"Too {side} ({words} words) - aim for 475-600"}
        side = "short" if words < 200 else "long"
        return {"score": 2, "max": max_pts, "pass": False,
                "note": f"Too {side} ({words} words) - aim for 475-600"}

    def _check_email(self, text):
        """Email professionalism check.

        Source: ~76% of hiring managers dismiss applications with unprofessional email
        addresses (The Interview Guys, 2026); ~30% disregarded for unprofessional emails
        (Motley Fool, via StandOut CV). Unprofessionalism stems from inappropriate
        words/handles (Glassdoor, 2018), not numeric content; birth-year emails are an
        age-discrimination risk (SeltzerFontaine, 2024) so digits alone are not penalized
        — only a purely numeric handle or inappropriate words are flagged.
        """
        max_pts = 5
        m = re.search(r"[a-zA-Z0-9._+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text)
        if not m:
            return {"score": 0, "max": max_pts, "pass": False, "note": "No email found"}
        email = m.group(0).lower()
        local = email.split("@")[0]
        red_flags = [
            r"^\d+$",
            r"^(cute|sexy|hot|cool|crazy|wild|funny|lazy)",
            r"(love|kiss|hate|baby|princess|prince)",
        ]
        if any(re.search(p, local) for p in red_flags):
            return {"score": 2, "max": max_pts, "pass": False,
                    "note": f"Email '{email}' may appear unprofessional - use firstname.lastname format"}
        return {"score": max_pts, "max": max_pts, "pass": True,
                "note": "Professional email format"}

    def _check_buzzwords(self, text):
        """Overused buzzwords check.

        Source: LinkedIn Annual Most Overused Buzzwords Report - generic
        terms like "synergy", "team player", "rockstar" reduce impact.
        """
        max_pts = 5
        # Use word boundary + exclude known compound terms
        EXCLUDED_CONTEXTS = {
            "creative": ["adobe creative", "creative suite", "creative cloud"],
            "dynamic": ["dynamic programming", "dynamic typing"],
        }
        text_lower = text.lower()
        found = []
        for b in BUZZWORDS:
            if not re.search(rf"\b{re.escape(b)}\b", text_lower):
                continue
            # Check if all occurrences are inside an excluded context
            excluded = EXCLUDED_CONTEXTS.get(b, [])
            if excluded:
                # Remove excluded contexts and re-check
                cleaned = text_lower
                for ctx in excluded:
                    cleaned = cleaned.replace(ctx, "")
                if not re.search(rf"\b{re.escape(b)}\b", cleaned):
                    continue
            found.append(b)

        if len(found) == 0:
            return {"score": max_pts, "max": max_pts, "pass": True, "note": "No overused buzzwords"}
        if len(found) <= 2:
            return {"score": 3, "max": max_pts, "pass": True,
                    "note": f"Minor buzzword use: {', '.join(found)}"}
        return {"score": 1, "max": max_pts, "pass": False,
                "note": f"Too many buzzwords ({len(found)}): {', '.join(found[:5])}"}

    # =================================================================
    # HELPERS
    # =================================================================

    def _empty_result(self):
        return {
            "ats_score": 0,
            "category_scores": {},
            "breakdown": {},
            "issues": ["Resume text too short or empty"],
            "strengths": [],
        }


# Validate weights sum to 100 on import
assert sum(CATEGORY_WEIGHTS.values()) == 100, \
    f"Category weights must sum to 100, got {sum(CATEGORY_WEIGHTS.values())}"


if __name__ == "__main__":
    import sys
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from parsers.resume_parser import ResumeParser

    test_file = sys.argv[1] if len(
        sys.argv) > 1 else "../data/raw/test_resume2.txt"

    print(f"\n{'=' * 60}")
    print(f"ATS Scoring (4-category framework): {test_file}")
    print(f"{'=' * 60}\n")

    parser = ResumeParser(verbose=False)
    parsed = parser.parse(test_file)
    if not parsed["success"]:
        print(f"Parse failed: {parsed.get('error')}")
        sys.exit(1)

    scorer = ATSScorer(verbose=True)
    result = scorer.score(parsed["text"])

    print(f"FINAL ATS SCORE: {result['ats_score']}/100\n")
    print("CATEGORY BREAKDOWN:")
    for cat_name, cat_data in result["category_scores"].items():
        bar = "█" * int(cat_data["percentage"] / 5)
        print(
            f"  {cat_name.upper():18s} {cat_data['display_score']:2d}/{cat_data['weight']:2d}  ({cat_data['percentage']:5.1f}%)  {bar}")
        for check in cat_data["checks"]:
            symbol = "✓" if check["pass"] else "✗"
            print(
                f"      {symbol} {check['name']:22s} {check['score']:2d}/{check['max']:2d}  -  {check['note']}")
        print()
