import os
import fitz  # PyMuPDF

pdf_dir = r"D:\Cross-platform Tracking of Anonymous Cyberbullies\引用论文"
output_file = "pdf_content.txt"

pdfs = [
    "基于图神经网络的网暴群组关键节点分析方法_吴安昊.pdf",
    "基于情报感知的网络暴力犯罪预警模型研究_崔连龙.pdf",
    "基于机器学习的网络暴力行为识别研究_胡万飞.pdf",
    "基于深度学习的网络暴力识别方法研究与应用_姜钰棋.pdf",
    "基于深度神经网络的网暴文本分析方法_齐彬廷.pdf",
    "数字化治理平台网络暴力的研究_赵韫淏.pdf",
    "涉网暴言论的情感倾向性分析方法研究_赵弘毅.pdf"
]

with open(output_file, "w", encoding="utf-8") as out_f:
    for pdf in pdfs:
        path = os.path.join(pdf_dir, pdf)
        out_f.write(f"\n{'='*50}\nFile: {pdf}\n{'='*50}\n")
        try:
            doc = fitz.open(path)
            # Extract first 3 pages
            text = ""
            for i in range(min(3, len(doc))):
                text += doc[i].get_text("text")
            
            # Simple heuristic to grab the abstract or relevant intro part
            # We will just dump the first ~3000 characters
            out_f.write(text[:3000])
            doc.close()
        except Exception as e:
            out_f.write(f"Error: {e}\n")

print("Done extracting!")
