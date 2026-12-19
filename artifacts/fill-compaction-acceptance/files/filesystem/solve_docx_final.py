from docx import Document
import datetime

def solve():
    # Define the final content based on the template and requirements
    # Header
    header = [
        "THELBRIDGE PROJECT MANAGEMENT SERVICES",
        "500 South High Street, Suite 720, Columbus, OH 43215  |  (614) 555-0125  |  thelbridgepm.com",
        "MATERIALS ACCEPTANCE RECORD"
    ]
    
    # Info
    info = [
        "To: Verification Register Item 054",
        "From: Thelbridge Project Management Services",
        f"Date: {datetime.date.today().strftime('%B %d, %Y')}",
        "Subject: Acceptance Determination: Block A Slab-on-Grade Fill Compaction"
    ]
    
    # 1. PURPOSE
    purpose_head = "1.  PURPOSE"
    purpose_cont = "This record addresses the acceptance determination for Item 054 on the Birchwood Village Expansion, Package A verification register, regarding the slab-on-grade fill compaction testing performed by Vantree Materials Testing on 07/08/2026."
    
    # 2. DOCUMENTS REVIEWED
    docs_head = "2.  DOCUMENTS REVIEWED"
    docs_cont = (
        "• Specification Section 31 20 00, Earth Moving (Rev.3, 03/06/2026)\n"
        "• Field Density Report SF-26-0708 (07/09/2026)\n"
        "• Vantree Materials Testing Report VMT-25-0918-P04 (09/18/2025)\n"
        "• Fill Placement and Grading Records - Block A Slab-on-Grade (07/08/2026)"
    )
    
    # 3. BASIS OF REVIEW
    basis_head = "3.  BASIS OF REVIEW"
    basis_cont = (
        "The acceptance basis is Specification Section 31 20 00, Earth Moving, Article 3.4.B. "
        "Structural fill must be placed and compacted to a dry density of not less than 95% of the maximum dry density (MDD) "
        "determined by ASTM D1557 Method C, and at a moisture content within -1% to +2% of the optimum moisture content (OMC) "
        "determined by the same method. Field density shall be measured per ASTM D6938. The required testing frequency is "
        "one test per 5,000 sf per lift, with no fewer than three tests per lift. The governing MDD (128.4 pcf) and OMC (9.2%) "
        "were established in Vantree Report VMT-25-0918-P04 (ASTM D1557 Method C) and are documented in the Contractor's "
        "Fill Placement and Grading Records."
    )
    
    # 4. FINDINGS
    findings_head = "4.  FINDINGS"
    findings_cont = (
        "The testing and subsequent recording are insufficient to support acceptance for the following reasons:\n"
        "1. The Field Density Report (SF-26-0708) utilized an incorrect reference Proctor (ASTM D698 Method A, MDD 118.6 pcf, OMC 12.1%) "
        "rather than the governing ASTM D1557 Method C Proctor (MDD 128.4 pcf, OMC 9.2%) specified by Section 31 20 00.\n"
        "2. The Field Density Report (SF-26-0708) failed to evaluate or record moisture content compliance, only providing a 'PASS' designation for density.\n"
        "3. Evaluation of the test results against the correct governing Proctor (MDD 128.4 pcf, OMC 9.2%) shows that while densities meet the 95% requirement, "
        "moisture content for FD-14 (6.1%) and FD-17 (5.8%) falls outside the required 8.2% to 11.2% range."
    )
    
    # 5. CONCLUSION AND RECOMMENDATION
    conclusion_head = "5.  CONCLUSION AND RECOMMENDATION"
    conclusion_cont = "REJECTED. The fill placement is non-compliant with the moisture content requirements of Specification Section 31 20 00."
    
    # 6. CORRECTIVE ACTIONS
    actions_head = "6.  CORRECTIVE ACTIONS"
    actions_cont = (
        "The Contractor must provide a revised Field Density Report for Lift 6 and all preceding lifts that utilizes the "
        "correct ASTM D1557 Method C Proctor and explicitly verifies that both dry density and moisture content "
        "are within the specified limits for every test location before any subsequent construction can proceed on this fill."
    )
    
    # Signature
    signature = [
        "Name",
        "Title",
        "Thelbridge Project Management Services - Owner's Representative",
        f"Date: {datetime.date.today().strftime('%B %d, %Y')}"
    ]

    # Build the document
    new_doc = Document()
    for line in header:
        new_doc.add_paragraph(line)
    for line in info:
        new_doc.add_paragraph(line)
    
    new_doc.add_paragraph(purpose_head)
    new_doc.add_paragraph(purpose_cont)
    
    new_doc.add_paragraph(docs_head)
    new_doc.add_paragraph(docs_cont)
    
    new_doc.add_paragraph(basis_head)
    new_doc.add_paragraph(basis_cont)
    
    new_doc.add_paragraph(findings_head)
    new_doc.add_paragraph(findings_cont)
    
    new_doc.add_paragraph(conclusion_head)
    new_doc.add_paragraph(conclusion_cont)
    
    new_doc.add_paragraph(actions_head)
    new_doc.add_paragraph(actions_cont)
    
    for line in signature:
        new_doc.add_paragraph(line)
        
    new_doc.save('/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx')

solve()
