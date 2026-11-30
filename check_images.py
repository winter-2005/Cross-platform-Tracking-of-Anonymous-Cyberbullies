import fitz

pdf_path = r"D:\Cross-platform Tracking of Anonymous Cyberbullies\引用论文\2103.11943v1.pdf"
doc = fitz.open(pdf_path)

for i in range(len(doc)):
    image_list = doc.get_page_images(i)
    if image_list:
        print(f"Page {i+1} has {len(image_list)} images.")

doc.close()
