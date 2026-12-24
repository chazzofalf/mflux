#!/bin/bash

# Workflow script for image generation and expansion
# Usage: ./workflow_generate_expand.sh "prompt" "output_base"
# Usage: ./workflow_generate_expand.sh --file-prompt "path/to/prompt.txt" "output_base"

SIZE="1328x1328"

if [[ "$1" == "--file-prompt" ]]; then
    PROMPT_FILE="$2"
    OUTPUT_BASE="$3"
    
    if [[ -z "$PROMPT_FILE" || -z "$OUTPUT_BASE" ]]; then
        echo "Usage: $0 --file-prompt <prompt_file> <output_base>"
        exit 1
    fi
    
    if [[ ! -f "$PROMPT_FILE" ]]; then
        echo "Error: Prompt file not found: $PROMPT_FILE"
        exit 1
    fi
    
    PROMPT=$(cat "$PROMPT_FILE")
else
    PROMPT="$1"
    OUTPUT_BASE="$2"
    
    if [[ -z "$PROMPT" || -z "$OUTPUT_BASE" ]]; then
        echo "Usage: $0 <prompt> <output_base>"
        echo "Example: $0 \"A beautiful landscape\" \"my_image\""
        exit 1
    fi
fi

# Split size into width and height
WIDTH=$(echo "$SIZE" | cut -d'x' -f1)
HEIGHT=$(echo "$SIZE" | cut -d'x' -f2)

echo "--- Step 1: Initial Generation ---"
echo "Generating 7 initial variations of $SIZE..."
./generate_general.sh --prompt "$PROMPT" --width "$WIDTH" --height "$HEIGHT" --output "$OUTPUT_BASE" --num_images 7

# Find the generated files. 
# We look for files starting with OUTPUT_BASE and ending in .png, sorted by creation time (newest first)
# We take the 7 most recent.
GENERATED_FILES=$(ls ${OUTPUT_BASE}_*.png 2>/dev/null | tail -n 7)

if [[ -z "$GENERATED_FILES" ]]; then
    echo "Error: No initial images were found matching ${OUTPUT_BASE}_*.png"
    exit 1
fi

# Expansion targets: "Label:Width:Height"
TARGETS=(
    "1080p:1920:1080"
    "desktop:1920:1200"
    "cellphone:1080:2340"
    "ipad_quarter:1194:1834"
)

for IMG in $GENERATED_FILES; do
    echo "--- Processing Initial Image: $IMG ---"
    
    # Get base name without extension for expansion output
    IMG_BASE="${IMG%.*}"
    
    for TARGET in "${TARGETS[@]}"; do
        IFS=':' read -r LABEL T_WIDTH T_HEIGHT <<< "$TARGET"
        
        echo "  Expanding to $LABEL ($T_WIDTH x $T_HEIGHT) - 3 variations..."
        
        # We create a unique base name for this specific expansion target and initial image
        EXPAND_BASE="${IMG_BASE}_${LABEL}"
        
        # Call expansion script for 3 variations
        ./expand_script_general.sh --width "$T_WIDTH" --height "$T_HEIGHT" --image-paths "$IMG" --output "$EXPAND_BASE" --num_images 3
        
        # Find the resulting expanded files for this specific target and initial image
        # Since we just generated them, they should be the most recent files starting with EXPAND_BASE
        EXPANDED_FILES=$(ls ${EXPAND_BASE}_*.png 2>/dev/null | tail -n 3)
        
        # If it's the ipad_quarter target, upscale each of the resulting images
        if [[ "$LABEL" == "ipad_quarter" ]]; then
            echo "    Upscaling ipad_quarter results to full ipad size..."
            for EXP_FILE in $EXPANDED_FILES; do
                # Define output name for upscaled image
                # E.g., BASE_#_TS_S_ipad_quarter_#_TS2_S2_upscaled.png
                UPSCALED_FILE="${EXP_FILE%.*}_ipad.png"
                echo "      Upscaling $EXP_FILE -> $UPSCALED_FILE"
                ./upscale.sh "$EXP_FILE" "$UPSCALED_FILE"
            done
        fi
    done
done

echo "--- Workflow Complete ---"
