# Comprobación de integridad de la base de datos farmacogen

- Base de datos: `farmacogen`
- Fecha de la comprobación: 08/12/2026 23:33
- Script: `src/t1/comprobar_integridad.py` (solo lectura)
- Resultado: 14 OK, 6 INFO, 2 AVISO, 0 ERROR

## 1. Validador $jsonSchema e índices

- **OK**: farmacogenes: validador activo e igual a schemas/farmacogenes.json.
- **OK**: farmacogenes: índice único simbolo_unico en el campo simbolo.
- **AVISO**: farmacos: la colección todavía no existe.
- **OK**: pacientes: validador activo e igual a schemas/pacientes.json.
- **OK**: pacientes: índice normal idx_pacientes_gen_ref en el campo genotipos.gen_ref.
- **OK**: pacientes: índice normal idx_pacientes_farmaco_ref en el campo prescripciones.farmaco_ref.
- **OK**: pacientes: índice normal idx_pacientes_prescripcion_status en el campo prescripciones.status.
- **OK**: pacientes: índice normal idx_pacientes_condicion_codigo en el campo condiciones.code.coding.code.

## 2. Conteos por colección y por nivel de anidamiento

- **INFO**: farmacogenes: 19 documentos; elementos por nivel: alelos[]: 1351; diplotipos[]: 112820; identificadores.uniprot[]: 19; alelos[].frecuencias[]: 2911; alelos[].variantes[]: 1936.
- **OK**: farmacogenes: documento más grande HGNC:10483 con 8.05 MB (límite de MongoDB: 16 MB).
- **INFO**: farmacos: colección no cargada todavía.
- **INFO**: pacientes: 2000 documentos; elementos por nivel: condiciones[]: 3462; genotipos[]: 4777; prescripciones[]: 3462; condiciones[].code.coding[]: 6924.
- **OK**: pacientes: documento más grande pac-1578 con 4.0 KB (límite de MongoDB: 16 MB).

## 3. Campos vacíos, nulos o con valores de relleno

- **INFO**: farmacogenes.alelos[].variantes[]: 46 de 1351 listas están vacías (el contrato lo permite).
- **INFO**: farmacogenes.alelos[].frecuencias[]: 719 de 1351 listas están vacías (el contrato lo permite).
- **OK**: pacientes: ningún campo vacío, nulo ni de relleno.

## 4. Referencias entre colecciones

- **INFO**: farmacos: colección no cargada todavía.
- **OK**: pacientes.genotipos[].gen_ref: 4777 enlaces a 13 documentos distintos de farmacogenes, ninguno roto.
- **AVISO**: pacientes.prescripciones[].farmaco_ref: no se puede comprobar porque farmacos no está cargada.
- **OK**: pacientes.prescripciones[].condicion_snomed_ref: las 3462 recetas apuntan a un diagnóstico SNOMED CT del mismo paciente.

## 5. Coherencia de los datos enlazados

- **OK**: pacientes.genotipos[].simbolo_gen: coincide con el documento enlazado (4777 casos revisados).
- **OK**: pacientes.genotipos[]: los 4777 genotipos con gen existente tienen un diplotipo, un fenotipo y una prioridad EHR que coinciden con la tabla de CPIC.
