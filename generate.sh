mflux-generate-qwen \
  --model mflux-community/qwen-image-2512-mflux-bf16 \
  --base-model qwen-image \
  --prompt "A puffin standing on a cliff" \
  --width 1024 \
  --height 1024 \
  --seed 42 \
  --steps 50 \
  --guidance 4.0 \
  --output image.png

