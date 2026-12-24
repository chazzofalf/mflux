#!/bin/bash

# mflux_cli.sh
# Master script that combines the functionality of:
#   * generate_concept_conda.sh    (--mode generate, fixed 1328x1328)
#   * ipad.sh                      (--mode expand --device ipad, 1472x1104)
#   * mac_book_pro.sh              (--mode expand --device mac_book_pro, 1584x1056)
#   * monitor_laptop_expand.sh     (--mode expand --device monitor_laptop, 1664x928)
#   * phone_expand.sh              (--mode expand --device phone, 928x1664)
#   * upscale_conda.sh             (--mode upscale, seedvr2-7b, 2x/3x)

# --- Conda setup (conda style, same as the conda scripts) ---
CONDA_BASE=$(conda info --base)
source "$CONDA_BASE/etc/profile.d/conda.sh"

# Activate your environment
conda activate mflux

# Resolve the directory of this script (used for helper scripts like prepare_expansion.py)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Fixed parameters ---
# Fixed generation size for --mode generate: the concept is drawn out at a set resolution
GEN_WIDTH=1328
GEN_HEIGHT=1328

# Device presets for --mode expand (from the device wrapper scripts)
IPAD_WIDTH=1472
IPAD_HEIGHT=1104
MAC_BOOK_PRO_WIDTH=1584
MAC_BOOK_PRO_HEIGHT=1056
MONITOR_LAPTOP_WIDTH=1664
MONITOR_LAPTOP_HEIGHT=928
PHONE_WIDTH=928
PHONE_HEIGHT=1664

# --- Default values ---
MODE=""
PROMPT=""
FILE=""
DEVICE=""
IMAGE_PATHS=""
IMAGE_PATH=""
OUTPUT_BASE=""
USER_SEED=""
NUM_IMAGES=""
RESOLUTION="2x"

# Help function
show_help() {
    echo "Usage: $0 --mode <generate|expand|upscale> [options]"
    echo ""
    echo "Modes (the commandline switch that chooses the behavior):"
    echo "  --mode generate    Generate a new image from a concept/prompt (fixed 1328x1328)"
    echo "  --mode expand      Expand/outpaint an existing image using a device preset"
    echo "  --mode upscale     Upscale an existing image (seedvr2-7b)"
    echo ""
    echo "Options for --mode generate:"
    echo "  --prompt           Text prompt (the concept) for image generation"
    echo "  --file             File containing the concept/prompt for image generation"
    echo "  --output           Base name for the output file (without extension)"
    echo "  --seed             Seed for generation (if omitted, a random 32-bit seed is used)"
    echo "  --num_images       Number of images to generate (default: 1)"
    echo ""
    echo "Options for --mode expand:"
    echo "  --device           Device preset: ipad, mac_book_pro, monitor_laptop, or phone"
    echo "  --image-paths      Path(s) to the base image(s)"
    echo "  --output           Base name for the output file (without extension)"
    echo "  --prompt           Text prompt for expansion (default: \"Extend the image beyond its boundaries using outpainting.\")"
    echo "  --seed             Seed for generation (if omitted, a random 32-bit seed is used)"
    echo "  --num_images       Number of images to generate (default: 13)"
    echo ""
    echo "Options for --mode upscale:"
    echo "  --image-path       Path to the image to upscale"
    echo "  --output           Path for the upscaled output image"
    echo "  --3x               Switch to 3x upscaling (default is 2x)"
    echo ""
    echo "Other:"
    echo "  --help             Show this help message"
    echo ""
    echo "Fixed parameters:"
    echo "  generate:          --width $GEN_WIDTH --height $GEN_HEIGHT"
    echo "                     --model mflux-community/qwen-image-2512-mflux-bf16"
    echo "                     --base-model qwen-image --steps 50 --guidance 4.0"
    echo "  expand:            --model mflux-community/qwen-image-edit-2511-mflux-bf16"
    echo "                     --base-model qwen-image-edit --steps 40 --guidance 4"
    echo "                     device presets:"
    echo "                       ipad            ${IPAD_WIDTH}x${IPAD_HEIGHT}"
    echo "                       mac_book_pro    ${MAC_BOOK_PRO_WIDTH}x${MAC_BOOK_PRO_HEIGHT}"
    echo "                       monitor_laptop  ${MONITOR_LAPTOP_WIDTH}x${MONITOR_LAPTOP_HEIGHT}"
    echo "                       phone           ${PHONE_WIDTH}x${PHONE_HEIGHT}"
    echo "  upscale:           --resolution 2x (default) or 3x (with --3x)"
    echo "                     --softness 0.5 --model seedvr2-7b"
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --mode)
            MODE="$2"
            shift 2
            ;;
        --prompt)
            PROMPT="$2"
            shift 2
            ;;
        --file)
            FILE="$2"
            shift 2
            ;;
        --device)
            DEVICE="$2"
            shift 2
            ;;
        --image-paths)
            IMAGE_PATHS="$2"
            shift 2
            ;;
        --image-path)
            IMAGE_PATH="$2"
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
        --3x)
            RESOLUTION="3x"
            shift
            ;;
        -h|--help)
            show_help
            conda deactivate
            exit 0
            ;;
        *)
            echo "Unknown parameter: $1"
            show_help
            conda deactivate
            exit 1
            ;;
    esac
done

# The mode is the commandline switch that chooses the behavior
if [[ -z "$MODE" ]]; then
    echo "Error: No mode selected."
    show_help
    conda deactivate
    exit 1
fi

case "$MODE" in
    generate)
        if [[ -n "$FILE" ]] ; then
            PROMPT="$(cat "$FILE")"
        fi

        # Check required parameters (width/height are handled by the fixed resolution)
        if [[ -z "$PROMPT" || -z "$OUTPUT_BASE" ]]; then
            echo "Error: Missing required parameters."
            show_help
            conda deactivate
            exit 1
        fi

        # Default number of images
        if [[ -z "$NUM_IMAGES" ]]; then
            NUM_IMAGES=1
        fi

        # If a seed is specified don't allow multiple images
        if [[ -n "$USER_SEED" && $NUM_IMAGES -gt 1 ]]; then
            echo "Error: Cannot specify both --seed and --num_images > 1 (it doesn't make sense if the images are all the same)."
            conda deactivate
            exit 1
        fi

        WIDTH=$GEN_WIDTH
        HEIGHT=$GEN_HEIGHT

        # Generate timestamp for filename
        TIMESTAMP=$(date +%Y%m%d_%H%M%S)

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
            # Structure: "${OUTPUT_BASE}${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"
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
        ;;
    expand)
        # The device preset chooses the fixed width/height
        case "$DEVICE" in
            ipad)
                WIDTH=$IPAD_WIDTH
                HEIGHT=$IPAD_HEIGHT
                ;;
            mac_book_pro|mac-book-pro|macbook_pro|macbook-pro)
                WIDTH=$MAC_BOOK_PRO_WIDTH
                HEIGHT=$MAC_BOOK_PRO_HEIGHT
                ;;
            monitor_laptop|monitor-laptop)
                WIDTH=$MONITOR_LAPTOP_WIDTH
                HEIGHT=$MONITOR_LAPTOP_HEIGHT
                ;;
            phone)
                WIDTH=$PHONE_WIDTH
                HEIGHT=$PHONE_HEIGHT
                ;;
            *)
                echo "Error: --device is required for --mode expand (ipad, mac_book_pro, monitor_laptop, or phone)."
                show_help
                conda deactivate
                exit 1
                ;;
        esac

        # Check required parameters
        if [[ -z "$IMAGE_PATHS" || -z "$OUTPUT_BASE" ]]; then
            echo "Error: Missing required parameters."
            show_help
            conda deactivate
            exit 1
        fi

        # Defaults taken from the device wrapper scripts
        if [[ -z "$NUM_IMAGES" ]]; then
            NUM_IMAGES=13
        fi
        if [[ -z "$PROMPT" ]]; then
            PROMPT="Extend the image beyond its boundaries using outpainting."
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
        python "$SCRIPT_DIR/prepare_expansion.py" --input "$IMAGE_PATHS" --output "$PREPARED_IMAGE" --width "$WIDTH" --height "$HEIGHT"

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
            # Structure: "${OUTPUT_BASE}${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"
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
        ;;
    upscale)
        # Check required parameters (also catches empty values)
        if [[ -z "$IMAGE_PATH" || -z "$OUTPUT_BASE" ]]; then
            echo "Error: Missing required parameters (--image-path and --output are required)."
            show_help
            conda deactivate
            exit 1
        fi

        echo "Upscaling image with ${RESOLUTION} resolution..."
        mflux-upscale-seedvr2 \
          --image-path "$IMAGE_PATH" \
          --resolution "$RESOLUTION" \
          --softness 0.5 \
          --model seedvr2-7b \
          --output "$OUTPUT_BASE"
        ;;
    *)
        echo "Unknown mode: $MODE"
        show_help
        conda deactivate
        exit 1
        ;;
esac

conda deactivate