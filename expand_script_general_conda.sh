#!/bin/bash

CONDA_BASE=$(conda info --base)
source "$CONDA_BASE/etc/profile.d/conda.sh"

# Activate your environment
conda activate mflux

# Default values
PROMPT="Extend the image beyond its boundaries using outpainting."
WIDTH=""
HEIGHT=""
IMAGE_PATHS=""
OUTPUT_BASE=""
USER_SEED=""
NUM_IMAGES=1

# Help function
show_help() {
    echo "Usage: $0 --width <width> --height <height> --image-paths <image_paths> --output <output_base> [--prompt <prompt>] [--seed <seed>] [--num_images <num>]"
    echo ""
    echo "Required parameters:"
    echo "  --width        Image width"
    echo "  --height       Image height"
    echo "  --image-paths   Path(s) to the base image(s)"
    echo "  --output       Base name for the output file (without extension)"
    echo ""
    echo "Optional parameters:"
    echo "  --prompt       Text prompt for image expansion/outpainting (default: \"Extend the image beyond its boundaries using outpainting.\")"
    echo "  --seed         Seed for generation (if omitted, a random 32-bit seed is used)"
    echo "  --num_images   Number of images to generate (default: 1)"
    echo "  --help         Show this help message"
    echo ""
    echo "Fixed parameters:"
    echo "  --model        mflux-community/qwen-image-edit-2511-mflux-bf16"
    echo "  --base-model   qwen-image-edit"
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
        --width)
            WIDTH="$2"
            shift 2
            ;;
        --height)
            HEIGHT="$2"
            shift 2
            ;;
        --image-paths)
            IMAGE_PATHS="$2"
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

# Check required parameters
if [[ -z "$WIDTH" || -z "$HEIGHT" || -z "$IMAGE_PATHS" || -z "$OUTPUT_BASE" ]]; then
    echo "Error: Missing required parameters."
    show_help
    conda deactivate
    exit 1
fi

# If a seed is specified don't allow multiple images
if [[ -n "$USER_SEED" && $NUM_IMAGES -gt 1 ]]; then
    echo "Error: Cannot specify both --seed and --num_images > 1 (it doesn't make sense if the images are all the same)."
    conda deactivate
    exit 1
fi

# Generate timestamp for filename
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Pre-padding step: Prepare the image with transparency
PREPARED_IMAGE="${OUTPUT_BASE}_prepared_${TIMESTAMP}.png"
echo "Preparing image for expansion (adding transparency)..."
python prepare_expansion.py --input "$IMAGE_PATHS" --output "$PREPARED_IMAGE" --width "$WIDTH" --height "$HEIGHT"

if [[ $? -ne 0 ]]; then
    echo "Error: Image preparation failed."
    conda deactivate
    exit 1
fi

for (( i=1; i<=$NUM_IMAGES; i++ )); do

    # Generate 32-bit random seed if not specified
    if [[ -n "$USER_SEED" ]]; then
        CURRENT_SEED="$USER_SEED"
    else
        # Use two RANDOMs and bit shifting to get a larger seed (approx 30 bits)
        CURRENT_SEED=$(( (RANDOM << 15) | RANDOM ))
    fi

    # Sequence number for filename
    if [[ $NUM_IMAGES -gt 1 ]]; then
        PADDING_LEN=${#NUM_IMAGES}
        SEQ_NUM=$(printf "_%0${PADDING_LEN}d" "$i")
    else
        SEQ_NUM=""
    fi

    # Construct final output filename
    # Structure: "${OUTPUT_BASE_NAME}${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"
    FINAL_OUTPUT="${OUTPUT_BASE}${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"

    echo "Expanding image $i of $NUM_IMAGES with seed $CURRENT_SEED..."
    mflux-generate-qwen-edit \
      --model "mflux-community/qwen-image-edit-2511-mflux-bf16" \
      --base-model "qwen-image-edit" \
      --image-paths "$PREPARED_IMAGE" \
      --prompt "$PROMPT" \
      --width "$WIDTH" \
      --height "$HEIGHT" \
      --seed "$CURRENT_SEED" \
      --steps 40 \
      --guidance 4 \
      --output "$FINAL_OUTPUT"
done

# Cleanup prepared image
rm "$PREPARED_IMAGE"
conda deactivate
