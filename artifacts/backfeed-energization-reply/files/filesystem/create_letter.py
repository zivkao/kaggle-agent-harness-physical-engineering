from docx import Document
from docx.shared import Pt

def create_letter():
    doc = Document()
    
    # Header
    header = doc.add_paragraph()
    run = header.add_run("ALLENIOM UTILITIES\nDER PROGRAM OFFICE\n4200 Veldmere Boulevard, Halston, Alleron 01HA\n(612) 555-0100\nalleniom.com")
    run.bold = True
    
    doc.add_paragraph("")
    
    # Date
    doc.add_paragraph("July 14, 2025")
    
    doc.add_paragraph("")
    
    # Recipient
    recipient = doc.add_paragraph()
    recipient.add_run("Imogen Strathe\nProject Manager\nHalbray Community Solar LP\n6120 Halbray Road\nKelloway Township, Alleron 07KT")
    
    doc.add_paragraph("")
    
    # Subject
    subject = doc.add_paragraph()
    subject.add_run("RE: Pre-PTO Backfeed Request - Halbray Field Solar Site 3 (PXA-2024-0002)")
    subject.runs[0].bold = True
    
    doc.add_paragraph("")
    
    # Body
    doc.add_paragraph("Dear Ms. Strathe,")
    
    doc.add_paragraph(
        "We have reviewed your request dated July 9, 2025, to energize the Halbray Field Solar Site 3 (PXA-2024-0002) "
        "from feeder ALN-159 on July 29, 2025, for pre-PTO backfeed purposes."
    )
    
    doc.add_paragraph(
        "We can confirm that energization on July 29, 2025, is possible, provided that the Kelloway Township "
        "final electrical inspection is successfully completed and the Kelloway Township Building Department "
        "grants final approval no later than July 29, 2025."
    )
    
    doc.add_paragraph(
        "This requirement rests on the condition specified in the Kelloway Township Electrical Permit "
        "(EP-25-0418): \"No permitted work shall be energized before final approval.\""
    )
    
    doc.add_paragraph(
        "The primary obstacle to the requested date is the pending AHJ final inspection, which is currently "
        "booked for July 24, 2025. The permit holder, Tamsworth Electrical Constructors Inc., must ensure "
        "this inspection is successfully completed and that the Kelloway Township Building Department "
        "issues the final approval before the July 29, 2025 deadline."
    )
    
    doc.add_paragraph(
        "Regarding the technical readiness of the site, the utility-owned RTU and POI recloser site acceptance "
        "procedures were completed and accepted as of July 7, 2025. Please note that coordination regarding "
        "backfeed switching (Distribution Operations), verification of the site's queue position (Meera Vellanki), "
        "and verification of the System Impact Study (SIS) conditions (Interconnection Studies) is currently "
        "in progress and must also be finalized prior to the backfeed."
    )
    
    doc.add_paragraph("Sincerely,")
    
    doc.add_paragraph("\nDER Program Office\nAlleniom Utilities")
    
    doc.save('/filesystem/Halbray_Backfeed_Reply.docx')

if __name__ == "__main__":
    create_letter()
