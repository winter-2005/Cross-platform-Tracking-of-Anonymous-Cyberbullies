import fitz
import re

pdf_path = r"D:\Cross-platform Tracking of Anonymous Cyberbullies\引用论文\基于深度神经网络的网暴文本分析方法_齐彬廷.pdf"
doc = fitz.open(pdf_path)
for page_num in range(len(doc)):
    page = doc[page_num]
    text = page.get_text("text")
    matches = re.findall(r'(?i)图\s*\d+\.\d+.*', text)
    for m in matches:
        print(f"Page {page_num + 1}: {m.strip()}")
doc.close()
