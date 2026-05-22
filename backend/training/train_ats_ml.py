"""
Stage 4b ML Training v2: Improved ATS Score Regressor

Improvements over v1:
- 5000 training resumes (5x larger)
- Rule sub-scores as additional features (394-dim input)
- 200 synthetic broken resumes for negative examples
- Random Forest model for comparison
"""

import sys
import time
import pickle
import random
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sentence_transformers import SentenceTransformer

sys.path.insert(0, str(Path(__file__).parent.parent))
from ml.ats_scorer import ATSScorer


BASE_DIR = Path(__file__).parent.parent
DATA_PATH = BASE_DIR / "data" / "labeled" / "resume_atlas.csv"
MODEL_DIR = BASE_DIR / "models"
MODEL_DIR.mkdir(exist_ok=True)

SAMPLE_SIZE = 5000
NUM_SYNTHETIC_BROKEN = 200
RANDOM_SEED = 42


def make_synthetic_broken(real_text, seed):
    """Create a deliberately broken version of a real resume."""
    random.seed(seed)
    broken_type = random.choice(["truncate", "scramble", "remove_sections", "minimal"])

    if broken_type == "truncate":
        words = real_text.split()[:50]
        return " ".join(words)

    if broken_type == "scramble":
        words = real_text.split()[:100]
        scrambled = " ".join(w.lower() for w in words if len(w) > 2)
        scrambled = re.sub(
            r"\b(education|experience|skills|certification|achievement|summary)\b",
            "",
            scrambled,
            flags=re.IGNORECASE,
        )
        return scrambled.strip()

    if broken_type == "remove_sections":
        text = re.sub(
            r"\b(education|experience|skills|certification|achievement|summary|"
            r"profile|objective|references)\b",
            "",
            real_text,
            flags=re.IGNORECASE,
        )
        words = text.split()[:200]
        return " ".join(words)

    return "name candidate education school year skills work experience"


def main():
    start = time.time()
    print("=" * 60)
    print("Stage 4b ML Training v2: Improved Hybrid Scorer")
    print("=" * 60)

    # Step 1: Load dataset
    print(f"\n[1/7] Loading ResumeAtlas dataset...")
    df = pd.read_csv(DATA_PATH)
    df = df.dropna(subset=["Text"])
    df = df[df["Text"].str.len() > 100]
    print(f"  Loaded {len(df)} resumes")

    # Step 2: Sample 5000 resumes (stratified by category)
    print(f"\n[2/7] Sampling {SAMPLE_SIZE} resumes (stratified)...")
    per_cat = max(1, SAMPLE_SIZE // df["Category"].nunique())
    sampled = df.groupby("Category", group_keys=False).apply(
        lambda g: g.sample(min(len(g), per_cat), random_state=RANDOM_SEED)
    )
    if len(sampled) > SAMPLE_SIZE:
        sampled = sampled.sample(SAMPLE_SIZE, random_state=RANDOM_SEED)
    real_texts = sampled["Text"].tolist()
    print(f"  Sampled {len(real_texts)} real resumes")

    # Step 3: Create synthetic broken resumes
    print(f"\n[3/7] Creating {NUM_SYNTHETIC_BROKEN} synthetic broken resumes...")
    broken_texts = []
    source_pool = sampled.sample(NUM_SYNTHETIC_BROKEN, random_state=RANDOM_SEED + 1)
    for i, text in enumerate(source_pool["Text"].values):
        broken = make_synthetic_broken(text, seed=RANDOM_SEED + i)
        broken_texts.append(broken)
    print(f"  Created {len(broken_texts)} synthetic broken resumes")

    all_texts = real_texts + broken_texts
    print(f"  Total training corpus: {len(all_texts)}")

    # Step 4: Run rule-based scorer to generate labels AND collect sub-scores
    print(f"\n[4/7] Generating labels + rule sub-scores...")
    scorer = ATSScorer(verbose=False)
    labels = []
    rule_features = []
    for i, text in enumerate(all_texts):
        result = scorer.score(text)
        labels.append(result["ats_score"])

        breakdown = result["breakdown"]
        sub_scores = []
        for check_name in ["contact_info", "sections", "action_verbs", "quantification",
                           "length", "professional_email", "date_format", "buzzwords",
                           "education_detail", "skills_detail"]:
            if check_name in breakdown:
                check = breakdown[check_name]
                sub_scores.append(check["score"] / check["max"] if check["max"] > 0 else 0)
            else:
                sub_scores.append(0)
        rule_features.append(sub_scores)

        if (i + 1) % 500 == 0:
            print(f"  Scored {i + 1}/{len(all_texts)} resumes...")

    labels = np.array(labels, dtype=float)
    rule_features = np.array(rule_features)
    print(f"\n  Labels distribution:")
    print(f"    Min: {labels.min():.0f}, Max: {labels.max():.0f}")
    print(f"    Mean: {labels.mean():.1f}, Std: {labels.std():.1f}")
    print(f"    Variance: {labels.var():.1f}  (higher is better for training)")

    # Step 5: Encode with Sentence Transformer
    print(f"\n[5/7] Encoding {len(all_texts)} resumes (this takes a few minutes)...")
    encoder = SentenceTransformer("all-MiniLM-L6-v2")
    embeddings = encoder.encode(
        all_texts,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
    )
    print(f"  Embedding shape: {embeddings.shape}")

    # Step 6: Use embeddings ONLY (rule features would cause target leakage)
    print(f"\n[6/7] Using embedding-only features...")
    print(f"  Note: rule sub-scores excluded to prevent target leakage")
    print(f"  (Labels are derived from rule scores; including them as features would inflate R²)")
    X = embeddings
    print(f"  Feature shape: {X.shape}")

    # Train/test split
    X_train, X_test, y_train, y_test = train_test_split(
        X, labels, test_size=0.2, random_state=RANDOM_SEED
    )
    print(f"  Train: {len(X_train)} | Test: {len(X_test)}")

    # Step 7: Train two models, pick the best
    print(f"\n[7/7] Training and comparing models...")

    models = {
        "Gradient Boosting": GradientBoostingRegressor(
            n_estimators=300, max_depth=5, learning_rate=0.05, random_state=RANDOM_SEED
        ),
        "Random Forest": RandomForestRegressor(
            n_estimators=300, max_depth=15, n_jobs=-1, random_state=RANDOM_SEED
        ),
    }

    best_model = None
    best_r2 = -np.inf
    best_name = None

    for name, model in models.items():
        print(f"\n  Training {name}...")
        model.fit(X_train, y_train)
        y_pred = model.predict(X_test)
        mae = mean_absolute_error(y_test, y_pred)
        rmse = np.sqrt(mean_squared_error(y_test, y_pred))
        r2 = r2_score(y_test, y_pred)
        print(f"    MAE: {mae:.2f}  |  RMSE: {rmse:.2f}  |  R²: {r2:.4f}")
        if r2 > best_r2:
            best_r2 = r2
            best_model = model
            best_name = name

    print(f"\n{'=' * 60}")
    print(f"BEST MODEL: {best_name}  (R² = {best_r2:.4f})")
    print(f"{'=' * 60}")

    model_path = MODEL_DIR / "ats_score_regressor.pkl"
    with open(model_path, "wb") as f:
        pickle.dump(best_model, f)
    print(f"\n  Saved to: {model_path}")

    config_path = MODEL_DIR / "ats_model_config.pkl"
    config = {
        "model_type": best_name,
        "uses_rule_features": False,
        "rule_feature_names": [
            "contact_info", "sections", "action_verbs", "quantification",
            "length", "professional_email", "date_format", "buzzwords",
            "education_detail", "skills_detail"
        ],
        "embedding_model": "all-MiniLM-L6-v2",
        "embedding_dim": 384,
    }
    with open(config_path, "wb") as f:
        pickle.dump(config, f)
    print(f"  Config saved to: {config_path}")

    elapsed = time.time() - start
    print(f"\nTotal time: {elapsed / 60:.1f} minutes")
    print()
    print("If R² is meaningfully higher than v1's 0.36, the improvement worked.")
    print("Now update ats_scorer_hybrid.py to use rule features in inference.")


if __name__ == "__main__":
    main()
