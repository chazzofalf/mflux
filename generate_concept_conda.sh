#!/bin/bash

CONDA_BASE=$(conda info --base)
source "$CONDA_BASE/etc/profile.d/conda.sh"

# Activate your environment
conda activate mflux

# Fixed generation size: the concept is drawn out at a set resolution
WIDTH=1328
HEIGHT=1328

# Default values
PROMPT=""
OUTPUT_BASE=""
USER_SEED=""
NUM_IMAGES=1

# Help function
show_help() {
    echo "Usage: $0 --prompt <prompt> --output <output_base> [--seed <seed>] [--num_images <num>]"
    echo ""
    echo "Required parameters:"
    echo "  --file       File containing the concept/prompt for image generation"
    echo "  --prompt     Text prompt (the concept) for image generation"
    echo "  --output     Base name for the output file (without extension)"
    echo ""
    echo "Optional parameters:"
    echo "  --seed       Seed for generation (if omitted, a random 32-bit seed is used)"
    echo "  --num_images Number of images to generate (default: 1)"
    echo "  --help       Show this help message"
    echo ""
    echo "Fixed parameters:"
    echo "  --width      $WIDTH (set by the fixed resolution)"
    echo "  --height     $HEIGHT (set by the fixed resolution)"
    echo "  --model      mflux-community/qwen-image-2512-mflux-bf16"
    echo "  --base-model qwen-image"
    conda deactivate
    exit 0
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --prompt)
            PROMPT="$2"
            shift 2
            ;;
        --file)
            FILE="$2"
            shift 2
            ;;
        --output)
            OUTPUT_BASE="$2"
            shift 2
            ;;
        --seed)
            USER_SEED="$2"
            shift 2
            ;;
        --num_images)
            NUM_IMAGES="$2"
            shift 2
            ;;
        -h|--help)
            show_help
            ;;
        *)
            echo "Unknown parameter: $1"
            show_help
            exit 1
            ;;
    esac
done
if [[ ! -z "$FILE" ]] ; then
	PROMPT="$(cat "$FILE")"
fi
# Check required parameters (width/height are handled by the fixed resolution)
if [[ -z "$PROMPT" || -z "$OUTPUT_BASE" ]]; then
    echo "Error: Missing required parameters."
    show_help
    conda deactivate
    exit 1
fi

# Item 7: if a seed is specified don't allow multiple images
if [[ -n "$USER_SEED" && $NUM_IMAGES -gt 1 ]]; then
    echo "Error: Cannot specify both --seed and --num_images > 1 (it doesn't make sense if the images are all the same)."
    conda deactivate
    exit 1
fi

# Generate timestamp for filename (item 8)
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

for (( i=1; i<=$NUM_IMAGES; i++ )); do
    # Item 3: Generate 32-bit random seed if not specified
    if [[ -n "$USER_SEED" ]]; then
        CURRENT_SEED="$USER_SEED"
    else
        # Use two RANDOMs and bit shifting to get a larger seed (approx 30 bits)
        CURRENT_SEED=$(( (RANDOM << 15) | RANDOM ))
    fi

    # Sequence number for filename (item 6, 8)
    if [[ $NUM_IMAGES -gt 1 ]]; then
        PADDING_LEN=${#NUM_IMAGES}
        SEQ_NUM=$(printf "_%0${PADDING_LEN}d" "$i")
    else
        SEQ_NUM=""
    fi

    # Construct final output filename (item 8)
    # Structure: "${OUTPUT_BASE_NAME}_$(date +%Y%m%d_%H%M%S)_${SEED}_${SEQUENCE_NUMBER_IF_APPROPRIATE}"
    FINAL_OUTPUT="${OUTPUT_BASE}${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"

    echo "Generating image $i of $NUM_IMAGES at ${WIDTH}x${HEIGHT} with seed $CURRENT_SEED..."
    mflux-generate-qwen \
      --model "mflux-community/qwen-image-2512-mflux-bf16" \
      --base-model "qwen-image" \
      --prompt "$PROMPT" \
      --width "$WIDTH" \
      --height "$HEIGHT" \
      --seed "$CURRENT_SEED" \
      --steps 50 \
      --guidance 4.0 \
      --output "$FINAL_OUTPUT"
done

conda deactivate