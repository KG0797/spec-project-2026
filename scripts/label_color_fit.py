"""
Walks through each row in data/attributes_updated.csv one photo at a time:
  1. Opens the photo in your default image viewer (Preview on Mac).
  2. Walks through EVERY auto-filled field -- category, layer_used,
     pattern, neckline, sleeve_length, material, has_layer_over_target --
     letting you confirm or correct each one against what you see.
  3. Prompts you to hand-label color and fit.
  4. Saves the CSV after every single photo, so nothing is lost if you
     stop partway through and come back later.

Run it from inside spec-project-2026/, and it'll pick up right where
you left off (skips rows that already have both color and fit filled in,
unless you pass --redo-all).
"""

import csv
import os
import subprocess
import sys

CSV_PATH = "data/attributes_updated.csv"  # working from your teammate's updated file
IMAGE_DIR = "/Users/ericatang/Desktop/deepfashion_data/images"  # match your setup

COLOR_OPTIONS = ["red", "orange", "yellow", "green", "blue", "purple",
                  "brown", "pink", "beige/tan", "black", "white", "gray",
                  "multicolor"]
FIT_OPTIONS = ["loose", "fitted", "unclear"]
LAYER_OPTIONS = ["upper", "outer"]
PATTERN_OPTIONS = ["floral", "graphic", "striped", "pure color", "lattice",
                    "other", "color block", "NA"]
NECKLINE_OPTIONS = ["V-shape", "square", "round", "standing", "lapel",
                     "suspenders", "NA"]
SLEEVE_OPTIONS = ["sleeveless", "short-sleeve", "medium-sleeve",
                   "long-sleeve", "not long-sleeve", "NA"]
MATERIAL_OPTIONS = ["denim", "cotton", "leather", "furry", "knitted",
                     "chiffon", "other", "NA"]
LAYER_OVER_OPTIONS = ["yes", "no"]


def open_image(path):
    if sys.platform == "darwin":
        subprocess.run(["open", path])
    elif sys.platform.startswith("linux"):
        subprocess.run(["xdg-open", path])
    elif sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore
    else:
        print(f"(Couldn't auto-open image; open it manually: {path})")


def prompt_choice_ci(label, options):
    """Case-insensitive version, but returns the option in its original casing."""
    lookup = {opt.lower(): opt for opt in options}
    print(f"{label} options: {', '.join(options)}")
    while True:
        val = input(f"{label}: ").strip().lower()
        if val in lookup:
            return lookup[val]
        print(f"  Please type one of: {', '.join(options)}")


def confirm_or_fix(row, field, options, corrections_log, field_label=None):
    """Shows the current value, asks if it's correct, lets you fix it if not.
    Logs the field name into corrections_log if it was changed."""
    label = field_label or field
    current = row.get(field, "")
    answer = input(f"  {label} = '{current}'  -- correct? [Y/n]: ").strip().lower()
    if answer == "n":
        new_val = prompt_choice_ci(f"Correct {label}", options)
        row[field] = new_val
        corrections_log.append(f"{field}: '{current}' -> '{new_val}'")
        return True  # changed
    return False  # unchanged


def load_rows():
    with open(CSV_PATH, newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fieldnames = list(reader.fieldnames)
    # Add the tracking column if it isn't already in the CSV
    if "fields_corrected" not in fieldnames:
        fieldnames.append("fields_corrected")
        for row in rows:
            row.setdefault("fields_corrected", "")
    return rows, fieldnames


def save_rows(rows, fieldnames):
    with open(CSV_PATH, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def label_one_photo(row):
    """Runs the full field-by-field QC + labeling flow for a single row, in place.
    Returns a list of human-readable strings describing what was corrected."""
    fname = row.get("filename", "")
    img_path = os.path.join(IMAGE_DIR, fname)

    if os.path.exists(img_path):
        open_image(img_path)
    else:
        print(f"  WARNING: image not found at {img_path}")

    print("Go through each field. Type 'n' if it's wrong, Enter/'y' if it's right.\n")

    corrections_log = []
    pattern_or_material_changed = False

    # category is free-typed since there's no fixed option list to validate against
    current_cat = row.get("category", "")
    cat_answer = input(f"  category = '{current_cat}'  -- correct? [Y/n]: ").strip().lower()
    if cat_answer == "n":
        new_cat = input("  Correct category: ").strip()
        row["category"] = new_cat
        corrections_log.append(f"category: '{current_cat}' -> '{new_cat}'")

    layer_changed = confirm_or_fix(row, "layer_used", LAYER_OPTIONS, corrections_log)
    if layer_changed:
        pattern_or_material_changed = True

    confirm_or_fix(row, "pattern", PATTERN_OPTIONS, corrections_log)
    confirm_or_fix(row, "neckline", NECKLINE_OPTIONS, corrections_log)
    confirm_or_fix(row, "sleeve_length", SLEEVE_OPTIONS, corrections_log)
    confirm_or_fix(row, "material", MATERIAL_OPTIONS, corrections_log)
    confirm_or_fix(row, "has_layer_over_target", LAYER_OVER_OPTIONS, corrections_log)

    if pattern_or_material_changed:
        print("  NOTE: you changed layer_used -- double check pattern/material above "
              "actually match the NEW layer (they were originally pulled for the old one).")

    print()
    print("  Color rule: pick the DOMINANT/base color (the one covering the most")
    print("  surface area), ignoring any print on top of it -- that's what 'pattern'")
    print("  is for. Only use 'multicolor' when no single color clearly dominates")
    print("  (e.g. an even color-block split, tie-dye).")
    row["color"] = prompt_choice_ci("Color", COLOR_OPTIONS)

    print()
    print("  Fit rule: 'fitted' = visibly follows the body's silhouette (waist/torso")
    print("  taper visible, sleeves close to the arm). 'loose' = visibly drapes away")
    print("  from the body (boxy, excess fabric, no visible taper). 'unclear' = reserve")
    print("  this for when the PHOTO prevents judgment -- hidden torso/waist, an open")
    print("  outer layer covering the drape, heavy bunching from pose, or no body")
    print("  reference (flat-lay/close-up) -- not just general uncertainty.")
    row["fit"] = prompt_choice_ci("Fit", FIT_OPTIONS)

    row["fields_corrected"] = "; ".join(corrections_log) if corrections_log else ""
    return corrections_log


def print_summary(row):
    print("\n  --- Summary for this photo ---")
    for field in ["category", "layer_used", "pattern", "neckline", "sleeve_length",
                  "material", "has_layer_over_target", "color", "fit"]:
        print(f"  {field}: {row.get(field, '')}")
    print()


def check_setup():
    """Fail fast with a clear message instead of a crash mid-session."""
    if not os.path.exists(CSV_PATH):
        print(f"ERROR: can't find {CSV_PATH}. Make sure you're running this from "
              f"inside the spec-project-2026 folder, and that the file exists there.")
        sys.exit(1)
    if not os.path.isdir(IMAGE_DIR):
        print(f"ERROR: IMAGE_DIR is set to '{IMAGE_DIR}', but that folder doesn't exist "
              f"on this machine. Edit IMAGE_DIR near the top of this script to match "
              f"where your images actually are, then run it again.")
        sys.exit(1)


def main():
    check_setup()
    redo_all = "--redo-all" in sys.argv
    rows, fieldnames = load_rows()

    todo = [r for r in rows if redo_all or not r.get("color") or not r.get("fit")]
    print(f"{len(todo)} of {len(rows)} photos still need labeling.\n")

    i = 0
    while i < len(todo):
        row = todo[i]
        print("=" * 60)
        print(f"[{i + 1}/{len(todo)}] {row.get('filename', '')}")

        while True:
            label_one_photo(row)
            print_summary(row)
            redo = input("Everything correct for THIS photo? [Y/n]: ").strip().lower()
            if redo != "n":
                break
            print("\nRe-doing this photo from the top...\n")
            fname_retry = row.get("filename", "")
            if os.path.exists(os.path.join(IMAGE_DIR, fname_retry)):
                open_image(os.path.join(IMAGE_DIR, fname_retry))

        save_rows(rows, fieldnames)
        print("  Saved.\n")

        nav = input("Press Enter for next photo, 'b' to go back and redo the "
                     "previous one, or 'q' to stop here: ").strip().lower()
        if nav == "q":
            print(f"Stopping. {len(todo) - i - 1} photos left for next time.")
            break
        elif nav == "b":
            if i == 0:
                print("Already at the first photo -- can't go back further.\n")
            else:
                i -= 1  # step back; the while loop will re-present this same photo
                continue
        i += 1

    print("Done for now.")

    corrected_rows = [r for r in rows if r.get("fields_corrected")]
    print(f"\n{len(corrected_rows)} of {len(rows)} total photos have at least one "
          f"corrected field so far. Details are in the 'fields_corrected' column "
          f"of {CSV_PATH}.")
    category_fixes = [r for r in corrected_rows if r["fields_corrected"].startswith("category:")
                       or "category:" in r["fields_corrected"]]
    if category_fixes:
        print(f"  Of those, {len(category_fixes)} had a corrected category label.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nStopped early (Ctrl+C). Don't worry -- your progress up through the "
              "last photo you finished was already saved. Just run the script again "
              "to pick up where you left off.")
        sys.exit(0)
