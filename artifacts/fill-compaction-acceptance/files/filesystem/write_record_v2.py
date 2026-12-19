from docx import Document
import datetime

doc = Document('/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx')

def find_and_replace(heading_text, content_text):
    for i, p in enumerate(doc.paragraphs):
        if heading_text in p.text:
            # The content should be the next non-empty paragraph
            for j in range(i + 1, len(doc.paragraphs)):
                if doc.paragraphs[j].text.strip() != "":
                    doc.paragraphs[j].text = content_text
                    return
            # If no non-empty paragraph found, just use the next one
            doc.paragraphs[i+1].text = content_text
            return

# Header info
# We'll just overwrite the first few paragraphs as they are fixed in the template
doc.paragraphs[3].text = "Verification Register Item 054"
doc.paragraphs[4].text = "Thelbridge Project Management Services"
doc.paragraphs[5].text = datetime.date.today().strftime('%B %d, %Y')
doc.paragraphs[6].text = "Acceptance Determination: Block A Slab-on-Grade Fill Compaction"

# Purpose
purpose = (
    "This record addresses the acceptance determination for Item 054 on the Birchwood Village Expansion, Package A "
    "verification register, regarding the slab-on-grade fill compaction testing performed by Vantree Materials Testing "
    "on 07/08/2026."
)
find_and_replace("1.  PURPOSE", purpose)

# Docs
docs = (
    "• Specification Section 31 20 00, Earth Moving (Rev.3, 03/06/2026)\n"
    "• Field Density Report SF-26-0708 (07/09/2026)\n"
    "• Vantree Materials Testing Report VMT-25-0918-P04 (09/18/2025)\n"
    "• Fill Placement and Grading Records - Block A Slab-on-Grade (07/08/2026)"
)
find_and_replace("2.  DOCUMENTS REVIEWED", docs)

# Basis
basis = (
    "The acceptance basis is Specification Section 31 20 00, Earth Moving, Article 3.4.B. "
    "Structural fill must be placed and compacted to a dry density of not less than 95% of the maximum dry density (MDD) "
    "determined by ASTM D1557 Method C, and at a moisture content within -1% to +2% of the optimum moisture content (OMC) "
    "determined by the same method. The governing MDD (128.4 pcf) and OMC (9.2%) were established in Vantree Report "
    "VMT-25-0918-P04 (ASTM D1557 Method C) and are documented in the Contractor's Fill Placement and Grading Records."
)
find_and_replace("3.  BASIS OF REVIEW", basis)

# Findings
findings = (
    "1. The Field Density Report (SF-26-0708) utilized an incorrect reference Proctor (ASTM D698 Method A, MDD 118.6 pcf, OMC 12.1%) "
    "rather than the governing ASTM D1557 Method C Proctor (MDD 128.4 pcf, OMC 9.2%) specified by Section 31 20 00.\n"
    "2. The Field Density Report (SF-26-0708) failed to evaluate or record moisture content compliance, only providing a 'PASS' designation for density.\n"
    "3. Evaluation of the test results against the correct governing Proctor (MDD 128.4 pcf, OMC 9.2%) shows the following:\n"
    "   - FD-14: 124.8 pcf (97.2% compaction) and 6.1% moisture (Requirement: 8.2% to 11.2%). FAILED moisture.\n"
    "   - FD-15: 123.5 pcf (96.2% compaction) and 9.8% moisture (Requirement: 8.2% to 11.2%). PASSED.\n"
    "   - FD-16: 122.9 pcf (95.7% compaction) and 10.4% moisture (Requirement: 8.2% to 11.2%). PASSED.\n"
    "   - FD-17: 126.1 pcf (98.2% compaction) and 5.8% moisture (Requirement: 8.2% to 11.2%). FAILED moisture."
)
find_and_replace("4.  FINDINGS", findings)

# Conclusion
conclusion = (
    "REJECTED. The fill placement is non-compliant with the moisture content requirements of Specification Section 31 20 00. "
    "The Contractor must provide a revised Field Density Report for Lift 6 and all preceding lifts that utilizes the "
    "correct ASTM D1557 Method C Proctor and explicitly verifies that both dry density and moisture content are "
    "within the specified limits for every test location before any subsequent construction can proceed on this fill."
)
find_and_replace("5.  CONCLUSION AND RECOMMENDATION", conclusion)

doc.save('/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx')
