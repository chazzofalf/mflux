#!/bin/bash
mflux-generate-qwen-edit \
  --model mflux-community/qwen-image-edit-2511-mflux-bf16 \
  --base-model qwen-image-edit \
  --image-paths Zethana_Queen_of_the_Abyss_Black_Sun_Throne_2026-11-14T163313Z_filled_1080p.png \
  --prompt "Turn this concept art into a photorealistic photograph. Preserve the composition, subject, pose, and key design details. Use realistic materials, natural lighting, lifelike textures, and photographic depth of field." \
  --width 1920 \
  --height 1080 \
  --seed $RANDOM \
  --steps 40 \
  --guidance 4.0 \
  --output Zethana_Queen_of_the_Abyss_Black_Sun_Throne_2026-11-14T163313Z_photo_1080p.png
