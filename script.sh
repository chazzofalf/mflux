#!/bin/bash
mflux-generate-qwen-edit \
  --model mflux-community/qwen-image-edit-2511-mflux-q5 \
  --base-model qwen-image-edit \
  --image-paths input.png \
  --prompt "A puffin standing on a cliff" \
  --width 1024 \
  --height 1024 \
  --seed 42 \
  --steps 40 \
  --guidance 4.0 \
  --output image.png
