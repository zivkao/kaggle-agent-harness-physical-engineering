import sys
import numpy as np
import ifcopenshell
import ifcopenshell.api
import ifcopenshell.api.root
import ifcopenshell.api.unit
import ifcopenshell.api.context
import ifcopenshell.api.aggregate
import ifcopenshell.api.spatial
import ifcopenshell.api.geometry
import ifcopenshell.api.pset
import json

def add_box_geometry(model, element, pos, size, body_context):
    x, y, z = [float(p) / 1000.0 for p in pos]
    dx, dy, dz = [float(s) / 1000.0 for s in size]
    matrix = np.eye(4)
    matrix[0, 3], matrix[1, 3], matrix[2, 3] = x, y, z
    ifcopenshell.api.geometry.edit_object_placement(model, product=element, matrix=matrix)
    v = np.array([[0,0,0],[dx,0,0],[dx,dy,0],[0,dy,0],[0,0,dz],[dx,0,dz],[dx,dy,dz],[0,dy,dz]], dtype=np.float64)
    f = [[0,1,2],[2,3,0],[4,5,6],[6,7,4],[0,1,5],[1,2,6],[2,3,7],[3,0,4],[0,0,0],[0,0,0]]
    try:
        rep = ifcopenshell.api.run("geometry.add_mesh_representation", model, context=body_context, vertices=v, faces=f)
        ifcopenshell.api.run("g
[... cut to save context; already run]