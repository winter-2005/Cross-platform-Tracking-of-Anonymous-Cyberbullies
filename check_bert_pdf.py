import fitz  # PyMuPDF
import os

pdf_path = r"D:\Cross-platform Tracking of Anonymous Cyberbullies\引用论文\2103.11943v1.pdf"

if not os.path.exists(pdf_path):
    print(f"File not found: {pdf_path}")
else:
    doc = fitz.open(pdf_path)
    print(f"Total pages: {len(doc)}")
    
    # Try to find figure captions to understand what images are there
    captions = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        lines = text.split('\n')
        for line in lines:
            if line.strip().startswith("Fig.") or line.strip().startswith("Figure"):
                captions.append(f"Page {page_num + 1}: {line.strip()}")
                
    print("\nFound potential figure captions:")
    for cap in captions:
        print(cap)
        
    doc.close()
