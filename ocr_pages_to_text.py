import os
import sys
import pytesseract
from PIL import Image

def ocr_images_to_markdown(image_folder, output_folder):
    """
    Reads text from JPEG images in a folder and writes them to markdown files.
    """
    if not os.path.exists(image_folder):
        print(f"Error: Image folder {image_folder} not found.")
        return

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
        print(f"Created folder: {output_folder}")

    # List all jpeg files in the image folder
    image_files = [f for f in os.listdir(image_folder) if f.lower().endswith(('.jpg', '.jpeg'))]
    image_files.sort() # Ensure pages are processed in order

    if not image_files:
        print(f"No JPEG images found in {image_folder}")
        return

    print(f"Performing OCR on {len(image_files)} images...")
    
    for filename in image_files:
        image_path = os.path.join(image_folder, filename)
        
        # Create corresponding markdown filename: page_1.jpg -> page_1.md
        base_name = os.path.splitext(filename)[0]
        md_filename = f"{base_name}.md"
        md_path = os.path.join(output_folder, md_filename)
        
        try:
            # Open image and perform OCR
            img = Image.open(image_path)
            text = pytesseract.image_to_string(img)
            
            # Write text to markdown file
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(text)
            
            print(f"Processed: {filename} -> {md_filename}")
        except Exception as e:
            print(f"Error processing {filename}: {e}")

    print(f"OCR completed. Text pages saved to {output_folder}")

if __name__ == "__main__":
    # Default values based on previous step
    input_dir = "2508.02324v1_pages"
    output_dir = "2508.02324v1_text_pages"
    
    # Allow overriding via command line arguments
    if len(sys.argv) > 1:
        input_dir = sys.argv[1]
    if len(sys.argv) > 2:
        output_dir = sys.argv[2]

    ocr_images_to_markdown(input_dir, output_dir)
