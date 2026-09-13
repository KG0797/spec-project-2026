"""
Randomly sample N unique clothing items (FRONT-VIEW photo only) of "tops"
from a local copy of the DeepFashion-MultiModal image folder, and save
them into a data/ folder.

DeepFashion filenames look like:
    WOMEN-Blouses_Shirts-id_00000123-03_4_full.jpg
    MEN-Denim-id_00000080-01_1_front.jpg

Breaking that down:
    GENDER   - MEN / WOMEN
    CATEGORY - Blouses_Shirts, Denim, Tees_Tanks, etc.
    id_XXXXXXXX - the base garment id
    -VV      - a variant/colorway number for that garment
    _N_view  - the specific photo (front/side/back/full/flat/additional)

Photos that share GENDER-CATEGORY-id_XXXXXXXX-VV are the SAME physical
garment/photoshoot, just different angles. We group on that key, keep
ONLY items that have a genuine "front" photo, and sample from those.
"""

import os
import re
import random
import shutil

# ---- CONFIG: edit these paths ----
IMAGE_DIR = "/Users/ericatang/Desktop/deepfashion_data/images"   # where your full downloaded DeepFashion images live
LABELED_FILE = "/Users/ericatang/Desktop/deepfashion_data/labels/shape/shape_anno_all.txt"
                                              # used to restrict sampling to photos that actually
                                              # have shape/fabric/pattern labels (only ~12,701 of the
                                              # 44,096 total images are covered)
OUTPUT_DIR = "data"                          # relative to wherever you run this script from
                                              # (run it from inside spec-project-2026/ so "data" lands in the repo)
N_SAMPLES = 60
SEED = 42  # set to None if you want a different random sample each run

# Category tokens (from the DeepFashion category list) that count as "tops".
# Double check these match what actually shows up in your IMAGE_DIR filenames.
TOP_CATEGORIES = {
    "Blouses_Shirts", "Tees_Tanks", "Sweaters", "Cardigans",
    "Sweatshirts_Hoodies", "Graphic_Tees", "Shirts_Polos", "Jackets_Vests",
}

FILENAME_RE = re.compile(
    r"^(?P<gender>MEN|WOMEN)-(?P<category>.+?)-id_(?P<id>\d+)-(?P<variant>\d+)_(?P<view>.+)\.jpg$"
)

def parse_filename(fname):
    m = FILENAME_RE.match(fname)
    if not m:
        return None
    d = m.groupdict()
    d["item_key"] = f"{d['gender']}-{d['category']}-id_{d['id']}-{d['variant']}"
    return d

def load_labeled_filenames(path):
    """Returns the set of filenames that have a row in shape_anno_all.txt
    (i.e. are part of the labeled full-body subset)."""
    labeled = set()
    with open(path, "r") as f:
        for line in f:
            parts = line.strip().split()
            if parts:
                labeled.add(parts[0])
    return labeled


def main():
    random.seed(SEED)

    labeled_filenames = load_labeled_filenames(LABELED_FILE)

    items = {}  # item_key -> list of filenames (different angles of same garment)
    for fname in os.listdir(IMAGE_DIR):
        if not fname.lower().endswith(".jpg"):
            continue
        parsed = parse_filename(fname)
        if parsed is None:
            continue
        if parsed["category"] not in TOP_CATEGORIES:
            continue
        items.setdefault(parsed["item_key"], []).append(fname)

    # Keep only items that have a "front" photo AND that photo is in the labeled subset
    front_only_items = {}
    for key, files in items.items():
        front_files = [
            f for f in files
            if re.search(r"_\d+_front\.jpg$", f) and f in labeled_filenames
        ]
        if front_files:
            front_only_items[key] = front_files

    print(f"Found {len(items)} unique top items total.")
    print(f"Of those, {len(front_only_items)} have a usable front-view photo.")

    if len(front_only_items) < N_SAMPLES:
        raise ValueError(
            f"Only {len(front_only_items)} items have a front photo, but {N_SAMPLES} requested. "
            "Either lower N_SAMPLES, or loosen TOP_CATEGORIES to include more items."
        )

    chosen_keys = random.sample(list(front_only_items.keys()), N_SAMPLES)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    chosen_files = []
    for key in chosen_keys:
        front_candidates = front_only_items[key]
        pick = random.choice(front_candidates) if len(front_candidates) > 1 else front_candidates[0]
        chosen_files.append(pick)
        shutil.copy(os.path.join(IMAGE_DIR, pick), os.path.join(OUTPUT_DIR, pick))

    print(f"Copied {len(chosen_files)} front-view photos into {OUTPUT_DIR}/")
    with open(os.path.join(OUTPUT_DIR, "sample_list.txt"), "w") as f:
        f.write("\n".join(sorted(chosen_files)))

if __name__ == "__main__":
    main()
