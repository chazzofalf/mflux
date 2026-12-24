import os
import sys
from pdf2image import convert_from_path

def extract_pdf_pages(pdf_path, output_folder, dpi=300):
    """
    Extracts pages of a PDF to JPEG images.
    """
    if not os.path.exists(pdf_path):
        print(f"Error: File {pdf_path} not found.")
        return

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
        print(f"Created folder: {output_folder}")

    print(f"Converting {pdf_path} to images at {dpi} DPI...")
    try:
        # Convert PDF pages to PIL images
        images = convert_from_path(pdf_path, dpi=dpi)
        
        for i, image in enumerate(images):
            # Save as JPEG
            # Filename format: page_1.jpg, page_2.jpg, etc.
            filename = f"page_{i+1}.jpg"
            filepath = os.path.join(output_folder, filename)
            image.save(filepath, "JPEG")
            print(f"Saved: {filepath}")
            
        print(f"Successfully extracted {len(images)} pages to {output_folder}")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    # Default values based on user request
    pdf_file = "2508.02324v1.pdf"
    output_dir = "2508.02324v1_pages"
    
    # Allow overriding via command line arguments
    if len(sys.argv) > 1:
        pdf_file = sys.argv[1]
    if len(sys.argv) > 2:
        output_dir = sys.argv[2]

    extract_pdf_pages(pdf_file, output_dir)
