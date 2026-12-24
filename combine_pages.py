import os
import sys
import re

def natural_sort_key(s):
    """
    Helper function to provide a sort key that sorts numbers naturally.
    Example: 'page_1.md', 'page_2.md', 'page_10.md' instead of 'page_1.md', 'page_10.md', 'page_2.md'
    """
    return [int(text) if text.isdigit() else text.lower() 
            for text in re.split('([0-9]+)', s)]

def combine_markdown_pages(input_folder, output_file):
    """
    Combines individual page markdown files into a single markdown document in sequential order.
    """
    if not os.path.exists(input_folder):
        print(f"Error: Input folder {input_folder} not found.")
        return

    # List all .md files in the folder
    files = [f for f in os.listdir(input_folder) if f.endswith('.md')]
    
    # Sort files naturally by page number
    files.sort(key=natural_sort_key)

    if not files:
        print(f"No markdown files found in {input_folder}")
        return

    print(f"Combining {len(files)} pages into {output_file}...")
    
    try:
        with open(output_file, "w", encoding="utf-8") as outfile:
            for filename in files:
                filepath = os.path.join(input_folder, filename)
                with open(filepath, "r", encoding="utf-8") as infile:
                    content = infile.read()
                    outfile.write(content)
                    # Add a newline between pages to ensure they don't merge on the same line
                    if not content.endswith('\n'):
                        outfile.write('\n')
                    outfile.write('\n') # Extra newline for clear page separation
                print(f"Appended: {filename}")
        
        print(f"Successfully combined all pages into {output_file}")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    # Default values
    input_dir = "2508.02324v1_text_pages"
    output_md = "2508.02324v1.md"
    
    # Allow overriding via command line arguments
    if len(sys.argv) > 1:
        input_dir = sys.argv[1]
    if len(sys.argv) > 2:
        output_md = sys.argv[2]

    combine_markdown_pages(input_dir, output_md)
