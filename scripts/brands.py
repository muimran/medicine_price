"""Brands to look up, per item of medicine_list.md.

Each item has:
  generic   - label for the item (as in medicine_list.md)
  expect    - words, one of which must appear in the generic MedEx shows on a
              brand page (case-insensitive). A brand whose MedEx generic does
              not match is reported as NOT FOUND (unless allow_generic is set).
  brands    - list of brand entries.

Brand entry keys:
  brand          - name as written in the source list (also the MedEx search term)
  names          - exact MedEx brand names to accept (default: [brand]).
                   Use this for variants named in the list (e.g. "Napa Extra").
  forms          - dosage forms to include, matched against the MedEx form with
                   the release prefix removed (XR/EC/SR/MR/...): e.g. "Tablet",
                   "Capsule", "Syrup", "Oral Suspension", "Dispersible Tablet".
                   None = every tablet/capsule form. "*" = every form.
  strengths      - MedEx strengths to include (e.g. "500 mg"). None = all.
  generic_page   - MedEx generic page "<id>/<slug>", used when the brand is not
                   found (its brand list is where we look for the closest name).
  allow_generic  - accept this MedEx generic even though it is not in `expect`.
  note           - note to add to every row of this brand.
  not_found_note - hand-written NOT FOUND note (otherwise generated).

Rule used: strengths named in the list are used; otherwise every tablet/capsule
strength MedEx lists for that brand. Brands with no tablet/capsule (insulin,
erythropoietin, inhalers) include every form.
"""

TABCAP = None   # every tablet / capsule form
ANY = "*"

ITEMS = {
    1: dict(generic="Paracetamol", expect=["Paracetamol"], brands=[
        dict(brand="Napa", forms=["Tablet"], strengths=["500 mg"]),
        dict(brand="Napa Extra", forms=["Tablet"]),
        dict(brand="Napa Extend", forms=["Tablet"], strengths=["665 mg"],
             note='Source text "650 mg extended" matches Napa Extend 665 mg on MedEx'),
        dict(brand="Napa", forms=["Syrup"], strengths=["120 mg/5 ml"]),
        dict(brand="Ace", forms=["Tablet"], strengths=["500 mg"]),
        dict(brand="Ace XR", forms=["Tablet"], strengths=["665 mg"],
             note="Paracetamol 665 mg extended-release"),
        dict(brand="Ace", forms=["Syrup"], strengths=["120 mg/5 ml"]),
    ]),
    2: dict(generic="Ibuprofen", expect=["Ibuprofen"], brands=[
        dict(brand="Flexi", forms=["Tablet"], strengths=["100 mg"], allow_generic="Aceclofenac",
             note="Listed under Ibuprofen in the source text, but MedEx lists Flexi as Aceclofenac"),
        dict(brand="Brufen", generic_page="593/ibuprofen-oral",
             not_found_note="NOT FOUND: Not listed on MedEx Ibuprofen brand list; closest name is Brofen 400 mg"),
        dict(brand="Ibu", generic_page="593/ibuprofen-oral",
             not_found_note="NOT FOUND: Not listed on MedEx Ibuprofen brand list; closest name is Iburex 200/400 mg"),
    ]),
    3: dict(generic="Ketorolac Tromethamine", expect=["Ketorolac"], brands=[
        dict(brand="Rolac", forms=["Tablet"], strengths=["10 mg"]),
        dict(brand="Ketorol", generic_page="648/ketorolac-tromethamine",
             not_found_note='NOT FOUND: Not listed on MedEx Ketorolac brand list; only a generic-labelled "Ketorolac 10 mg" exists'),
    ]),
    4: dict(generic="Naproxen Sodium", expect=["Naproxen"], brands=[
        dict(brand="Naprox", forms=["Tablet"], strengths=["250 mg", "500 mg"]),
        dict(brand="Nipo", generic_page="795/naproxen-sodium",
             not_found_note="NOT FOUND: Not listed on MedEx Naproxen brand list; closest name is Nipoxen 250 mg / SR 500 mg"),
    ]),
    5: dict(generic="Omeprazole", expect=["Omeprazole"], brands=[
        dict(brand="Seclo", forms=["Capsule"], strengths=["20 mg"]),
        dict(brand="Losectil", forms=["Capsule"], strengths=["20 mg"]),
    ]),
    6: dict(generic="Esomeprazole", expect=["Esomeprazole"], brands=[
        dict(brand="Nexum", forms=["Capsule", "Tablet"], strengths=["20 mg", "40 mg"]),
        dict(brand="Esmo", generic_page="433/esomeprazole"),
        dict(brand="Maxpro", forms=["Capsule", "Tablet"], strengths=["20 mg", "40 mg"]),
    ]),
    7: dict(generic="Rabeprazole / Pantoprazole", expect=["Rabeprazole", "Pantoprazole"], brands=[
        dict(brand="Finix", forms=["Capsule", "Tablet"], strengths=["20 mg", "40 mg"]),
        dict(brand="Pantonix", forms=["Capsule", "Tablet"], strengths=["20 mg", "40 mg"]),
        dict(brand="Rabet", generic_page="942/rabeprazole-sodium"),
    ]),
    8: dict(generic="Domperidone", expect=["Domperidone"], brands=[
        dict(brand="Motilium", forms=["Tablet", "Oral Suspension"], strengths=["10 mg", "5 mg/5 ml"]),
        dict(brand="Omidon", forms=["Tablet", "Oral Suspension"], strengths=["10 mg", "5 mg/5 ml"]),
        dict(brand="Dompack", generic_page="380/domperidone-maleate"),
    ]),
    9: dict(generic="Metformin Hydrochloride", expect=["Metformin"], brands=[
        dict(brand="Comet", forms=["Tablet"], strengths=["500 mg", "850 mg"]),
        dict(brand="Omet", generic_page="734/metformin-hydrochloride"),
        dict(brand="Glucophage", generic_page="734/metformin-hydrochloride"),
    ]),
    10: dict(generic="Gliclazide / Glimepiride", expect=["Gliclazide", "Glimepiride"], brands=[
        dict(brand="Diamicron", names=["Diamicron MR"], forms=TABCAP),
        dict(brand="Amaryl", forms=TABCAP),
    ]),
    11: dict(generic="Sitagliptin / Vildagliptin / Empagliflozin",
             expect=["Sitagliptin", "Vildagliptin", "Empagliflozin"], brands=[
        dict(brand="Januvia", generic_page="990/sitagliptin"),
        dict(brand="Galvus", forms=TABCAP),
        dict(brand="Jardiance", forms=TABCAP),
    ]),
    12: dict(generic="Human Insulin / Insulin Glargine / Biphasic Insulin", expect=["Insulin"], brands=[
        dict(brand="Mixtard", names=["Mixtard 30", "Mixtard 50"], forms=ANY),
        dict(brand="Humulin", names=["Humulin", "Humulin R", "Humulin N"], forms=ANY),
        dict(brand="Lantus", names=["Lantus", "Lantus SoloStar"], forms=ANY),
    ]),
    13: dict(generic="Amlodipine", expect=["Amlodipine"], brands=[
        dict(brand="Amlod", generic_page="62/amlodipine-besilate"),
        dict(brand="Norvasc", generic_page="62/amlodipine-besilate"),
        dict(brand="Amlocal", generic_page="62/amlodipine-besilate"),
    ]),
    14: dict(generic="Losartan Potassium / Telmisartan", expect=["Losartan", "Telmisartan"], brands=[
        dict(brand="Losacad", generic_page="699/losartan-potassium"),
        dict(brand="Telmisan", generic_page="1038/telmisartan"),
        dict(brand="Micardis", generic_page="1038/telmisartan"),
    ]),
    15: dict(generic="Atorvastatin / Rosuvastatin", expect=["Atorvastatin", "Rosuvastatin"], brands=[
        dict(brand="Atorva", generic_page="92/atorvastatin-calcium"),
        dict(brand="Rosuva", forms=["Tablet"], strengths=["10 mg", "20 mg"]),
        dict(brand="Lipitor", generic_page="92/atorvastatin-calcium"),
    ]),
    16: dict(generic="Clopidogrel / Aspirin", expect=["Clopidogrel", "Aspirin"], brands=[
        dict(brand="Plavix", generic_page="286/clopidogrel-bisulphate"),
        dict(brand="Clopid", forms=["Tablet"], strengths=["75 mg"]),
        dict(brand="Ecosprin", forms=["Tablet"], strengths=["75 mg"]),
    ]),
    17: dict(generic="Bisoprolol / Metoprolol", expect=["Bisoprolol", "Metoprolol"], brands=[
        dict(brand="Concor", generic_page="135/bisoprolol-fumarate"),
        dict(brand="Betaloc", forms=TABCAP),
        dict(brand="Bisocor", forms=TABCAP),
    ]),
    18: dict(generic="Azithromycin", expect=["Azithromycin"], brands=[
        dict(brand="Zithromax", generic_page="100/azithromycin-dihydrate"),
        dict(brand="Azith", generic_page="100/azithromycin-dihydrate"),
        dict(brand="Trimax", generic_page="100/azithromycin-dihydrate"),
    ]),
    19: dict(generic="Ciprofloxacin / Levofloxacin", expect=["Ciprofloxacin", "Levofloxacin"], brands=[
        dict(brand="Cipro", forms=["Tablet"], strengths=["500 mg"]),
        dict(brand="Levox", forms=["Tablet"], strengths=["500 mg"]),
        dict(brand="Tavanic", generic_page="680/levofloxacin-hemihydrate"),
    ]),
    20: dict(generic="Cefixime / Cefuroxime Axetil", expect=["Cefixime", "Cefuroxime"], brands=[
        dict(brand="Cef-3", forms=TABCAP),
        dict(brand="Taxim", generic_page="226/cefuroxime-axetil"),
        dict(brand="Zinnat", generic_page="226/cefuroxime-axetil"),
    ]),
    21: dict(generic="Amoxicillin + Clavulanic Acid", expect=["Clavulanic"], brands=[
        dict(brand="Augmentin", generic_page="70/amoxicillin-clavulanic-acid"),
        dict(brand="Moxiclav", generic_page="70/amoxicillin-clavulanic-acid"),
    ]),
    22: dict(generic="Montelukast", expect=["Montelukast"], brands=[
        dict(brand="Montene", forms=TABCAP, strengths=["10 mg", "5 mg"]),
        dict(brand="Monas", forms=TABCAP, strengths=["10 mg", "5 mg"]),
        dict(brand="Singulair", generic_page="768/montelukast-sodium"),
    ]),
    23: dict(generic="Salbutamol / Formoterol + Budesonide inhaler",
             expect=["Salbutamol", "Formoterol", "Budesonide", "Salmeterol"], brands=[
        dict(brand="Ventolin", generic_page="1317/salbutamol-inhaler"),
        dict(brand="Symbicort", generic_page="150/budesonide-formoterol-fumarate"),
        dict(brand="Seroflo", generic_page="1049/salmeterol-fluticasone-propionate"),
    ]),
    24: dict(generic="Fexofenadine / Loratadine / Rupatadine",
             expect=["Fexofenadine", "Loratadine", "Rupatadine"], brands=[
        dict(brand="Fexo", forms=["Tablet"], strengths=["120 mg"],
             note='Source text says "Fexo 1200 mg"; MedEx has 120 mg'),
    ]),
    25: dict(generic="Pregabalin / Gabapentin", expect=["Pregabalin", "Gabapentin"], brands=[
        dict(brand="Neurolin", forms=TABCAP),
        dict(brand="Pregaba", forms=TABCAP),
    ]),
    26: dict(generic="Clonazepam / Sertraline", expect=["Clonazepam", "Sertraline"], brands=[
        dict(brand="Rivotril", forms=TABCAP),
        dict(brand="Sertil", generic_page="981/sertraline-hydrochloride"),
    ]),
    27: dict(generic="Erythropoietin", expect=["Erythropoietin"], brands=[
        dict(brand="Epokine", generic_page="422/erythropoietin-alfa"),
        dict(brand="Recormon", forms=ANY),
    ]),
    28: dict(generic="ORS & Zinc", expect=["Oral rehydration", "Zinc"], brands=[
        dict(brand="ORSaline-N", generic_page="78/oral-rehydration-salt-glucose-based"),
        dict(brand="Baby Zinc", forms=TABCAP),
    ]),
    29: dict(generic="Calcium Carbonate + Vitamin D3", expect=["Calcium"], brands=[
        dict(brand="Calbo-D", forms=TABCAP),
        dict(brand="Osteocal", generic_page="169/conventional-calcium-vitamin-d3"),
    ]),
    30: dict(generic="Iron + Folic Acid / Vitamin B1, B6, B12",
             expect=["Ferrous", "Iron", "Folic", "Vitamin B1"], brands=[
        dict(brand="Fecum", generic_page="466/ferrous-sulfate-folic-acid"),
        dict(brand="Neurobion", generic_page="1135/vitamin-b1-b6-b12"),
    ]),
}
