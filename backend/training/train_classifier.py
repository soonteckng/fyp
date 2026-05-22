"""
Stage 4a: Job Category Classifier Training Script

Architecture: Sentence Transformer (frozen) + Logistic Regression (trained)
Dataset: ResumeAtlas (Heakl et al., 2024) - 13,389 resumes across 43 categories

Outputs:
- Trained classifier saved to backend/models/category_classifier.pkl
- Label encoder saved to backend/models/label_encoder.pkl
- Sentence Transformer used as feature extractor (loaded at inference time)
"""

import os
import re
import time
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, top_k_accuracy_score
from sklearn.preprocessing import LabelEncoder
from sentence_transformers import SentenceTransformer


# Paths
BASE_DIR = Path(__file__).parent.parent
DATA_PATH = BASE_DIR / "data" / "labeled" / "resume_atlas.csv"
MODEL_DIR = BASE_DIR / "models"
MODEL_DIR.mkdir(exist_ok=True)


def clean_text(text):
    """Match the preprocessing style of ResumeAtlas: lowercase, no punctuation."""
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def main():
    start = time.time()
    print("=" * 60)
    print("Stage 4a: Job Category Classifier Training")
    print("=" * 60)

    # Step 1: Load dataset
    print(f"\n[1/6] Loading dataset from {DATA_PATH}...")
    df = pd.read_csv(DATA_PATH)
    print(f"  Loaded {len(df)} resumes across {df['Category'].nunique()} categories")

    # Step 2: Drop rows with missing text
    df = df.dropna(subset=["Text"])
    df["Text"] = df["Text"].apply(clean_text)
    df = df[df["Text"].str.len() > 50]
    print(f"  After cleaning: {len(df)} resumes")

    # Step 3: Encode labels
    print(f"\n[2/6] Encoding {df['Category'].nunique()} category labels...")
    le = LabelEncoder()
    df["label"] = le.fit_transform(df["Category"])
    n_classes = len(le.classes_)
    print(f"  {n_classes} classes encoded")

    # Step 4: Train/test split (stratified)
    print(f"\n[3/6] Splitting train/test (80/20, stratified)...")
    X_train_text, X_test_text, y_train, y_test = train_test_split(
        df["Text"].to_numpy(dtype=str),
        df["label"].to_numpy(dtype=int),
        test_size=0.2,
        stratify=df["label"].to_numpy(dtype=int),
        random_state=42,
    )
    print(f"  Train: {len(X_train_text)} | Test: {len(X_test_text)}")

    # Step 5: Encode with Sentence Transformer
    print(f"\n[4/6] Loading Sentence Transformer (all-MiniLM-L6-v2)...")
    encoder = SentenceTransformer("all-MiniLM-L6-v2")
    print(f"  Encoding {len(X_train_text)} train resumes (this takes a few minutes)...")
    X_train_emb = encoder.encode(
        list(X_train_text),
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
    )
    print(f"  Encoding {len(X_test_text)} test resumes...")
    X_test_emb = encoder.encode(
        list(X_test_text),
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
    )
    print(f"  Embedding shape: {X_train_emb.shape}")

    # Step 6: Train Logistic Regression
    print(f"\n[5/6] Training Logistic Regression classifier...")
    clf = LogisticRegression(
        max_iter=1000,
        class_weight="balanced",
        n_jobs=-1,
        random_state=42,
    )
    clf.fit(X_train_emb, y_train)
    print(f"  Training complete")

    # Step 7: Evaluate
    print(f"\n[6/6] Evaluating on test set...")
    y_pred = clf.predict(X_test_emb)
    y_proba = clf.predict_proba(X_test_emb)

    top1 = accuracy_score(y_test, y_pred)
    top3 = top_k_accuracy_score(y_test, y_proba, k=3, labels=range(n_classes))
    top5 = top_k_accuracy_score(y_test, y_proba, k=5, labels=range(n_classes))

    print(f"\n{'=' * 60}")
    print(f"RESULTS")
    print(f"{'=' * 60}")
    print(f"Top-1 accuracy: {top1:.4f}  ({top1 * 100:.2f}%)")
    print(f"Top-3 accuracy: {top3:.4f}  ({top3 * 100:.2f}%)")
    print(f"Top-5 accuracy: {top5:.4f}  ({top5 * 100:.2f}%)")

    # Per-class report
    print(f"\nPer-category performance:")
    report = classification_report(
        y_test,
        y_pred,
        target_names=le.classes_,
        zero_division=0,
    )
    print(report)

    # Save model
    print(f"\n[Saving] Saving model...")
    model_path = MODEL_DIR / "category_classifier.pkl"
    encoder_path = MODEL_DIR / "label_encoder.pkl"
    with open(model_path, "wb") as f:
        pickle.dump(clf, f)
    with open(encoder_path, "wb") as f:
        pickle.dump(le, f)
    print(f"  Classifier saved to {model_path}")
    print(f"  Label encoder saved to {encoder_path}")

    elapsed = time.time() - start
    print(f"\nTotal time: {elapsed / 60:.1f} minutes")


if __name__ == "__main__":
    main()
