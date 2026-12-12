# Comprobación de integridad de la base de datos farmacogen

- Base de datos: `farmacogen`
- Fecha de la comprobación: 12/12/2026 19:21
- Script: `src/t1/comprobar_integridad.py` (solo lectura)
- Resultado: 23 OK, 9 INFO, 1 AVISO, 0 ERROR

## 1. Validador $jsonSchema e índices

- **OK**: farmacogenes: validador activo e igual a schemas/farmacogenes.json.
- **OK**: farmacogenes: índice único simbolo_unico en el campo simbolo.
- **OK**: farmacos: validador activo e igual a schemas/farmacos.json.
- **OK**: farmacos: índice normal gen_ref_idx en el campo interacciones_pgx.gen_ref.
- **OK**: farmacos: índice normal nombre_idx en el campo nombre.
- **OK**: farmacos: índice normal atc_codigo_idx en el campo atc.codigo.
- **OK**: pacientes: validador activo e igual a schemas/pacientes.json.
- **OK**: pacientes: índice normal idx_pacientes_gen_ref en el campo genotipos.gen_ref.
- **OK**: pacientes: índice normal idx_pacientes_farmaco_ref en el campo prescripciones.farmaco_ref.
- **OK**: pacientes: índice normal idx_pacientes_prescripcion_status en el campo prescripciones.status.
- **OK**: pacientes: índice normal idx_pacientes_condicion_codigo en el campo condiciones.code.coding.code.

## 2. Conteos por colección y por nivel de anidamiento

- **INFO**: farmacogenes: 21 documentos; elementos por nivel: alelos[]: 1377; diplotipos[]: 112880; identificadores.uniprot[]: 21; alelos[].frecuencias[]: 2949; alelos[].variantes[]: 1963.
- **OK**: farmacogenes: documento más grande HGNC:10483 con 8.05 MB (límite de MongoDB: 16 MB).
- **INFO**: farmacos: 72 documentos; elementos por nivel: interacciones_pgx[]: 90; presentaciones_es[]: 1517; recomendaciones_condicionadas[]: 851; interacciones_pgx[].recomendaciones[]: 208; recomendaciones_condicionadas[].condiciones[]: 1447.
- **OK**: farmacos: documento más grande RxNorm:704 con 192.2 KB (límite de MongoDB: 16 MB).
- **INFO**: pacientes: 2000 documentos; elementos por nivel: condiciones[]: 3462; genotipos[]: 4777; prescripciones[]: 3462; condiciones[].code.coding[]: 6924.
- **OK**: pacientes: documento más grande pac-1578 con 4.0 KB (límite de MongoDB: 16 MB).

## 3. Campos vacíos, nulos o con valores de relleno

- **INFO**: farmacogenes.diplotipos[]: 2 de 21 listas están vacías (el contrato lo permite).
- **INFO**: farmacogenes.alelos[].variantes[]: 49 de 1377 listas están vacías (el contrato lo permite).
- **INFO**: farmacogenes.alelos[].frecuencias[]: 740 de 1377 listas están vacías (el contrato lo permite).
- **INFO**: farmacos.recomendaciones_condicionadas[]: 37 de 72 listas están vacías (el contrato lo permite).
- **INFO**: farmacos.presentaciones_es[]: 12 de 72 listas están vacías (el contrato lo permite).
- **INFO**: farmacos.interacciones_pgx[].recomendaciones[]: 40 de 90 listas están vacías (el contrato lo permite).
- **AVISO**: farmacos.interacciones_pgx[].recomendaciones[].implicacion: 36 de 208 valores son de relleno: "n/a" (36).
- **OK**: pacientes: ningún campo vacío, nulo ni de relleno.

## 4. Referencias entre colecciones

- **OK**: farmacos.interacciones_pgx[].gen_ref: 90 enlaces a 21 documentos distintos de farmacogenes, ninguno roto.
- **OK**: pacientes.genotipos[].gen_ref: 4777 enlaces a 13 documentos distintos de farmacogenes, ninguno roto.
- **OK**: pacientes.prescripciones[].farmaco_ref: 3462 enlaces a 33 documentos distintos de farmacos, ninguno roto.
- **OK**: pacientes.prescripciones[].condicion_snomed_ref: las 3462 recetas apuntan a un diagnóstico SNOMED CT del mismo paciente.

## 5. Coherencia de los datos enlazados

- **OK**: farmacos.interacciones_pgx[].simbolo_gen: coincide con el documento enlazado (90 casos revisados).
- **OK**: pacientes.genotipos[].simbolo_gen: coincide con el documento enlazado (4777 casos revisados).
- **OK**: pacientes.genotipos[]: los 4777 genotipos con gen existente tienen un diplotipo, un fenotipo y una prioridad EHR que coinciden con la tabla de CPIC.
- **OK**: pacientes.prescripciones[].nombre_farmaco: coincide con el documento enlazado (3462 casos revisados).
