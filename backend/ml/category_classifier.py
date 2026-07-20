"""
Job Category Classifier - Inference module
Loads the trained model and predicts top-K job categories for a given resume text.
"""

import pickle
import re
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer


class JobCategoryClassifier:
    """Predicts job category from resume text using saved Sentence Transformer + Logistic Regression model."""

    DEFAULT_MODEL_DIR = Path(__file__).parent.parent / "models"

    # Below this top-1 probability the classifier is considered "uncertain" and an
    # LLM disambiguation pass is invoked (see classify()). At or above it, the
    # trained classifier's result is used directly with NO LLM call — preserving
    # the validated primary path for the confident majority.
    CLASSIFIER_CONFIDENCE_THRESHOLD = 0.40

    def __init__(self, model_dir=None, verbose=True):
        self.verbose = verbose
        model_dir = Path(model_dir) if model_dir else self.DEFAULT_MODEL_DIR

        self._log(f"Loading classifier from {model_dir}...")
        with open(model_dir / "category_classifier.pkl", "rb") as f:
            self.clf = pickle.load(f)
        with open(model_dir / "label_encoder.pkl", "rb") as f:
            self.le = pickle.load(f)
        self._log(f"  {len(self.le.classes_)} categories loaded")

        self._log("Loading Sentence Transformer (all-MiniLM-L6-v2)...")
        self.encoder = SentenceTransformer("all-MiniLM-L6-v2")
        self._log("Ready.")

    def _clean(self, text):
        if not isinstance(text, str):
            return ""
        text = text.lower()
        text = re.sub(r"[^a-z0-9\s]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def predict(self, text, top_k=3):
        """
        Predict top-K job categories for a resume.

        Returns:
            list of {"category": str, "probability": float, "rank": int}
            sorted by probability descending.
        """
        cleaned = self._clean(text)
        if len(cleaned) < 50:
            return []

        embedding = self.encoder.encode([cleaned], convert_to_numpy=True)
        proba = self.clf.predict_proba(embedding)[0]

        top_indices = np.argsort(proba)[::-1][:top_k]

        results = []
        for rank, idx in enumerate(top_indices, start=1):
            results.append({
                "rank": rank,
                "category": self.le.classes_[idx],
                "probability": float(proba[idx]),
            })
        return results

    # ------------------------------------------------------------------
    # Classification with LLM disambiguation fallback
    # ------------------------------------------------------------------

    def classify(self, text, top_k=3):
        """
        Primary classifier with an LLM fallback used ONLY when uncertain.

        - Runs the trained classifier (predict) as always.
        - If top-1 probability >= CLASSIFIER_CONFIDENCE_THRESHOLD, returns it
          directly with NO LLM call.
        - If below the threshold, asks Groq/Llama once to pick the best category
          from the exact 43-label list, primarily from the stated objective/role.
          Invalid/failed/unavailable → falls back to the classifier's top-1.

        Returns:
            {
                "predicted_category": str | None,   # final category actually used
                "predicted_confidence": float,      # classifier's top-1 probability
                "top_3": [ {rank, category, probability}, ... ],
                "source": "classifier" | "llm_assisted",
                "llm_reason": str | None,
            }
        """
        predictions = self.predict(text, top_k=max(top_k, 3))
        if not predictions:
            return {
                "predicted_category": None,
                "predicted_confidence": 0.0,
                "top_3": [],
                "source": "classifier",
                "llm_reason": None,
            }

        top1 = predictions[0]
        result = {
            "predicted_category": top1["category"],
            "predicted_confidence": top1["probability"],
            "top_3": predictions[:3],
            "source": "classifier",
            "llm_reason": None,
        }

        thr = self.CLASSIFIER_CONFIDENCE_THRESHOLD
        if top1["probability"] >= thr:
            self._log(
                f"category='{top1['category']}' via classifier "
                f"(confidence {top1['probability']:.1%} >= {thr:.0%}; no LLM)"
            )
            return result

        # Uncertain — one LLM disambiguation attempt.
        self._log(
            f"low confidence ({top1['probability']:.1%} < {thr:.0%}) — "
            f"calling LLM to disambiguate from top-3 "
            f"{[c['category'] for c in predictions[:3]]}"
        )
        llm_category, llm_reason = self._llm_disambiguate(text, predictions[:3])
        if llm_category is not None:
            result["predicted_category"] = llm_category
            result["source"] = "llm_assisted"
            result["llm_reason"] = llm_reason
            self._log(f"category='{llm_category}' via LLM (llm_assisted). Reason: {llm_reason}")
        else:
            self._log(
                f"LLM unavailable/invalid — falling back to classifier top-1 "
                f"'{top1['category']}'"
            )
        return result

    def _llm_disambiguate(self, text, top3):
        """Ask Groq/Llama to choose one of the 43 labels. Returns (category, reason)
        or (None, None) on any failure/invalid response."""
        try:
            from ml.llm_client import GroqClient
            if not GroqClient.is_available():
                return None, None
            client = GroqClient.get_client()
        except Exception:
            return None, None

        labels = list(self.le.classes_)
        candidates = ", ".join(
            f"{c['category']} ({c['probability'] * 100:.1f}%)" for c in top3
        )
        excerpt = (text or "").strip()[:3000]

        system_prompt = (
            "You are an expert resume classifier for the Malaysian job market. "
            "You assign each resume to exactly one job category from a fixed list."
        )
        user_prompt = (
            "This resume was hard to classify automatically. Based primarily on the "
            "candidate's stated objective, role, and skills, choose the single "
            "best-fitting job category.\n\n"
            f"You MUST choose from this exact list of {len(labels)} categories:\n"
            f"{labels}\n\n"
            f"The automatic classifier's low-confidence top-3 guesses were: {candidates}\n\n"
            "Prefer the stated target role over incidental themes (awards, "
            "volunteering, coursework, one-off projects).\n\n"
            f"RESUME:\n{excerpt}\n\n"
            'Return JSON: {"category": "<one of the exact labels above>", '
            '"reason": "<one short sentence>"}'
        )

        data = client.json_complete(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=200,
            temperature=0,
        )
        if not isinstance(data, dict):
            return None, None

        cat = (data.get("category") or "").strip()
        reason = (data.get("reason") or "").strip() or None

        # Validate: exact match first, then a normalised match (maps to canonical label)
        if cat in labels:
            return cat, reason
        norm_to_label = {self._norm(l): l for l in labels}
        canon = norm_to_label.get(self._norm(cat))
        if canon:
            return canon, reason
        return None, None  # not one of the 43 — caller falls back to classifier top-1

    @staticmethod
    def _norm(s):
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())

    def _log(self, msg):
        if self.verbose:
            print(f"[CategoryClassifier] {msg}")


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
        test_file = "../data/raw/test_resume2.txt"

    print(f"\n{'=' * 60}")
    print(f"Testing classifier on: {test_file}")
    print(f"{'=' * 60}\n")

    parser = ResumeParser(verbose=False)
    result = parser.parse(test_file)
    if not result["success"]:
        print(f"Parser failed: {result.get('error')}")
        sys.exit(1)

    clf = JobCategoryClassifier(verbose=True)
    predictions = clf.predict(result["text"], top_k=5)

    print(f"\n{'=' * 60}")
    print(f"TOP 5 PREDICTED CATEGORIES")
    print(f"{'=' * 60}")
    for p in predictions:
        bar = "█" * int(p["probability"] * 40)
        print(f"  {p['rank']}. {p['category']:30s} {p['probability'] * 100:5.2f}%  {bar}")
