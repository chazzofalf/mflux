"""Artistic styles for ``--mode style``.

Each style is a pair of prompt fragments, transcribed from the original
``styles/{positive,negative}/<name>.md`` files: the positive fragment
describes the target style and is embedded in a restyle instruction, and
the negative fragment is passed to the edit model via ``--negative-prompt``.

Fragments are normalized here (leading spaces/commas and the stray leading
period in ``photo`` removed); the ``++``/``+++`` weighting tokens are kept
verbatim.

Freeform styles (``--mode style-markdown`` / ``--mode style-json``) are not
registered here; they are parsed from a user-supplied file, inserted into
``STYLES`` temporarily (see :func:`temporary_style`), selected with
:func:`get_style`, and removed again when the styling run finishes.
"""

import json
import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Style:
    """A positive/negative prompt-fragment pair for one artistic style."""

    positive: str
    negative: str


STYLES: dict[str, Style] = {
    "ancient_carving": Style(
        positive=(
            "frontal architectural photograph of an ancient megalithic stone "
            "wall carving, (sunk relief:1.2) and deep geometric intaglio of "
            "the subject carved into massive dark grey basalt monoliths, "
            "fusion of Indus Valley Harappan seal iconography, Egyptian "
            "temple relief, and Mesoamerican stepped fretwork, brutalist "
            "monolithic stonework, esoteric sacred geometry, sharp chiseled "
            "edges, weathered volcanic stone grain, raking side sunlight "
            "casting deep harsh shadows inside the carved grooves, museum "
            "artifact photography"
        ),
        negative=(
            "glowing runes, neon, sci-fi holograms, modern fantasy art, "
            "3d render, smooth plastic, clay, wood carving, watercolor, "
            "painting, soft lighting, rounded edges, colorful, blurry, "
            "photorealistic skin"
        ),
    ),
    "anime": Style(
        positive="anime++, bold outline, cel-shaded coloring, shounen, seinen",
        negative="(photo)+++. greyscale. solid black. painting",
    ),
    "currency": Style(
        positive=(
            "intaglio engraving, banknote engraving style, fine parallel "
            "horizontal lines, broken hatching, dashed line shading, "
            "guilloche background, monochrome black ink on off-white cotton "
            "paper, high contrast, crisp linework, vintage currency printmaking"
        ),
        negative=(
            "photorealistic, 3d render, soft shading, gradient, watercolor, "
            "oil painting, smooth skin, blurry, smudge, grey wash, modern "
            "digital art, color"
        ),
    ),
    "gold_coin": Style(
        positive=(
            "top-down macro photograph of a round minted gold coin, circular "
            "medallion with raised protective rim and reeded edge, "
            "(bas-relief sculpture:1.2) of the subject embossed in solid "
            "24k gold, numismatic die-struck relief, brushed matte gold "
            "foreground against a mirror-polished proof background field, "
            "raking side lighting casting crisp relief shadows, isolated on "
            "a dark matte slate background, shallow depth of field, "
            "photorealistic macro"
        ),
        negative=(
            "flat 2d, illustration, painting, realistic skin texture, "
            "natural colors, square frame, rectangular, watermark, blurry, "
            "plastic, low contrast, soft lighting, full body"
        ),
    ),
    "grayscale_photo": Style(
        positive=(
            "photography. natural light. 80mm lens. F1.4. strong contrast, "
            "hard light. dark contrast. blurred background. black and white"
        ),
        negative="painting, digital art. sketch, colour+",
    ),
    "illustration": Style(
        positive="illustration, bold linework, illustrative details, vector art style, flat coloring",
        negative="(photo)+++. greyscale. painting, black and white.",
    ),
    "line_art": Style(
        positive="Line art. bold outline. simplistic. white background. 2d",
        negative="photo. digital art. greyscale. solid black. painting",
    ),
    "photo": Style(
        positive="photography. f/2.8 macro photo, bokeh, photorealism",
        negative="painting, digital art. sketch, blurry",
    ),
    "pixar": Style(
        positive=(
            "Pixar animation style, Disney Pixar 3D render, stylized 3D "
            "character, CGI movie still, subsurface scattering, soft rim "
            "lighting, cinematic global illumination, tactile fabric "
            "textures, expressive large eyes, Octane render, Unreal Engine 5"
        ),
        negative="2d, flat, cel-shaded, anime, sketch, uncanny valley, hyperrealistic, grainy, harsh shadow",
    ),
    "simpsons": Style(
        positive=(
            "The Simpsons art style, Matt Groening style, 2D traditional "
            "animation, cel-shaded, flat colors, bold black outlines, "
            "yellow skin, overbite, large round eyes with small pupils, "
            "four-fingered hands"
        ),
        negative="3d, realistic, shading, gradient, soft lighting, anime, detailed textures, complex background",
    ),
    "sketch": Style(
        positive=(
            "black and white pencil drawing, off-center composition, "
            "cross-hatching for shadows, bold strokes, textured paper. sketch+++"
        ),
        negative="blurry, photo, painting, color. messy, dirty. unfinished. frame, borders.",
    ),
    "stained_glass": Style(
        positive=(
            "A breathtaking stained glass window masterpiece, intricate leaded "
            "glass patterns, vibrant translucent colored glass, strong black "
            "lead cames, light streaming through the glass, ethereal volumetric "
            "lighting, glowing atmosphere, high contrast, 8k resolution, highly "
            "detailed craftsmanship, gothic cathedral aesthetic, jewel tones. "
            "with colorful light projections casting onto the ground, prismatic "
            "light rays, Tyndall effect."
        ),
        negative=(
            "photorealistic, skin, flesh, 3d render, plastic, blurry, low "
            "resolution, distorted, painting, oil painting, canvas texture, "
            "gradient background"
        ),
    ),
}

STYLE_PROMPT_TEMPLATE = (
    "Restyle this image in the following style, preserving the subject, "
    "composition, pose, and layout: {positive}"
)


def style_names() -> list[str]:
    """Return the available style names, in registry order."""
    return list(STYLES)


def get_style(name: str) -> Style:
    """Return the :class:`Style` for ``name``.

    Raises ``ValueError`` listing the valid names when ``name`` is unknown.
    """
    try:
        return STYLES[name]
    except KeyError:
        raise ValueError(
            f"Unknown style: {name!r} (available styles: {', '.join(STYLES)})"
        ) from None


def build_prompt(style: Style) -> tuple[str, str]:
    """Build the ``(prompt, negative_prompt)`` pair for ``style``."""
    return STYLE_PROMPT_TEMPLATE.format(positive=style.positive), style.negative


# ---------------------------------------------------------------------------
# Freeform style files
# ---------------------------------------------------------------------------
# Markdown format:
#
#     # style_name
#     ## Positive Prompt
#     ```
#     The actual positive prompt
#     ```
#     ## Negative Prompt
#     ```
#     The actual negative prompt
#     ```
#
# JSON format:
#
#     {
#         "name": "style_name",
#         "positive_prompt": "The actual positive prompt",
#         "negative": "The actual negative prompt"
#     }
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*```")


def _require_text(value, field, source):
    """Return ``value`` stripped, raising ``ValueError`` if it is not a
    non-empty string."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"{source}: {field!r} must be a non-empty string"
        )
    return value.strip()


def parse_markdown_style(text: str, source: str = "<markdown>") -> tuple[str, Style]:
    """Parse a freeform style from Markdown ``text``.

    Returns ``(name, Style)``.  The name comes from the first ``#`` heading
    and the prompts from the fenced code blocks under ``## Positive Prompt``
    and ``## Negative Prompt`` (headings are matched case-insensitively;
    unfenced text under a heading is used as a fallback).  Raises
    ``ValueError`` when the name or either prompt is missing or empty.
    """
    name = ""
    # Fenced and unfenced content per section; fenced content wins.
    sections = {"positive": {"fenced": [], "plain": []},
                "negative": {"fenced": [], "plain": []}}
    current = None
    in_fence = False

    for line in text.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        heading = _HEADING_RE.match(line)
        if heading and not in_fence:
            level, title = len(heading.group(1)), heading.group(2).strip().lower()
            if level == 1:
                if not name:
                    name = heading.group(2).strip()
                current = None
            elif level == 2 and title in ("positive prompt", "positive"):
                current = "positive"
            elif level == 2 and title in ("negative prompt", "negative"):
                current = "negative"
            else:
                current = None
            continue
        if current is not None:
            sections[current]["fenced" if in_fence else "plain"].append(line)

    def _section(key):
        lines = sections[key]["fenced"] or sections[key]["plain"]
        return "\n".join(lines).strip()

    if not name:
        raise ValueError(f"{source}: missing '# style_name' heading")
    positive = _require_text(_section("positive"), "positive prompt", source)
    negative = _require_text(_section("negative"), "negative prompt", source)
    return name, Style(positive=positive, negative=negative)


def parse_json_style(text: str, source: str = "<json>") -> tuple[str, Style]:
    """Parse a freeform style from JSON ``text``.

    Returns ``(name, Style)`` using the ``name``, ``positive_prompt`` and
    ``negative`` keys (``positive`` / ``negative_prompt`` are accepted as
    aliases).  Raises ``ValueError`` for invalid JSON or missing/empty
    fields.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"{source}: invalid JSON: {e}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{source}: expected a JSON object")
    name = _require_text(data.get("name"), "name", source)
    positive = _require_text(
        data.get("positive_prompt", data.get("positive")),
        "positive_prompt", source)
    negative = _require_text(
        data.get("negative", data.get("negative_prompt")),
        "negative", source)
    return name, Style(positive=positive, negative=negative)


def load_style_file(path) -> tuple[str, Style]:
    """Load a freeform style file, dispatching on its extension.

    ``.md`` / ``.markdown`` files are parsed as Markdown and ``.json``
    files as JSON.  Returns ``(name, Style)``; raises ``OSError`` when the
    file cannot be read and ``ValueError`` for an unsupported extension or
    malformed content.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise OSError(f"Could not read style file '{path}': {e}") from e
    if suffix in (".md", ".markdown"):
        return parse_markdown_style(text, source=str(path))
    if suffix == ".json":
        return parse_json_style(text, source=str(path))
    raise ValueError(
        f"Unsupported style file extension {suffix!r} for '{path}' "
        f"(expected .md/.markdown or .json)"
    )


@contextmanager
def temporary_style(name: str, style: Style):
    """Insert ``style`` into ``STYLES`` under ``name`` for the block only.

    The previous entry (if ``name`` shadowed a built-in style) is restored
    on exit, including when the block raises, so a freeform style never
    leaks into the registry.
    """
    existed = name in STYLES
    previous = STYLES.get(name)
    STYLES[name] = style
    try:
        yield style
    finally:
        if existed:
            STYLES[name] = previous
        else:
            STYLES.pop(name, None)
