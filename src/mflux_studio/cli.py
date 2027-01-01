"""
mflux_studio.cli

The ``mflux_studio`` command-line interface (converted from ``mflux_cli.py``).

Master script that combines the functionality of:
  * generate_concept_conda.sh    (--mode generate, default 1328x1328, or a
                                  --device preset: ipad, mac_book_pro,
                                  monitor_laptop, or phone)
  * ipad.sh                      (--mode expand --device ipad, 1472x1104)
  * mac_book_pro.sh              (--mode expand --device mac_book_pro, 1584x1056)
  * monitor_laptop_expand.sh     (--mode expand --device monitor_laptop, 1664x928)
  * phone_expand.sh              (--mode expand --device phone, 928x1664)
  * upscale_conda.sh             (--mode upscale, seedvr2-7b, 2x/3x)
  * (new)                        (--mode style, qwen-image-edit restyle at
                                  the input image's original size)
  * (new)                        (--mode style-markdown / style-json,
                                  freeform style from a Markdown/JSON file)
  * (new)                        (--mode generate --zImage, Tongyi-MAI/Z-Image;
                                  --turbo selects Tongyi-MAI/Z-Image-Turbo)
  * (new)                        (--mode side-by-side, square qwen-image-2512
                                  turbo and square z-image turbo, stitched
                                  horizontally into one image)

Note on the conda setup
-----------------------
The original bash script ran ``conda activate mflux`` so that the
``mflux-generate-qwen``, ``mflux-generate-qwen-edit`` and
``mflux-upscale-seedvr2`` commands were available on the PATH.  This tool is
expected to be run from an environment where those commands are already
resolvable (for example, with the ``mflux`` conda environment active), so no
explicit activation step is needed here.  If a command is missing, a friendly
error is printed instead of a raw traceback.
"""

import os
import random
import subprocess
import sys
from datetime import datetime

from mflux_studio.stitch import stitch_side_by_side
from mflux_studio.styles import (
    build_prompt,
    get_style,
    load_style_file,
    parse_json_style,
    parse_markdown_style,
    style_names,
    temporary_style,
)

# --- Fixed parameters ---
# Default generation size for --mode generate when no --device preset is
# given: the concept is drawn out at a set resolution.
GEN_WIDTH = 1328
GEN_HEIGHT = 1328

# Named size presets, shared by --mode generate and --mode expand (the
# device presets are from the device wrapper scripts; ``square`` is the
# original --mode generate resolution).  --mode generate defaults to
# GEN_WIDTH x GEN_HEIGHT (i.e. ``square``) when no preset is given;
# --mode expand requires one.
DEVICE_PRESETS = {
    "square": (GEN_WIDTH, GEN_HEIGHT),
    "ipad": (1472, 1104),
    "mac_book_pro": (1584, 1056),
    "monitor_laptop": (1664, 928),
    "phone": (928, 1664),
}

# Accepted spellings for the preset names above.
DEVICE_ALIASES = {
    "mac-book-pro": "mac_book_pro",
    "macbook_pro": "mac_book_pro",
    "macbook-pro": "mac_book_pro",
    "monitor-laptop": "monitor_laptop",
}

# Meta-value for --device: run the mode once per preset above, sequentially,
# in definition order.  --num_images is per size (so --device all with
# --num_images 3 generates 5 x 3 = 15 images), and the output filename
# includes the device name (output_<device>_<seq>_<ts>_<seed>.png) so the
# sizes don't collide.  Available for --mode generate and --mode expand
# only (the style* modes keep the input image's size and upscale has no
# size presets).
ALL_DEVICE = "all"

# Default expansion prompt (taken from the device wrapper scripts).
DEFAULT_EXPAND_PROMPT = "Extend the image beyond its boundaries using outpainting."

# Seed conflict error message (shared by generate and expand modes).
SEED_CONFLICT_ERROR = (
    "Error: Cannot specify both --seed and --num_images > 1 "
    "(it doesn't make sense if the images are all the same)."
)

# Turbo (draft) mode: --turbo swaps the full-quality sampling settings for
# an 8-step Lightning distillation LoRA matched to the base model in use
# (qwen-image-2512 for --mode generate, qwen-image-edit-2511 for the edit
# modes).  The LoRAs are referenced in mflux's ``repo:filename`` collection
# format (see ``--lora`` in the mflux help); the bf16 files match the bf16
# base models above.  A distilled LoRA is trained for 8 steps at guidance
# (true_cfg_scale) 1.0, so the usual guidance 4.0/4 must not be kept.
# Output is draft quality: fast iteration, not final artwork.
TURBO_STEPS = "8"
TURBO_GUIDANCE = "1.0"
TURBO_LORAS = {
    "generate": "lightx2v/Qwen-Image-2512-Lightning:"
                "Qwen-Image-2512-Lightning-8steps-V1.0-bf16.safetensors",
    "edit": "lightx2v/Qwen-Image-Edit-2511-Lightning:"
            "Qwen-Image-Edit-2511-Lightning-8steps-V1.0-bf16.safetensors",
}

# Z-Image (Tongyi-MAI) text-to-image family, --mode generate only.
# --zImage selects Tongyi-MAI/Z-Image (50 steps, guidance 4.0) via
# mflux-generate-z-image; adding --turbo selects the distilled
# Tongyi-MAI/Z-Image-Turbo (9 steps) via mflux-generate-z-image-turbo.
# Turbo is guidance-distilled -- mflux forces its guidance to 0.0, so the
# minimum 0.0 is passed and no LoRA is used (unlike the Qwen --turbo
# Lightning LoRA above).  There is no Z-Image edit variant, so
# expand/style* and upscale reject --zImage.
ZIMAGE_VARIANTS = {
    "base": {
        "command": "mflux-generate-z-image",
        "model": "Tongyi-MAI/Z-Image",
        "base_model": "z-image",
        "steps": "50",
        "guidance": "4.0",
    },
    "turbo": {
        "command": "mflux-generate-z-image-turbo",
        "model": "Tongyi-MAI/Z-Image-Turbo",
        "base_model": "z-image-turbo",
        "steps": "9",
        "guidance": "0.0",
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
class _MissingCommandResult:
    """Stand-in for a CompletedProcess when the executable is not found.

    Mirrors the bash behaviour where a missing command prints an error and the
    script continues (the shell has no ``set -e``), reporting exit code 127.
    """

    def __init__(self):
        self.returncode = 127


def run_command(cmd):
    """Run a command, returning a result with a ``returncode`` attribute.

    If the executable cannot be found, print a helpful message and return a
    result with returncode 127 (instead of raising), so the script keeps going
    like the original bash script does.
    """
    try:
        return subprocess.run(cmd)
    except FileNotFoundError:
        print(f"Error: command not found: {cmd[0]}")
        print("Make sure the mflux environment is activated and on your PATH.")
        return _MissingCommandResult()


def random_seed():
    """Generate a random seed the way the bash script does.

    The bash script used two ``$RANDOM`` values (each 0..32767) and combined
    them with a bit shift to obtain a larger (~30 bit) seed:
    ``$(( (RANDOM << 15) | RANDOM ))``.
    """
    return (random.randrange(0, 32768) << 15) | random.randrange(0, 32768)


def timestamp():
    """Return the current timestamp formatted like ``date +%Y%m%d_%H%M%S``."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def sequence_number(index, num_images_str, num_images):
    """Build the ``_%0Nd`` sequence suffix used in the output filename.

    Returns an empty string when only a single image is generated.  The
    padding length is derived from the length of the ``--num_images`` string,
    exactly like ``PADDING_LEN=${#NUM_IMAGES}`` in the bash script.
    """
    if num_images > 1:
        padding_len = len(num_images_str)
        return f"_{index:0{padding_len}d}"
    return ""


def program_name():
    """Return a friendly invocation name for the usage line.

    Uses the base name of the invoked script (``mflux_studio``), and reports
    ``python -m mflux_studio`` when the package was started as a module
    (where ``sys.argv[0]`` is the path of ``__main__.py``).
    """
    prog = os.path.basename(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    if prog == "__main__.py":
        return "python -m mflux_studio"
    return prog or "mflux_studio"


def preset_names():
    """Return the canonical preset names, in definition order."""
    return ", ".join(DEVICE_PRESETS)


def lookup_device_preset(name):
    """Return the ``(width, height)`` for a preset name, or ``None``.

    Accepts the canonical names in :data:`DEVICE_PRESETS` as well as the
    hyphenated / ``macbook_*`` spellings in :data:`DEVICE_ALIASES`.
    """
    if not name:
        return None
    return DEVICE_PRESETS.get(DEVICE_ALIASES.get(name, name))


def resolve_device_sizes(device):
    """Return the list of ``(name, (width, height))`` sizes for a device.

    ``"all"`` expands to every preset in :data:`DEVICE_PRESETS` (in
    definition order); any other name resolves to a single entry (or ``None``
    when the name is unknown).  An empty device yields ``None``.
    """
    if not device:
        return None
    if device == ALL_DEVICE:
        return list(DEVICE_PRESETS.items())
    size = lookup_device_preset(device)
    if size is None:
        return None
    return [(DEVICE_ALIASES.get(device, device), size)]


def opts_device(opts):
    """Return the preset requested via ``--device`` (or its aliases).

    ``--size`` and ``--preset`` are accepted as aliases for ``--device``.
    """
    return opts.get("device") or opts.get("size") or opts.get("preset") or ""


def show_help():
    """Print the usage/help message (mirrors the bash ``show_help``)."""
    prog = program_name()
    print(f"Usage: {prog} --mode <generate|expand|style|style-markdown|style-json|upscale|side-by-side> [options]")
    print("")
    print("Modes (the commandline switch that chooses the behavior):")
    print("  --mode generate       Generate a new image from a concept/prompt (default 1328x1328, or a device preset)")
    print("  --mode side-by-side   Generate a square qwen-image-2512 turbo image and a square")
    print("                        z-image turbo image from the same prompt, stitched side by side")
    print("  --mode expand         Expand/outpaint an existing image using a device preset")
    print("  --mode style          Restyle an existing image with a built-in style (same size as input)")
    print("  --mode style-markdown Restyle with a freeform style from a Markdown file (same size as input)")
    print("  --mode style-json     Restyle with a freeform style from a JSON file (same size as input)")
    print("  --mode upscale        Upscale an existing image (seedvr2-7b)")
    print("")
    print("Options for --mode generate:")
    print("  --prompt           Text prompt (the concept) for image generation")
    print("  --file             File containing the concept/prompt for image generation")
    print("  --device           Named size preset: " + preset_names()
          + ", or 'all' (run every preset in turn)"
          + f" (default: {GEN_WIDTH}x{GEN_HEIGHT})")
    print("  --output           Base name for the output file (without extension)")
    print("  --seed             Seed for generation (if omitted, a random 32-bit seed is used)")
    print("  --num_images       Number of images to generate (default: 1)")
    print("  --turbo            Draft quality: 8 steps with the Lightning LoRA (see Fixed parameters)")
    print("  --zImage           Use Tongyi-MAI/Z-Image instead of Qwen (50 steps,")
    print("                     guidance 4.0); with --turbo, use Tongyi-MAI/Z-Image-Turbo")
    print("                     instead (9 steps, guidance 0.0; see Fixed parameters)")
    print("")
    print("Options for --mode side-by-side:")
    print("  --prompt           Text prompt for both generations (qwen and z-image)")
    print("  --file             File containing the prompt for both generations")
    print("  --output           Base name for the output file (without extension)")
    print("  --seed             Seed for generation, used by both models (if omitted,")
    print("                     a random 32-bit seed is used)")
    print("  --num_images       Number of side-by-side images to generate (default: 1)")
    print("  --device           Only 'square' is accepted (the default size for this mode)")
    print("  --turbo / --zImage Not accepted (both halves are already turbo variants)")
    print("")
    print("Options for --mode expand:")
    print("  --device           Device preset: " + preset_names()
          + ", or 'all' (run every preset in turn)")
    print("  --image-paths      Path(s) to the base image(s)")
    print("  --output           Base name for the output file (without extension)")
    print("  --prompt           Text prompt for expansion (default: \"Extend the image beyond its boundaries using outpainting.\")")
    print("  --seed             Seed for generation (if omitted, a random 32-bit seed is used)")
    print("  --num_images       Number of images to generate (default: 13)")
    print("  --turbo            Draft quality: 8 steps with the Lightning LoRA (see Fixed parameters)")
    print("")
    print("Options for --mode style:")
    print("  --style            Artistic style to apply (required): " + ", ".join(style_names()))
    print("  --style-file       Freeform style file (.md/.markdown or .json) instead of --style")
    print("  --image-path       Path to the image to restyle")
    print("  --output           Base name for the output file (without extension)")
    print("  --seed             Seed for generation (if omitted, a random 32-bit seed is used)")
    print("  --num_images       Number of images to generate (default: 1)")
    print("  --turbo            Draft quality: 8 steps with the Lightning LoRA (see Fixed parameters)")
    print("")
    print("Options for --mode style-markdown / --mode style-json:")
    print("  --style-file       Path to a freeform style file (required; .md for")
    print("                     style-markdown, .json for style-json)")
    print("  --image-path       Path to the image to restyle")
    print("  --output           Base name for the output file (without extension)")
    print("  --seed             Seed for generation (if omitted, a random 32-bit seed is used)")
    print("  --num_images       Number of images to generate (default: 1)")
    print("  --turbo            Draft quality: 8 steps with the Lightning LoRA (see Fixed parameters)")
    print("  Freeform Markdown style file:")
    print("    # style_name")
    print("    ## Positive Prompt")
    print("    ```")
    print("    The actual positive prompt")
    print("    ```")
    print("    ## Negative Prompt")
    print("    ```")
    print("    The actual negative prompt")
    print("    ```")
    print("  Freeform JSON style file:")
    print('    {"name": "style_name", "positive_prompt": "The actual positive')
    print('     prompt", "negative": "The actual negative prompt"}')
    print("")
    print("Options for --mode upscale:")
    print("  --image-path       Path to the image to upscale")
    print("  --output           Path for the upscaled output image")
    print("  --3x               Switch to 3x upscaling (default is 2x)")
    print("")
    print("Other:")
    print("  --help             Show this help message")
    print("")
    print("Fixed parameters:")
    print(f"  generate:          --width {GEN_WIDTH} --height {GEN_HEIGHT} (default)")
    print("                     --model mflux-community/qwen-image-2512-mflux-bf16")
    print("                     --base-model qwen-image --steps 50 --guidance 4.0")
    print("                     device presets (--device, optional):")
    for name, (width, height) in DEVICE_PRESETS.items():
        print(f"                       {name:<16} {width}x{height}")
    print("  expand:            --model mflux-community/qwen-image-edit-2511-mflux-bf16")
    print("                     --base-model qwen-image-edit --steps 40 --guidance 4")
    print("                     device presets (--device, required):")
    for name, (width, height) in DEVICE_PRESETS.items():
        print(f"                       {name:<16} {width}x{height}")
    print("  all:               --device all (generate/expand only) runs the")
    print("                     mode once per preset above, in order;")
    print("                     --num_images is per size, and output filenames")
    print("                     include the device name:")
    print("                     output_<device>_<seq>_<ts>_<seed>.png")
    print("  upscale:           --resolution 2x (default) or 3x (with --3x)")
    print("                     --softness 0.5 --model seedvr2-7b")
    print("  style:             --model mflux-community/qwen-image-edit-2511-mflux-bf16")
    print("                     --base-model qwen-image-edit --steps 40 --guidance 4")
    print("                     --width/--height taken from the input image")
    print("  style-markdown /   same as style, but the style is loaded from a")
    print("  style-json:        --style-file and registered temporarily in the")
    print("                     styles dictionary for the run")
    print("  z-image:           --model Tongyi-MAI/Z-Image --base-model z-image")
    print("                     --steps 50 --guidance 4.0 (with --zImage)")
    print("  z-image-turbo:     --model Tongyi-MAI/Z-Image-Turbo")
    print("                     --base-model z-image-turbo --steps 9")
    print("                     --guidance 0.0 (with --zImage --turbo; guidance-")
    print("                     distilled, so the minimum 0.0 and no LoRA)")
    print("                     --zImage is --mode generate only (no Z-Image edit")
    print("                     model exists for expand/style*).")
    print("  turbo (--turbo):   draft quality for generate/expand/style*:")
    print("                     --steps 8 --guidance 1.0 with an 8-step Lightning")
    print("                     LoRA (bf16, downloaded on first use):")
    print("                       generate:  " + TURBO_LORAS["generate"])
    print("                       edit:      " + TURBO_LORAS["edit"])
    print("                     With --zImage, --turbo instead selects the")
    print("                     z-image-turbo variant above.")
    print("                     Not available for --mode upscale.")
    print("  side-by-side:      square (1328x1328) qwen-image-2512 turbo")
    print("                     (8 steps, guidance 1.0, Lightning LoRA) left of")
    print("                     z-image-turbo (9 steps, guidance 0.0), stitched")
    print("                     horizontally into one 2656x1328 PNG; the same")
    print("                     seed is used for both halves, and the temporary")
    print("                     half images are deleted after stitching")
    print("                     output_<seq> is inserted only for --num_images > 1:")
    print("                     output_side-by-side_<seq>_<ts>_<seed>.png")


def die(message=None, show_help_too=True):
    """Print an optional error message, optionally show help, then exit 1."""
    if message is not None:
        print(message)
    if show_help_too:
        show_help()
    sys.exit(1)


# ---------------------------------------------------------------------------
# Argument parsing (mirrors the bash while/case loop)
# ---------------------------------------------------------------------------
def parse_args(argv):
    opts = {
        "mode": "",
        "prompt": "",
        "file": "",
        "device": "",
        "size": "",
        "preset": "",
        "image_paths": "",
        "image_path": "",
        "output": "",
        "seed": "",
        "num_images": "",
        "style": "",
        "style_file": "",
        "resolution": "2x",
        "turbo": False,
        "z_image": False,
    }

    i = 0
    n = len(argv)
    while i < n:
        arg = argv[i]

        if arg == "--mode":
            opts["mode"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--prompt":
            opts["prompt"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--file":
            opts["file"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--device":
            opts["device"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--size":
            opts["size"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--preset":
            opts["preset"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--image-paths":
            opts["image_paths"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--image-path":
            opts["image_path"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--output":
            opts["output"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--seed":
            opts["seed"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--num_images":
            opts["num_images"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--style":
            opts["style"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg in ("--style-file", "--style_file"):
            opts["style_file"] = argv[i + 1] if i + 1 < n else ""
            i += 2
        elif arg == "--3x":
            opts["resolution"] = "3x"
            i += 1
        elif arg == "--turbo":
            opts["turbo"] = True
            i += 1
        elif arg in ("--zImage", "--z-image", "--zimage"):
            opts["z_image"] = True
            i += 1
        elif arg in ("-h", "--help"):
            show_help()
            sys.exit(0)
        else:
            print(f"Unknown parameter: {arg}")
            show_help()
            sys.exit(1)

    return opts


# ---------------------------------------------------------------------------
# Mode implementations
# ---------------------------------------------------------------------------
def reject_style(opts):
    """Reject ``--style``/``--style-file`` outside the style modes."""
    if opts.get("style") or opts.get("style_file"):
        die("Error: --style and --style-file are only supported for "
            "--mode style, style-markdown, or style-json.")


def reject_turbo(opts):
    """Reject ``--turbo`` where no Lightning LoRA applies (upscale)."""
    if opts.get("turbo"):
        die("Error: --turbo is only supported for --mode generate, expand, "
            "style, style-markdown, and style-json.")


def reject_zimage(opts):
    """Reject ``--zImage`` outside ``--mode generate`` (text-to-image only)."""
    if opts.get("z_image"):
        die("Error: --zImage is only supported for --mode generate "
            "(Z-Image has no edit model for expand/style*).")


def reject_device_all(opts):
    """Reject ``--device all`` outside the size-driven modes."""
    if opts_device(opts) == ALL_DEVICE:
        die("Error: --device all is only supported for --mode generate and "
            "--mode expand (the style* modes keep the input image's size, "
            "and --mode upscale has no size presets).")


def zimage_settings(opts):
    """Return the :data:`ZIMAGE_VARIANTS` entry for ``--zImage``, or ``None``.

    ``--turbo`` alongside ``--zImage`` selects the ``"turbo"`` variant;
    without it the full-quality ``"base"`` variant is used.
    """
    if not opts.get("z_image"):
        return None
    return ZIMAGE_VARIANTS["turbo" if opts.get("turbo") else "base"]


def sampling_args(opts, kind, steps, guidance):
    """Return ``(steps, guidance, lora_args)`` for a generation command.

    With ``--turbo`` the fixed draft settings (8 steps, guidance 1.0, and
    the Lightning LoRA for ``kind`` -- ``"generate"`` or ``"edit"``) replace
    the caller's full-quality ``steps``/``guidance``; otherwise the caller's
    settings are returned unchanged with no LoRA args.
    """
    if opts.get("turbo"):
        return TURBO_STEPS, TURBO_GUIDANCE, ["--lora", TURBO_LORAS[kind]]
    return steps, guidance, []


def resolve_prompt(opts):
    """Return the prompt text from ``--prompt`` (or ``--file``, if given).

    If a prompt file is provided, read the concept from it.  Command
    substitution in bash strips trailing newlines, so mirror that here.
    ``--file`` takes precedence over a literal ``--prompt``, as in the
    original bash script.
    """
    prompt = opts["prompt"]
    file_path = opts["file"]
    if file_path:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                prompt = f.read().rstrip("\n")
        except OSError as e:
            die(f"Error: Could not read prompt file '{file_path}': {e}")
    return prompt


def run_generate(opts):
    reject_style(opts)
    prompt = resolve_prompt(opts)
    output_base = opts["output"]
    user_seed = opts["seed"]
    num_images_str = opts["num_images"]

    # Check required parameters (width/height are handled by the fixed size).
    if not prompt or not output_base:
        die("Error: Missing required parameters.")

    # Default number of images.
    if not num_images_str:
        num_images_str = "1"

    try:
        num_images = int(num_images_str)
    except ValueError:
        die("Error: --num_images must be an integer.")

    # If a seed is specified don't allow multiple images.
    if user_seed and num_images > 1:
        print(SEED_CONFLICT_ERROR)
        sys.exit(1)

    # A --device preset picks the size, as in --mode expand; omit it for the
    # default GEN_WIDTH x GEN_HEIGHT.  --device all runs every preset in turn.
    device = opts_device(opts)
    if not device:
        sizes = [("", (GEN_WIDTH, GEN_HEIGHT))]
    else:
        sizes = resolve_device_sizes(device)
        if sizes is None:
            die(f"Error: Unknown --device '{device}' for --mode generate "
                f"({preset_names()}, 'all', or omit --device for the default "
                f"{GEN_WIDTH}x{GEN_HEIGHT}).")
    all_sizes = device == ALL_DEVICE

    # Generate timestamp for filename.
    ts = timestamp()

    zimage = zimage_settings(opts)
    if zimage is not None:
        # --zImage (optionally --turbo): a whole model family, not a LoRA,
        # so no sampling_args()/Lightning LoRA applies.
        command, model, base_model = (
            zimage["command"], zimage["model"], zimage["base_model"])
        steps, guidance, lora_args = zimage["steps"], zimage["guidance"], []
        model_note = " (z-image-turbo)" if opts.get("turbo") else " (z-image)"
    else:
        command, model, base_model = (
            "mflux-generate-qwen",
            "mflux-community/qwen-image-2512-mflux-bf16",
            "qwen-image")
        steps, guidance, lora_args = sampling_args(opts, "generate", "50", "4.0")
        model_note = " (turbo)" if opts.get("turbo") else ""

    for size_name, (width, height) in sizes:
        if all_sizes:
            print(f"--- device {ALL_DEVICE}: {size_name} ({width}x{height}) ---")
        for i in range(1, num_images + 1):
            # Generate a random seed if not specified.
            current_seed = user_seed if user_seed else random_seed()

            # Sequence number for filename.
            seq_num = sequence_number(i, num_images_str, num_images)

            # Construct final output filename:
            # "${OUTPUT_BASE}[_${DEVICE}]${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"
            # (the device name is only inserted for --device all)
            device_part = f"_{size_name}" if all_sizes else ""
            final_output = f"{output_base}{device_part}{seq_num}_{ts}_{current_seed}.png"

            print(f"Generating image {i} of {num_images} at {width}x{height} with seed {current_seed}{model_note}...")
            run_command([
                command,
                "--model", model,
                "--base-model", base_model,
                "--prompt", prompt,
                "--width", str(width),
                "--height", str(height),
                "--seed", str(current_seed),
                *lora_args,
                "--steps", steps,
                "--guidance", guidance,
                "--output", final_output,
            ])


def _remove_quietly(path):
    """Best-effort removal of a temp file (silently ignore failures)."""
    try:
        os.remove(path)
    except OSError:
        pass


def run_side_by_side(opts):
    """Generate a qwen turbo and a z-image turbo square, stitched side by side.

    Both halves use the same prompt, the same seed, and the ``square``
    preset (1328x1328), joined horizontally (qwen left, z-image right)
    into a single 2656x1328 PNG named
    ``<output>_side-by-side[_<seq>]_<ts>_<seed>.png``.  The individual
    half images are temporary and are deleted after a successful stitch.
    """
    reject_style(opts)
    if opts.get("turbo"):
        die("Error: --turbo is baked into --mode side-by-side (both halves "
            "already use a turbo variant).")
    if opts.get("z_image"):
        die("Error: --zImage is baked into --mode side-by-side (the right "
            "half already uses z-image-turbo).")
    device = opts_device(opts)
    if device and device != "square":
        die(f"Error: --mode side-by-side always uses the square preset "
            f"({GEN_WIDTH}x{GEN_HEIGHT}); got --device '{device}'.")

    prompt = resolve_prompt(opts)
    output_base = opts["output"]
    user_seed = opts["seed"]
    num_images_str = opts["num_images"]

    if not prompt or not output_base:
        die("Error: Missing required parameters.")

    if not num_images_str:
        num_images_str = "1"

    try:
        num_images = int(num_images_str)
    except ValueError:
        die("Error: --num_images must be an integer.")

    # If a seed is specified don't allow multiple images.
    if user_seed and num_images > 1:
        print(SEED_CONFLICT_ERROR)
        sys.exit(1)

    width, height = DEVICE_PRESETS["square"]
    zimage = ZIMAGE_VARIANTS["turbo"]

    # Generate timestamp for filename.
    ts = timestamp()

    for i in range(1, num_images + 1):
        # Generate a random seed if not specified; the same seed is used
        # for both halves so they stay directly comparable.
        current_seed = user_seed if user_seed else random_seed()
        seq_num = sequence_number(i, num_images_str, num_images)

        # Construct final output filename:
        # "${OUTPUT_BASE}_side-by-side${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"
        final_output = f"{output_base}_side-by-side{seq_num}_{ts}_{current_seed}.png"
        qwen_output = f"{output_base}_side-by-side{seq_num}_{ts}_{current_seed}_qwen.png"
        zimage_output = f"{output_base}_side-by-side{seq_num}_{ts}_{current_seed}_z-image-turbo.png"

        print(f"Generating side-by-side image {i} of {num_images} at "
              f"{width}x{height} with seed {current_seed} "
              f"(qwen-image-2512 turbo, z-image turbo)...")

        # Left half: qwen-image-2512 with the Lightning turbo LoRA, the
        # same settings as --mode generate --turbo.
        qwen_result = run_command([
            "mflux-generate-qwen",
            "--model", "mflux-community/qwen-image-2512-mflux-bf16",
            "--base-model", "qwen-image",
            "--prompt", prompt,
            "--width", str(width),
            "--height", str(height),
            "--seed", str(current_seed),
            "--lora", TURBO_LORAS["generate"],
            "--steps", TURBO_STEPS,
            "--guidance", TURBO_GUIDANCE,
            "--output", qwen_output,
        ])
        if qwen_result.returncode != 0:
            print(f"Error: qwen generation failed for side-by-side image {i}; skipping.")
            _remove_quietly(qwen_output)
            continue

        # Right half: Tongyi-MAI/Z-Image-Turbo, the same settings as
        # --mode generate --zImage --turbo.
        zimage_result = run_command([
            zimage["command"],
            "--model", zimage["model"],
            "--base-model", zimage["base_model"],
            "--prompt", prompt,
            "--width", str(width),
            "--height", str(height),
            "--seed", str(current_seed),
            "--steps", zimage["steps"],
            "--guidance", zimage["guidance"],
            "--output", zimage_output,
        ])
        if zimage_result.returncode != 0:
            print(f"Error: z-image generation failed for side-by-side image {i}; skipping.")
            _remove_quietly(qwen_output)
            _remove_quietly(zimage_output)
            continue

        try:
            stitch_side_by_side([qwen_output, zimage_output], final_output)
        except (OSError, ValueError) as e:
            # Keep the halves so the pair isn't lost; stitching can be
            # redone manually from them.
            print(f"Error: Could not stitch side-by-side image {i}: {e} "
                  f"(temporary halves kept: {qwen_output}, {zimage_output})")
            continue

        _remove_quietly(qwen_output)
        _remove_quietly(zimage_output)
        print(f"Wrote {final_output}")


def run_expand(opts):
    reject_style(opts)
    reject_zimage(opts)
    device = opts_device(opts)
    image_paths = opts["image_paths"]
    output_base = opts["output"]
    prompt = opts["prompt"]
    user_seed = opts["seed"]
    num_images_str = opts["num_images"]

    # The device preset chooses the fixed width/height; --device all runs
    # every preset in turn.
    device = opts_device(opts)
    sizes = resolve_device_sizes(device)
    if sizes is None:
        die(f"Error: --device is required for --mode expand "
            f"({preset_names()}, or 'all').")
    all_sizes = device == ALL_DEVICE

    # Check required parameters.
    if not image_paths or not output_base:
        die("Error: Missing required parameters.")

    # Defaults taken from the device wrapper scripts.
    if not num_images_str:
        num_images_str = "13"
    if not prompt:
        prompt = DEFAULT_EXPAND_PROMPT

    try:
        num_images = int(num_images_str)
    except ValueError:
        die("Error: --num_images must be an integer.")

    # If a seed is specified don't allow multiple images.
    if user_seed and num_images > 1:
        print(SEED_CONFLICT_ERROR)
        sys.exit(1)

    # Generate timestamp for filename.
    ts = timestamp()

    steps, guidance, lora_args = sampling_args(opts, "edit", "40", "4")
    turbo_note = " (turbo)" if opts.get("turbo") else ""

    for size_name, (width, height) in sizes:
        if all_sizes:
            print(f"--- device {ALL_DEVICE}: {size_name} ({width}x{height}) ---")

        # Pre-padding step: prepare the image with transparency.  The helper
        # ships inside this package, so it is invoked as a module rather than
        # by path.  With --device all the device name is part of the temp
        # file name so sizes can't collide if a run is interrupted.
        device_part = f"_{size_name}" if all_sizes else ""
        prepared_image = f"{output_base}{device_part}_prepared_{ts}.png"
        print("Preparing image for expansion (adding transparency)...")
        prep_result = run_command([
            sys.executable,
            "-m", "mflux_studio.prepare_expansion",
            "--input", image_paths,
            "--output", prepared_image,
            "--width", str(width),
            "--height", str(height),
        ])

        if prep_result.returncode != 0:
            die("Error: Image preparation failed.", show_help_too=False)

        for i in range(1, num_images + 1):
            # Generate a random seed if not specified.
            current_seed = user_seed if user_seed else random_seed()

            # Sequence number for filename.
            seq_num = sequence_number(i, num_images_str, num_images)

            # Construct final output filename.
            final_output = f"{output_base}{device_part}{seq_num}_{ts}_{current_seed}.png"

            print(f"Expanding image {i} of {num_images} with seed {current_seed}{turbo_note}...")
            run_command([
                "mflux-generate-qwen-edit",
                "--model", "mflux-community/qwen-image-edit-2511-mflux-bf16",
                "--base-model", "qwen-image-edit",
                "--image-paths", prepared_image,
                "--prompt", prompt,
                "--width", str(width),
                "--height", str(height),
                "--seed", str(current_seed),
                *lora_args,
                "--steps", steps,
                "--guidance", guidance,
                "--output", final_output,
            ])

        # Cleanup prepared image.
        try:
            os.remove(prepared_image)
        except OSError:
            pass


def run_style(opts):
    """Restyle with a built-in ``--style`` name or a ``--style-file``."""
    reject_device_all(opts)
    style_name = opts.get("style", "")
    style_file = opts.get("style_file", "")
    if style_name and style_file:
        die("Error: Specify only one of --style or --style-file.")
    if style_file:
        try:
            name, style = load_style_file(style_file)
        except (OSError, ValueError) as e:
            die(f"Error: {e}")
        # Register the freeform style temporarily, then select it from the
        # styles dictionary like a built-in style.
        with temporary_style(name, style):
            _run_style(opts, get_style(name), name)
        return
    if not style_name:
        die("Error: --style is required for --mode style (available styles: "
            + ", ".join(style_names()) + ").")
    try:
        style = get_style(style_name)
    except ValueError as e:
        die(f"Error: {e}")
    _run_style(opts, style, style_name)


def _run_freeform_style(opts, parser, mode_label):
    """Shared implementation of the freeform style modes.

    ``parser`` is called with the file's text and returns ``(name, Style)``.
    The loaded style is registered in ``STYLES`` temporarily and selected
    via :func:`get_style` before the shared styling run.
    """
    reject_device_all(opts)
    if opts.get("style"):
        die(f"Error: --style is not used with --mode {mode_label} "
            f"(use --style-file instead).")
    style_file = opts.get("style_file", "")
    if not style_file:
        die(f"Error: --style-file is required for --mode {mode_label}.")
    try:
        with open(style_file, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        die(f"Error: Could not read style file '{style_file}': {e}")
    try:
        name, style = parser(text, source=style_file)
    except ValueError as e:
        die(f"Error: {e}")
    with temporary_style(name, style):
        _run_style(opts, get_style(name), name)


def run_style_markdown(opts):
    """Restyle with a freeform style described by a Markdown file."""
    _run_freeform_style(opts, parse_markdown_style, "style-markdown")


def run_style_json(opts):
    """Restyle with a freeform style described by a JSON file."""
    _run_freeform_style(opts, parse_json_style, "style-json")


def _run_style(opts, style, style_name):
    reject_zimage(opts)
    image_path = opts["image_path"]
    output_base = opts["output"]
    user_seed = opts["seed"]
    num_images_str = opts["num_images"]

    # Check required parameters.
    if not image_path or not output_base:
        die("Error: Missing required parameters (--image-path and --output are required).")

    # The output keeps the input image's original dimensions.
    try:
        from PIL import Image
        with Image.open(image_path) as img:
            width, height = img.size
    except (OSError, ValueError) as e:
        die(f"Error: Could not read image '{image_path}': {e}")

    prompt, negative_prompt = build_prompt(style)

    # Default number of images.
    if not num_images_str:
        num_images_str = "1"

    try:
        num_images = int(num_images_str)
    except ValueError:
        die("Error: --num_images must be an integer.")

    # If a seed is specified don't allow multiple images.
    if user_seed and num_images > 1:
        print(SEED_CONFLICT_ERROR)
        sys.exit(1)

    # Generate timestamp for filename.
    ts = timestamp()

    steps, guidance, lora_args = sampling_args(opts, "edit", "40", "4")
    turbo_note = " (turbo)" if opts.get("turbo") else ""

    for i in range(1, num_images + 1):
        # Generate a random seed if not specified.
        current_seed = user_seed if user_seed else random_seed()

        # Sequence number for filename.
        seq_num = sequence_number(i, num_images_str, num_images)

        # Construct final output filename:
        # "${OUTPUT_BASE}${SEQ_NUM}_${TIMESTAMP}_${CURRENT_SEED}.png"
        final_output = f"{output_base}{seq_num}_{ts}_{current_seed}.png"

        print(f"Styling image {i} of {num_images} ({style_name}) at {width}x{height} with seed {current_seed}{turbo_note}...")
        run_command([
            "mflux-generate-qwen-edit",
            "--model", "mflux-community/qwen-image-edit-2511-mflux-bf16",
            "--base-model", "qwen-image-edit",
            "--image-paths", image_path,
            "--prompt", prompt,
            "--negative-prompt", negative_prompt,
            "--width", str(width),
            "--height", str(height),
            "--seed", str(current_seed),
            *lora_args,
            "--steps", steps,
            "--guidance", guidance,
            "--output", final_output,
        ])


def run_upscale(opts):
    reject_style(opts)
    reject_zimage(opts)
    reject_turbo(opts)
    reject_device_all(opts)
    image_path = opts["image_path"]
    output_base = opts["output"]
    resolution = opts["resolution"]

    # Check required parameters (also catches empty values).
    if not image_path or not output_base:
        die("Error: Missing required parameters (--image-path and --output are required).")

    print(f"Upscaling image with {resolution} resolution...")
    run_command([
        "mflux-upscale-seedvr2",
        "--image-path", image_path,
        "--resolution", resolution,
        "--softness", "0.5",
        "--model", "seedvr2-7b",
        "--output", output_base,
    ])


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main(argv=None):
    """Run the CLI.  ``argv`` defaults to ``sys.argv[1:]`` when omitted."""
    if argv is None:
        argv = sys.argv[1:]

    opts = parse_args(argv)

    # The mode is the commandline switch that chooses the behavior.
    mode = opts["mode"]
    if not mode:
        die("Error: No mode selected.")

    if mode == "generate":
        run_generate(opts)
    elif mode in ("side-by-side", "side_by_side", "sbs"):
        run_side_by_side(opts)
    elif mode == "expand":
        run_expand(opts)
    elif mode == "style":
        run_style(opts)
    elif mode in ("style-markdown", "style_md", "style-md"):
        run_style_markdown(opts)
    elif mode in ("style-json", "style_json", "style-json"):
        run_style_json(opts)
    elif mode == "upscale":
        run_upscale(opts)
    else:
        die(f"Unknown mode: {mode}")


if __name__ == "__main__":
    main()