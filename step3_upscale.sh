#!/bin/bash

# Step 3: Upscaling
# Usage: ./step3_upscale.sh "path/to/image.png" ["path/to/output.png"]

INPUT_FILE="$1"
OUTPUT_FILE="$2"

if [[ -z "$INPUT_FILE" ]]; then
    echo "Usage: $0 <input_file> [output_file]"
    exit 1
fi

if [[ ! -f "$INPUT_FILE" ]]; then
    echo "Error: Input image file not found: $INPUT_FILE"
    exit 1
fi

if [[ -n "$OUTPUT_FILE" ]]; then
    UPSCALED_FILE="$OUTPUT_FILE"
else
    # Define output name for upscaled image
    # E.g., BASE_#_TS_S_ipad_quarter_#_TS2_S2_upscaled.png
    UPSCALED_FILE="${INPUT_FILE%.*}_ipad.png"
fi

echo "--- Step 3: Upscaling Image ---"
echo "Upscaling $INPUT_FILE -> $UPSCALED_FILE"
./upscale.sh "$INPUT_FILE" "$UPSCALED_FILE"
