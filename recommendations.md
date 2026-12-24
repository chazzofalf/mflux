# Model Recommendations

For `mflux-generate-qwen-edit` running **Qwen Image Edit 2511** (`--model qwen-image-edit-2511`), the **mflux CLI defaults** are:

| Parameter | Default | Notes |
|-----------|---------|-------|
| `--steps` | **20** | Same schedule as 2509 (per PR #844) |
| `--guidance` | **2.5** | Shared default for all qwen-edit variants |
| `--width` / `--height` | **Preserved from first input image** | Since v0.19.0; explicit values or `2x` opt into resizing |
| `--seed` | **42** | |

However, the **2511 checkpoint itself recommends** (per the [Qwen/Qwen-Image-Edit-2511](https://huggingface.co/Qwen/Qwen-Image-Edit-2511) card):

- **40 steps**
- **true_cfg_scale = 4.0** (i.e., `--guidance 4.0`)
- **guidance_scale = 1.0** (the internal distillation guidance, not exposed as a separate mflux flag)

The **mflux-server** registry uses the model-recommended settings (40 steps / guidance 4) for 2511 specifically, recognizing it differs from the 2509 defaults.

**TL;DR**: If you run the bare CLI command with no flags, you get 20 steps @ 2.5 guidance. For quality closer to the model's intent, explicitly pass `--steps 40 --guidance 4.0`. 

No — **Qwen-Image-2512** is a text-to-image model run via `mflux-generate-qwen`, not the edit command, and its defaults differ:

| Parameter | `mflux-generate-qwen` (2512) | `mflux-generate-qwen-edit` (2511) |
|-----------|------------------------------|-----------------------------------|
| CLI default steps | **25** (mflux-server registry) | 20 |
| CLI default guidance | **3.5** (text-to-image) | 2.5 (edit) |
| Model-recommended steps | **50** | 40 |
| Model-recommended guidance | **4.0** (true_cfg_scale) | 4.0 (true_cfg_scale) |

Key differences:

- **Guidance**: The text-to-image default is 3.5, not 2.5. The model card recommends 4.0.
- **Steps**: The model's own quick-start uses **50 steps** (vs. 40 for edits), and the mflux-server registry lists 25 as its operational default.
- **No reference images**: 2512 is prompt-only; there's no `--image-paths` equivalent.

So if you want quality close to the model's intent for 2512, pass `--steps 50 --guidance 4.0` explicitly.
