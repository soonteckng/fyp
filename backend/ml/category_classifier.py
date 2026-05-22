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
