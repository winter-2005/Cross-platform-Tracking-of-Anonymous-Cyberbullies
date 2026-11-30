import fitz
import os
import sys
import glob

# 用法：python analyze_experiments.py a.pdf b.pdf
# 或把待分析的 PDF 放进 references/ 目录后直接运行
pdfs = sys.argv[1:] or sorted(glob.glob(os.path.join("references", "*.pdf")))

for pdf in pdfs:
    if os.path.exists(pdf):
        print(f"\n--- Analyzing {os.path.basename(pdf)} ---")
        doc = fitz.open(pdf)
        text_content = ""
        # Extract all text to find sections
        for page_num in range(len(doc)):
            text_content += doc[page_num].get_text("text")
        
        # Simple heuristic to find experimental section
        lines = text_content.split('\n')
        in_exp_section = False
        exp_lines = []
        for line in lines:
            line = line.strip()
            # Look for typical headings like "3 实验", "4 系统实现", "实验结果"
            if len(line) < 20 and ("实验" in line or "系统实现" in line or "结果与分析" in line or "结果分析" in line or "模型评估" in line):
                in_exp_section = True
                exp_lines.append(f"\n[HEADING?]: {line}")
            elif in_exp_section and len(line) < 20 and ("结论" in line or "结束语" in line or "参考文献" in line):
                in_exp_section = False
                exp_lines.append(f"\n[END_HEADING?]: {line}")
                break
            elif in_exp_section:
                exp_lines.append(line)
        
        print("\n".join(exp_lines[:200])) # Print first 200 lines of the extracted section
        doc.close()
