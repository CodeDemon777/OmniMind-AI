# OmniMind AI — Training & Fine-Tuning Workspace (`ai/`)

Keep training experiments, cloud notebooks, datasets, and model cards isolated from the FastAPI runtime under `backend/`.

## Tracks

| Track | File | Environment | Output |
|---|---|---|---|
| Classical ML Baseline | `ai/training/sentiment_baseline.py` | Local Python (`scikit-learn`) | Held-out Accuracy & Macro F1 JSON |
| Transformer Classification | `ai/notebooks/colab/01_distilbert_text_classification.ipynb` | Google Colab (T4) | Fine-tuned DistilBERT + `omnimind-distilbert-metrics.json` |
| QLoRA Instruction Fine-Tuning | `ai/notebooks/kaggle/02_lora_instruction_finetuning.ipynb` | Kaggle (T4) | 4-bit QLoRA adapter + `omnimind-lora-metrics.json` + `MODEL_CARD.md` |

## Registering a Trained Model in OmniMind AI

1. Run one of the notebooks above and download the exported `metrics.json` and `MODEL_CARD.md`.
2. Open **Model Lab** at `http://localhost:3000/models`.
3. Create/update the Training Job with your **measured** metrics (never fabricate scores).
4. Register the new model version along with its license (`Apache-2.0`, etc.) and model card notes.
