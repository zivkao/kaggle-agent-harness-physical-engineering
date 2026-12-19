from docx import Document

doc = Document()
doc.add_heading('Resolution-Basis Technical Note', 0)

p = doc.add_paragraph()
p.add_run('To: Marguerite\n').bold = True
p.add_run('Subject: Resolution-Basis Item - Ocotillo Phase 1 rev B\n').bold = True

doc.add_paragraph('The plume resolution index for the primary result is 7.5, based on a cell size (dx) of 0.5 m and a plume length scale (D*) of 3.76 m. This value is within the required 5–10 band.')

doc.add_paragraph('Resolution acceptance rests on the plume resolution index (D*/dx) and the Pope resolved-TKE fraction (k_res/(k_res + k_sgs)). A decision is required from you regarding the use of an ambient temperature (T_inf) of 20 °C (293.15 K) as the basis for these calculations, as it is not representative of the site\'s observed ambient temperatures.')

doc.add_paragraph('The resolved-energy figure (Pope resolved-TKE fraction of 84%) was taken on the plume axis at z = 0.75 D*, which is within the region described by the resolution index.')

doc.add_paragraph('The ambient values used for the plume length scale (T_inf = 20 °C) do not represent the site, where temperatures reach up to 41.8 °C. Higher site temperatures would decrease the plume length scale (D*) and consequently decrease the resolution index (D*/dx).')

doc.add_paragraph('The resolution-basis item can close if the 20 °C ambient temperature basis is accepted. If it is not accepted, the item will require a decision on whether to re-calculate the resolution index using site-representative temperatures.')

doc.add_page_break()
doc.add_heading('Source Conditions', level=1)
doc.add_paragraph('D*/dx = 7.5 (three_grid_study_outputs.txt, LES RESOLUTION ASSESSMENT)')
doc.add_paragraph('D* = 3.76 m (three_grid_study_outputs.txt, LES RESOLUTION ASSESSMENT)')
doc.add_paragraph('dx = 0.5 m (three_grid_study_outputs.txt, GRID 3 of 3)')
doc.add_paragraph('k_res/(k_res+k_sgs) = 0.84 (three_grid_study_outputs.txt, GRID 3 of 3)')
doc.add_paragraph('T_inf = 293.15 K (three_grid_study_outputs.txt, LES RESOLUTION ASSESSMENT)')
doc.add_paragraph('Required band D*/dx = 5–10 (three_grid_study_outputs.txt, LES RESOLUTION ASSESSMENT)')
doc.add_paragraph('Minimum Pope fraction = 80% (three_grid_study_outputs.txt, LES RESOLUTION ASSESSMENT)')
doc.add_paragraph('Site ambient temperature T_amb_C range is 24.5 to 41.5 °C (site_met_avra_valley_2015-2024.csv, Data rows)')
doc.add_paragraph('Instructs to caveat if Marguerite\'s approval is pending (20251009_Buckhalter_second_direction.eml, Body)')

doc.add_heading('Source Discrepancies', level=1)
doc.add_paragraph('T_inf used in calculation (20 °C in three_grid_study_outputs.txt) vs. site ambient temperatures (24.5–41.5 °C in site_met_avra_valley_2015-2024.csv). The resolution index depends on the choice of T_inf.')

doc.save('/filesystem/CFDME-2025-041_resolution_note_revA.docx')
