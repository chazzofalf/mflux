"""Artistic styles for ``--mode style``.

Each style is a pair of prompt fragments, transcribed from the original
``styles/{positive,negative}/<name>.md`` files: the positive fragment
describes the target style and is embedded in a restyle instruction, and
the negative fragment is passed to the edit model via ``--negative-prompt``.

Fragments are normalized here (leading spaces/commas and the stray leading
period in ``photo`` removed); the ``++``/``+++`` weighting tokens are kept
verbatim.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Style:
    """A positive/negative prompt-fragment pair for one artistic style."""

    positive: str
    negative: str


STYLES: dict[str, Style] = {
    "anime": Style(
        positive="anime++, bold outline, cel-shaded coloring, shounen, seinen",
        negative="(photo)+++. greyscale. solid black. painting",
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
