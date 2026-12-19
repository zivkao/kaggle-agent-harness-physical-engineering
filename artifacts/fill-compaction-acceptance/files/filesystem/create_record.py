from docx import Document
from docx.shared import Pt

doc = Document('/filesystem/Thelbridge_Materials_Acceptance_Record_TEMPLATE.docx')

# Since the template might have some formatting, we'll just add the content.
# But the template is basically just headings.
# Let's just rebuild it more cleanly.

doc = Document()

def add_heading(text, level):
    h = doc.add_heading(text, level)
    return h

def add_paragraph(text):
    p = doc.add_paragraph(text)
    return p

# Header
p = doc.add_paragraph()
p.add_run("THELBRIDGE PROJECT MANAGEMENT SERVICES\n").bold = True
p.add_run("500 South High Street, Suite 720, Columbus, OH 43215 | (614) 555-0125 | thelbridgepm.com\n").bold = True
p.add_run("MATERIALS ACCEPTANCE RECORD").bold = True

# To/From/Date/Subject
doc.add_paragraph("To: Rowan Bay Constructors, Inc.")
doc.add_paragraph("From: Thelbridge Project Management Services")
doc.add_paragraph("Date: 07/15/2026")
doc.add_paragraph("Subject: Acceptance Determination: Block A Slab-on-Grade Fill Compaction (Lift 6)")

# 1. PURPOSE
add_heading("1. PURPOSE", 2)
add_paragraph("This record provides the verification for Item 054 on the verification register, determining the acceptance of the slab-on-grade fill compaction testing conducted on 07/08/2026 for Block A.")

# 2. DOCUMENTS REVIEWED
add_heading("2. DOCUMENTS REVIEWED", 2)
doc.add_paragraph("• Spec_312000_Earth_Moving_Rev3.pdf (03/06/2026)")
doc.add_paragraph("• Fill_Placement_Records_BlockA_SlabOnGrade.xlsx")
doc.add_paragraph("• Field_Density_Report_SF-26-0708.pdf (07/09/2026)")
doc.add_paragraph("• Proctor_D1557_PackageA_Structural_Fill.pdf (09/18/2025)")

# 3. BASIS OF REVIEW
add_heading("3. BASIS OF REVIEW", 2)
add_paragraph("The basis of acceptance is Specification Section 31 20 00, Article 3.4.B.")
add_paragraph("Acceptance Criteria:")
add_paragraph("• Dry density ≥ 95% of the maximum dry density (determined by ASTM D1557 Method C).")
add_paragraph("• Moisture content within -1% to +2% of the optimum moisture content (determined by ASTM D1557 Method C).")
add_paragraph("The governing Proctor reference for this fill is Vantree Report VMT-25-0918-P04 (ASTM D1557 Method C), which establishes γd,max = 128.4 pcf and wopt = 9.2%.")

# 4. FINDINGS
add_heading("4. FINDINGS", 2)
doc.add_paragraph("1. The Field Density Report SF-26-0708 used the incorrect reference Proctor (ASTM D698 Method A, γd,max = 118.6 pcf, wopt = 12.1%) instead of the required ASTM D1557 Method C (VMT-25-0918-P04, γd,max = 128.4 pcf, wopt = 9.2%).")
doc.add_paragraph("2. The Field Density Report SF-26-0708 failed to evaluate or report on the moisture content requirement, only providing a 'PASS' designation for density.")
doc.add_paragraph("3. Even when evaluated against the correct governing Proctor (VMT-25-0918-P04), the moisture content at test locations FD-14 (6.1%) and FD-17 (5.8%) fails the required -1% to +2% range (8.2% to 11.2%).")
doc.add_paragraph("4. The reported testing method was ASTM D698, which contradicts the required ASTM D1557 Method C basis for the compaction criteria.")

# 5. CONCLUSION AND RECOMMENDATION
add_heading("5. CONCLUSION AND RECOMMENDATION", 2)
add_paragraph("REJECTED").bold = True
add_paragraph("The compaction testing for Lift 6 of the Block A slab-on-grade fill is non-compliant with Specification Section 31 20 00. No construction shall proceed on this fill until the following are provided:")
doc.add_paragraph("• A revised Field Density Report using the correct ASTM D1557 Method C Proctor (VMT-25-0918-P04) that explicitly confirms compliance for BOTH dry density (≥ 95%) and moisture content (-1% to +2% of optimum).")
doc.add_paragraph("• Verification that all preceding lifts (Lifts 1-5) have been tested and accepted under the same compliant criteria.")

# Signatures
doc.add_paragraph("\n\n__________________________")
doc.add_paragraph("Name: [Engineer Name]")
doc.add_paragraph("Title: Project Engineer")
doc.add_paragraph("Thelbridge Project Management Services - Owner's Representative")
doc.add_paragraph("Date: 07/15/2026")

doc.save('/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx')
