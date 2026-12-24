#!/bin/bash
mflux-generate-qwen-edit \
  --model mflux-community/qwen-image-edit-2511-mflux-bf16 \
  --base-model qwen-image-edit \
  --image-paths c88f12c3-6456-4496-b518-2c90785471ce_unfilled.png \
  --prompt "Extend the image beyond its boundaries using outpainting." \
  --width 1920 \
  --height 1080 \
  --seed 42 \
  --steps 40 \
  --guidance 4.0 \
  --output c88f12c3-6456-4496-b518-2c90785471ce_filled.png
