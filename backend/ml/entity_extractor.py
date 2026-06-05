"""
Resume Entity Extractor (v3 — improved filters)
Hybrid neural-symbolic approach combining spaCy NER and skills dictionary matching.

Components:
- spaCy NER (en_core_web_sm) for general entities (PERSON, ORG, GPE, DATE)
- PhraseMatcher against curated skills database (1,300+ skills)
- Regex for contact information (email, phone, LinkedIn, GitHub)
- Multi-layer post-processing filters
"""

import os
import re
from collections import defaultdict
from pathlib import Path

import spacy
from spacy.matcher import PhraseMatcher

# LLM client — optional; falls back gracefully if unavailable
try:
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).parent.parent))
    from ml.llm_client import llm_client
except Exception:
    llm_client = None


GENERIC_SKILL_NOISE = {
    "operations", "transactions", "programming", "interactive", "analytical",
    "technical", "inventory", "warehouse", "ordering", "expenses", "website",
    "reports", "content", "design", "training", "research", "engineering",
    "writing", "editing", "marketing", "advertising", "consulting",
    "scheduling", "filing", "billing", "purchasing", "vendors", "contracts",
    "improvement", "process", "improvements", "investigation", "investigations",
    "analytics", "compliance", "regulations", "specifications", "documentation",
    "presentations", "communication", "collaboration", "leadership", "policies",
    "operational excellence", "process improvement",
    "financial reports", "data management", "analytical skills", "ad words",
    "financial analysis", "financial models", "financial controls", "financial modeling",
    "data analysis", "data analytics", "data entry", "data quality",
    "project management", "project planning", "project plan", "project delivery",
    "system", "systems", "email", "phone", "address",
    "sales", "finance", "human resources", "customer service",
    "general ledger", "key performance indicators", "kpi", "kpis",
    "due diligence", "real estate", "supply chain", "supply chain management",
    "business analysis", "business development", "business intelligence",
    "business management", "business plans", "business planning", "business process",
    "business processes", "business strategy", "business systems", "business stakeholders",
    "business issues", "business cases", "client services", "client service",
    "client relationships", "internal customers", "internal communications",
    "internal stakeholders", "external partners", "stakeholder management",
    "resource management", "talent management", "talent acquisition",
    "vendor management", "contract management", "risk management",
    "quality management", "quality control", "quality standards", "quality assurance",
    "information management", "information technology", "information security",
    "information system", "operating systems", "office software",
    "phone calls", "status reports", "standard operating procedures", "sops",
    "technical issues", "technical skills", "technical knowledge", "technical training",
    "product knowledge", "product line", "product launch", "product design",
    "product development", "product management", "product marketing", "product owner",
    "product quality", "experimental", "experiments",
}

BULLET_MARKERS = ["•", "●", "○", "▪", "▫", "■", "□", "♦", "◆", "*", "▶", "▸"]

ACTION_VERB_PREFIXES = {
    "developed", "managed", "designed", "applied", "built", "created",
    "implemented", "led", "organized", "coordinated", "supported",
    "assisted", "occasionally", "advanced", "proficient", "familiar",
    "responsible", "handled", "maintained", "delivered", "prepared",
    "monitored", "achieved", "improved", "increased", "decreased",
}

SECTION_HEADERS = {
    "skills", "technical skills", "language skills", "soft skills",
    "tools & technologies", "tools and technologies",
    "programming languages", "working experience", "work experience",
    "education", "projects", "references", "awards", "scholarships",
    "extra curriculum", "extracurricular", "certifications", "achievements",
    "summary", "profile", "objective", "career objective", "personal statement",
    "core competencies", "professional experience", "professional summary",
    "additional information", "interests", "hobbies", "languages",
    "contact", "contact information", "personal details", "personal information",
    "projects restaurant food ordering system", "projects restaurant website",
}

PROJECT_INDICATORS = {
    "website", "system", "project", "application", "app", "software",
    "platform", "tool", "framework", "library", "module", "service",
}

ORG_INDICATORS = {
    "school", "sekolah", "college", "university", "universiti",
    "institute", "academy", "ltd", "limited", "inc", "incorporated",
    "corporation", "corp", "company", "co", "club", "society",
    "association", "foundation", "department", "ministry", "kementerian",
}


class ResumeEntityExtractor:
    """Extracts structured entities from parsed resume text."""

    DEFAULT_SKILLS_PATH = Path(__file__).parent.parent / "data" / "processed" / "skills_combined.txt"

    def __init__(self, skills_path=None, verbose=True, use_llm_cleanup=True):
        self.verbose = verbose
        self.use_llm_cleanup = use_llm_cleanup

        self._log("Loading spaCy model (en_core_web_sm)...")
        self.nlp = spacy.load("en_core_web_sm")
        self._log("spaCy model loaded.")

        skills_file = Path(skills_path) if skills_path else self.DEFAULT_SKILLS_PATH
        self._log(f"Loading skills database from {skills_file.name}...")
        self.skills_list = self._load_skills(skills_file)
        self._log(f"Loaded {len(self.skills_list)} skills.")

        self.matcher = PhraseMatcher(self.nlp.vocab, attr="LOWER")
        patterns = [self.nlp.make_doc(skill) for skill in self.skills_list]
        self.matcher.add("SKILL", patterns)
        self._log("PhraseMatcher built. Extractor ready.")

        self._skills_lower_set = {s.lower() for s in self.skills_list}

    def _load_skills(self, path):
        if not path.exists():
            raise FileNotFoundError(f"Skills file not found: {path}")
        with open(path, "r", encoding="utf-8") as f:
            skills = []
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    skills.append(line)
        return skills

    def extract(self, text):
        if not text or len(text.strip()) < 20:
            return self._empty_result()

        doc = self.nlp(text[:1_000_000])
        entities = self._extract_general_entities(doc)
        skills = self._extract_skills(doc)
        entities = self._apply_filters(entities, skills)

        # Optional LLM cleanup pass: reclassifies all four lists in one call
        llm_cleanup_ran = False
        if self.use_llm_cleanup and llm_client is not None and llm_client.is_available():
            cleaned = self._llm_cleanup_entities(entities, skills)
            if cleaned is not None:
                entities["persons"] = cleaned["persons"]
                entities["organizations"] = cleaned["organizations"]
                entities["locations"] = cleaned["locations"]
                skills = cleaned["skills"]
                llm_cleanup_ran = True

        contact = self._extract_contact(text)

        return {
            "contact": contact,
            "persons": entities["persons"],
            "organizations": entities["organizations"],
            "locations": entities["locations"],
            "dates": entities["dates"],
            "skills": skills,
            "llm_cleanup_ran": llm_cleanup_ran,
            "stats": {
                "char_count": len(text),
                "word_count": len(text.split()),
                "entities_found": sum(len(v) for v in entities.values()),
                "skills_found": len(skills),
            },
        }

    def _extract_general_entities(self, doc):
        grouped = defaultdict(list)
        seen = defaultdict(set)
        label_map = {
            "PERSON": "persons",
            "ORG": "organizations",
            "GPE": "locations",
            "LOC": "locations",
            "DATE": "dates",
        }
        for ent in doc.ents:
            key = label_map.get(ent.label_)
            if not key:
                continue
            text = ent.text.strip()
            if len(text) < 2:
                continue
            normalized = text.lower()
            if normalized in seen[key]:
                continue
            seen[key].add(normalized)
            grouped[key].append(text)
        for k in ["persons", "organizations", "locations", "dates"]:
            grouped.setdefault(k, [])
        return dict(grouped)

    def _extract_skills(self, doc):
        matches = self.matcher(doc)
        seen_lower = {}
        for match_id, start, end in matches:
            span = doc[start:end]
            text = span.text.strip()
            lower = text.lower()
            if lower in GENERIC_SKILL_NOISE:
                continue
            if len(text) < 2:
                continue
            if lower not in seen_lower:
                seen_lower[lower] = text
            else:
                existing = seen_lower[lower]
                if existing.islower() and not text.islower():
                    seen_lower[lower] = text
        return sorted(seen_lower.values(), key=lambda x: -len(x))

    def _apply_filters(self, entities, skills):
        skills_lower = {s.lower() for s in skills}
        filtered = {"persons": [], "organizations": [], "locations": [], "dates": []}

        for ent in entities.get("persons", []):
            if self._is_person_noise(ent, skills_lower):
                continue
            filtered["persons"].append(ent)

        for ent in entities.get("organizations", []):
            if self._is_org_noise(ent, skills_lower):
                continue
            filtered["organizations"].append(ent)

        for ent in entities.get("locations", []):
            if self._is_generic_noise(ent, skills_lower):
                continue
            filtered["locations"].append(ent)

        filtered["dates"] = entities.get("dates", [])
        return filtered

    def _is_generic_noise(self, text, skills_lower):
        text = text.strip()
        text_lower = text.lower()

        if any(b in text for b in BULLET_MARKERS):
            return True
        if text_lower in SECTION_HEADERS:
            return True
        if text_lower in skills_lower:
            return True
        if len(text) < 3:
            return True
        if re.search(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}\b", text):
            return True
        if not any(c.isalpha() for c in text):
            return True
        if text.count("(") != text.count(")"):
            return True
        first_word = text_lower.split()[0] if text_lower.split() else ""
        if first_word in ACTION_VERB_PREFIXES:
            return True
        for header in SECTION_HEADERS:
            if header in text_lower:
                return True
        return False

    def _is_person_noise(self, text, skills_lower):
        if self._is_generic_noise(text, skills_lower):
            return True
        text_lower = text.lower()
        text_words = text_lower.split()
        for word in text_words:
            if word in PROJECT_INDICATORS:
                return True
        for word in text_words:
            if word in ORG_INDICATORS:
                return True
        if len(text_words) > 4:
            return True
        return False

    def _is_org_noise(self, text, skills_lower):
        if self._is_generic_noise(text, skills_lower):
            return True
        text_lower = text.lower()
        if len(text) <= 4 and text.isupper() and " " not in text:
            return True
        return False

    def _llm_cleanup_entities(self, entities, skills):
        """
        ONE Groq call that reclassifies all four entity lists simultaneously.

        spaCy commonly mislabels technologies as ORG/GPE/PERSON and the
        PhraseMatcher picks up degree names and generic terms as skills.
        This method asks the LLM to sort every item into the correct bucket.

        Returns {"persons": [...], "organizations": [...], "locations": [...], "skills": [...]}
        or None on failure (caller keeps the spaCy/matcher output unchanged).
        """
        persons = entities.get("persons", [])
        orgs = entities.get("organizations", [])
        locs = entities.get("locations", [])

        # Trim skill list sent to LLM — only items that look potentially noisy
        # (short words, title-cased, no version numbers) to keep prompt size down.
        # Real single-word technologies are fine to send; the LLM will keep them.
        skills_to_check = skills  # send all; LLM is fast and context is cheap

        if not any([persons, orgs, locs, skills_to_check]):
            return None

        system_prompt = (
            "You are a strict resume data classifier. "
            "You receive items extracted by an NLP model from a resume, each labelled with its "
            "current (possibly wrong) category. Reclassify every item into exactly one of: "
            "'person' (a real human name — first name + last name or recognisable full name), "
            "'organization' (a real named company, university, school, or institution), "
            "'location' (a real city, country, state, or geographic place), "
            "'skill' (a specific technology, programming language, framework, tool, library, "
            "or methodology — e.g. Python, React, Docker, PostgreSQL, Kubernetes, Agile), "
            "or 'discard' (anything that does not fit the above). "
            "\n\nPERSON rules: only real human names. Discard place names, single words like "
            "'Dean', tool names like 'Git', 'Spring Boot', 'Grafana', job titles, "
            "and anything that is not obviously a person's name. "
            "\n\nSKILL rules — DISCARD these even if they look skill-like: "
            "degree names ('Bachelor of Computer Science', 'Software Engineering'), "
            "institution names ('Universiti Malaya', 'Sunway University'), "
            "achievement phrases ('Dean\\'s List', 'First Class Honours'), "
            "certification titles phrased as achievements ('Certified Kubernetes Administrator'), "
            "generic nouns ('architecture', 'workflows', 'database', 'requests', 'queries', "
            "'migration', 'performance improvement', 'CGPA', 'Computer Science'). "
            "KEEP specific named technologies, languages, and tools. "
            "When unsure whether something is a real skill or a generic term, discard it. "
            "\n\nReturn ONLY a JSON object — no prose, no markdown, no explanation."
        )

        items_lines = (
            [f'  - (person) "{p}"' for p in persons]
            + [f'  - (organization) "{o}"' for o in orgs]
            + [f'  - (location) "{l}"' for l in locs]
            + [f'  - (skill) "{s}"' for s in skills_to_check]
        )
        user_prompt = (
            "Items to reclassify:\n" + "\n".join(items_lines) + "\n\n"
            "Return a JSON object with exactly these four keys:\n"
            '{"persons": ["real human names only"], '
            '"organizations": ["real companies/institutions only"], '
            '"locations": ["real geographic places only"], '
            '"skills": ["specific technologies/tools/languages/frameworks only"]}'
        )

        self._log(
            f"LLM cleanup: reclassifying {len(persons)} persons, {len(orgs)} orgs, "
            f"{len(locs)} locations, {len(skills_to_check)} skills..."
        )
        result = llm_client.json_complete(system_prompt, user_prompt, max_tokens=1200)

        if not isinstance(result, dict):
            self._log("LLM cleanup returned invalid result — skipping.")
            return None

        def _clean_list(key):
            return [s.strip() for s in result.get(key, []) if isinstance(s, str) and s.strip()]

        cleaned_persons = _clean_list("persons")
        cleaned_orgs = _clean_list("organizations")
        cleaned_locs = _clean_list("locations")
        cleaned_skills = _clean_list("skills")

        # Dedupe each list case-insensitively, preserving first-seen casing
        def _dedupe(lst):
            seen = set()
            out = []
            for item in lst:
                if item.lower() not in seen:
                    seen.add(item.lower())
                    out.append(item)
            return out

        cleaned_persons = _dedupe(cleaned_persons)
        cleaned_orgs = _dedupe(cleaned_orgs)
        cleaned_locs = _dedupe(cleaned_locs)
        cleaned_skills = _dedupe(cleaned_skills)

        self._log(
            f"LLM cleanup done: "
            f"persons {len(persons)}→{len(cleaned_persons)}, "
            f"orgs {len(orgs)}→{len(cleaned_orgs)}, "
            f"locs {len(locs)}→{len(cleaned_locs)}, "
            f"skills {len(skills_to_check)}→{len(cleaned_skills)}"
        )
        return {
            "persons": cleaned_persons,
            "organizations": cleaned_orgs,
            "locations": cleaned_locs,
            "skills": cleaned_skills,
        }

    def _extract_contact(self, text):
        contact = {"email": None, "phone": None, "linkedin": None, "github": None}

        email_match = re.search(
            r"[a-zA-Z0-9._+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
            text,
        )
        if email_match:
            contact["email"] = email_match.group(0).rstrip(".,;")

        phone_patterns = [
            r"\+?6?0?1[0-9][-\s]?\d{3,4}[-\s]?\d{4}",
            r"\+?\d{1,3}[-\s.]?\(?\d{2,4}\)?[-\s.]?\d{3,4}[-\s.]?\d{3,4}",
        ]
        for pattern in phone_patterns:
            match = re.search(pattern, text)
            if match:
                contact["phone"] = match.group(0).strip()
                break

        # Try URL form first (gives clean URL)
        linkedin_match = re.search(
            r"(?:linkedin\.com/in/|linkedin\.com/pub/)[a-zA-Z0-9_-]+",
            text,
            re.IGNORECASE,
        )
        if linkedin_match:
            contact["linkedin"] = linkedin_match.group(0)
        else:
            # Fallback: detect "LinkedIn: <name>" or just "LinkedIn" mention
            # (PDF hyperlinks lose the URL during text extraction)
            linkedin_text_match = re.search(
                r"linkedin\s*[:\-]\s*([A-Za-z][A-Za-z0-9_\s-]{1,40})",
                text,
                re.IGNORECASE,
            )
            if linkedin_text_match:
                contact["linkedin"] = f"LinkedIn: {linkedin_text_match.group(1).strip()}"
            elif re.search(r"\blinkedin\b", text, re.IGNORECASE):
                contact["linkedin"] = "LinkedIn (URL not extracted - check resume)"

        github_match = re.search(
            r"github\.com/[a-zA-Z0-9_-]+",
            text,
            re.IGNORECASE,
        )
        if github_match:
            contact["github"] = github_match.group(0)
        else:
            github_text_match = re.search(
                r"github\s*[:\-]\s*([A-Za-z][A-Za-z0-9_\s-]{1,40})",
                text,
                re.IGNORECASE,
            )
            if github_text_match:
                contact["github"] = f"GitHub: {github_text_match.group(1).strip()}"
            elif re.search(r"\bgithub\b", text, re.IGNORECASE):
                contact["github"] = "GitHub (URL not extracted - check resume)"

        return contact

    def _empty_result(self):
        return {
            "contact": {"email": None, "phone": None, "linkedin": None, "github": None},
            "persons": [],
            "organizations": [],
            "locations": [],
            "dates": [],
            "skills": [],
            "stats": {"char_count": 0, "word_count": 0, "entities_found": 0, "skills_found": 0},
        }

    def _log(self, message):
        if self.verbose:
            print(f"[EntityExtractor] {message}")


if __name__ == "__main__":
    import sys
    import io
    # Force UTF-8 output on Windows
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from parsers.resume_parser import ResumeParser

    if len(sys.argv) > 1:
        test_file = sys.argv[1]
    else:
        test_file = "../data/raw/test_resume.txt"

    print(f"\n{'='*60}")
    print(f"Testing entity extractor on: {test_file}")
    print(f"{'='*60}\n")

    parser = ResumeParser(verbose=True)
    parse_result = parser.parse(test_file)

    if not parse_result["success"]:
        print(f"Parser failed: {parse_result.get('error', 'unknown error')}")
        sys.exit(1)

    extractor = ResumeEntityExtractor(verbose=True)
    result = extractor.extract(parse_result["text"])

    print(f"\n{'='*60}")
    print(f"EXTRACTION RESULTS")
    print(f"{'='*60}")
    print(f"\nStats:")
    for k, v in result["stats"].items():
        print(f"  {k:20s}: {v}")

    print(f"\n--- CONTACT INFO ---")
    for k, v in result["contact"].items():
        print(f"  {k:10s}: {v}")

    print(f"\n--- PERSONS ({len(result['persons'])}) ---")
    for p in result['persons']:
        print(f"  - {p}")

    print(f"\n--- ORGANIZATIONS ({len(result['organizations'])}) ---")
    for org in result['organizations']:
        print(f"  - {org}")

    print(f"\n--- LOCATIONS ({len(result['locations'])}) ---")
    for loc in result['locations']:
        print(f"  - {loc}")

    print(f"\n--- DATES ({len(result['dates'])}) ---")
    for d in result['dates']:
        print(f"  - {d}")

    print(f"\n--- SKILLS ({len(result['skills'])}) ---")
    for s in result['skills'][:30]:
        print(f"  - {s}")
    if len(result['skills']) > 30:
        print(f"  ... and {len(result['skills']) - 30} more")
