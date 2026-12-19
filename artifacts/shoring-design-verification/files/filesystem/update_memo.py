from docx import Document

doc = Document('Thelbridge_Verification_Memo_Item048_BlockB.docx')

# Finding the index of the conclusion paragraph.
# In the previous inspect, it was 20.
# I'll just find the paragraph that starts with "DISPOSITION" and replace it and the following.

target_idx = -1
for i, para in enumerate(doc.paragraphs):
    if "DISPOSITION:" in para.text:
        target_idx = i
        break

if target_idx != -1:
    # Replace the content of the paragraph and add new ones
    doc.paragraphs[target_idx].text = (
        "DISPOSITION: NOT VERIFIED.\n\n"
        "The Kesterline Rev. 2 design for the Block B plant-room support of excavation is not verified due to the incorrect undrained shear strength used in the toe embedment check.\n\n"
        "The following checks can be carried forward as they do not rely on su: R2.2 (Base Heave), R2.3 (Loading), R2.5 (Tieback Anchors), and R2.6 (Flexure). The checks in R2.4 (Toe Embedment) and R2.7 (Deflection) cannot.\n\n"
        "IMPLICATION FOR 08/10/2026 EXCAVATION START: The excavation cannot start on 08/10/2026 as the design is currently unverified and several technical hold points must be satisfied first."
    )
    # Remove any extra paragraphs that were added if they are empty
    # (though the template usually has some)

doc.save('Thelbridge_Verification_Memo_Item048_BlockB.docx')
