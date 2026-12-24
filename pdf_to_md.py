import pdfplumber
import os

def extract_pdf_text(pdf_path):
    """Extracts text from a PDF file and returns it as a string."""
    text_content = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_content.append(page_text)
        return "\n\n".join(text_content)
    except Exception as e:
        return f"Error extracting PDF: {e}"

def main():
    pdf_filename = "2508.02324v1.pdf"
    md_filename = pdf_filename.replace(".pdf", ".md")
    
    if not os.path.exists(pdf_filename):
        print(f"Error: File {pdf_filename} not found.")
        return

    print(f"Extracting text from {pdf_filename}...")
    text = extract_pdf_text(pdf_filename)
    
    with open(md_filename, "w", encoding="utf-8") as f:
        f.write(text)
    
    print(f"Successfully extracted text to {md_filename}")

if __name__ == "__main__":
    main()
