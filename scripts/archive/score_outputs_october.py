"""
Score LLaVA outputs against our ground-truth attribute table.  Runs LOCALLY
(no GPU needed), from inside spec-project-2026/:

    python scripts/score_outputs.py

Inputs
  data/attributes_updated.xlsx      ground truth (dataset labels + our color/fit)
  outputs/llava_outputs.jsonl       what the Colab notebook wrote

Outputs
  outputs/scoring_review.xlsx
     - "review"      one row per (photo, attribute): truth, what the first-pass
                     description said, what the follow-up said, and the status
                     of each.  Two empty columns let you override the automatic
                     extraction by hand (fp_override / fu_override).
     - "summary"     per-attribute numbers (coverage, accuracy, recovery, flips)
     - "descriptions" the full first-pass text for each photo, for reading
  The summary is also printed to the terminal.

Manual overrides
  The auto-extraction is keyword matching, so it will sometimes misread a
  description (e.g. picks up the color of the pants).  Rows where it is unsure
  are marked needs_review = yes.  To fix one, type the correct value into
  fp_override or fu_override (use the same words as the truth column, or
  "none" for not mentioned / no answer), save, and rerun this script: your
  overrides are kept and the summary is recomputed.
"""

import json
import os
import re
import sys

import pandas as pd

TRUTH_PATH = "data/attributes_updated.xlsx"
OUTPUTS_PATH = "outputs/llava_outputs.jsonl"
REVIEW_PATH = "outputs/scoring_review.xlsx"

ATTRIBUTES = ["pattern", "color", "neckline", "sleeve_length", "material", "fit"]

# Photos left out of scoring, with the reason (keep this list short and documented).
EXCLUDE = {
    "WOMEN-Tees_Tanks-id_00000184-01_1_front.jpg":
        "labels describe the inner tee, but an open jacket is worn over it; "
        "the prompt asks about the outermost top",
}

# --------------------------------------------------------------------------
# Keyword -> canonical value.  Canonical values use exactly the words in our
# attribute table, so they can be compared to the truth column directly.
# Each attribute's list is checked in order; for a given value, ANY of its
# regexes counts as a mention.
# --------------------------------------------------------------------------
SYNONYMS = {
    "pattern": {
        "pure color":  [r"\bsolid\b", r"\bplain\b", r"pure colou?r", r"single[- ]colou?r(ed)?", r"\bone colou?r", r"no (visible )?pattern"],
        "striped":     [r"\bstripe[sd]?\b", r"\bstriped\b", r"pinstripe"],
        "floral":      [r"\bfloral\b", r"\bflowers?\b", r"\bflowery\b"],
        "graphic":     [r"\bgraphic\b", r"\blogo\b", r"\blettering\b", r"\bslogan\b", r"\btext\b", r"\bwords?\b"],
        "lattice":     [r"\bplaid\b", r"\bcheck(ed|ered)\b", r"\bgingham\b", r"\bgrid\b", r"\blattice\b", r"\btartan\b"],
        "color block": [r"colou?r[- ]?block(ed|ing)?", r"contrast(ing)? panels?"],
    },
    "color": {
        "multicolor": [r"multi[- ]?colou?r(ed)?", r"\bcolou?rful\b", r"\brainbow\b"],
        "red":        [r"\bred\b", r"\bmaroon\b", r"\bburgundy\b", r"\bcrimson\b", r"\bscarlet\b"],
        "orange":     [r"\borange\b", r"\bcoral\b"],
        "yellow":     [r"\byellow\b", r"\bmustard\b", r"\bgold(en)?\b"],
        "green":      [r"\bgreen\b", r"\bolive\b", r"\bmint\b", r"\bteal\b"],
        "blue":       [r"\bblue\b", r"\bnavy\b", r"\bdenim[- ]blue\b", r"\bturquoise\b"],
        "purple":     [r"\bpurple\b", r"\bviolet\b", r"\blavender\b", r"\blilac\b", r"\bplum\b"],
        "brown":      [r"\bbrown\b", r"\bchocolate\b", r"\bcoffee\b"],
        "pink":       [r"\bpink\b", r"\bmagenta\b", r"\bfuchsia\b", r"\bblush\b"],
        "beige/tan":  [r"\bbeige\b", r"\btan\b", r"\bcream\b", r"\bkhaki\b", r"\bcamel\b", r"\bnude\b", r"\btaupe\b"],
        "black":      [r"\bblack\b"],
        "white":      [r"\bwhite\b", r"\bivory\b", r"off[- ]white"],
        "gray":       [r"\bgr[ae]y\b", r"\bcharcoal\b", r"\bsilver\b"],
    },
    "neckline": {
        "V-shape":    [r"\bv[- ]?neck(line|ed)?\b", r"\bv[- ]shaped?\b"],
        "round":      [r"\bround\b", r"\bcrew[- ]?neck\b", r"\bscoop\b"],
        "square":     [r"\bsquare\b"],
        "standing":   [r"\bstand(ing|-up)? collar\b", r"\bmandarin\b", r"\bhigh[- ]neck(ed|line)?\b", r"\bmock[- ]neck\b", r"\bturtle[- ]?neck\b"],
        "lapel":      [r"\blapels?\b", r"\bcollar(ed)?\b", r"\bpolo\b", r"\bbutton[- ]down\b"],
        "suspenders": [r"\bstraps?\b", r"\bspaghetti\b", r"\bsuspenders?\b", r"\bhalter\b", r"\bcamisole\b", r"\bstrappy\b"],
    },
    "sleeve_length": {
        "sleeveless":    [r"\bsleeveless\b", r"(without|no) sleeves", r"\btank top\b", r"\bcamisole\b"],
        "short-sleeve":  [r"\bshort[- ]sleeve[sd]?\b", r"\bcap sleeves?\b", r"\bsleeves? (is|are) short\b"],
        "medium-sleeve": [r"three[- ]quarter", r"3/4", r"elbow[- ]length", r"\bhalf[- ]sleeve", r"\bmid[- ]length sleeve", r"\bmedium[- ](length )?sleeve"],
        "long-sleeve":   [r"\blong[- ]sleeve[sd]?\b", r"\bsleeves? (is|are) long\b"],
    },
    "material": {
        "cotton":  [r"\bcotton\b", r"\bjersey\b"],
        "chiffon": [r"\bchiffon\b"],
        "knitted": [r"\bknit(ted)?\b", r"\bknitwear\b", r"\bcable[- ]knit\b"],
        "denim":   [r"\bdenim\b"],
        "leather": [r"\bleather\b"],
        "furry":   [r"\bfur(ry)?\b", r"\bfaux fur\b"],
        "other":   [r"\bsilk(y)?\b", r"\bsatin\b", r"\bpolyester\b", r"\blinen\b", r"\brayon\b", r"\bwool\b", r"\blace\b", r"\bsheer\b", r"\bnylon\b", r"\bspandex\b", r"\bvelvet\b"],
    },
    "fit": {
        "loose":  [r"\bloose\b", r"\bloose[- ]fitting\b", r"\brelaxed\b", r"\boversized\b", r"\bflowy\b", r"\bbaggy\b", r"\bboxy\b", r"\broomy\b"],
        "fitted": [r"\bfitted\b", r"\btight\b", r"\bslim\b", r"\bform[- ]fitting\b", r"\bsnug\b", r"\bclose[- ]fitting\b", r"\bbody[- ]hugging\b", r"\btailored\b"],
    },
}

CANNOT_TELL = re.compile(r"cannot tell|can't tell|can not tell|not (clearly )?visible|unable to (tell|determine)|not sure|unclear|difficult to (tell|determine)", re.I)


def find_values(text, attribute):
    """Return canonical values mentioned in text, ordered by first appearance."""
    if not isinstance(text, str):
        return []
    hits = []
    for value, patterns in SYNONYMS[attribute].items():
        positions = [m.start() for p in patterns for m in re.finditer(p, text, re.I)]
        if positions:
            hits.append((min(positions), value))
    return [v for _, v in sorted(hits)]


# Two colors named together for the same garment ("blue and white striped",
# "red-and-black plaid", "blue, red and black") count as multicolor.
def names_two_colors(text):
    words = []
    for value, patterns in SYNONYMS["color"].items():
        if value == "multicolor":
            continue
        for p in patterns:
            for m in re.finditer(p, text, re.I):
                words.append((m.start(), m.end(), value))
    words.sort()
    for (s1, e1, v1), (s2, e2, v2) in zip(words, words[1:]):
        gap = text[e1:s2].lower()
        if v1 != v2 and gap.strip() in ("and", ",", ", and", "&", "-and-", "-"):
            return True
    return False


def extract(text, attribute, is_followup):
    """-> (value or None, needs_review bool)."""
    if attribute == "color" and isinstance(text, str) and names_two_colors(text):
        return "multicolor", False
    values = find_values(text, attribute)
    if is_followup and not values and isinstance(text, str) and CANNOT_TELL.search(text):
        return None, False
    if not values:
        # A follow-up that gives an answer outside our options (e.g. "Lace")
        # still counts as an answer -- just not a correct one.
        if is_followup and isinstance(text, str) and text.strip():
            return f"other: {text.strip()}", False
        return None, False
    # Multiple different values: take the first one, but flag it.
    return values[0], len(values) > 1


def status(value, truth):
    if value is None:
        return "not mentioned"
    return "correct" if value.lower() == str(truth).lower() else "wrong"


def load_truth():
    df = pd.read_excel(TRUTH_PATH)
    df = df[["filename"] + ATTRIBUTES].copy()
    return df.set_index("filename")


def load_outputs():
    by_image = {}
    with open(OUTPUTS_PATH) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            by_image.setdefault(rec["filename"], {})[rec["prompt_id"]] = rec["response"]
    return by_image


def load_overrides():
    if not os.path.exists(REVIEW_PATH):
        return {}
    old = pd.read_excel(REVIEW_PATH, sheet_name="review")
    keep = {}
    for _, r in old.iterrows():
        o = {}
        for col in ("fp_override", "fu_override"):
            v = r.get(col)
            if isinstance(v, str) and v.strip():
                o[col] = v.strip()
        if o:
            keep[(r["filename"], r["attribute"])] = o
    return keep


def apply_override(raw):
    return None if raw.lower() in ("none", "no", "not mentioned", "no answer", "cannot tell") else raw


def build_review(truth, outputs, overrides):
    rows = []
    for fname, resp in outputs.items():
        if fname in EXCLUDE:
            continue
        if fname not in truth.index:
            print(f"WARNING: {fname} is in the outputs but not in the truth table; skipped")
            continue
        desc = resp.get("description", "")
        for attr in ATTRIBUTES:
            t = truth.loc[fname, attr]
            if pd.isna(t) or str(t).strip().upper() in ("", "NA"):
                continue  # not applicable for this garment (e.g. neckline on a cardigan)
            fu_text = resp.get(f"followup_{attr}", "")
            fp_val, fp_flag = extract(desc, attr, is_followup=False)
            fu_val, fu_flag = extract(fu_text, attr, is_followup=True)

            ov = overrides.get((fname, attr), {})
            fp_used = apply_override(ov["fp_override"]) if "fp_override" in ov else fp_val
            fu_used = apply_override(ov["fu_override"]) if "fu_override" in ov else fu_val

            fp_status = status(fp_used, t)
            fu_status = status(fu_used, t)
            if fu_status == "not mentioned":
                fu_status = "no answer"

            rows.append({
                "filename": fname,
                "attribute": attr,
                "truth": t,
                "fp_auto": fp_val or "",
                "fp_override": ov.get("fp_override", ""),
                "fp_status": fp_status,
                "followup_answer": fu_text,
                "fu_auto": fu_val or "",
                "fu_override": ov.get("fu_override", ""),
                "fu_status": fu_status,
                "needs_review": "yes" if (fp_flag or fu_flag) and not ov else "",
            })
    return pd.DataFrame(rows)


def pct(num, den):
    return f"{num}/{den} ({num / den:.0%})" if den else "–"


def summarize(review):
    out = []
    groups = [(a, review[review.attribute == a]) for a in ATTRIBUTES] + [("ALL", review)]
    for attr, g in groups:
        fp_mentioned = g[g.fp_status != "not mentioned"]
        fp_correct = g[g.fp_status == "correct"]
        fu_answered = g[g.fu_status != "no answer"]
        missing = g[g.fp_status == "not mentioned"]
        recovered = missing[missing.fu_status == "correct"]
        flipped = fp_correct[fp_correct.fu_status == "wrong"]
        out.append({
            "attribute": attr,
            "n": len(g),
            "first-pass coverage (mentioned)": pct(len(fp_mentioned), len(g)),
            "first-pass accuracy (of mentioned)": pct(len(fp_correct), len(fp_mentioned)),
            "follow-up answer rate": pct(len(fu_answered), len(g)),
            "follow-up accuracy (of answered)": pct((fu_answered.fu_status == "correct").sum(), len(fu_answered)),
            "recoverability: missing -> correct after follow-up": pct(len(recovered), len(missing)),
            "reliability: first-pass correct -> follow-up wrong": pct(len(flipped), len(fp_correct)),
        })
    return pd.DataFrame(out)


def main():
    for p in (TRUTH_PATH, OUTPUTS_PATH):
        if not os.path.exists(p):
            sys.exit(f"Can't find {p}. Run this from inside spec-project-2026/ "
                     f"and put the Colab output at {OUTPUTS_PATH}.")

    truth = load_truth()
    outputs = load_outputs()
    overrides = load_overrides()
    review = build_review(truth, outputs, overrides)
    summary = summarize(review)
    descriptions = pd.DataFrame(
        [{"filename": f, "description": r.get("description", "")} for f, r in outputs.items()])

    os.makedirs(os.path.dirname(REVIEW_PATH), exist_ok=True)
    with pd.ExcelWriter(REVIEW_PATH, engine="openpyxl") as xw:
        review.to_excel(xw, sheet_name="review", index=False)
        summary.to_excel(xw, sheet_name="summary", index=False)
        descriptions.to_excel(xw, sheet_name="descriptions", index=False)
        ws = xw.sheets["review"]
        widths = {"A": 46, "B": 14, "C": 12, "D": 12, "E": 12, "F": 14, "G": 50, "H": 12, "I": 12, "J": 12, "K": 12}
        for col, w in widths.items():
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "C2"
        xw.sheets["descriptions"].column_dimensions["A"].width = 46
        xw.sheets["descriptions"].column_dimensions["B"].width = 120

    pd.set_option("display.width", 250, "display.max_columns", 20)
    for f, why in EXCLUDE.items():
        print(f"Excluded {f}: {why}")
    print(f"Scored {len(outputs) - len(EXCLUDE)} photos, {len(review)} attribute checks "
          f"({len(overrides)} manual overrides applied).\n")
    print(summary.to_string(index=False))
    print(f"\n{(review.needs_review == 'yes').sum()} rows flagged needs_review = yes.")
    print(f"Wrote {REVIEW_PATH}")


if __name__ == "__main__":
    main()
