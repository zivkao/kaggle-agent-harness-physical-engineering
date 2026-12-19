import openpyxl

wb = openpyxl.load_workbook('Birchwood/PackageA/00_Program/Thelbridge_Verification_Register_PkgA.xlsx', data_only=False)
ws = wb['REGISTER']

target_row_idx = None
for row in ws.iter_rows(min_row=2):
    val = row[0].value
    if val is not None:
        val_str = str(val).strip().zfill(3)
        if val_str == '048':
            target_row_idx = row[0].row
            break

if target_row_idx:
    ws.cell(row=target_row_idx, column=9).value = "Design not verified. Kesterline used su = 1,400 psf in R2.4, whereas Geotech Report KGI-2024-0417 Rev.2 specifies 900–1,100 psf. Revised design required."
    ws.cell(row=target_row_idx, column=10).value = "A. Vance"
    ws.cell(row=target_row_idx, column=11).value = "07/20/2026"
    ws.cell(row=target_row_idx, column=12).value = "Open"
    ws.cell(row=target_row_idx, column=13).value = None # Set to None if not verified
    wb.save('Birchwood/PackageA/00_Program/Thelbridge_Verification_Register_PkgA.xlsx')
    print(f"Updated row {target_row_idx}")
else:
    print("Item 048 not found.")
