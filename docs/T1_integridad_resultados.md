# Comprobación de integridad de la base de datos farmacogen

- Base de datos: `farmacogen`
- Fecha de la comprobación: 04/12/2026 13:05
- Script: `src/t1/comprobar_integridad.py` (solo lectura)
- Resultado: 3 OK, 8 INFO, 2 AVISO, 0 ERROR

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

## 4. Referencias entre colecciones

- **INFO**: farmacos: colección no cargada todavía.
- **INFO**: pacientes: colección no cargada todavía.

## 5. Coherencia de los datos enlazados

- **INFO**: pacientes: colección no cargada todavía (sin genotipos que revisar).
