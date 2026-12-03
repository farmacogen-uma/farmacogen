# Comprobación de integridad de la base de datos farmacogen

- Base de datos: `farmacogen`
- Fecha de la comprobación: 03/12/2026 18:01
- Script: `src/t1/comprobar_integridad.py` (solo lectura)
- Resultado: 3 OK, 8 INFO, 4 AVISO, 0 ERROR

## 1. Validador $jsonSchema e índices

- **OK**: farmacogenes: validador activo e igual a schemas/farmacogenes.json.
- **OK**: farmacogenes: índice único simbolo_unico en el campo simbolo.
- **AVISO**: farmacos: la colección todavía no existe.
- **AVISO**: pacientes: la colección todavía no existe.

## 2. Conteos por colección y por nivel de anidamiento

- **INFO**: farmacogenes: 19 documentos; elementos por nivel: alelos[]: 1351; diplotipos[]: 112820; identificadores.uniprot[]: 19; alelos[].frecuencias[]: 2911; alelos[].variantes[]: 1936.
- **OK**: farmacogenes: documento más grande HGNC:10483 con 8.05 MB (límite de MongoDB: 16 MB).
- **INFO**: farmacos: colección no cargada todavía.
- **INFO**: pacientes: colección no cargada todavía.

## 3. Campos vacíos, nulos o con valores de relleno

- **INFO**: farmacogenes.alelos[].variantes[]: 46 de 1351 listas están vacías (el contrato lo permite).
- **INFO**: farmacogenes.alelos[].frecuencias[]: 719 de 1351 listas están vacías (el contrato lo permite).
- **AVISO**: farmacogenes.diplotipos[].prioridad_ehr: 22036 de 112820 valores son de relleno: "none" (16576), "None" (5460).

## 4. Referencias entre colecciones

- **INFO**: farmacos: colección no cargada todavía.
- **INFO**: pacientes: colección no cargada todavía.

## 5. Coherencia de los datos enlazados

- **AVISO**: farmacogenes.diplotipos[].prioridad_ehr: CPIC usa valores que el contrato de pacientes no admite y que hay que normalizar al generar pacientes: "Normal Risk" (31647 filas en CACNA1S, G6PD, RYR1); "none" (16576 filas en CYP2B6, CYP2C19, CYP2C9, CYP2D6, CYP3A5, NAT2, SLCO1B1, UGT1A1); "Normal/Routine/ Low Risk" (904 filas en CYP2D6); "Priority/High Risk" (903 filas en NAT2); "Priority/High-Risk" (2 filas en HLA-A, HLA-B); "Routine/Low-Risk" (2 filas en HLA-A, HLA-B).
- **INFO**: pacientes: colección no cargada todavía (sin genotipos que revisar).
