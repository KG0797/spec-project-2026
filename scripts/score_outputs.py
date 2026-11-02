"""
Step 1 of the analysis: score every model answer against data/labels_final.csv.
Run from the repo root:  python scripts/score_outputs.py

Inputs   data/labels_final.csv, outputs/raw/llava_outputs.jsonl, outputs/raw/llava_tests.jsonl
Output   outputs/results/scored_rows.csv  (one row per photo x attribute)

Scoring is keyword matching plus the hand-reviewed corrections in DESC_OVERRIDES
and DESC_COLOR_OVERRIDES below. Each answer is correct, wrong, or none (no answer).
Color rule: an answer is correct if it names at least one top_color and every
color it names is in top_color or other_colors.
"""

import json
import os
import re

import pandas as pd

LABELS_PATH = "data/labels_final.csv"
RAW_PATHS = ["outputs/raw/llava_outputs.jsonl", "outputs/raw/llava_tests.jsonl"]
SCORED_PATH = "outputs/results/scored_rows.csv"

ATTRIBUTES = ["pattern", "color", "neckline", "sleeve_length", "material", "fit"]

# Hand-reviewed fixes to what keyword matching read from the first-pass description.
# Key = photo_id. None means the description did not state this attribute for the top.
DESC_OVERRIDES = {
    14: {"material": None},        # "leather" describes the pants
    16: {"material": None},        # "lace-up" is not a material claim
    19: {"material": None},        # "lace-up"
    35: {"material": None},        # "lace-up"
    44: {"material": None},        # "lace-up"
    38: {"pattern": None},         # "plaid" describes the skirt
    39: {"pattern": None},         # "plaid" describes the skirt
    4: {"pattern": "color block"}, # "a black top and a white bottom"
    7: {"pattern": "graphic"},     # "a pattern of elephants"
    48: {"pattern": "graphic"},    # "polka dot"
    11: {"neckline": "other: off the shoulder"},
}
# Colors of the top only, for descriptions that also name the color of other clothes.
DESC_COLOR_OVERRIDES = {12: {"blue"}, 14: {"white"}, 21: {"white"}}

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
        return "none"
    return "correct" if value.lower() == str(truth).lower() else "wrong"


def split_colors(text):
    return {c.strip() for c in str(text).split(",") if c.strip() and c.strip() != "nan"}


def named_colors(text):
    return {v for v in find_values(text, "color") if v != "multicolor"}


def color_status(names, top, other):
    if not names:
        return "none"
    return "correct" if names & top and names <= (top | other) else "wrong"


def score_followup(text, attribute, truth):
    """truth is a label, or (top colors, other colors) for color."""
    if attribute == "color":
        names = named_colors(text)
        if not names:
            return "none" if CANNOT_TELL.search(text or "") else "wrong"
        return color_status(names, *truth)
    return status(extract(text, attribute, True)[0], truth)


def load_labels():
    return pd.read_csv(LABELS_PATH)


def load_answers():
    """{filename: {prompt_id: answer}}. The latest answer wins, so descriptions use the "in detail" version."""
    answers = {}
    for path in RAW_PATHS:
        with open(path) as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    answers.setdefault(r["filename"], {})[r["prompt_id"]] = r["response"]
    return answers


def main():
    labels = load_labels()
    answers = load_answers()
    rows = []
    for _, r in labels[labels.excluded == "no"].iterrows():
        a = answers[r.filename]
        top, other = split_colors(r.top_color), split_colors(r.other_colors)
        for attr in ATTRIBUTES:
            if attr != "color" and pd.isna(r[attr]):
                continue  # not applicable, e.g. neckline on an open cardigan
            description = a["description"]
            if attr == "color":
                names = DESC_COLOR_OVERRIDES.get(r.photo_id, named_colors(description))
                desc_status, desc_value = color_status(names, top, other), ", ".join(sorted(names))
                truth, shown, followup = (top, other), f"{r.top_color} + {r.other_colors}", "color_final"
            else:
                value = extract(description, attr, False)[0]
                value = DESC_OVERRIDES.get(r.photo_id, {}).get(attr, value) if attr in DESC_OVERRIDES.get(r.photo_id, {}) else value
                desc_status, desc_value = status(value, r[attr]), value or ""
                truth, shown, followup = r[attr], r[attr], f"followup_{attr}"
            row = dict(photo_id=r.photo_id, filename=r.filename, attribute=attr, truth=shown,
                       description_value=desc_value, description_status=desc_status,
                       followup_answer=a[followup], followup_status=score_followup(a[followup], attr, truth),
                       memory_answer=a[f"memory_{attr}"], memory_status=score_followup(a[f"memory_{attr}"], attr, truth))
            if attr == "material":  # lenient variant: denim counts as cotton
                row["followup_lenient"] = "correct" if (extract(a[followup], attr, True)[0] == "denim" and r[attr] == "cotton") else row["followup_status"]
            rows.append(row)
    os.makedirs(os.path.dirname(SCORED_PATH), exist_ok=True)
    pd.DataFrame(rows).to_csv(SCORED_PATH, index=False)
    print(f"Scored {len(set(x['photo_id'] for x in rows))} photos, {len(rows)} attribute checks. Wrote {SCORED_PATH}")


if __name__ == "__main__":
    main()
