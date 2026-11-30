import fitz
import re
import os

pdf_path = r"D:\Cross-platform Tracking of Anonymous Cyberbullies\引用论文\基于图神经网络的网暴群组关键节点分析方法_吴安昊.pdf"

if not os.path.exists(pdf_path):
    print(f"File not found: {pdf_path}")
else:
    doc = fitz.open(pdf_path)
    captions = []
    
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text")
        
        # Look for Figure or 图 captions
        matches = re.findall(r'(?i)(?:Fig\.|Figure|图)\s*\d+.*', text)
        for m in matches:
            captions.append(f"Page {page_num + 1}: {m.strip()}")
            
    print(f"Total pages: {len(doc)}")
    print("Found potential figure captions:")
    for cap in captions:
        print(cap)
        
    doc.close()
