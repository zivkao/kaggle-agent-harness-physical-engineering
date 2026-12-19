import docx
from docx import Document

def create_memo():
    doc = Document('Thelbridge_Verification_Memo_TEMPLATE_v1.docx')
    
    def set_para(idx, text):
        while len(doc.paragraphs) <= idx:
            doc.add_paragraph("")
        doc.paragraphs[idx].text = text

    # We'll add CC at 5, shifting everything from 5 onwards.
    # 0-2: Header
    # 3: To
    # 4: From
    # 5: CC (New)
    # 6: Date
    # 7: Subject
    # 8: 1. PURPOSE (Heading)
    # 9: Content
    # 10: empty
    # 11: 2. DOCUMENTS REVIEWED (Heading)
    # 12: Content
    # 13: empty
    # 14: 3. BASIS OF REVIEW (Heading)
    # 15: Content
    # 16: empty
    # 17: 4. FINDINGS (Heading)
    # 18: Content
    # 19: empty
    # 20: 5. CONCLUSION AND RECOMMENDATION (Heading)
    # 21: Content
    # 22: empty
    # 23: empty
    # 24: Name
    # 25: Title
    # 26: Company
    # 27: Date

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
        "5. Settlement_Monitoring_BlockC.xlsx shows cumulative settlement was 0.22 in as of 06/28/2026, with a non-stabilized settlement rate. Note: This value (0.22 in) conflicts with the reading of 0.61 in on 06/26/2026 noted in the Verification Register; the discrepancy must be resolved to confirm actual current settlement levels."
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
    set_para(27, "07/18/2026")
    
    # Clean up any unwanted duplicate/empty headings that might have been left from the template.
    # The template's original headings were at 7, 10, 13, 16, 19.
    # In our new scheme (with CC at 5), they are at 8, 11, 14, 17, 20.
    # So we must clear 7, 10, 13, 16, 19.
    for idx in [7, 10, 13, 16, 19]:
        if idx < len(doc.paragraphs):
            doc.paragraphs[idx].text = ""

    doc.save('Thelbridge_Verification_Memo_Item051_BlockC.docx')

if __name__ == "__main__":
    create_memo()
