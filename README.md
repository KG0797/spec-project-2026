# Spec Project 2026: LLaVA clothing descriptions for blind and low-vision shoppers

We test how well LLaVA-1.5-13B describes tops for shoppers who cannot check the photo themselves.
We check six attributes: pattern, color, neckline, sleeve length, material, and fit.

**Questions**
- **Recoverability:** if the first description leaves out an attribute, can a follow-up question get it back correctly?
- **Reliability:** when the description already states an attribute, does asking directly change the answer or add errors?

**Setup:** 60 photos of tops from DeepFashion-MultiModal, 58 scored. `llava-hf/llava-1.5-13b-hf`, 4-bit, greedy decoding, run on a Colab T4 GPU. The image processor resizes each photo to 336 px on its short side, then center-crops to 336 x 336. On our 750 x 1101 photos this keeps the middle 68% of the height.

These are descriptive results from a small sample and one model. They do not generalize to other models or to clothing in general.

## Folder guide

```
data/
  labels_final.csv      THE ANSWER KEY. Use only this file for labels.
  photos/               The 60 photos
  dataset_labels/       Original DeepFashion-MultiModal label files
  sample_list.txt       Filenames of the 60 sampled photos
  archive/              Older label files, kept for the record
notebooks/
  1_main_run.ipynb      October run: 1 description + 6 follow-ups per photo
  2_followup_tests.ipynb  November run: color, neckline, sleeve, and memory tests
outputs/
  raw/                  Every prompt and model answer. Never edit these by hand.
    llava_outputs.jsonl   from notebook 1
    llava_tests.jsonl     from notebook 2
  results/              Final numbers and figures. Cite these in the report.
  archive/              Earlier result tables. Their numbers are out of date.
scripts/
  score_outputs.py      Step 1: scores every answer
  analyze_results.py    Step 2: makes the final tables and figures
  setup/                Scripts that sampled the photos and built the first labels. Not needed to reproduce results.
  archive/              October version of the scorer
```

## The answer key: `data/labels_final.csv`

| Column | Meaning | Source |
|---|---|---|
| `photo_id` | Photo number, 1 to 60, in filename order | |
| `pattern`, `neckline`, `sleeve_length`, `material` | Attribute labels. An empty neckline means not applicable, e.g. an open cardigan. | Dataset, corrected in two rounds of manual checks |
| `fit` | loose or fitted | Hand-labeled |
| `top_color` | The color you would name first. Two colors means either is accepted. | Prefilled by Claude from the photos, reviewed and corrected by one team member |
| `other_colors` | Other colors visible on the top | Same as `top_color` |
| `old_color` | The earlier single color or "multicolor" label. Not used for scoring. | Hand-labeled |
| `excluded`, `exclude_reason` | Photos left out of scoring, and why | |

Two photos are excluded (#23 and #42). In both, the labels describe an inner top, but the prompt asks about the outermost top and the model describes the jacket.

## How answers are scored

- **Most attributes:** the answer must match the label. An answer outside our options counts as wrong. "Cannot tell" counts as no answer.
- **Color:** correct if the answer names at least one `top_color` and every color it names is in `top_color` or `other_colors`.
- **Descriptions:** keyword matching, then hand-reviewed corrections listed at the top of `scripts/score_outputs.py`.
- **Not changed after seeing results:** dataset labels. Some model answers look reasonable but differ from them (e.g. #6, #11, #40). We report this as a limitation.

## Files in `outputs/results/`

| File | What it shows |
|---|---|
| `scored_rows.csv` | Every photo x attribute, with each answer and its score |
| `summary_by_attribute.csv` | Coverage, accuracy, and always guessing the most common label |
| `description_vs_followup.csv` | The same attribute mentions across description, follow-up, and memory |
| `missing_attributes.csv` | Attributes the description left out, without and with the description in context |
| `sleeve_tests.csv`, `neckline_tests.csv`, `color_tests.csv` | Results for each question wording |
| `fig1_followup_vs_baseline.png` | Follow-up accuracy against always guessing the most common label |
| `fig2_sleeve_answers.png`, `fig3_neckline_answers.png` | What the model answered under each question wording |

## Reproduce the results

No GPU is needed for this. From the repo root:

```bash
pip install pandas matplotlib
python scripts/score_outputs.py
python scripts/analyze_results.py
```

To rerun the model, use the notebooks in Colab with a T4 GPU. They read photos from `My Drive/spec-project-2026/data/` and write answers to `My Drive/spec-project-2026/outputs/`. The Drive folder keeps the original flat layout and does not match this repo's `data/photos/` layout.

## Limitations to state in the report

- All main follow-ups are stateless. The memory test only adds the first description, not earlier follow-ups, and a matching answer may just repeat that description.
- Small sample, one quantized model, and full-outfit photos cropped by the image processor.
- Color and fit are subjective. Color labels were redefined after the first results and were reviewed by one person.
- Dataset categories overlap (e.g. denim is also cotton).
- The October description prompt was first run without "in detail" on 20 photos. Scoring uses the "in detail" version for all photos.
