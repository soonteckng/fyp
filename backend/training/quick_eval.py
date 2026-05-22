"""Quick evaluation of the saved classifier."""
import pickle
import re
import time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score, top_k_accuracy_score
from sentence_transformers import SentenceTransformer


BASE_DIR = Path(__file__).parent.parent
DATA_PATH = BASE_DIR / "data" / "labeled" / "resume_atlas.csv"
MODEL_DIR = BASE_DIR / "models"


def clean_text(text):
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


print("Loading saved model...")
with open(MODEL_DIR / "category_classifier.pkl", "rb") as f:
    clf = pickle.load(f)
with open(MODEL_DIR / "label_encoder.pkl", "rb") as f:
    le = pickle.load(f)
n_classes = len(le.classes_)
print(f"  Classes: {n_classes}")

print("Loading data and recreating test split...")
df = pd.read_csv(DATA_PATH)
df = df.dropna(subset=["Text"])
df["Text"] = df["Text"].apply(clean_text)
df = df[df["Text"].str.len() > 50]
df["label"] = le.transform(df["Category"])

_, X_test_text, _, y_test = train_test_split(
    df["Text"].to_numpy(dtype=str),
    df["label"].to_numpy(dtype=int),
    test_size=0.2,
    stratify=df["label"].to_numpy(dtype=int),
    random_state=42,
)
print(f"  Test set: {len(X_test_text)} resumes")

print("Encoding test resumes...")
encoder = SentenceTransformer("all-MiniLM-L6-v2")
X_test_emb = encoder.encode(
    list(X_test_text),
    batch_size=32,
    show_progress_bar=True,
    convert_to_numpy=True,
)

print("Predicting...")
y_pred = clf.predict(X_test_emb)
y_proba = clf.predict_proba(X_test_emb)

top1 = accuracy_score(y_test, y_pred)
top3 = top_k_accuracy_score(y_test, y_proba, k=3, labels=range(n_classes))
top5 = top_k_accuracy_score(y_test, y_proba, k=5, labels=range(n_classes))

print()
print("=" * 60)
print("CLASSIFIER EVALUATION")
print("=" * 60)
print(f"Top-1 accuracy: {top1:.4f}  ({top1 * 100:.2f}%)")
print(f"Top-3 accuracy: {top3:.4f}  ({top3 * 100:.2f}%)")
print(f"Top-5 accuracy: {top5:.4f}  ({top5 * 100:.2f}%)")
print()
print("Per-category report:")
print(classification_report(y_test, y_pred, target_names=le.classes_, zero_division=0))
