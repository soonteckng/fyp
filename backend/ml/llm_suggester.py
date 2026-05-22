"""
Stage 5 Layer 2: LLM-Guided Bullet Rewriter

Architecture: Hybrid LLM-classification + Python-templated rewriting

After empirical evaluation showed that small open-source LLMs (Flan-T5-base,
Flan-T5-large, T5-paraphraser) consistently fail at open-ended bullet rewriting
on CPU (tendency to echo input), this implementation reframes the task as
constrained verb selection — a task LLMs are well-suited for.

Pipeline:
1. Detect weak bullet (rule-based)
2. Parse weak opener + content (Python)
3. LLM selects best strong action verb from constrained candidate list
4. Python reconstructs the bullet with the chosen verb
5. Cleanup (Python) - avoid repetition, preserve grammar
6. Validation (rule-based)

This design combines:
- LLM strength: contextual classification (verb selection)
- Python strength: deterministic mechanical transformation

Source: Flan-T5 (Chung et al., 2022); constrained-output prompting pattern
common in production LLM applications.
"""

import re
import sys
import time
from pathlib import Path
from typing import List, Dict, Optional, Tuple


# Weak openers mapped to context-appropriate replacement verb candidates
# Sources: Harvard Business Review, LinkedIn Resume Best Practices, Jobscan
WEAK_OPENER_MAP = {
    "was responsible for": ["Managed", "Led", "Owned", "Directed", "Oversaw", "Drove"],
    "responsible for": ["Managed", "Led", "Owned", "Directed", "Oversaw", "Drove"],
    "in charge of": ["Led", "Managed", "Directed", "Headed", "Oversaw"],
    "duties included": ["Performed", "Executed", "Handled", "Delivered", "Conducted"],
    "assisted with": ["Supported", "Contributed to", "Coordinated", "Helped deliver", "Collaborated on"],
    "assisted in": ["Contributed to", "Supported", "Coordinated", "Compiled", "Prepared"],
    "assisted": ["Supported", "Contributed to", "Coordinated", "Helped"],
    "helped with": ["Supported", "Contributed to", "Collaborated on", "Coordinated"],
    "helped to": ["Enabled", "Contributed to", "Supported"],
    "helped": ["Supported", "Enabled", "Contributed to"],
    "worked on": ["Developed", "Built", "Implemented", "Designed", "Created", "Engineered"],
    "worked with": ["Collaborated with", "Partnered with", "Coordinated with", "Engaged with"],
    "worked at": ["Served at", "Employed by"],
    "worked": ["Performed", "Executed"],
    "was tasked with": ["Tasked to", "Charged with", "Assigned to"],
    "involved in": ["Participated in", "Contributed to", "Engaged in", "Drove"],
    "involved with": ["Engaged with", "Partnered with", "Coordinated with"],
    "participated in": ["Contributed to", "Engaged in", "Drove", "Led"],
    "engaged in": ["Performed", "Conducted", "Executed"],
    "took part in": ["Participated in", "Contributed to", "Engaged in"],
}


class LLMSuggester:
    """LLM-guided verb selection + Python templated bullet rewriter."""

    MODEL_NAME = "google/flan-t5-large"

    def __init__(self, verbose: bool = True):
        self.verbose = verbose
        self._log(f"Loading {self.MODEL_NAME}...")

        from transformers import T5ForConditionalGeneration, T5Tokenizer
        self.tokenizer = T5Tokenizer.from_pretrained(self.MODEL_NAME)
        self.model = T5ForConditionalGeneration.from_pretrained(
            self.MODEL_NAME)
        self._log("Model loaded.")

    def detect_weak_bullets(self, resume_text: str) -> List[str]:
        """Find lines that look like weak resume bullets."""
        weak_bullets = []
        lines = resume_text.split("\n")

        for line in lines:
            line_clean = line.strip()
            if len(line_clean) < 15 or len(line_clean) > 300:
                continue

            line_check = re.sub(r"^[\-\*\.\d\)\s]+", "", line_clean).strip()
            line_lower = line_check.lower()

            for opener in WEAK_OPENER_MAP.keys():
                if line_lower.startswith(opener):
                    weak_bullets.append(line_check)
                    break

        return weak_bullets

    def _identify_weak_opener(self, bullet: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Split bullet into (weak_opener, rest_of_sentence).
        Returns (None, None) if no weak opener found.
        Matches LONGEST opener first to handle 'was responsible for' before 'responsible for'.
        """
        bullet_lower = bullet.lower()
        # Sort by length descending so longest matches first
        sorted_openers = sorted(WEAK_OPENER_MAP.keys(), key=len, reverse=True)
        for opener in sorted_openers:
            if bullet_lower.startswith(opener):
                rest = bullet[len(opener):].strip()
                return opener, rest
        return None, None

    def _pick_verb_with_llm(self, content: str, candidates: List[str]) -> Optional[str]:
        """
        Use LLM to pick the best verb from candidates for given content.
        Returns the chosen verb, or None on failure.
        """
        # Format candidate list as labeled options (LLMs do better with structure)
        options_str = ", ".join(candidates)

        prompt = (
            f"Which of these action verbs best describes the following work activity?\n"
            f"Activity: {content}\n"
            f"Verbs: {options_str}\n"
            f"Answer with just one verb from the list:"
        )

        try:
            inputs = self.tokenizer(
                prompt,
                return_tensors="pt",
                max_length=256,
                truncation=True,
            )
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=10,
                num_beams=4,
                early_stopping=True,
                do_sample=False,
            )
            response = self.tokenizer.decode(
                outputs[0], skip_special_tokens=True).strip()

            self._log(f"  LLM chose: '{response}' from {candidates}")

            # Match LLM output to one of our candidates (case-insensitive, partial match)
            response_lower = response.lower()
            for candidate in candidates:
                if candidate.lower() == response_lower or candidate.lower() in response_lower:
                    return candidate

            # If LLM output doesn't match exactly, find best partial match
            for candidate in candidates:
                if response_lower in candidate.lower():
                    return candidate

            # Last resort: use first candidate (still better than nothing)
            self._log(
                f"  LLM output didn't match candidates; falling back to: {candidates[0]}")
            return candidates[0]

        except Exception as e:
            self._log(f"  LLM verb selection failed: {e}")
            return candidates[0] if candidates else None

    def _reconstruct_bullet(self, new_verb: str, content: str) -> str:
        """
        Build a clean rewritten bullet using the new verb and original content.
        Handles common cleanup issues:
        - Removes leading prepositions if verb already implies them
        - Avoids "Compiled ... compiling" type duplication
        - Preserves grammar
        """
        # Capitalize content's first letter properly if it's mid-sentence
        if content and content[0].islower():
            content = content[0].upper(
            ) + content[1:] if len(content) > 1 else content.upper()

        # Detect if content starts with a gerund (-ing word) that duplicates the verb root
        # E.g., new_verb="Compiled" + content starts with "by compiling" → replace with "by preparing"
        gerund_replacements = {
            "compiling": "preparing",
            "managing": "overseeing",
            "leading": "directing",
            "developing": "building",
            "designing": "creating",
            "implementing": "executing",
        }

        verb_root = new_verb.lower().rstrip("ed").rstrip("d").rstrip("e")
        for gerund, replacement in gerund_replacements.items():
            if gerund.startswith(verb_root) and gerund in content.lower():
                # Replace the duplicate gerund
                content = re.sub(
                    rf"\b{gerund}\b", replacement, content, flags=re.IGNORECASE)
                break

        # Lowercase the first letter of content since the new verb is now the sentence start
        if content and content[0].isupper():
            content = content[0].lower(
            ) + content[1:] if len(content) > 1 else content.lower()

        return f"{new_verb} {content}"

    def rewrite_bullet(self, bullet: str) -> Optional[Dict]:
        """
        Rewrite a weak bullet using LLM-guided verb selection.
        Returns rewrite dict or None on failure.
        """
        # Step 1: Identify the weak opener and content
        opener, content = self._identify_weak_opener(bullet)
        if not opener or not content:
            self._log(f"  No weak opener found in: {bullet[:60]}...")
            return None

        self._log(f"  Identified opener: '{opener}'")
        self._log(f"  Content: '{content[:80]}...'")

        # Step 2: Get candidate verbs for this opener
        candidates = WEAK_OPENER_MAP.get(opener, [])
        if not candidates:
            self._log(f"  No candidates available for opener '{opener}'")
            return None

        # Step 3: LLM picks the best verb for the content
        chosen_verb = self._pick_verb_with_llm(content, candidates)
        if not chosen_verb:
            self._log(f"  Verb selection failed")
            return None

        # Step 4: Python reconstructs the bullet
        rewritten = self._reconstruct_bullet(chosen_verb, content)

        # Step 5: Validation
        if rewritten.lower().strip() == bullet.lower().strip():
            self._log(f"  Rewrite identical to original; rejecting")
            return None
        if len(rewritten) < 15:
            self._log(f"  Rewrite too short; rejecting")
            return None

        return {
            "original": bullet,
            "rewritten": rewritten,
            "chosen_verb": chosen_verb,
            "candidates_offered": candidates,
            "warning": "AI-guided rewrite (verb selected by LLM, sentence reconstructed by template).",
        }

    def suggest(self, resume_text: str, max_rewrites: int = 5) -> Dict:
        """Main entry point. Detect weak bullets and rewrite them."""
        weak_bullets = self.detect_weak_bullets(resume_text)
        self._log(f"Detected {len(weak_bullets)} weak bullets")

        rewrites = []
        skipped = 0

        for i, bullet in enumerate(weak_bullets[:max_rewrites]):
            self._log(
                f"Rewriting bullet {i + 1}/{min(len(weak_bullets), max_rewrites)}...")
            result = self.rewrite_bullet(bullet)
            if result:
                rewrites.append(result)
            else:
                skipped += 1

        return {
            "weak_bullets_found": len(weak_bullets),
            "rewrites": rewrites,
            "total_rewritten": len(rewrites),
            "skipped": skipped,
        }

    def _log(self, msg: str):
        if self.verbose:
            print(f"[LLMSuggester] {msg}")


# === Test harness ===
if __name__ == "__main__":
    if sys.stdout.encoding != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from parsers.resume_parser import ResumeParser

    test_file = sys.argv[1] if len(
        sys.argv) > 1 else "../data/raw/test_resume3.txt"

    print(f"\n{'=' * 60}")
    print(f"LLM-Guided Bullet Rewriter Test: {test_file}")
    print(f"{'=' * 60}\n")

    parser = ResumeParser(verbose=False)
    parsed = parser.parse(test_file)
    if not parsed["success"]:
        print(f"Parse failed: {parsed.get('error')}")
        sys.exit(1)

    start = time.time()
    suggester = LLMSuggester(verbose=True)
    result = suggester.suggest(parsed["text"], max_rewrites=5)
    elapsed = time.time() - start

    print(f"\n{'=' * 60}")
    print(f"RESULTS  ({elapsed:.1f}s elapsed)")
    print(f"{'=' * 60}\n")

    print(f"Weak bullets detected: {result['weak_bullets_found']}")
    print(f"Successfully rewritten: {result['total_rewritten']}")
    print(f"Skipped: {result['skipped']}\n")

    if not result["rewrites"]:
        print("No rewrites generated.")
        if result["weak_bullets_found"] == 0:
            print("(This resume has no weak openers - that's a good thing!)")
        sys.exit(0)

    print(f"{'=' * 60}")
    print("REWRITES")
    print(f"{'=' * 60}\n")

    for i, rewrite in enumerate(result["rewrites"], start=1):
        print(f"#{i}")
        print(f"  ORIGINAL:  {rewrite['original']}")
        print(f"  REWRITE:   {rewrite['rewritten']}")
        print(
            f"  LLM picked: '{rewrite['chosen_verb']}' from {rewrite['candidates_offered']}")
        print(f"  Note: {rewrite['warning']}")
        print()
