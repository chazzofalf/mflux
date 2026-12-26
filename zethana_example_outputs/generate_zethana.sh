#!/bin/bash
# Generate, expand, upscale and restyle the Zethana image with mflux_studio.
#
# Steps:
#   1. Dump the prompt to a Markdown file and generate 1 image from it
#      (mflux_studio --mode generate --num_images 1).
#   2. Expand that image to the monitor/desktop preset (monitor_laptop,
#      1664x928) -- 1 image, output base derived from the generated file
#      name with "_monitor_laptop" appended.
#   3. Upscale the expanded image 3x -- output name derived from the
#      expanded file name with "_3x" appended.
#   4. Apply every built-in style to the expanded image -- 1 image per
#      style, output base derived from the expanded file name with the
#      style name appended.
#   5. Apply every JSON style in $STYLE_EXAMPLES_DIR (default
#      ~/projs/mflux/style_examples) to the expanded image -- 1 image per
#      style, output base derived from the expanded file name with the
#      style's "name" appended.
#
# Usage: ./generate_zethana.sh [--output-dir DIR] [--help]
#
# Environment overrides:
#   OUTPUT_DIR          Where outputs are written (default: this script's
#                       directory).
#   STYLE_EXAMPLES_DIR  Directory of JSON styles for step 5
#                       (default: ~/projs/mflux/style_examples).
#   MFLUX_STUDIO        Path to the mflux_studio binary (default: found on
#                       PATH, falling back to
#                       ~/projs/mflux/.venv/bin/mflux_studio).
#   EXPAND_PRESET       Expand device preset (default: monitor_laptop).
#                       Valid: ipad, mac_book_pro, monitor_laptop, phone.
#
# Note: mflux_studio appends "_<timestamp>_<seed>.png" (and a sequence
# number when --num_images > 1) to the --output base, so each step
# discovers the exact file it just created by diffing a before/after
# snapshot of "<output base>_*.png" instead of guessing a filename.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="${OUTPUT_DIR:-$SCRIPT_DIR}"
STYLE_EXAMPLES_DIR="${STYLE_EXAMPLES_DIR:-$HOME/projs/mflux/style_examples}"
EXPAND_PRESET="${EXPAND_PRESET:-monitor_laptop}"
BASE_NAME="zethana"

# Built-in styles (mflux_studio --help / mflux_studio.styles.STYLES).
BUILTIN_STYLES=(
    ancient_carving
    anime
    currency
    gold_coin
    grayscale_photo
    illustration
    line_art
    photo
    pixar
    simpsons
    sketch
    stained_glass
)

show_help() {
    echo "Usage: $0 [--output-dir DIR] [--help]"
    echo
    echo "Generate, expand, upscale and restyle the Zethana image with mflux_studio."
    echo "  1. Dump the prompt to zethana_prompt.md, generate 1 image from it."
    echo "  2. Expand it to the monitor/desktop preset (monitor_laptop, 1664x928)."
    echo "  3. Upscale the expanded image 3x."
    echo "  4. Apply every built-in style to the expanded image."
    echo "  5. Apply every JSON style in \$STYLE_EXAMPLES_DIR to the expanded image."
    echo
    echo "Environment overrides:"
    echo "  OUTPUT_DIR          Output directory (default: this script's directory)."
    echo "  STYLE_EXAMPLES_DIR  JSON styles directory (default: ~/projs/mflux/style_examples)."
    echo "  MFLUX_STUDIO        Path to mflux_studio (default: PATH, else ~/projs/mflux/.venv/bin/mflux_studio)."
    echo "  EXPAND_PRESET       Expand preset (default: monitor_laptop)."
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --output-dir)
            [[ $# -ge 2 ]] || { echo "Error: --output-dir requires an argument." >&2; exit 1; }
            OUTPUT_DIR="$2"; shift 2 ;;
        -h|--help)
            show_help; exit 0 ;;
        *)
            echo "Error: unknown parameter: $1" >&2; show_help >&2; exit 1 ;;
    esac
done

PROMPT_FILE="$OUTPUT_DIR/zethana_prompt.md"

# --- Resolve the mflux_studio binary ---------------------------------------
if [[ -n "${MFLUX_STUDIO:-}" ]]; then
    :
elif command -v mflux_studio >/dev/null 2>&1; then
    MFLUX_STUDIO="$(command -v mflux_studio)"
elif [[ -x "$HOME/projs/mflux/.venv/bin/mflux_studio" ]]; then
    MFLUX_STUDIO="$HOME/projs/mflux/.venv/bin/mflux_studio"
else
    echo "Error: mflux_studio not found on PATH or at $HOME/projs/mflux/.venv/bin/mflux_studio." >&2
    exit 1
fi
[[ -x "$MFLUX_STUDIO" ]] || { echo "Error: mflux_studio is not executable: $MFLUX_STUDIO" >&2; exit 1; }

mkdir -p "$OUTPUT_DIR"
[[ -d "$STYLE_EXAMPLES_DIR" ]] || { echo "Error: style examples directory not found: $STYLE_EXAMPLES_DIR" >&2; exit 1; }
shopt -s nullglob
JSON_STYLES=("$STYLE_EXAMPLES_DIR"/*.json)
shopt -u nullglob
[[ ${#JSON_STYLES[@]} -gt 0 ]] || { echo "Error: no .json styles found in $STYLE_EXAMPLES_DIR" >&2; exit 1; }

# --- Helpers ---------------------------------------------------------------
# List "<output base>_*.png" files (sorted) into the given file.
snapshot() {
    local base="$1" list_file="$2" f
    : > "$list_file"
    for f in "${base}"_*.png; do
        [[ -e "$f" ]] && printf '%s\n' "$f" >> "$list_file"
    done
    LC_ALL=C sort -u -o "$list_file" "$list_file"
}

# Print the single file matching "<output base>_*.png" created since the
# snapshot in $1. Fails unless exactly one new file appeared.
find_new_file() {
    local before_file="$1" base="$2" after_file new_file
    after_file="$(mktemp)"
    snapshot "$base" "$after_file"
    LC_ALL=C comm -23 "$after_file" "$before_file" > "${after_file}.new"
    rm -f "$after_file"
    if [[ ! -s "${after_file}.new" ]]; then
        echo "Error: expected mflux_studio to create a new ${base}_*.png, but none appeared." >&2
        rm -f "${after_file}.new"; exit 1
    fi
    if [[ "$(wc -l < "${after_file}.new")" -ne 1 ]]; then
        echo "Error: expected exactly 1 new ${base}_*.png, found:" >&2
        cat "${after_file}.new" >&2
        rm -f "${after_file}.new"; exit 1
    fi
    new_file="$(cat "${after_file}.new")"
    rm -f "${after_file}.new"
    printf '%s\n' "$new_file"
}

# Style name from a JSON style file ("name" field; filename as fallback).
json_style_name() {
    local name=""
    if command -v python3 >/dev/null 2>&1; then
        name="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["name"])' "$1" 2>/dev/null || true)"
    fi
    if [[ -z "$name" ]]; then
        name="$(basename "$1" .json)"
    fi
    printf '%s\n' "$name"
}

# --- Step 1: dump prompt, generate 1 image --------------------------------
cat > "$PROMPT_FILE" <<'EOF'
A photo of Zethana, The Favored One, a 21-year-old woman possessing a captivating blend of global features. She has a rich, golden-olive complexion and high, sculpted cheekbones that define her refined and strong facial structure, characterized by a balanced, symmetrical profile. Her large, almond-shaped eyes are a mesmerizing iridescent amber-hazel, shimmering with an internal light, and she maintains a confident, serene expression with full, naturally shaped lips and a straight, elegant nose. Flowing raven black hair frames her face, complemented by a regal ruby crown with seven primary points, each branching into ten smaller obsidian spikes tipped in brilliant gold. Her attire consists of a lustrous black silk underlayer beneath a refracting diamond breastplate, with spiked pauldrons crafted from deep black quartz crystal. Her lower body is protected by overlapping skirted greaves of alternating polished amber and obsidian plates, paired with heavy plated ruby gauntlets and boots. Zethana gazes directly at the viewer while her right hand is raised, pointing toward the zenith with her index, middle, and ring fingers extended. She stands within a gargantuan circular city characterized by concentric canals and a massive seven-tiered megastructure at its center, where the highest tier is dominated by a monolithic hexagonal black quartz tower reaching seven miles high. In the distance, snow-capped mountains of equal height rise against a horizon filled with thick, oppressive black smoky clouds. The scene is set during a clear midday; the sun is positioned precisely so that the tip of the central tower appears to pierce the solar disk, creating a dramatic focal point of light. The image contains no recognizable text.
EOF
echo "--- Step 1: generate (prompt: $PROMPT_FILE) ---"
GENERATED_BASE="$OUTPUT_DIR/$BASE_NAME"
BEFORE="$(mktemp)"
snapshot "$GENERATED_BASE" "$BEFORE"
"$MFLUX_STUDIO" --mode generate --file "$PROMPT_FILE" --output "$GENERATED_BASE" --num_images 1
GENERATED_IMAGE="$(find_new_file "$BEFORE" "$GENERATED_BASE")"
rm -f "$BEFORE"
echo "Generated: $GENERATED_IMAGE"

# --- Step 2: expand to the monitor/desktop preset (1 image) ---------------
EXPANDED_BASE="${GENERATED_IMAGE%.png}_$EXPAND_PRESET"
echo "--- Step 2: expand $GENERATED_IMAGE -> preset $EXPAND_PRESET ---"
BEFORE="$(mktemp)"
snapshot "$EXPANDED_BASE" "$BEFORE"
"$MFLUX_STUDIO" --mode expand --device "$EXPAND_PRESET" --image-paths "$GENERATED_IMAGE" --output "$EXPANDED_BASE" --num_images 1
EXPANDED_IMAGE="$(find_new_file "$BEFORE" "$EXPANDED_BASE")"
rm -f "$BEFORE"
echo "Expanded: $EXPANDED_IMAGE"

# --- Step 3: upscale the expanded image 3x ---------------------------------
UPSCALED_IMAGE="${EXPANDED_IMAGE%.png}_3x.png"
echo "--- Step 3: upscale $EXPANDED_IMAGE -> $UPSCALED_IMAGE (3x) ---"
"$MFLUX_STUDIO" --mode upscale --image-path "$EXPANDED_IMAGE" --output "$UPSCALED_IMAGE" --3x
[[ -f "$UPSCALED_IMAGE" ]] || { echo "Error: upscale did not create $UPSCALED_IMAGE" >&2; exit 1; }
echo "Upscaled: $UPSCALED_IMAGE"

# --- Step 4: every built-in style on the expanded image --------------------
echo "--- Step 4: built-in styles (${#BUILTIN_STYLES[@]} styles) ---"
for style in "${BUILTIN_STYLES[@]}"; do
    STYLE_BASE="${EXPANDED_IMAGE%.png}_$style"
    echo "  Style: $style"
    BEFORE="$(mktemp)"
    snapshot "$STYLE_BASE" "$BEFORE"
    "$MFLUX_STUDIO" --mode style --style "$style" --image-path "$EXPANDED_IMAGE" --output "$STYLE_BASE" --num_images 1
    STYLED_IMAGE="$(find_new_file "$BEFORE" "$STYLE_BASE")"
    rm -f "$BEFORE"
    echo "  -> $STYLED_IMAGE"
done

# --- Step 5: every JSON style on the expanded image ------------------------
echo "--- Step 5: JSON styles from $STYLE_EXAMPLES_DIR (${#JSON_STYLES[@]} styles) ---"
for style_file in "${JSON_STYLES[@]}"; do
    style="$(json_style_name "$style_file")"
    STYLE_BASE="${EXPANDED_IMAGE%.png}_$style"
    echo "  Style: $style ($style_file)"
    BEFORE="$(mktemp)"
    snapshot "$STYLE_BASE" "$BEFORE"
    "$MFLUX_STUDIO" --mode style-json --style-file "$style_file" --image-path "$EXPANDED_IMAGE" --output "$STYLE_BASE" --num_images 1
    STYLED_IMAGE="$(find_new_file "$BEFORE" "$STYLE_BASE")"
    rm -f "$BEFORE"
    echo "  -> $STYLED_IMAGE"
done

echo "--- Done ---"
echo "Generated: $GENERATED_IMAGE"
echo "Expanded:  $EXPANDED_IMAGE"
echo "Upscaled:  $UPSCALED_IMAGE"
