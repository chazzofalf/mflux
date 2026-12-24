#!/bin/bash

CONDA_BASE=$(conda info --base)
source "$CONDA_BASE/etc/profile.d/conda.sh"

# Activate your environment
conda activate mflux

# Default values
IMAGE_PATH=""
OUTPUT=""
RESOLUTION="2x"

# Help function
show_help() {
    echo "Usage: $0 --image-path <image_path> --output <output> [--3x]"
    echo ""
    echo "Required parameters:"
    echo "  --image-path    Path to the image to upscale"
    echo "  --output        Path for the upscaled output image"
    echo ""
    echo "Optional parameters:"
    echo "  --3x            Switch to 3x upscaling (upscale3x.sh behavior);"
    echo "                  default is 2x (upscale.sh behavior)"
    echo "  --help          Show this help message"
    echo ""
    echo "Fixed parameters:"
    echo "  --resolution    2x (default) or 3x (with --3x)"
    echo "  --softness      0.5"
    echo "  --model         seedvr2-7b"
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --image-path)
            IMAGE_PATH="$2"
            shift 2
            ;;
        --output)
            OUTPUT="$2"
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
            echo "Error: Unknown or invalid parameter: $1"
            show_help
            conda deactivate
            exit 1
            ;;
    esac
done

# Check required parameters (also catches empty values)
if [[ -z "$IMAGE_PATH" || -z "$OUTPUT" ]]; then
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
  --output "$OUTPUT"

conda deactivate