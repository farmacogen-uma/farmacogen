# Contrato de datos de FarmacoGen (MongoDB `$jsonSchema`)

Documento técnico de referencia del modelo de datos para la base de datos **`farmacogen`** en MongoDB. Define la estructura común de las tres colecciones, los **4 niveles reales de anidamiento** por colección, las relaciones mediante identificadores estándar y las reglas de validación automática.

## 1. Diagrama del modelo de datos

![Modelo de datos de FarmacoGen con 3 colecciones y 4 niveles de anidamiento](diagrama_modelo_datos.svg)

## 2. Resumen de niveles de anidamiento (4 niveles en cada colección)

Para cumplir con holgura el requisito de la asignatura (mínimo 3 niveles de anidamiento en cada colección, independientemente de si el documento raíz se cuenta como nivel 0 o nivel 1), las tres colecciones implementan **4 niveles reales** con información clínicamente relevante procedente de sus estándares de origen:

| Colección | Clave `_id` | Nivel 1 (raíz) | Nivel 2 | Nivel 3 | Nivel 4 | Estándares y fuentes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `farmacogenes` | `HGNC:<num>` (ej. `HGNC:2621`) | Documento del gen (`_id`, `simbolo`, `nombre`, `cromosoma`, `identificadores`, `alelos`, `estado_diplotipos`, `diplotipos`, `fuente`) | `alelos[]`, `identificadores`, `diplotipos[]`, `fuente` | `alelos[].variantes[]` y `alelos[].frecuencias[]` | `alelos[].variantes[].ubicacion` (`cromosoma`, `posicion`, `ensamblado`, `referencia`, `alternativo`) | CPIC (`api.cpicpgx.org/v1/`), HGNC (`rest.genenames.org`), PharmVar |
| `farmacos` | `RxNorm:<num>` (ej. `RxNorm:32968`) | Documento del principio activo (`_id`, `nombre`, `atc`, `identificadores`, `interacciones_pgx`, `recomendaciones_condicionadas`, `presentaciones_es`, `fuente`) | `interacciones_pgx[]`, `recomendaciones_condicionadas[]`, `atc`, `identificadores`, `presentaciones_es[]`, `fuente` | `interacciones_pgx[].recomendaciones[]`, `recomendaciones_condicionadas[].condiciones[]`, `recomendaciones_condicionadas[].guia` y `atc.jerarquia` | `interacciones_pgx[].recomendaciones[].guia` (`id_cpic`, `nombre`, `url`) | CPIC (`api.cpicpgx.org/v1/`), ATC OMS, RxNorm, DrugBank, CIMA AEMPS (SNOMED VTM) |
| `pacientes` | `pac-<num>` (ej. `pac-0001`) | Recurso HL7 FHIR R4 `Patient` (`_id`, `resourceType`, `active`, `gender`, `birthDate`, `poblacion`, `condiciones`, `genotipos`, `prescripciones`) | `condiciones[]` (`Condition`), `genotipos[]` (`Observation`), `prescripciones[]` (`MedicationRequest`) | `condiciones[].code` (`CodeableConcept`), `genotipos[].resultado`, `prescripciones[].dosis` | `condiciones[].code.coding[]` (`Coding` con `system`, `code`, `display` para SNOMED CT y CIE-10 OMS) | HL7 FHIR R4, SNOMED CT (`http://snomed.info/sct`), CIE-10 OMS (`http://hl7.org/fhir/sid/icd-10`), `tx.fhir.org` |

## 3. Enlaces entre colecciones e índices recomendados

Las tres colecciones se enlazan por referencia mediante identificadores estándar (sin duplicar la tabla completa de alelos ni las guías clínicas dentro de cada paciente) y se resuelven con `$lookup`:

1. `farmacos.interacciones_pgx[].gen_ref` apunta a `farmacogenes._id` (cardinalidad N:1).
2. `pacientes.genotipos[].gen_ref` apunta a `farmacogenes._id` (cardinalidad N:1).
3. `pacientes.prescripciones[].farmaco_ref` apunta a `farmacos._id` (cardinalidad N:1).
4. Enlace clínico interno dentro de `pacientes`: `prescripciones[].condicion_snomed_ref` coincide con el código SNOMED CT de uno de los diagnósticos de `condiciones[].code.coding[]` del mismo paciente, lo que permite agrupar alertas por fármaco, servicio hospitalario y diagnóstico sin ambigüedades en T2 (`q3`).

Índices que deben crearse en MongoDB al poblar las colecciones:

- En `farmacogenes`: índice único en `simbolo` (además del índice primario automático en `_id`).
- En `farmacos`: índice en `interacciones_pgx.gen_ref`, índice en `nombre` e índice en `atc.codigo`.
- En `pacientes`: índice en `genotipos.gen_ref`, índice en `prescripciones.farmaco_ref`, índice en `prescripciones.status` e índice en `condiciones.code.coding.code`.

## 4. Decisiones de diseño justificadas

1. **Formato nativo `$jsonSchema` de MongoDB (`bsonType`):** los ficheros [schemas/farmacogenes.json](../schemas/farmacogenes.json), [schemas/farmacos.json](../schemas/farmacos.json) y [schemas/pacientes.json](../schemas/pacientes.json) usan exclusivamente palabras clave soportadas por MongoDB (evitando operadores no admitidos como `$schema` o `const`). Así cada pareja puede pasarlos directamente al crear su colección:
   ```python
   db.create_collection(
       "pacientes",
       validator={"$jsonSchema": esquema_pacientes},
       validationLevel="strict",
       validationAction="error",
   )
   ```
2. **Sin claves dinámicas:** todos los conjuntos variables (alelos, variantes, frecuencias, interacciones, recomendaciones, condiciones, genotipos y prescripciones) se almacenan como listas de subdocumentos con nombres de campo fijos, facilitando la indexación, las agregaciones `$unwind` y `$lookup` en T2 y el mapeo a clases OWL en T3.
3. **Doble codificación FHIR en diagnósticos (`CodeableConcept`):** cada entrada de `pacientes.condiciones[].code.coding` incluye obligatoriamente un código SNOMED CT (`http://snomed.info/sct`) y un código CIE-10 internacional de la OMS (`http://hl7.org/fhir/sid/icd-10`), todos validados en `tx.fhir.org` (ver [docs/T1_diagnosticos_snomed.md](T1_diagnosticos_snomed.md)).
4. **Nivel 4 con valor funcional real:** `alelos[].variantes[].ubicacion` conserva las coordenadas genómicas GRCh38 reales de CPIC; `interacciones_pgx[].recomendaciones[].guia` aporta el enlace directo a la guía oficial de CPIC para mostrarlo en las vistas HTML del servicio de farmacia; y `condiciones[].code.coding[]` sigue literalmente el modelo estándar de HL7 FHIR R4.
5. **Trazabilidad de recomendaciones condicionadas y listas vacías (revisión 12/12/2026):** para no excluir fármacos prescritos cuyas reglas de CPIC usan puntuación de actividad, condiciones conjuntas de varios genes o algoritmos fuera de la tabla `recommendation` (como warfarina), `farmacos` admite `interacciones_pgx[].recomendaciones: []` únicamente cuando se declara `estado_recomendaciones` (`solo_condicionadas` o `sin_tabla_cpic`) y `motivo_sin_recomendaciones`, reforzado con una regla `oneOf`. Las reglas conjuntas o por actividad se almacenan en `recomendaciones_condicionadas[]` con su lista `condiciones[]` (`gen_ref`, `simbolo_gen`, `tipo_criterio`, `valor`) en lógica `AND`. De forma análoga, `farmacogenes` añade `estado_diplotipos` (`disponible` o `no_publicada_en_cpic`) con regla `oneOf` para poder cargar los 21 genes de nivel A completos (`CYP4F2` y `VKORC1` incluidos) sin enlaces rotos desde `farmacos`.

## 5. Validación automática del contrato en local

Antes de cargar cualquier colección en MongoDB o proponer cambios en `schemas/`, se ejecuta el validador automático incluido en el repositorio:

```powershell
python src/t1/validar_contrato.py
```

Para exigir integridad referencial completa entre todos los documentos de ejemplo o de un volcado completo, se añade la opción `--estricto`:

```powershell
python src/t1/validar_contrato.py --estricto
```
