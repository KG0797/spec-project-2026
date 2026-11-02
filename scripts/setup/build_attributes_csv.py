"""
For each photo in data/sample_list.txt, look up its row in the three
DeepFashion-MultiModal label files and pull out the 4 attributes we can
get automatically: pattern, neckline, sleeve length, material.
Leaves "color" and "fit" blank for hand-labeling.

Also flags photos where the TARGET garment has another layer sitting over
it (has_layer_over_target) as a caution: the shape file's sleeve_length/
neckline aren't split by layer, so on those rows they may describe the
layer covering your target garment rather than the target itself.
"""

import os
import csv
import re

# ---- CONFIG ----
LABELS_DIR = "/Users/ericatang/Desktop/deepfashion_data/labels"
SAMPLE_LIST = "data/sample_list.txt"     # the file the sampling script wrote
OUTPUT_CSV = "data/attributes.csv"

SHAPE_FILE = os.path.join(LABELS_DIR, "shape", "shape_anno_all.txt")
FABRIC_FILE = os.path.join(LABELS_DIR, "texture", "fabric_ann.txt")
PATTERN_FILE = os.path.join(LABELS_DIR, "texture", "pattern_ann.txt")

# Categories whose garment is the OUTER layer rather than the upper layer
OUTER_LAYER_CATEGORIES = {"Cardigans", "Jackets_Vests"}

SLEEVE_MAP = {0: "sleeveless", 1: "short-sleeve", 2: "medium-sleeve",
              3: "long-sleeve", 4: "not long-sleeve", 5: "NA"}
NECKLINE_MAP = {0: "V-shape", 1: "square", 2: "round", 3: "standing",
                4: "lapel", 5: "suspenders", 6: "NA"}
FABRIC_MAP = {0: "denim", 1: "cotton", 2: "leather", 3: "furry",
              4: "knitted", 5: "chiffon", 6: "other", 7: "NA"}
PATTERN_MAP = {0: "floral", 1: "graphic", 2: "striped", 3: "pure color",
               4: "lattice", 5: "other", 6: "color block", 7: "NA"}

FILENAME_RE = re.compile(r"^(?:MEN|WOMEN)-(?P<category>.+?)-id_\d+-\d+_")


def load_label_file(path):
    """Returns dict: filename -> list[int] of all values on that line."""
    lookup = {}
    with open(path, "r") as f:
        for line in f:
            parts = line.strip().split()
            if not parts:
                continue
            fname = parts[0]
            values = [int(v) for v in parts[1:]]
            lookup[fname] = values
    return lookup


def get_category(fname):
    m = FILENAME_RE.match(fname)
    return m.group("category") if m else None


def main():
    with open(SAMPLE_LIST) as f:
        sampled_files = [line.strip() for line in f if line.strip()]

    shape_lookup = load_label_file(SHAPE_FILE)
    fabric_lookup = load_label_file(FABRIC_FILE)
    pattern_lookup = load_label_file(PATTERN_FILE)

    rows = []
    missing = []
    for fname in sampled_files:
        category = get_category(fname)
        layer_idx = 2 if category in OUTER_LAYER_CATEGORIES else 0  # 0=upper, 2=outer

        if fname not in shape_lookup or fname not in fabric_lookup or fname not in pattern_lookup:
            missing.append(fname)
            continue

        shape_vals = shape_lookup[fname]
        fabric_vals = fabric_lookup[fname]
        pattern_vals = pattern_lookup[fname]

        sleeve_length = SLEEVE_MAP.get(shape_vals[0], "unknown")
        neckline = NECKLINE_MAP.get(shape_vals[9], "unknown")
        material = FABRIC_MAP.get(fabric_vals[layer_idx], "unknown")
        pattern = PATTERN_MAP.get(pattern_vals[layer_idx], "unknown")

        # Flag if the TARGET garment has another layer sitting over it.
        # (Only relevant when the target is the "upper" garment: if the
        # target itself is the "outer" garment, nothing sits over it by
        # definition, so this is always "no" in that case.)
        outer_fabric_val = fabric_vals[2]
        has_layer_over_target = "yes" if layer_idx == 0 and outer_fabric_val != 7 else "no"

        rows.append({
            "filename": fname,
            "category": category,
            "layer_used": "outer" if layer_idx == 2 else "upper",
            "pattern": pattern,
            "neckline": neckline,
            "sleeve_length": sleeve_length,
            "material": material,
            "has_layer_over_target": has_layer_over_target,
            "color": "",   # fill in by hand
            "fit": "",     # fill in by hand
        })

    os.makedirs(os.path.dirname(OUTPUT_CSV), exist_ok=True)
    with open(OUTPUT_CSV, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {OUTPUT_CSV}")
    if missing:
        print(f"WARNING: {len(missing)} sampled files had no matching label row:")
        for m in missing:
            print(f"  {m}")


if __name__ == "__main__":
    main()
