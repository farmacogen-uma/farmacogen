# Catálogo de diagnósticos SNOMED CT y CIE-10 (colección pacientes)

Fecha de validación automática: 2026-11-27

Fuentes consultadas:
- Servidor FHIR R4: https://tx.fhir.org/r4/CodeSystem/$lookup
- API de CPIC (nivel A): https://api.cpicpgx.org/v1/pair_view

| N.º | Diagnóstico (español) | SNOMED CT | Display oficial (tx.fhir.org) | CIE-10 | Fármacos CPIC nivel A (RxNorm) | Genes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Infarto agudo de miocardio | `22298006` | Myocardial infarction | `I21` | clopidogrel (RxNorm:32968) | CYP2C19 |
| 2 | Fibrilación auricular | `49436004` | Atrial fibrillation | `I48` | warfarin (RxNorm:11289) | CYP4F2, VKORC1, CYP2C9 |
| 3 | Trombosis venosa profunda | `128053003` | Deep venous thrombosis | `I80.2` | warfarin (RxNorm:11289) | CYP4F2, VKORC1, CYP2C9 |
| 4 | Hipercolesterolemia | `13644009` | Hypercholesterolemia | `E78.0` | simvastatin (RxNorm:36567), atorvastatin (RxNorm:83367), rosuvastatin (RxNorm:301542) | SLCO1B1, ABCG2 |
| 5 | Enfermedad por reflujo gastroesofágico | `235595009` | Gastroesophageal reflux disease | `K21` | omeprazole (RxNorm:7646), pantoprazole (RxNorm:40790), lansoprazole (RxNorm:17128) | CYP2C19 |
| 6 | Trastorno depresivo mayor | `370143000` | Major depressive disorder | `F32` | sertraline (RxNorm:36437), citalopram (RxNorm:2556), escitalopram (RxNorm:321988), amitriptyline (RxNorm:704) | CYP2C19, CYP2D6 |
| 7 | Dolor agudo postoperatorio | `213299007` | Postoperative pain | `R52.0` | codeine (RxNorm:2670), tramadol (RxNorm:10689) | CYP2D6 |
| 8 | Artrosis (osteoartritis) | `396275006` | Osteoarthritis | `M19.9` | celecoxib (RxNorm:140587), ibuprofen (RxNorm:5640), meloxicam (RxNorm:41493) | CYP2C9 |
| 9 | Cáncer colorrectal | `363406005` | Malignant neoplasm of colon | `C18` | fluorouracil (RxNorm:4492), capecitabine (RxNorm:194000) | DPYD |
| 10 | Cáncer de mama | `254837009` | Malignant neoplasm of breast | `C50` | tamoxifen (RxNorm:10324), capecitabine (RxNorm:194000) | CYP2D6, DPYD |
| 11 | Leucemia linfoblástica aguda | `91857003` | Acute lymphoid leukemia | `C91.0` | mercaptopurine (RxNorm:103), thioguanine (RxNorm:10485) | TPMT, NUDT15 |
| 12 | Enfermedad de Crohn | `34000006` | Crohn's disease | `K50` | azathioprine (RxNorm:1256) | TPMT, NUDT15 |
| 13 | Gota | `90560007` | Gout | `M10` | allopurinol (RxNorm:519) | HLA-B |
| 14 | Epilepsia | `84757009` | Epilepsy | `G40` | phenytoin (RxNorm:8183), carbamazepine (RxNorm:2002), oxcarbazepine (RxNorm:32624) | CYP2C9, HLA-B, HLA-A |
| 15 | Estado postrasplante renal | `737295003` | Transplanted kidney present | `Z94.0` | tacrolimus (RxNorm:42316) | CYP3A5 |
| 16 | Infección por VIH | `86406008` | Human immunodeficiency virus infection | `B20` | abacavir (RxNorm:190521), efavirenz (RxNorm:195085), atazanavir (RxNorm:343047) | HLA-B, CYP2B6, UGT1A1 |
| 17 | Náuseas y vómitos por quimioterapia | `16932000` | Nausea and vomiting | `R11` | ondansetron (RxNorm:26225) | CYP2D6 |
| 18 | Aspergilosis invasiva | `65553006` | Aspergillosis | `B44` | voriconazole (RxNorm:121243) | CYP2C19 |
