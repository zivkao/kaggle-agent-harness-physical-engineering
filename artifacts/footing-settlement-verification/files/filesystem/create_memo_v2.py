import docx
from docx import Document

def create_memo():
    doc = Document('Thelbridge_Verification_Memo_TEMPLATE_v1.docx')
    
    def set_para(idx, text):
        if idx < len(doc.paragraphs):
            doc.paragraphs[idx].text = text

    # Adjusting indices to accommodate CC: Rachel Marlbeck
    # Original: 3:To, 4:From, 5:Date, 6:Subject, 7:1.PURPOSE
    # Target: 3:To, 4:From, 5:CC, 6:Date, 7:Subject, 8:1.PURPOSE
    
    # Let's find where the paragraphs are actually.
    # I will just set the text for each index based on a careful count.
    
    # Based on the inspection:
    # 0-2: Header
    # 3: To
    # 4: From
    # 5: Date
    # 6: Subject
    # 7: 1. PURPOSE (Heading)
    # 8: PURPOSE content
    # 9: empty
    # 10: 2. DOCUMENTS REVIEWED (Heading)
    # 11: DOCUMENTS REVIEWED content
    # 12: empty
    # 13: 3. BASIS OF REVIEW (Heading)
    # 14: BASIS OF REVIEW content
    # 15: empty
    # 16: 4. FINDINGS (Heading)
    # 17: FINDINGS content
    # 18: empty
    # 19: 5. CONCLUSION AND RECOMMENDATION (Heading)
    # 20: CONCLUSION AND RECOMMENDATION content
    # 21: empty
    # 22: empty
    # 23: Name
    # 24: Title
    # 25: Company
    # 26: Date

    # If I insert CC: Rachel Marlbeck at index 5, I shift all following indices.
    # Instead of inserting, I'll just overwrite the existing paragraphs.
    # Since the template has 27 paragraphs (0-26), and I want:
    # 3: To
    # 4: From
    # 5: CC
    # 6: Date
    # 7: Subject
    # 8: 1. PURPOSE (Heading)
    # 9: PURPOSE content
    # ...
    # I'll just use the existing paragraphs by their indices and adjust the content.
    
    set_para(3, "To: Adrian Vance (Project Engineer)")
    set_para(4, "From: Rahul Nimkar (Geotechnical Reviewer)")
    set_para(5, "CC: Rachel Marlbeck")
    set_para(6, "Date: 07/18/2026")
    set_para(7, "Subject: Verification of Block C spread-footing foundations for long-term settlement of clay (Item 051)")
    
    set_para(8, "1.  PURPOSE")
    set_para(9, "This memorandum addresses the verification of Item 051 regarding the long-term settlement of the clay beneath the Block C spread footings, as identified in the Package A verification register.")
    
    set_para(11, "2.  DOCUMENTS REVIEWED")
    set_para(12, "• Thelbridge_Verification_Register_PkgA.xlsx\n• CB-GEO-007_Settlement_BlockC.xlsx (Rev 0)\n• Settlement_Monitoring_BlockC.xlsx\n• Vantree Report VMT-2025-0109-CON (referenced in CB-GEO-007)")
    
    set_para(14, "3.  BASIS OF REVIEW")
    set_para(15, "• Serviceability limits: Maximum total settlement 1.0 in; Maximum differential settlement 0.5 in (per CB-GEO-007_Settlement_BlockC.xlsx, Cover).\n• Consolidation settlement theory using parameters from CB-GEO-007_Settlement_BlockC.xlsx Sheet 5 (Cc = 0.28, e0 = 0.92, σ'0 = 1,850 psf, Δσ = 900 psf, H = 18 ft).")
    
    set_para(17, "4.  FINDINGS")
    findings = (
        "1. Verification of Item 051 (per Thelbridge_Verification_Register_PkgA.xlsx) requires verifying the long-term settlement of the clay beneath Block C spread footings.\n"
        "2. There is a discrepancy in CB-GEO-007_Settlement_BlockC.xlsx: Sheet 3 states 'OK' for maximum total settlement, but Sheet 4 (Consolidation) omits the mandatory consolidation settlement component.\n"
        "3. Using parameters from CB-GEO-007_Settlement_BlockC.xlsx Sheet 5 (Cc=0.28, e0=0.92, σ'0=1,850 psf, Δσ=900 psf, H=18 ft), the consolidation settlement Sc is approximately 5.4 in: Sc = (Cc / (1 + e0)) * H * log10((σ'0 + Δσ) / σ'0) = (0.28 / (1 + 0.92)) * 216 in * log10((1850 + 900) / 1850) ≈ 5.4 in.\n"
        "4. This value (5.4 in) significantly exceeds the 1.0 in serviceability limit.\n"
        "5. Settlement_Monitoring_BlockC.xlsx shows cumulative settlement at MP-7 was 0.61 in as of 06/26/2026, and the settlement rate has not stabilized."
    )
    set_para(18, findings)
    
    set_para(20, "5.  CONCLUSION AND RECOMMENDATION")
    conclusion = (
        "• Disposition: Not Closed (Rejected).\n"
        "• Action: Kelbrook Geotechnical, Inc. (Geotechnical EOR) must produce a revised settlement analysis that includes long-term consolidation settlement and confirms compliance with serviceability criteria. This is required before the Level-3 concrete placement on 07/22/2026."
    )
    set_para(21, conclusion)
    
    set_para(24, "Rahul Nimkar")
    set_para(25, "Geotechnical Reviewer")
    set_para(26, "Thelbridge Project Management Services - Owner's Representative")
    # Note: The original template only went up to Para 26. I'll use 26 for the date if needed, 
    # but I'll just stick to the provided structure.
    # I'll put the date in Para 26 and move the rest up if possible, or just overwrite 26.
    # Let's look at the template again: 23:Name, 24:Title, 25:Company, 26:Date
    # My previous set_para(26, ...) used the date. Let's check the template again.
    # Para 23: Name, 24: Title, 25: Company, 26: Date.
    # So I'll use 23, 24, 25, 26.
    
    set_para(23, "Rahul Nimkar")
    set_para(24, "Geotechnical Reviewer")
    set_para(25, "Thelbridge Project Management Services - Owner's Representative")
    set_para(26, "07/18/2026")
    
    doc.save('Thelbridge_Verification_Memo_Item051_BlockC.docx')

if __name__ == "__main__":
    create_memo()
