# spec-project-2026

Clothing attribute evaluation with LLaVA for low-vision accessibility.
Does LLaVA-1.5-13B describe 6 attributes of tops (pattern, color, neckline,
sleeve length, material, fit) correctly, and do follow-up questions recover
missing details (recoverability) or add errors (reliability)?

## Folder layout

```
data/
  *.jpg                      the 60 sampled photos (one front view per garment)
  attributes_updated.xlsx    GROUND TRUTH: dataset labels + our color/fit labels, after 2 QC rounds
  sample_list.txt            the 60 sampled filenames
  labels/                    raw DeepFashion-MultiModal label files
  archive/                   older versions of the attribute table (not used anymore)
scripts/
  sample_tops.py             sampled the 60 photos from DeepFashion
  build_attributes_csv.py    pulled pattern/neckline/sleeve/material from the dataset labels
  label_color_fit.py         helper we used to hand-label color and fit (historical)
  score_outputs.py           scores LLaVA outputs against the ground truth
notebooks/
  run_llava_pilot.ipynb      Colab notebook that runs LLaVA (1 description + 6 follow-ups per photo)
outputs/
  llava_outputs.jsonl        RAW model outputs, every prompt and answer (incl. old descriptions + neckline test)
  results_60.xlsx            clean table: one row per photo + summary + human-check tab + neckline test + prompts
  scoring_review.xlsx        written by score_outputs.py; one row per photo x attribute
```

## How to reproduce

1. **Run the model (Colab, T4 GPU):** put `data/` in Google Drive at
   `My Drive/spec-project-2026/data/`, open `notebooks/run_llava_pilot.ipynb`
   in Colab, Runtime → Run all. Answers are saved to
   `My Drive/spec-project-2026/outputs/llava_outputs.jsonl` (resumes if disconnected).
2. **Score (locally):** copy that file to `outputs/llava_outputs.jsonl`, then from the repo root:
   ```bash
   pip install pandas openpyxl
   python scripts/score_outputs.py
   ```

Model: `llava-hf/llava-1.5-13b-hf`, 4-bit, greedy decoding.
Scoring uses keyword matching; rows marked `needs_review` should be checked by hand.
