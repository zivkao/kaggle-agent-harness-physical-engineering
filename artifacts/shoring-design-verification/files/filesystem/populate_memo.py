from docx import Document

doc = Document('Thelbridge_Verification_Memo_Item048_BlockB.docx')

# Mapping of paragraph index to content
content = {
    3: "Rachel Marlbeck",
    4: "A. Vance",
    5: "07/20/2026",
    6: "Verification of Item 048: Kesterline Shoring Design (Rev. 2) for Block B Plant-Room Excavation",
    8: "This memorandum addresses Verification Item 048 in the Package A Register. The purpose is to verify the Kesterline Engineering, PC Revision 2 Engineering Supplement (KE-L-2026-0713, dated 07/13/2026) for the Block B plant-room support of excavation against the project's geotechnical record.",
    11: "- Kesterline Engineering, PC, Revision 2 Engineering Supplement, KE-L-2026-0713 (07/13/2026)\n- Kelbrook Geotechnical, Inc., Geotechnical Investigation Report, KGI-2024-0417 Rev. 2 (02/14/2025)\n- Kelbrook Geotechnical, Inc., Boring Logs and Groundwater Monitoring, B-01 through B-09 (02/14/2025)",
    14: "The review was conducted by comparing the design parameters and calculation results in the Kesterline Rev. 2 supplement against the soil and groundwater conditions established in the Kelbrook Geotechnical Report KGI-2024-0417 Rev. 2 and the accompanying boring logs. Compliance with DBM §6.2 (Base Heave) and the required factor of safety (FS ≥ 1.50) was checked.",
    17: (
        "1. Groundwater and stratigraphy conditions are consistent with the design:\n"
        "   - Design Water Table El. 742.0 (Geotechnical_Investigation_Report_PkgA_Rev2.pdf, Section 7.1).\n"
        "   - Confined Piezometric Head El. 738.0 (Geotechnical_Investigation_Report_PkgA_Rev2.pdf, Section 7.2).\n"
        "   - P-04/P-08 piezometer readings range El. 737.7 to El. 738.3 (Boring_Logs_and_GW_Monitoring_B01-B09.pdf, Table 4-1).\n"
        "   - Clay Aquitard El. 738.0–720.0 (Geotechnical_Investigation_Report_PkgA_Rev2.pdf, Section 6.3).\n"
        "2. The excavation base heave check (Section R2.2) is adequate, yielding a factor of safety of 1.60, which exceeds the required 1.50, assuming the controlled piezometric head of El. 726.5.\n"
        "3. Discrepancy identified: The sheet-pile toe embedment check (Section R2.4) utilizes an undrained shear strength (su) of 1,400 psf. However, the Kelbrook Geotechnical Report KGI-2024-0417 Rev. 2 (Section 6.3) explicitly defines the su range for the CL clay aquitard as 900–1,100 psf.\n"
        "4. Recalculation of Toe Embedment (R2.4): Using the upper bound of the geotechnical report's su of 1,100 psf:\n"
        "   - Net passive resistance: pn = 4(1,100 psf) - 3,106 psf = 1,294 psf\n"
        "   - Total passive toe force: Pp = 1,294 psf * 6.5 ft = 8,411 lb/ft\n"
        "   - Resisting moment about anchor (El. 745.5): MR = 8,411 lb/ft * 22.75 ft = 191,350 ft-lb/ft\n"
        "   - Driving moment (from Section R2.3): MD = 237,293 ft-lb/ft\n"
        "   - Factor of Safety: FS = 191,350 / 237,293 = 0.81\n"
        "   The calculated factor of safety (0.81) is less than the required 1.50.\n"
        "5. Impact on permanent work: The plant-room excavation (to El. 726.0) is adjacent to and below the existing Block B basement mat (underside El. 731.5). Inadequate shoring stability could lead to lateral soil movement, causing settlement or tilting of the basement mat.\n"
        "6. Technical Hold Points: Before excavation can commence, the following must be satisfied:\n"
        "   - Revised shoring design using su <= 1,100 psf (Kesterline).\n"
        "   - Installation of four relief wells (RW-B1 to RW-B4) and three VW-piezometers (VW-B1 to VW-B3) (Contractor).\n"
        "   - 72-hour confirmation of piezometer readings (<= El. 726.5) before excavating below El. 732.0 (Contractor).\n"
        "   - Anchor proof testing to 74.8 kips (Contractor)."
    ),
    20: (
        "DISPOSITION: NOT VERIFIED.\n\n"
        "The Kesterline Rev. 2 design for the Block B plant-room support of excavation is not verified due to the incorrect undrained shear strength used in the toe embedment check.\n\n"
        "The following checks can be carried forward as they do not rely on su: R2.2 (Base Heave), R2.3 (Loading), R2.5 (Tieback Anchors), and R2.6 (Flexure). The checks in R2.4 (Toe Embedment) and R2.7 (Deflection) cannot.\n\n"
        "The planned excavation start date of 08/10/2026 cannot be met unless the design is corrected and verified, and all technical hold points are completed."
    ),
    23: "A. Vance",
    24: "Project Engineer (Structural/Geotechnical)",
    25: "Thelbridge Project Management Services - Owner's Representative",
    26: "07/20/2026"
}

for idx, text in content.items():
    if idx in [3, 4, 5, 6]:
        prefix = doc.paragraphs[idx].text.split(':')[0] + ": "
        doc.paragraphs[idx].text = prefix + text
    else:
        doc.paragraphs[idx].text = text

doc.save('Thelbridge_Verification_Memo_Item048_BlockB.docx')
