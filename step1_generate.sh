#!/bin/bash

# Step 1: Initial Generation
# Usage: ./step1_generate.sh "prompt" "output_base"
# Usage: ./step1_generate.sh --file-prompt "path/to/prompt.txt" "output_base"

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

WIDTH=$(echo "$SIZE" | cut -d'x' -f1)
HEIGHT=$(echo "$SIZE" | cut -d'x' -f2)

echo "--- Step 1: Initial Generation ---"
echo "Generating 7 initial variations of $SIZE..."
./generate_general.sh --prompt "$PROMPT" --width "$WIDTH" --height "$HEIGHT" --output "$OUTPUT_BASE" --num_images 7
