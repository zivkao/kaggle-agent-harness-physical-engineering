import openpyxl
import sys

def find_inverter(file_path, sheet_name, search_term):
    wb = openpyxl.load_workbook(file_path)
    if sheet_name not in wb.sheetnames:
        print(f"Sheet {sheet_name} not found")
        return False
    sheet = wb[sheet_name]
    for row in sheet.iter_rows():
        for cell in row:
            if cell.value and search_term.lower() in str(cell.value).lower():
                print(f"Found: {cell.value}")
                return True
    return False

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python3 find_inverter.py <file> <sheet> <search_term>")
        sys.exit(1)
    if not find_inverter(sys.argv[1], sys.argv[2], sys.argv[3]):
        print("Not found")
