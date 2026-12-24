# mflux_studio

A pip-installable command-line tool that wraps the mflux image workflows:
generation from a prompt, expansion (outpainting) with device presets, and
upscaling with seedvr2-7b.

It is a Python conversion of `mflux_cli.sh`, combining the functionality of:

- `generate_concept_conda.sh` (`--mode generate`, fixed 1328x1328)
- `ipad.sh` (`--mode expand --device ipad`, 1472x1104)
- `mac_book_pro.sh` (`--mode expand --device mac_book_pro`, 1584x1056)
- `monitor_laptop_expand.sh` (`--mode expand --device monitor_laptop`, 1664x928)
- `phone_expand.sh` (`--mode expand --device phone`, 928x1664)
- `upscale_conda.sh` (`--mode upscale`, seedvr2-7b, 2x/3x)

## Installation

```bash
pip install .
# or, with uv (also installs into .venv):
uv sync
```

The tool shells out to the `mflux-generate-qwen`, `mflux-generate-qwen-edit`,
and `mflux-upscale-seedvr2` commands, so run it from an environment where
those are on your PATH (for example, with the `mflux` conda environment
active). If a command is missing, a friendly error is printed instead of a
raw traceback.

## Usage

```bash
mflux_studio --help
```

Entry points:

- `mflux_studio ...` — console script installed by pip/uv
- `python -m mflux_studio ...` — module entry point
- `./bin/mflux_studio ...` — launcher that also works straight from a source
  checkout without installing anything

### Generate

```bash
mflux_studio --mode generate --prompt "a watercolor fox" --output fox --num_images 3
mflux_studio --mode generate --file my_concept.md --output fox --seed 12345
```

### Expand (outpaint)

```bash
mflux_studio --mode expand --device ipad --image-paths input/photo.png --output expanded
```

Device presets: `ipad`, `mac_book_pro`, `monitor_laptop`, `phone`.

### Upscale

```bash
mflux_studio --mode upscale --image-path input/photo.png --output upscaled --3x
```

## Notes

- The legacy `mflux_cli.py` at the repository root remains as a thin shim for
  `python mflux_cli.py ...` usage; prefer the installed `mflux_studio` command.
- `prepare_expansion.py` is still used directly by the bash helper scripts at
  the repository root; the package ships its own copy for `--mode expand`.