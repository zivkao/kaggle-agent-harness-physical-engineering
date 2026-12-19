from docx import Document
from docx.shared import Pt

doc = Document()

# Memo Header
p = doc.add_paragraph()
p.add_run("MEMORANDUM").bold = True
p.alignment = 1 # Center

doc.add_paragraph("To: Lena Kovalchuk (System Operations Center)")
doc.add_paragraph("From: Reviewing Engineer, P.E. (DER Program Office)")
doc.add_paragraph("Date: July 14, 2025")
doc.add_paragraph("Subject: Permission to Operate Determination - Corwyn Office Complex PV (PXA-2023-0629)")

doc.add_paragraph()

# Determination
doc.add_paragraph("Permission to Operate can be issued on 08/04/2025.")

# Basis
doc.add_paragraph("Basis for Determination:")
doc.add_paragraph("The following requirements from the Interconnection Service Agreement (ISA) and commissioning protocols have been satisfied as of 07/14/2025:")

items = [
    "The Interconnection Service Agreement (ISA-Corwyn-OfficeComplex) was executed on 09/12/2024.",
    "Utility facilities (RTU, POI recloser, and revenue meter RM-0629) were commissioned and accepted by SCADA/EMS Engineering, Distribution Protection Engineering, and Alleniom Metering on 07/08/2025.",
    "Telemetry was confirmed live at the SOC by the SOC Shift Supervisor (L. Kovalchuk) on 07/08/2025.",
    "The required witness test (WT-0629-01) was held and passed on 07/08/2025.",
    "Final AHJ approval (Permit WEP-25-0317) was received from the City of Wrenford on 07/02/2025.",
    "Inverters (Vexlar VX-140C) are verified as certified per CEL-2025-Q2."
]

for item in items:
    doc.add_paragraph(item, style='List Bullet')

doc.add_paragraph()
doc.add_paragraph("Sincerely,")
doc.add_paragraph()
doc.add_paragraph("__________________________")
doc.add_paragraph("Reviewing Engineer, P.E.")
doc.add_paragraph("DER Program Office")

doc.save('/filesystem/Corwyn_PTO_Memo.docx')
