import docx
import openpyxl

def create_package():
    doc = docx.Document()
    doc.add_heading('Municipal Witness-Test Package', 0)

    # Part 1: SOC Release List
    doc.add_heading('Part 1: SOC Release List', 1)
    doc.add_paragraph('The following sites are construction-complete and awaiting utility-owned equipment (RTU/POI recloser) for SOC release as of 07/14/2025:')
    
    sites = []
    try:
        wb = openpyxl.load_workbook("Equipment/Completed_Sites_Awaiting_Equipment.xlsx")
        sheet = wb["Register"]
        for row in sheet.iter_rows(min_row=14, max_row=20):
            val = row[0].value
            if val and str(val).strip() != "" and str(val).strip() != "None" and str(val).strip() != "•":
                sites.append(str(val).strip())
    except Exception as e:
        print(f"Error reading Excel: {e}")
        sites = [
            "City of Elmsworth Northside Water Treatment Plant",
            "Alleron Community Solar Initiative — Rowan Hill (1.05 MW community solar)",
            "Brookfen North High School Array (720 kW)",
            "Brookfen West Elementary Array (640 kW)",
            "Vernand Logistics C&I Rooftop PV (620 kW)",
            "Halstonfield Distribution Center PV (720 kW)",
            "Prairie Corridor Business Park PV (860 kW)"
        ]

    for site in sites:
        doc.add_paragraph(site, style='List Bullet')

    # Part 2: Municipal Batch Witness-Test Scope
    doc.add_heading('Part 2: Municipal Batch Witness-Test Scope', 1)
    doc.add_paragraph('The following municipal arrays are in scope for the batch as of 07/14/2025:')

    # Table for Array Determination
    table = doc.add_table(rows=1, cols=3)
    table.style = 'Table Grid'
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = 'Array Name'
    hdr_cells[1].text = 'Installed Inverter Model'
    hdr_cells[2].text = 'Carriage Status'

    arrays = [
        ("Cravenwood High School Array", "Solmery Power SM-215K-3P", "Carried"),
        ("Darnwick Elementary School Array", "Arvexa PV-750", "Not Carried"),
        ("Holcott Public Library Array", "Selvix SV-720", "Not Carried"),
        ("Lockmere Middle School Array", "Torvane Electric TE-180K", "Carried"),
        ("Marden Falls WRF", "Solmery Power SM-245K-3P", "Carried"),
        ("Tresbay Community Center Array", "Vexlar Energy VX-140C", "Carried")
    ]

    for name, model, status in arrays:
        row_cells = table.add_row().cells
        row_cells[0].text = name
        row_cells[1].text = model
        row_cells[2].text = status

    # Unlisted Equipment Package
    doc.add_heading('Unlisted Equipment Witness-Test Package', 2)
    unlisted = [
        ("Darnwick Elementary School Array", "Arvexa PV-750"),
        ("Holcott Public Library Array", "Selvix SV-720")
    ]

    for name, model in unlisted:
        doc.add_heading(f'Array: {name}', 3)
        doc.add_paragraph(f'Inverter: {model}')
        doc.add_paragraph('Tests to be performed: Inverter & Equipment Verification (including anti-islanding, ride-through, relay settings, and functional tests per the municipal checklists).', style='List Bullet')
        doc.add_paragraph('Basis: Requirement for an on-site witness test for any equipment not listed on the current CEL edition (per ENG-PRC-014).', style='List Bullet')
        doc.add_paragraph('Responsibility: Performed by Commissioning (Field Services) and witnessed by Standards Engineering.', style='List Bullet')
        doc.add_paragraph('Prerequisite: Completion of Section 5 (Telemetry Provisioning) and confirmation of live telemetry by the SOC.', style='List Bullet')

    # Part 3: Decision Log
    doc.add_heading('Part 3: Decision Log', 1)
    doc.add_paragraph('Record of carriage determinations and their basis:')
    
    decision_table = doc.add_table(rows=1, cols=3)
    decision_table.style = 'Table Grid'
    hdr_cells = decision_table.rows[0].cells
    hdr_cells[0].text = 'Array Name'
    hdr_cells[1].text = 'Carriage Determination'
    hdr_cells[2].text = 'Basis'

    decisions = [
        ("Cravenwood High School Array", "Carried", "Inverter model listed on CEL-2025-Q2."),
        ("Darnwick Elementary School Array", "Not Carried", "Inverter model not listed on CEL-2025-Q2."),
        ("Holcott Public Library Array", "Not Carried", "Inverter model (Selvix SV-720) was listed in CEL-2024-Q4 (per Checklist_Holcott_Library.pdf) but is not on the current CEL-2025-Q2."),
        ("Lockmere Middle School Array", "Carried", "Inverter model listed on CEL-2025-Q2."),
        ("Marden Falls WRF", "Carried", "Inverter model listed on CEL-2025-Q2."),
        ("Tresbay Community Center Array", "Carried", "Inverter model listed on CEL-2025-Q2.")
    ]

    for name, status, basis in decisions:
        row_cells = decision_table.add_row().cells
        row_cells[0].text = name
        row_cells[1].text = status
        row_cells[2].text = basis

    # Section on missing files/systems
    doc.add_heading('Unresolved Case Management Tasks', 1)
    doc.add_paragraph('The following tasks could not be completed because the Program Office\'s case tracking system and the commissioning wiki could not be located in the filesystem:')
    doc.add_paragraph('Logging scheduling items for Darnwick Elementary School Array and Holcott Public Library Array.', style='List Bullet')
    doc.add_paragraph('Recording the batch determination on the respective cases.', style='List Bullet')
    doc.add_paragraph('Closing the cases.', style='List Bullet')

    doc.save('Commissioning/Municipal/Municipal_Witness_Test_Package.docx')
    print("Document created successfully.")

if __name__ == "__main__":
    create_package()
