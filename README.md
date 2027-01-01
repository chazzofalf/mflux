# mflux

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](https://www.python.org/downloads/)

A collection of tools built around the mflux image-generation CLI (MLX, Apple
Silicon macOS), centred on **`mflux_studio`** — a pip-installable Python CLI
for generating, expanding (outpainting), restyling, and upscaling images.

The repository also contains the legacy Bash scripts that `mflux_studio`
replaces, a small Flask web UI for the generate → expand → upscale pipeline,
and standalone PDF-to-Markdown / OCR utilities.

> This is a personal workflow tool, distributed as source only — it is not
> published to PyPI. Install it from a clone of this repository (see
> [Installation](#installation)).

## Features

`mflux_studio` shells out to the underlying `mflux-*` commands, so model
loading, sampling, and output writing stay with mflux; the CLI adds fixed
per-workflow parameters, device presets, seed handling, and output naming.

| Mode | Command | What it does | Fixed parameters |
|---|---|---|---|
| `generate` | `mflux-generate-qwen` (or `mflux-generate-z-image` / `mflux-generate-z-image-turbo` with `--zImage`) | Generate from a prompt or prompt file | `qwen-image-2512`, 1328×1328 default or a device preset, 50 steps, guidance 4.0; with `--zImage`: `Tongyi-MAI/Z-Image`, 50 steps, guidance 4.0 (`Tongyi-MAI/Z-Image-Turbo` with `--turbo`: 9 steps, guidance 0.0) |
| `side-by-side` | `mflux-generate-qwen` + `mflux-generate-z-image-turbo` | Generate a square qwen-image-2512 turbo image and a square z-image turbo image from the same prompt/seed, stitched horizontally into one image | Both halves 1328×1328 (output 2656×1328); qwen turbo: 8 steps, guidance 1.0, Lightning LoRA; z-image turbo: 9 steps, guidance 0.0 |
| `expand` | `mflux-generate-qwen-edit` | Outpaint an image to a device preset (image first centred on a transparent canvas of the target size) | `qwen-image-edit-2511`, 40 steps, guidance 4 |
| `style` | `mflux-generate-qwen-edit` | Restyle an image in a built-in style, keeping the input's dimensions | `qwen-image-edit-2511`, 40 steps, guidance 4 |
| `style-markdown` | `mflux-generate-qwen-edit` | Restyle with a freeform style from a Markdown file, keeping the input's dimensions | `qwen-image-edit-2511`, 40 steps, guidance 4 |
| `style-json` | `mflux-generate-qwen-edit` | Restyle with a freeform style from a JSON file, keeping the input's dimensions | `qwen-image-edit-2511`, 40 steps, guidance 4 |
| `upscale` | `mflux-upscale-seedvr2` | Upscale 2× (default) or 3× with `--3x` | `seedvr2-7b`, softness 0.5 |

Named size presets, shared by `--mode generate` (optional; omit `--device`
for the default 1328×1328) and `--mode expand` (required):

| Device | Size |
|---|---|
| `square` | 1328×1328 (the original generate resolution) |
| `ipad` | 1472×1104 |
| `mac_book_pro` | 1584×1056 |
| `monitor_laptop` | 1664×928 |
| `phone` | 928×1664 |

Hyphenated / `macbook_*` spellings (`mac-book-pro`, `macbook_pro`,
`macbook-pro`, `monitor-laptop`) are also accepted as aliases.

`all` is a meta-preset for `--device`: `--device all` runs the mode once
per preset above, sequentially, in the order shown. `--num_images` is per
size (so `--device all --num_images 3` generates 5 × 3 = 15 images), and
output filenames include the device name
(`output_<device>_<seq>_<ts>_<seed>.png`) so the sizes don't collide. A
fixed `--seed` is reused across all sizes, making them directly
comparable. `all` is available for `generate` and `expand` only (the
style* modes keep the input image's size and `upscale` has no size
presets, so both reject it).

### Turbo (draft quality)

`--turbo` is available on `generate`, `expand`, and the `style*` (edit)
modes. It swaps the full-quality sampling settings for an 8-step
[Lightning](https://huggingface.co/lightx2v) distillation LoRA matched to
the base model — `Qwen-Image-2512-Lightning-8steps-V1.0-bf16` for
`generate`, `Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16` for the edit
modes — at 8 steps and guidance 1.0 (distilled LoRAs are trained for
guidance 1.0, not 4.0). The LoRA (~850 MB) is downloaded on first use.
Expect draft-quality output, roughly 5–6× faster than the full settings:

```bash
mflux_studio --mode generate --prompt "a watercolor fox" --output fox --turbo
mflux_studio --mode expand --device ipad --image-paths input/photo.png --output expanded --turbo
mflux_studio --mode style --style pixar --image-path input/photo.png --output styled --turbo
```

`--turbo` is not supported for `upscale`.

### Z-Image (`--zImage`)

`--mode generate --zImage` swaps the Qwen model for the
[Tongyi-MAI Z-Image](https://huggingface.co/Tongyi-MAI/Z-Image) family,
keeping the same sizes, seeds, and output naming:

```bash
mflux_studio --mode generate --prompt "a watercolor fox" --output fox --zImage
mflux_studio --mode generate --prompt "a watercolor fox" --output fox --zImage --turbo
```

Without `--turbo` it uses `Tongyi-MAI/Z-Image` via `mflux-generate-z-image`
(50 steps, guidance 4.0). With `--turbo` it uses
`Tongyi-MAI/Z-Image-Turbo` via `mflux-generate-z-image-turbo` (9 steps,
guidance 0.0 — the minimum; turbo is guidance-distilled, so no LoRA is
involved, unlike the Qwen `--turbo` Lightning LoRA above). `--zImage` is
`generate` only: Z-Image has no edit model, so `expand`, `style*`, and
`upscale` reject it.

### Side-by-side

`--mode side-by-side` generates the same prompt twice — a square
1328×1328 `qwen-image-2512` turbo image (left) and a square 1328×1328
`Tongyi-MAI/Z-Image-Turbo` image (right) — with the same seed, and
stitches them directly adjacent into a single 2656×1328 PNG:

```bash
mflux_studio --mode side-by-side --prompt "a watercolor fox" --output fox
mflux_studio --mode side-by-side --file my_concept.md --output fox --num_images 3
```

The output is named `<prefix>_side-by-side[_<seq>]_<YYYYMMDD_HHMMSS>_<seed>.png`
(the sequence appears only when `--num_images > 1`). The two half images
are temporary and are deleted after a successful stitch (if a generation
or the stitch fails, the pair is skipped and any halves already written
are kept for the stitch-failure case). Both turbo variants are baked in,
so `--turbo`, `--zImage`, and `--style` are rejected, and `--device`
accepts only `square` (or is omitted).

## Prerequisites

- **Apple Silicon macOS** (mflux/MLX)
- **Python 3.12+** (see `.python-version`)
- The mflux commands on your `PATH`:
  `mflux-generate-qwen`, `mflux-generate-qwen-edit`,
  `mflux-generate-z-image`, `mflux-generate-z-image-turbo` (for `--zImage`),
  and `mflux-upscale-seedvr2`. The original setup used a conda environment named
  `mflux`; `mflux_studio` does **not** activate conda itself, so run it with
  that environment active (or otherwise ensure the commands are resolvable).
  If a command is missing, the CLI prints a friendly error instead of a
  traceback.
- Only one Python dependency for the CLI itself: **Pillow**.

## Installation

```bash
git clone <repository-url>   # this repository is not published to PyPI
cd mflux

# With uv (recommended; creates .venv and installs the package editable):
uv sync

# Or with pip:
pip install .
```

Then use any of these entry points:

- `mflux_studio ...` — console script installed by pip/uv
- `python -m mflux_studio ...` — module entry point
- `./bin/mflux_studio ...` — launcher that works from a source checkout
  without installing anything
- `python mflux_cli.py ...` — legacy shim kept for backward compatibility;
  prefer `mflux_studio`

## Usage

```bash
mflux_studio --help
```

### Generate

```bash
mflux_studio --mode generate --prompt "a watercolor fox" --output fox --num_images 3
mflux_studio --mode generate --file my_concept.md --output fox --seed 12345
mflux_studio --mode generate --prompt "a watercolor fox" --device phone --output fox
mflux_studio --mode generate --prompt "a watercolor fox" --device all --output fox
```

`--device` selects one of the named size presets above (`square`, `ipad`,
`mac_book_pro`, `monitor_laptop`, `phone`) or `all` (every preset in
turn); without it, generate uses the default 1328×1328. `--file` reads the
whole prompt from a text file (handy for long concept specs such as those
in `all_example_prompts.md`). Default: 1 image, random seed.

### Expand (outpaint)

```bash
mflux_studio --mode expand --device ipad --image-paths input/photo.png --output expanded
mflux_studio --mode expand --device all --image-paths input/photo.png --output expanded
```

Defaults: 13 images, prompt
`Extend the image beyond its boundaries using outpainting.` (override with
`--prompt`). The input is first resized to fit the preset size and centred on
a transparent canvas (`mflux_studio.prepare_expansion`); the temporary
prepared image is deleted afterwards.

### Style

```bash
mflux_studio --mode style --style pixar --image-path input/photo.png --output styled
```

Styles: `ancient_carving`, `anime`, `currency`, `gold_coin`,
`grayscale_photo`, `illustration`, `line_art`, `photo`, `pixar`,
`simpsons`, `sketch`, `stained_glass`. Each style supplies a positive prompt
fragment and a negative prompt; the output keeps the input image's exact
width and height.

### Freeform styles (`style-markdown` / `style-json`)

Define a one-off style in a file instead of using a built-in name. The
loaded style is registered temporarily in the styles dictionary under the
name from the file, selected for the run, and removed afterwards:

```bash
mflux_studio --mode style-markdown --style-file my_style.md --image-path input/photo.png --output styled
mflux_studio --mode style-json --style-file my_style.json --image-path input/photo.png --output styled
```

(`--mode style --style-file <file>` works too, dispatching on the
`.md`/`.markdown`/`.json` extension.) Markdown format:

```markdown
# style_name
## Positive Prompt
```
The actual positive prompt
```
## Negative Prompt
```
The actual negative prompt
```
```

JSON format:

```json
{
    "name": "style_name",
    "positive_prompt": "The actual positive prompt",
    "negative": "The actual negative prompt"
}
```

Ready-made examples live in `style_examples/`, each in both formats
(`<name>.md` and `<name>.json` with identical prompts):
`watercolor_professional`, `oil_painting_van_gogh`, `nes_1980s_raster`,
`apple_ii_green_screen`, `aerial_flower_garden`, `crayon_child_drawing`,
`play_doh_sculpture`, `funko_pop_oil_painting`, `sky_cloud_drawing`, and
`chalk_sidewalk_drawing`. For example:

```bash
mflux_studio --mode style-markdown --style-file style_examples/watercolor_professional.md --image-path input/photo.png --output styled
mflux_studio --mode style-json --style-file style_examples/nes_1980s_raster.json --image-path input/photo.png --output styled
```

### Upscale

```bash
mflux_studio --mode upscale --image-path input/photo.png --output upscaled.png
mflux_studio --mode upscale --image-path input/photo.png --output upscaled.png --3x
```

Unlike the other modes, `--output` for upscale is passed through verbatim as
the output path (no timestamp/seed suffix is appended).

### Output naming and seeds

For `generate`, `expand`, and `style`, output files are named

```text
<output>[_<sequence>]_<YYYYMMDD_HHMMSS>_<seed>.png
```

where `<sequence>` appears only when more than one image is generated, and
`<seed>` is the given `--seed` or a freshly generated random seed. `--seed`
and `--num_images > 1` cannot be combined (all images would be identical),
so the CLI exits with an error in that case. `side-by-side` follows the
same pattern with `side-by-side` inserted after the prefix:
`<output>_side-by-side[_<sequence>]_<YYYYMMDD_HHMMSS>_<seed>.png`.

## Web UI (experimental)

`app.py` is a Flask app (`templates/index.html`) that runs the three-step
pipeline — generate (`step1_generate.sh`), expand (`step2_expand.sh`), and
upscale (`step3_upscale.sh`) — in background threads and streams progress
over server-sent events. Outputs land in `static/outputs/`.

```bash
pip install flask   # not declared in pyproject.toml or requirements.txt
python app.py       # http://localhost:5000
```

It drives the legacy Bash step scripts, not `mflux_studio`, and currently
hardcodes the author's `~/.local/bin` path and runs with `debug=True`, so
adjust it before using it on another machine.

## Legacy Bash scripts

The Python CLI was converted from `mflux_cli.sh`. The original scripts are
kept in the repository root, including conda variants (`*_conda.sh`, which
activate the `mflux` environment), device wrappers (`ipad.sh`,
`mac_book_pro.sh`, `monitor_laptop_expand.sh`, `phone_expand.sh`), the
`step1_*`/`step2_*`/`step3_*` pipeline scripts used by the web UI, and
one-off example invocations (`generate.sh`, `photo_script.sh`, …).
`prepare_expansion.py` at the root is still used directly by some of those
helpers; the package ships its own copy under `src/mflux_studio/`.

## PDF and OCR utilities

Standalone scripts for turning PDFs into Markdown, installed from
`requirements.txt` (plus the system binaries required by `pdf2image` and
`pytesseract`):

| Script | Purpose |
|---|---|
| `pdf_to_md.py` | Extract text from a PDF with `pdfplumber` |
| `extract_pdf_pages.py` | Rasterise PDF pages to JPEGs with `pdf2image` |
| `ocr_pages_to_text.py` | OCR page images to Markdown with `pytesseract` |
| `combine_pages.py` | Combine per-page Markdown files in natural (numeric) order |

## Project layout

```text
.
├── pyproject.toml            # mflux_studio package definition (uv_build)
├── src/mflux_studio/         # the CLI package
│   ├── __init__.py           # package marker, __version__, re-export of main
│   ├── cli.py                # argument parsing and the seven modes
│   ├── styles.py             # built-in styles and freeform style-file parsers
│   ├── prepare_expansion.py  # transparent-canvas pre-padding for --mode expand
│   ├── stitch.py             # horizontal stitching for --mode side-by-side
│   └── __main__.py           # python -m mflux_studio
├── bin/mflux_studio          # install-free launcher
├── mflux_cli.py              # backward-compatible shim
├── app.py / templates/       # Flask web UI
├── style_examples/           # freeform style examples, paired .md/.json files
├── tests/test_styles.py      # unittest suite for --mode style
├── *.sh                      # legacy Bash workflows
└── *.py (root)               # PDF/OCR utilities and root prepare_expansion.py
```

## Development

```bash
uv sync
uv run python -m unittest discover -s tests -v   # 105 tests, all using stdlib unittest
```

The test suite covers the style registry, the freeform Markdown/JSON style
parsers, the `generate` device-preset sizes (shared with `expand`), the
`style`/`style-markdown`/`style-json` modes, `--turbo`, `--zImage`, and
`side-by-side` (mocking the underlying `mflux-*` invocation); `pytest` is
not used. The package version is `0.1.0`.

## License

No `LICENSE` file is included in this repository, so no licence is granted
beyond the default copyright terms.
