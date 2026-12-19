"""
OmniMind AI — Classical ML Sentiment Baseline (scikit-learn)
Produces reproducible held-out evaluation metrics JSON for registering in Model Lab.
Run: pip install scikit-learn && python ai/training/sentiment_baseline.py
"""
import json
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


SAMPLE_DATA = [
    ("Excellent platform performance and clear RAG citations", 1),
    ("Deployment was seamless and documentation helped immediately", 1),
    ("Agents paused properly for human approval, great safety control", 1),
    ("Fast vector retrieval and clean workspace isolation", 1),
    ("Love how easy it is to switch between Ollama and Hugging Face", 1),
    ("Dataset profiler caught missing values right away", 1),
    ("Upload failed with unclear error message", 0),
    ("Slow response latency when context window grew large", 0),
    ("Login session expired unexpectedly during workflow run", 0),
    ("Missing citations made the answer hard to verify", 0),
    ("Duplicate rows were not flagged before export", 0),
    ("API timeout occurred under concurrent requests", 0),
]


def main() -> None:
    texts = [x[0] for x in SAMPLE_DATA]
    labels = [x[1] for x in SAMPLE_DATA]
    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.33, random_state=42, stratify=labels
    )
    pipe = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
        ("clf", LogisticRegression(max_iter=500, random_state=42)),
    ])
    pipe.fit(X_train, y_train)
    preds = pipe.predict(X_test)
    metrics = {
        "model": "tfidf-logreg-baseline",
        "accuracy": round(float(accuracy_score(y_test, preds)), 4),
        "f1_macro": round(float(f1_score(y_test, preds, average="macro")), 4),
        "test_samples": len(y_test),
        "note": "Replace SAMPLE_DATA with an open held-out dataset (e.g. SST-2 / IMDB subset) for real benchmarks.",
    }
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
