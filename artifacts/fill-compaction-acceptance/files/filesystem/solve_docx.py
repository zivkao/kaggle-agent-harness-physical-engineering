from docx import Document
import datetime

def solve():
    doc = Document('/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx')

    def replace_after_heading(heading_text, new_text):
        found_heading = False
        for i, p in enumerate(doc.paragraphs):
            if heading_text in p.text:
                found_heading = True
                # Look for the next non-empty paragraph
                for j in range(i + 1, len(doc.paragraphs)):
                    if doc.paragraphs[j].text.strip() != "":
                        doc.paragraphs[j].text = new_text
                        return True
        return False

    # 1. PURPOSE
    purpose = (
        "This record addresses the acceptance determination for Item 054 on the Birchwood Village Expansion, Package A "
        "verification register, regarding the slab-on-grade fill compaction testing performed by Vantree Materials Testing "
        "on 07/08/2026."
    )
    replace_after_heading("1.  PURPOSE", purpose)

    # 2. DOCUMENTS REVIEWED
    docs = (
        "• Specification Section 31 20 00, Earth Moving (Rev.3, 03/06/2026)\n"
        "• Field Density Report SF-26-0708 (07/09/2026)\n"
        "• Vantree Materials Testing Report VMT-25-0918-P04 (09/18/2025)\n"
        "• Fill Placement and Grading Records - Block A Slab-on-Grade (07/08/2026)"
    )
    replace_after_heading("2.  DOCUMENTS REVIEWED", docs)

    # 3. BASIS OF REVIEW
    basis = (
        "The acceptance basis is Specification Section 31 20 00, Earth Moving, Article 3.4.B. "
        "Structural fill must be placed and compacted to a dry density of not less than 95% of the maximum dry density (MDD) "
        "determined by ASTM D1557 Method C, and at a moisture content within -1% to +2% of the optimum moisture content (OMC) "
        "determined by the same method. Field density shall be measured per ASTM D6938. The required testing frequency is "
        "one test per 5,000 sf per lift, with no fewer than three tests per lift. The governing MDD (128.4 pcf) and OMC (9.2%) "
        "were established in Vantree Report VMT-25-0918-P04 (ASTM D1557 Method C) and are documented in the Contractor's "
        "Fill Placement and Grading Records."
    )
    replace_after_heading("3.  BASIS OF REVIEW", basis)

    # 4. FINDINGS
    findings = (
        "The testing and subsequent recording are insufficient to support acceptance for the following reasons:\n"
        "1. The Field Density Report (SF-26-0708) utilized an incorrect reference Proctor (ASTM D698 Method A, MDD 118.6 pcf, OMC 12.1%) "
        "rather than the governing ASTM D1557 Method C Proctor (MDD 128.4 pcf, OMC 9.2%) specified by Section 31 20 00.\n"
        "2. The Field Density Report (SF-26-0708) failed to evaluate or record moisture content compliance, only providing a 'PASS' designation for density.\n"
        "3. Evaluation of the test results against the correct governing Proctor (MDD 128.4 pcf, OMC 9.2%) shows that while densities meet the 95% requirement, "
        "moisture content for FD-14 (6.1%) and FD-17 (5.8%) falls outside the required 8.2% to 11.2% range."
    )
    replace_after_heading("4.  FINDINGS", findings)

    # 5. CONCLUSION AND RECOMMENDATION
    conclusion = "REJECTED. The fill placement is non-compliant with the moisture content requirements of Specification Section 31 20 00."
    replace_after_heading("5.  CONCLUSION AND RECOMMENDATION", conclusion)

    # 6. CORRECTIVE ACTIONS
    # Add a new heading and paragraph at the end before the signature
    # We need to find where the signature starts. 
    # Let's look for "Name" or "Title" in the footer.
    signature_start = -1
    for i, p in enumerate(doc.paragraphs):
        if "Name" in p.text or "Title" in p.text:
            signature_start = i
            break
    
    if signature_start != -1:
        # Insert heading
        new_heading = doc.add_paragraph()
        new_heading.text = "6.  CORRECTIVE ACTIONS"
        # Insert content
        new_content = doc.add_paragraph(
            "The Contractor must provide a revised Field Density Report for Lift 6 and all preceding lifts that utilizes "
            "the correct ASTM D1557 Method C Proctor and explicitly verifies that both dry density and moisture content "
            "are within the specified limits for every test location before any subsequent construction can proceed on this fill."
        )
        # Move them to before the signature
        # Actually doc.add_paragraph adds to the end. Let's just append them and then re-order if necessary, 
        # but a simpler way is to find the index.
        # Since we can't easily move paragraphs in python-docx without some hacks, 
        # let's just find where the signature is and append.
        
    # Wait, if I just add them at the end, they will be after the signature.
    # Let's try to insert them.
    # Actually, the signature part is just paragraphs.
    # Let's find the first signature paragraph and insert before it.
    
    # Let's just rebuild the document if it's too complex, or use a simpler approach.
    # Let's find the paragraph with "Name" and insert before it.
    
    # To insert, we can't easily. Let's try this:
    # Instead of adding at the end, let's find the paragraph after "5. CONCLUSION..." 
    # and use it to find the insertion point.
    
    # Actually, let's just find the index of "Name" and use doc.paragraphs[index].insert_before... no, docx doesn't have that.
    # I will use a workaround: append everything and then find the signature part to be at the end.
    # But the current doc already has the signature.

    # Alternative: Just find the index where the signature starts and use the 'insert' hack if I had it.
    # Since I don't, I will append to the end and then append the signature? No.
    # Let's just use the doc.paragraphs directly and replace the signature's place.

    # Let's try this:
    # Find the signature index.
    # Insert heading and content at that index.
    
    # Re-finding signature start
    sig_idx = -1
    for i, p in enumerate(doc.paragraphs):
        if "Name" in p.text or "Title" in p.text:
            sig_idx = i
            break
    
    if sig_idx != -1:
        # We need to insert. Since we can't insert easily, we will:
        # 1. Create a new document.
        # 2. Copy paragraphs from old doc up to sig_idx.
        # 3. Add new heading and content.
        # 4. Add remaining paragraphs.
        
        new_doc = Document()
        # Copy elements
        for i in range(sig_idx):
            new_doc.add_paragraph(doc.paragraphs[i].text, doc.paragraphs[i].style)
        
        new_doc.add_paragraph("6.  CORRECTIVE ACTIONS")
        new_doc.add_paragraph(
            "The Contractor must provide a revised Field Density Report for Lift 6 and all preceding lifts that utilizes "
            "the correct ASTM D1557 Method C Proctor and explicitly verifies that both dry density and moisture content "
            "are within the specified limits for every test location before any subsequent construction can proceed on this fill."
        )
        
        for i in range(sig_idx, len(doc.paragraphs)):
            new_doc.add_paragraph(doc.paragraphs[i].text, doc.paragraphs[i].style)
            
        new_doc.save('/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx')
    else:
        doc.save('/filesystem/Thelbridge_Materials_Acceptance_Fill_Compaction_2026-0708.docx')

solve()
