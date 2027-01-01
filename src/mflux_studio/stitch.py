"""Horizontal stitching of two (or more) images side by side.

Used by ``--mode side-by-side`` to combine the qwen and z-image halves of a
pair into a single PNG.  This module is pure Pillow, so it is testable
without the ``mflux-*`` commands installed.
"""

from PIL import Image


def stitch_side_by_side(image_paths, output_path):
    """Stitch the images at ``image_paths`` together horizontally.

    The images are placed directly adjacent, in the order given, on a
    canvas whose width is the sum of the image widths and whose height
    is the maximum image height (shorter images are top-aligned).  The
    combined image is saved to ``output_path`` as a PNG and the
    ``(width, height)`` of the result is returned.
    """
    images = []
    try:
        for path in image_paths:
            images.append(Image.open(path).convert("RGB"))
        width = sum(img.size[0] for img in images)
        height = max(img.size[1] for img in images)
        canvas = Image.new("RGB", (width, height))
        x = 0
        for img in images:
            canvas.paste(img, (x, 0))
            x += img.size[0]
        canvas.save(output_path, "PNG")
        return canvas.size
    finally:
        for img in images:
            img.close()
