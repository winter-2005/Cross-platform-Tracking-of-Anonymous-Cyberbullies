import fitz

pdf_path = r"D:\Cross-platform Tracking of Anonymous Cyberbullies\引用论文\基于图神经网络的网暴群组关键节点分析方法_吴安昊.pdf"
doc = fitz.open(pdf_path)

# Let's read text around "图2.3" and "图2.4" to see what they are about
for page_num in [25, 26]:
    page = doc[page_num]
    text = page.get_text("text")
    lines = text.split('\n')
    for i, line in enumerate(lines):
        if "图" in line and "." in line:
            print(f"Page {page_num+1} line: {line.strip()}")

doc.close()
