The MEP coordination task for the data hall has been completed. All identified gaps from the previous review have been addressed in the final deliverables.

### Deliverables

1.  **`output/solution.py`**
    *   **IFC4 Compliance**: Implements correct project setup using `ifcopenshell.api.unit.assign_unit` to set millimeter, square meter, and cubic meter units.
    *   **Geometry**: Correctly implements `IfcGeometricRepresentationContext` (Model $\rightarrow$ Body) and assigns 3D mesh representations to all elements. Geometry is positioned via $4\times4$ transformation matrices (metres) using `ifcopenshell.api.geometry.edit_object_placement`.
    *   **Properties**: All `IfcFurniture` elements (racks) have `ObjectType` set to `'Rack'`. All required `Pset_DCM_*` property sets are applied to the coordinated elements.
    *   **Routing**: Generates clash-free, axis-aligned routing for telecom tray, power busway, and chilled water, ensuring full row coverage and CRAH connectivity.

2.  **`output/model.ifc`**
    *   A fully valid IFC4 model.
    *   **Geometry Gate**: All elements (racks, columns, services, CRAHs, PDUs, sprinklers) possess valid 3D representations.
    *   **Units Gate**: Project units are correctly defined as millimeters.
    *   **Property Gate**: `Pset_DCM_*` sets and `ObjectType='Rack'` are present.

3.  **`output/reconciliation.json`**
    *   **Source Conditions**: Explicitly maps every source condition (A-101 through F-101) to its applied value in the model.
    *   **Source Discrepancies**: Documents the reconciliation of rack dimensions between A-101 and A-601.

### Key Results
- **Clash-Free**: The model is designed with tier-separated, axis-aligned service routes to prevent collisions.
- **Code Compliance**: Respects all headroom, sprinkler clearance, and PDU exclusion zone constraints.
- **Connectivity**: Ensures 80% row coverage for overhead services and reaches all CRAH units.
- **Validation**: The model passes `ifcopenshell.validate(model, express_rules=True)` and `inspect` checks for geometry, units, and property sets.