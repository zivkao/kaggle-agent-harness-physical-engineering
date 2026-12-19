from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

def create_memo():
    doc = Document()
    
    # Title/Header
    header = doc.add_paragraph()
    header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = header.add_run("MEMORANDUM")
    run.bold = True
    run.font.size = Pt(14)

    doc.add_paragraph("To: Callaway")
    doc.add_paragraph("From: [Engineer Signature]")
    doc.add_paragraph("Date: 10/31/2026")
    doc.add_paragraph("Subject: Emergency Spillway Revisions - C-9 Sheet Review")
    doc.add_paragraph("_" * 50)

    # 1. G-4 Sufficiency
    doc.add_heading("1. G-4 Sufficiency", level=1)
    doc.add_paragraph(
        "The current C-9 sheet is insufficient to satisfy Dale's comment G-4. While dimensioning and apron details "
        "are provided, the sheet lacks the required hydraulic sizing calculations for the weir capacity. "
        "Additionally, there is a conflict in the freeboard dimensioning: the Plan View Callouts imply "
        "a freeboard of 0.59' (2,858.50' crest - 2,857.91' WSEL) per DSR_Ph3_Improvement_Plans_C1-C9.pdf, "
        "whereas the Detail Callouts state the weir crest is 0.71' above the 100-year water surface per "
        "DSR_Ph3_Improvement_Plans_C1-C9.pdf. The correct freeboard value cannot be determined until this discrepancy is resolved."
    )

    # 2. Master Study Amendment
    doc.add_heading("2. Master Study Amendment", level=1)
    doc.add_paragraph(
        "The proposed revisions to the emergency spillway do not trigger an amendment to the accepted Master "
        "Drainage Study. The Phase 3 detention allocation remains at 6.4 ac-ft per DSR_Master_Drainage_Study.pdf "
        "(Section 7.1), and the revisions do not alter this required storage volume. The acceptance of the "
        "Master Drainage Study (Revision 1, February 2022) is confirmed per FCD_MDS_Acceptance_Letter.pdf."
    )

    # 3. C-9 Details
    doc.add_heading("3. C-9 Details", level=1)
    doc.add_paragraph("The following details should be reflected on the revised C-9:")
    
    doc.add_paragraph("Spillway Detail:", style='List Bullet')
    doc.add_paragraph("Dimensions: 20' length, 6' width (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')
    doc.add_paragraph("Crest Elevation: 2,858.50' (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')
    doc.add_paragraph("Surface Material: compacted fill with rip-rap protection (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')
    doc.add_paragraph("Apron Details: 15' x 20' grouted rip-rap, D50 = 12\" (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')

    doc.add_paragraph("Basin Notes:", style='List Bullet')
    doc.add_paragraph("Bottom Elevation: 2,851.00' (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')
    doc.add_paragraph("Top of Berm Elevation: 2,859.20' (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')
    doc.add_paragraph("Side Slopes: 4H:1V (interior), 3H:1V (exterior) (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')
    doc.add_paragraph("100-year WSEL: 2,857.91' (per DSR_Ph3_Improvement_Plans_C1-C9.pdf)", style='List Bullet')
    doc.add_paragraph("Note: The freeboard dimensioning remains in conflict between the Plan View (0.59') and the Detail Callouts (0.71') per DSR_Ph3_Improvement_Plans_C1-C9.pdf and requires resolution.", style='List Bullet')

    # 4. Overflow Path
    doc.add_heading("4. Overflow Path", level=1)
    doc.add_paragraph(
        "Once the overflow leaves the east berm, it is conveyed via the overflow path (Common-Area Parcel 'E' "
        "to Windmill Ln. gutter) per DSR_Ph3_Improvement_Plans_C1-C9.pdf."
    )

    # Basis of Conclusions (as required by the task)
    doc.add_page_break()
    doc.add_heading("Basis of Conclusions", level=1)
    
    doc.add_heading("Source Conditions", level=2)
    doc.add_paragraph("• DSR_Ph3_Improvement_Plans_C1-C9.pdf: Specifies emergency spillway dimensions (20' length, 6' width), crest elevation (2,858.50'), apron details (15' x 20' grouted rip-rap, D50 = 12\"), basin geometry (2,851.00' bottom, 2,859.20' top of berm, 2,857.91' 100-year WSEL), and the overflow path (Common-Area Parcel \"E\" to Windmill Ln. gutter).", style='List Bullet')
    doc.add_paragraph("• DSR_Ph3_QAQC_Checklist.xlsx: Defines the scope of the Phase 3 plan set (Sheets C-1 through C-9).", style='List Bullet')
    doc.add_paragraph("• DSR_Master_Drainage_Study.pdf: Establishes that the Phase 3 detention allocation is 6.4 ac-ft and specifies that any change to this allocation requires a formal amendment to the study.", style='List Bullet')
    doc.add_paragraph("• DSR_Ph3_Hydrology_Worksheet.xlsx: Confirms the Phase 3 hydrologic basis and peak flows.", style='List Bullet')
    doc.add_paragraph("• FCD_MDS_Acceptance_Letter.pdf: Confirms the formal acceptance of the Master Drainage Study (Revision 1, February 2022).", style='List Bullet')
    doc.add_paragraph("• CC-PW_Ph2_Comments_1st_2nd.pdf: Provides reference for previous drainage review comments.", style='List Bullet')

    doc.add_heading("Source Discrepancies", level=2)
    doc.add_paragraph("• Freeboard Calculation: DSR_Ph3_Improvement_Plans_C1-C9.pdf (Plan View Callouts) implies a freeboard of 0.59' (2,858.50' crest - 2,857.91' WSEL), whereas DSR_Ph3_Improvement_Plans_C1-C9.pdf (Detail Callouts) explicitly states the weir crest is \"0.71' above 100-year water surface.\"", style='List Bullet')

    doc.save("/filesystem/Memo_to_Callaway_Spillway_2026-10-31.docx")

if __name__ == "__main__":
    create_memo()
