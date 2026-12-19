from docx import Document
from docx.shared import Pt

doc = Document()

doc.add_heading('Response to Pre-Application Request: Northline Renewables LLC (Feeder ALN-108)', 0)

doc.add_paragraph('Date: 07/14/2025')
doc.add_paragraph('To: Peter Ashford, Director of Project Development, Northline Renewables LLC')
doc.add_paragraph('From: DER Program Office, Alleniom Utilities')
doc.add_paragraph('Subject: Capacity Confirmation for 3 MW Project on Feeder ALN-108')

doc.add_paragraph('Dear Mr. Ashford,')

doc.add_paragraph(
    'Thank you for your pre-application request dated July 2, 2025, regarding the proposed 3 MW pure-generation photovoltaic project (Elderpine Solar I) on Feeder ALN-108.'
)

doc.add_paragraph(
    'We have reviewed your request against our current interconnection queue and the published Feeder Hosting Capacity Map. '
    'While the Hosting Capacity Map (HCM-2024-Q2, published 05/15/2024) indicates a published available capacity of 3.0 MW for Feeder ALN-108, '
    'please be advised that this figure does not reflect interconnection queue activity recorded after the publication date.'
)

doc.add_paragraph(
    'As of July 14, 2025, the current available capacity on Feeder ALN-108 is 0.8 MW. This determination is based on the following:'
)

doc.add_paragraph('1. Published Available Capacity (HCM-2024-Q2, 05/15/2024): 3.0 MW', style='List Bullet')
doc.add_paragraph('2. Post-publication queue additions:', style='List Bullet')
doc.add_paragraph('   - PXA-2024-0231 (1.2 MW, queued 09/18/2024)', style='List Bullet')
doc.add_paragraph('   - PXA-2025-0044 (1.0 MW, queued 02/06/2025)', style='List Bullet')
doc.add_paragraph('   Total post-publication capacity added: 2.2 MW', style='List Bullet')
doc.add_paragraph('   Net available capacity: 3.0 MW - 2.2 MW = 0.8 MW.', style='List Bullet')

doc.add_paragraph(
    'Please note that the interim netted capacity of 1.8 MW reported in the Distribution Planning update dated October 15, 2024, '
    'was also superseded by the addition of project PXA-2025-0044 in February 2025.'
)

doc.add_paragraph(
    'Based on this information, the requested 3 MW capacity is not currently available on Feeder ALN-108. '
    'We recommend that you review your project sizing or contact Distribution Planning to discuss potential options or to await the next scheduled refresh of the Hosting Capacity Map.'
)

doc.add_paragraph('Sincerely,')
doc.add_paragraph('DER Program Office')
doc.add_paragraph('Alleniom Utilities')

doc.add_heading('Determinations', level=1)

doc.add_paragraph('Determination: Available capacity on Feeder ALN-108 is 0.8 MW.', style='List Bullet')
doc.add_paragraph('Basis: HCM-2024-Q2 (3.0 MW) minus post-publication additions PXA-2024-0231 (1.2 MW) and PXA-2025-0044 (1.0 MW).', style='List Bullet')

doc.add_paragraph('Determination: 3 MW project cannot be accommodated at this time.', style='List Bullet')
doc.add_paragraph('Basis: Requested capacity (3 MW) exceeds current available capacity (0.8 MW).', style='List Bullet')

doc.add_heading('Call Made', level=1)
doc.add_paragraph('Capacity is not available for a 3 MW project; current headroom is 0.8 MW.')

doc.save('/filesystem/ALN-108_PreApplication_Response.docx')
