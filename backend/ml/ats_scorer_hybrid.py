"""
Stage 4b Hybrid ATS Scorer v2

Combines rule-based scoring with ML regressor that uses both
text embeddings AND rule sub-scores as features (distant supervision + 
feature engineering).
"""

import pickle
import sys
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

try:
    from .ats_scorer import ATSScorer
except ImportError:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from ml.ats_scorer import ATSScorer


class HybridATSScorer:
    """Hybrid ATS scorer combining rules + ML."""

    DEFAULT_MODEL_DIR = Path(__file__).parent.parent / "models"

    RULE_FEATURE_ORDER = [
        "contact_info", "sections", "action_verbs", "quantification",
        "length", "professional_email", "date_format", "buzzwords",
        "education_detail", "skills_detail"
    ]

    def __init__(self, model_dir=None, rule_weight=0.8, verbose=True):
        self.verbose = verbose
        self.rule_weight = rule_weight
        self.ml_weight = 1 - rule_weight

        model_dir = Path(model_dir) if model_dir else self.DEFAULT_MODEL_DIR

        self.rule_scorer = ATSScorer(verbose=False)

        self._log(f"Loading ML regressor from {model_dir}...")
        with open(model_dir / "ats_score_regressor.pkl", "rb") as f:
            self.ml_model = pickle.load(f)

        config_path = model_dir / "ats_model_config.pkl"
        if config_path.exists():
            with open(config_path, "rb") as f:
                self.config = pickle.load(f)
            self.uses_rule_features = self.config.get(
                "uses_rule_features", False)
        else:
            self.config = None
            self.uses_rule_features = False

        self._log(
            f"  Model type: {self.config.get('model_type', 'Unknown') if self.config else 'v1'}")
        self._log(f"  Uses rule features: {self.uses_rule_features}")

        self._log("Loading Sentence Transformer (all-MiniLM-L6-v2)...")
        self.encoder = SentenceTransformer("all-MiniLM-L6-v2")
        self._log("Hybrid scorer ready.")

    def _extract_rule_features(self, breakdown):
        """Extract normalized rule sub-scores as features."""
        features = []
        for name in self.RULE_FEATURE_ORDER:
            if name in breakdown:
                check = breakdown[name]
                features.append(check["score"] / check["max"]
                                if check["max"] > 0 else 0)
            else:
                features.append(0)
        return features

    def score(self, text, entities=None, file_path=None):
        rule_result = self.rule_scorer.score(
            text, entities=entities, file_path=file_path)
        rule_score = rule_result["ats_score"]

        embedding = self.encoder.encode([text], convert_to_numpy=True)
        if self.uses_rule_features:
            rule_features = np.array(
                [self._extract_rule_features(rule_result["breakdown"])])
            X = np.hstack([embedding, rule_features])
        else:
            X = embedding

        ml_score = float(self.ml_model.predict(X)[0])
        ml_score = max(0, min(100, ml_score))

        final_score = round(self.rule_weight * rule_score +
                            self.ml_weight * ml_score)

        return {
            "ats_score": final_score,
            "rule_score": rule_score,
            "ml_score": round(ml_score, 1),
            "breakdown": rule_result["breakdown"],
            "category_scores": rule_result.get("category_scores", {}),
            "issues": rule_result["issues"],
            "strengths": rule_result["strengths"],
            "weights": {"rules": self.rule_weight, "ml": self.ml_weight},
        }

    def _log(self, msg):
        if self.verbose:
            print(f"[HybridATSScorer] {msg}")


if __name__ == "__main__":
    import sys
    import io
    # Force UTF-8 output on Windows
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from parsers.resume_parser import ResumeParser

    test_file = sys.argv[1] if len(
        sys.argv) > 1 else "../data/raw/test_resume2.txt"

    print(f"\n{'=' * 60}")
    print(f"Hybrid ATS Scoring: {test_file}")
    print(f"{'=' * 60}\n")

    parser = ResumeParser(verbose=False)
    parsed = parser.parse(test_file)
    if not parsed["success"]:
        print(f"Parse failed: {parsed.get('error')}")
        sys.exit(1)

    scorer = HybridATSScorer(verbose=True)
    result = scorer.score(parsed["text"])

    print(f"\n{'=' * 60}")
    print(f"FINAL SCORE: {result['ats_score']}/100")
    print(f"{'=' * 60}")
    print(
        f"  Rule-based: {result['rule_score']}/100  (weight {result['weights']['rules']})")
    print(
        f"  ML-based:   {result['ml_score']}/100  (weight {result['weights']['ml']})")
    print()

    print("BREAKDOWN:")
    for name, check in result["breakdown"].items():
        symbol = "✓" if check["pass"] else "✗"
        print(
            f"  {symbol} {name:25s} {check['score']:2d}/{check['max']:2d}  -  {check['note']}")

    if result["issues"]:
        print("\nISSUES:")
        for i in result["issues"]:
            print(f"  ! {i}")
