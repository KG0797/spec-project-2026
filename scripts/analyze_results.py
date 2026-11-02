"""
Step 2 of the analysis: turn the scored answers into final tables and figures.
Run from the repo root, after score_outputs.py:  python scripts/analyze_results.py

Output in outputs/results/:
  summary_by_attribute.csv       coverage, accuracy, follow-up accuracy, majority-guess baseline
  description_vs_followup.csv    same attribute mentions compared across question types
  missing_attributes.csv         attributes the description left out: without vs with the description in context
  sleeve_tests.csv, neckline_tests.csv, color_tests.csv   results of each question variant
  fig1_followup_vs_baseline.png, fig2_sleeve_answers.png, fig3_neckline_answers.png
"""

import sys
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, "scripts")
import score_outputs as so

OUT = "outputs/results/"
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#d9d8d3"
BLUE, GRAY = "#2a78d6", "#b5b4ad"
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"]

scored = pd.read_csv(OUT + "scored_rows.csv", keep_default_na=False)
labels = so.load_labels()
labels = labels[labels.excluded == "no"]
answers = so.load_answers()
ORDER = so.ATTRIBUTES


def n_is(df, column, value):
    return int((df[column] == value).sum())


# ---- 1. Summary by attribute
rows = []
for attr in ORDER + ["ALL"]:
    g = scored if attr == "ALL" else scored[scored.attribute == attr]
    mentioned = g[g.description_status != "none"]
    baseline, base_value = "", ""
    if attr not in ("color", "ALL"):
        counts = g.truth.value_counts()
        baseline, base_value = int(counts.iloc[0]), counts.index[0]
    rows.append(dict(attribute=attr, n=len(g), description_mentioned=len(mentioned),
                     description_correct=n_is(mentioned, "description_status", "correct"),
                     followup_answered=len(g) - n_is(g, "followup_status", "none"),
                     followup_correct=n_is(g, "followup_status", "correct"),
                     majority_label=base_value, majority_correct=baseline))
summary = pd.DataFrame(rows)
summary.to_csv(OUT + "summary_by_attribute.csv", index=False)

# ---- 2. Same mentions, three question types
m = scored[scored.description_status != "none"]
rows = []
groups = {a: m[m.attribute == a] for a in ORDER}
groups["ALL"] = m
groups["ALL except sleeve and color"] = m[~m.attribute.isin(["sleeve_length", "color"])]
for name, g in groups.items():
    right = g.description_status == "correct"
    rows.append(dict(group=name, n=len(g), description_correct=int(right.sum()),
                     followup_correct=n_is(g, "followup_status", "correct"), memory_correct=n_is(g, "memory_status", "correct"),
                     correct_to_wrong_followup=int((right & (g.followup_status != "correct")).sum()),
                     wrong_to_correct_followup=int((~right & (g.followup_status == "correct")).sum()),
                     correct_to_wrong_memory=int((right & (g.memory_status != "correct")).sum()),
                     wrong_to_correct_memory=int((~right & (g.memory_status == "correct")).sum())))
pd.DataFrame(rows).to_csv(OUT + "description_vs_followup.csv", index=False)

# ---- 3. Attributes the description left out
x = scored[scored.description_status == "none"]
rows = []
for name, g in [(a, x[x.attribute == a]) for a in ORDER if a != "color"] + [("ALL", x), ("ALL except material", x[x.attribute != "material"])]:
    rows.append(dict(group=name, n=len(g), followup_answered=len(g) - n_is(g, "followup_status", "none"),
                     followup_correct=n_is(g, "followup_status", "correct"),
                     memory_answered=len(g) - n_is(g, "memory_status", "none"), memory_correct=n_is(g, "memory_status", "correct")))
pd.DataFrame(rows).to_csv(OUT + "missing_attributes.csv", index=False)


# ---- 4. Question variants
def variant_table(attribute, prompts, frame):
    rows, dists = [], {}
    for prompt_id, name in prompts.items():
        values = [so.extract(answers[r.filename][prompt_id], attribute, True)[0] for r in frame.itertuples()]
        tidy = [v if v and not v.startswith("other") else "no type given" for v in values]
        correct = sum(str(v).lower() == str(getattr(r, attribute)).lower() for v, r in zip(values, frame.itertuples()))
        dists[name] = Counter(tidy)
        rows.append(dict(prompt_id=prompt_id, question=name, n=len(frame), correct=correct, **{f"said_{k}": v for k, v in Counter(tidy).items()}))
    return pd.DataFrame(rows), dists


sleeve_prompts = {"followup_sleeve_length": "Original options", "sleeve_reversed": "Options reversed", "sleeve_open": "No options", "memory_sleeve_length": "Sees the description"}
sleeve, sleeve_d = variant_table("sleeve_length", sleeve_prompts, labels)
sleeve.to_csv(OUT + "sleeve_tests.csv", index=False)
neck_frame = labels[labels.neckline.notna()]
neck_prompts = {"followup_neckline": "Original options", "neckline_crop": "Upper-body crop", "neckline_clear": "Clearer options", "neckline_open": "No options",
                "neckline_crop_open": "No options + crop", "memory_neckline": "Sees the description"}
neck, neck_d = variant_table("neckline", neck_prompts, neck_frame)
neck.to_csv(OUT + "neckline_tests.csv", index=False)

rows = []
for prompt_id, name in {"followup_color": "One main color (October)", "color_v2": "Main + other colors", "color_final": "List all colors (used for results)", "memory_color": "Main color, sees the description"}.items():
    statuses, multi = [], 0
    for r in labels.itertuples():
        text = answers[r.filename][prompt_id]
        statuses.append(so.score_followup(text, "color", (so.split_colors(r.top_color), so.split_colors(r.other_colors))))
        multi += len(so.named_colors(text)) > 1
    rows.append(dict(prompt_id=prompt_id, question=name, n=len(statuses), correct=statuses.count("correct"), answers_naming_2plus_colors=multi))
pd.DataFrame(rows).to_csv(OUT + "color_tests.csv", index=False)


# ---- Figures
def clean(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="y", length=0, labelsize=10, colors=INK)
    ax.tick_params(axis="x", length=0, labelsize=9, colors=MUTED)


names = {"pattern": "Pattern", "neckline": "Neckline", "sleeve_length": "Sleeve length", "material": "Material", "fit": "Fit"}
t = summary[summary.attribute.isin(names)].copy()
t["acc"] = t.followup_correct / t.n * 100
t["base"] = t.majority_correct.astype(float) / t.n * 100
t = t.sort_values("acc")
fig, ax = plt.subplots(figsize=(7, 3.4))
pos = range(len(t))
ax.barh([p + 0.2 for p in pos], t.acc, height=0.36, color=BLUE, label="Follow-up question correct")
ax.barh([p - 0.2 for p in pos], t.base, height=0.36, color=GRAY, label="Always guessing the most common label")
for p, row in zip(pos, t.itertuples()):
    ax.text(row.acc + 1, p + 0.2, f"{row.acc:.0f}%", va="center", fontsize=9, color=INK)
    ax.text(row.base + 1, p - 0.2, f"{row.base:.0f}%", va="center", fontsize=9, color=MUTED)
ax.set_yticks(list(pos), [names[a] for a in t.attribute])
ax.set_xlim(0, 100)
ax.set_xlabel("% of photos", fontsize=9, color=MUTED)
ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.45, 1.17), ncol=2)
clean(ax)
fig.tight_layout()
fig.savefig(OUT + "fig1_followup_vs_baseline.png", dpi=200)


def stacked(dists, truth_counts, classes, colors, pretty, path, title_n):
    rows = ["True labels"] + list(dists)
    fig, ax = plt.subplots(figsize=(7.4, 0.55 * len(rows) + 1.3))
    for i, row in enumerate(rows):
        c = truth_counts if row == "True labels" else dists[row]
        left = 0
        for cls, col in zip(classes, colors):
            v = c.get(cls, 0)
            if v:
                ax.barh(len(rows) - 1 - i, v, left=left, height=0.62, color=col, edgecolor="white", linewidth=1.5)
                if v >= 3:
                    ax.text(left + v / 2, len(rows) - 1 - i, str(v), ha="center", va="center", fontsize=9, color=INK)
                left += v
    ax.set_yticks(range(len(rows)), rows[::-1])
    handles = [plt.Rectangle((0, 0), 1, 1, color=col) for col in colors]
    ax.legend(handles, [pretty[c] for c in classes], frameon=False, fontsize=9, ncol=len(classes), loc="upper center", bbox_to_anchor=(0.45, 1.0 + 0.5 / (len(rows) + 1)), columnspacing=1, handlelength=1)
    ax.set_xlim(0, title_n)
    ax.set_xlabel(f"Number of photos (n = {title_n})", fontsize=9, color=MUTED)
    clean(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")


stacked(sleeve_d, Counter(labels.sleeve_length), ["sleeveless", "short-sleeve", "medium-sleeve", "long-sleeve"], PALETTE[:4],
        {"sleeveless": "Sleeveless", "short-sleeve": "Short", "medium-sleeve": "Medium", "long-sleeve": "Long"}, OUT + "fig2_sleeve_answers.png", len(labels))
stacked(neck_d, Counter(neck_frame.neckline), ["V-shape", "round", "lapel", "suspenders", "standing", "square", "no type given"], PALETTE + ["#6250d6", GRAY],
        {"V-shape": "V-neck", "round": "Round", "lapel": "Collar", "suspenders": "Straps", "standing": "Stand", "square": "Square", "no type given": "No type"}, OUT + "fig3_neckline_answers.png", len(neck_frame))
print("Wrote tables and figures to", OUT)
