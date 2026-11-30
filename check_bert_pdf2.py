import fitz
import re

pdf_path = r"D:\Cross-platform Tracking of Anonymous Cyberbullies\引用论文\2103.11943v1.pdf"
doc = fitz.open(pdf_path)

captions = []
for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text("text")
    # find lines starting with Fig or Figure
    matches = re.findall(r'(?i)(?:Fig\.|Figure)\s*\d+.*', text)
    for m in matches:
        captions.append(f"Page {page_num + 1}: {m}")

print("Captions found:")
for c in captions:
    print(c)
doc.close()
