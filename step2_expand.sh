#!/bin/bash

# Step 2: Expansion
# Usage: ./step2_expand.sh "path/to/image.png" [output_base]

INPUT_IMAGE="$1"
OUTPUT_BASE_OVERRIDE="$2"

if [[ -z "$INPUT_IMAGE" ]]; then
    echo "Usage: $0 <input_image> [output_base]"
    exit 1
fi

if [[ ! -f "$INPUT_IMAGE" ]]; then
    echo "Error: Input image file not found: $INPUT_IMAGE"
    exit 1
fi

# Expansion targets: "Label:Width:Height"
TARGETS=(
    "1080p:1920:1080"
    "desktop:1920:1200"
    "cellphone:1080:2340"
    "ipad_quarter:1834:1194"
)

echo "--- Processing Initial Image: $INPUT_IMAGE ---"

# Use override if provided, otherwise use input image base name
if [[ -n "$OUTPUT_BASE_OVERRIDE" ]]; then
    BASE="$OUTPUT_BASE_OVERRIDE"
else
    BASE="${INPUT_IMAGE%.*}"
fi

for TARGET in "${TARGETS[@]}"; do
    IFS=':' read -r LABEL T_WIDTH T_HEIGHT <<< "$TARGET"
    
    echo "  Expanding to $LABEL ($T_WIDTH x $T_HEIGHT) - 3 variations..."
    
    # We create a unique base name for this specific expansion target and initial image
    EXPAND_BASE="${BASE}_${LABEL}"
    
    # Call expansion script for 3 variations
    ./expand_script_general.sh --width "$T_WIDTH" --height "$T_HEIGHT" --image-paths "$INPUT_IMAGE" --output "$EXPAND_BASE" --num_images 3
done
