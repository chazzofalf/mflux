import argparse
from PIL import Image
import os

def prepare_expansion(input_path, output_path, target_width, target_height):
    """
    Resizes an input image to fit within target dimensions while maintaining aspect ratio,
    and places it on a transparent canvas of the target size.
    """
    try:
        with Image.open(input_path) as img:
            # Convert to RGBA to ensure transparency support
            img = img.convert("RGBA")
            
            orig_width, orig_height = img.size
            print(f"Original size: {orig_width}x{orig_height}")

            # Calculate scaling factor to fit within target dimensions while maintaining aspect ratio
            scale = min(target_width / orig_width, target_height / orig_height)
            new_width = int(orig_width * scale)
            new_height = int(orig_height * scale)
            
            print(f"Resizing to: {new_width}x{new_height} (scale: {scale:.4f})")
            img_resized = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

            # Create a transparent canvas of the target size
            canvas = Image.new("RGBA", (target_width, target_height), (0, 0, 0, 0))

            # Center the resized image on the canvas
            offset_x = (target_width - new_width) // 2
            offset_y = (target_height - new_height) // 2
            
            canvas.paste(img_resized, (offset_x, offset_y))

            # Save as PNG to preserve transparency
            canvas.save(output_path, "PNG")
            print(f"Saved transparent canvas to: {output_path}")

    except Exception as e:
        print(f"Error processing image: {e}")
        exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepare an image for outpainting by resizing it to fit a transparent canvas.")
    parser.add_argument("--input", required=True, help="Path to input image")
    parser.add_argument("--output", required=True, help="Path to save the output PNG")
    parser.add_argument("--width", type=int, required=True, help="Target canvas width")
    parser.add_argument("--height", type=int, required=True, help="Target canvas height")

    args = parser.parse_args()

    prepare_expansion(args.input, args.output, args.width, args.height)
