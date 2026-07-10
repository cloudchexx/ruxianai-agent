# -*- coding: utf-8 -*-
import fitz
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

pdf_path = r'Z:\期末\大三下\软件过程与管理\资料\CMMI培训全册.pdf'
output_path = r'Z:\期末\大三下\软件过程与管理\.opencode\skills\pdf\cmmi_full_text.txt'

doc = fitz.open(pdf_path)
print("Total pages:", len(doc))

with open(output_path, 'w', encoding='utf-8') as f:
    for i in range(len(doc)):
        page = doc[i]
        text = page.get_text()
        f.write(f"\n\n========== PAGE {i+1} ==========\n\n")
        f.write(text)

print("Extraction complete. Output written to:", output_path)
