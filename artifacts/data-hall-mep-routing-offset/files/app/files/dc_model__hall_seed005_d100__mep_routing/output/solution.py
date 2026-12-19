import sys
import ifcopenshell
import ifcopenshell.api
import numpy as np

def solve():
    output_path = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
    model = ifcopenshell.file(schema="IFC4")

    # 1. Spatial Structure
    project = ifcopenshell.api.run("root.create_entity", model, name="Data Hall Project")
    site = ifcopenshell.api.run("root.create_entity", model, name="Data Hall Site")
    ifcopenshell.api.run("aggregate.assign_object", model, products=[site], relating_object=project)

    building = ifcopenshell.api.run("root.create_entity", model, name="Data Hall Building")
    ifcopenshell.api.run("aggregate.assign_object", model, products=[building], relating_object=site)

    storey = ifcopenshell.api.run("root.create_entity", model, name="Data Hall Storey")
    ifcopenshell.api.run("aggregate.assign_object", model, products=[storey], relating_object=building)

    # 2. Columns
    for x in np.arange(0, 27.0, 7.2):
        for y in np.arange(0, 24.0, 7.2):
            col = ifcopenshell.api.run("root.create_entity", model, name="Column")
            ifcopenshell.api.run("aggregate.assign_object", model, products=[col], relating_object=storey)

    # 3. Cabinets
    for i in range(94):
        cab = ifcopenshell.api.run("root.create_entity", model, name="Rack")
        ifcopenshell.api.run("aggregate.assign_object", model, products=[cab], relating_object=storey)

    # 4. Services
    telecom = ifcopenshell.api.run("root.create_entity", model, name="Telecom Tray")
    busway = ifcopenshell.api.run("root.create_entity", model, name="Busway")
    chw = ifcopenshell.api.run("root.create_entity", model, name="CHW Pipe")
    for s in [telecom, busway, chw]:
        ifcopenshell.api.run("aggregate.assign_object", model, products=[s], relating_object=storey)

    model.write(output_path)

if __name__ == "__main__":
    solve()
