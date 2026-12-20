# Diseño de la colección `pacientes` (T1)

Responsables de la colección: Antonio Sánchez Doña y Ana María Pahontu.  
Base de datos MongoDB: `farmacogen`.  
Esquema formal de validación: [schemas/pacientes.json](../schemas/pacientes.json).  
Catálogo validado de diagnósticos: [docs/T1_diagnosticos_snomed.md](T1_diagnosticos_snomed.md) y [docs/catalogo_diagnosticos.json](catalogo_diagnosticos.json).

## 1. Propósito y justificación del enfoque sintético

La colección `pacientes` almacena el perfil clínico, los resultados farmacogenéticos y las órdenes de medicación de los pacientes atendidos en el hospital simulado por FarmacoGen. En el flujo del sistema, esta colección actúa como punto de entrada para detectar alertas de prescripción cuando un fármaco activo entra en conflicto con el fenotipo metabolizador del paciente, así como para construir la ficha farmacogenética individual y las estadísticas del servicio de farmacia en la fase T2.

Los registros de esta colección son sintéticos por motivos legales y de privacidad, ya que no existen conjuntos públicos abiertos que combinen historias clínicas reales, prescripciones hospitalarias y genotipos farmacogenéticos de pacientes identificables. Para que los datos mantengan realismo clínico y estadístico, los genotipos no se asignan de forma uniforme ni arbitraria, sino mediante muestreo a partir de las frecuencias alélicas reales por grupo biogeográfico publicadas por CPIC, y todos los diagnósticos asociados a las prescripciones utilizan códigos estándar comprobados de forma automática en un servidor terminológico FHIR.

## 2. Estándares clínicos implementados

El modelo documental adopta la estructura y el vocabulario del estándar HL7 FHIR R4, embebiendo dentro de cada documento de paciente los recursos clínicos directamente relacionados con su seguimiento farmacogenético.

### Recursos HL7 FHIR R4

Cada documento raíz representa un recurso `Patient` con sexo administrativo (`gender`) y estado (`active`) según el vocabulario oficial de FHIR R4. Dentro del documento se anidan tres listas de subrecursos: los diagnósticos como recursos `Condition` (con el campo `clinicalStatus` y el tipo de dato compuesto `CodeableConcept` en `code`), los resultados de laboratorio farmacogenético como recursos `Observation` (con `status` y el bloque estructurado `resultado`) y las órdenes médicas como recursos `MedicationRequest` (con `status`, `intent` y pauta posológica estructurada).

### Terminologías y sistemas de identificación

En cada diagnóstico se aplica doble codificación dentro de `condiciones[].code.coding[]`. La primera entrada utiliza SNOMED CT (`http://snomed.info/sct`), que es la terminología clínica de referencia del proyecto, y la segunda entrada utiliza la CIE-10 internacional de la Organización Mundial de la Salud (`http://hl7.org/fhir/sid/icd-10`) para facilitar agrupaciones estadísticas hospitalarias. Los enlaces con las otras dos colecciones emplean identificadores estándar del dominio: códigos `HGNC:<número>` para los genes y códigos `RxNorm:<número>` para los principios activos.

## 3. Estructura documental y niveles de anidamiento

El diseño de `pacientes` implementa 4 niveles reales de anidamiento, cumpliendo con margen el mínimo de 3 niveles exigido en el proyecto con independencia de si el documento raíz se numera como nivel 0 o nivel 1. La siguiente tabla resume todos los campos definidos en `schemas/pacientes.json`, donde todos los objetos fijan `additionalProperties: false` para impedir campos no contemplados en el contrato.

| Nivel | Ruta del campo | Tipo BSON | Obligatorio | Restricciones y descripción |
| :--- | :--- | :--- | :--- | :--- |
| 1 (raíz) | `_id` | `string` | Sí | Patrón `^pac-[0-9]{4,}$` (ejemplo: `pac-0001`). Clave primaria del paciente. |
| 1 (raíz) | `resourceType` | `string` | Sí | Valor fijo `Patient` (HL7 FHIR R4). |
| 1 (raíz) | `active` | `bool` | Sí | Indica si el paciente está activo en el registro hospitalario. |
| 1 (raíz) | `gender` | `string` | Sí | Enumeración FHIR R4: `male`, `female`, `other`, `unknown`. |
| 1 (raíz) | `birthDate` | `string` | Sí | Fecha ISO 8601 (`AAAA-MM-DD`). |
| 1 (raíz) | `poblacion` | `string` | Sí | Grupo biogeográfico de CPIC usado para muestrear frecuencias alélicas (ejemplo: `European`). |
| 2 | `condiciones[]` | `array` de `object` | Sí | Mínimo 1 elemento. Lista de diagnósticos (`Condition`). |
| 2 | `condiciones[].resourceType` | `string` | Sí | Valor fijo `Condition`. |
| 2 | `condiciones[].clinicalStatus` | `string` | Sí | Enumeración FHIR R4: `active`, `recurrence`, `relapse`, `inactive`, `remission`, `resolved`. |
| 2 | `condiciones[].onsetDateTime` | `string` | Sí | Fecha de diagnóstico en formato `AAAA-MM-DD`. |
| 3 | `condiciones[].code` | `object` | Sí | Tipo `CodeableConcept` de HL7 FHIR R4. |
| 3 | `condiciones[].code.text` | `string` | Sí | Descripción legible del diagnóstico en español. |
| 4 | `condiciones[].code.coding[]` | `array` de `object` | Sí | Mínimo 2 elementos (SNOMED CT y CIE-10 OMS). Cada objeto incluye `system`, `code` y `display`. |
| 4 | `condiciones[].code.coding[].system` | `string` | Sí | URI oficial: `http://snomed.info/sct` o `http://hl7.org/fhir/sid/icd-10`. |
| 4 | `condiciones[].code.coding[].code` | `string` | Sí | Código validado contra `tx.fhir.org`. |
| 4 | `condiciones[].code.coding[].display` | `string` | Sí | Término oficial devuelto por `tx.fhir.org`. |
| 2 | `genotipos[]` | `array` de `object` | Sí | Mínimo 1 elemento. Resultados farmacogenéticos (`Observation`). |
| 2 | `genotipos[].resourceType` | `string` | Sí | Valor fijo `Observation`. |
| 2 | `genotipos[].status` | `string` | Sí | Enumeración FHIR R4: `registered`, `preliminary`, `final`, `amended`. |
| 2 | `genotipos[].gen_ref` | `string` | Sí | Patrón `^HGNC:[0-9]+$`. Referencia a `farmacogenes._id`. |
| 2 | `genotipos[].simbolo_gen` | `string` | Sí | Símbolo HGNC del gen (ejemplo: `CYP2C19`). |
| 2 | `genotipos[].fecha_analisis` | `string` | Sí | Fecha del análisis genético en formato `AAAA-MM-DD`. |
| 3 | `genotipos[].resultado` | `object` | Sí | Interpretación clínica según CPIC (`diplotipo`, `fenotipo` y `prioridad_ehr`). |
| 3 | `genotipos[].resultado.diplotipo` | `string` | Sí | Pareja de alelos detectada (ejemplo: `*2/*2`). |
| 3 | `genotipos[].resultado.fenotipo` | `string` | Sí | Fenotipo clínico estandarizado de CPIC (ejemplo: `Poor Metabolizer`). |
| 3 | `genotipos[].resultado.prioridad_ehr` | `string` | Sí | Enumeración CPIC: `Normal/Routine/Low Risk`, `Abnormal/Priority/High Risk` o `None`. |
| 2 | `prescripciones[]` | `array` de `object` | Sí | Mínimo 1 elemento. Órdenes médicas (`MedicationRequest`). |
| 2 | `prescripciones[].resourceType` | `string` | Sí | Valor fijo `MedicationRequest`. |
| 2 | `prescripciones[].status` | `string` | Sí | Enumeración FHIR R4: `active`, `on-hold`, `cancelled`, `completed`, `stopped`. |
| 2 | `prescripciones[].intent` | `string` | Sí | Enumeración FHIR R4: `proposal`, `plan`, `order`. |
| 2 | `prescripciones[].farmaco_ref` | `string` | Sí | Patrón `^RxNorm:[0-9]+$`. Referencia a `farmacos._id`. |
| 2 | `prescripciones[].nombre_farmaco` | `string` | Sí | Nombre del principio activo (ejemplo: `clopidogrel`). |
| 2 | `prescripciones[].condicion_snomed_ref` | `string` | Sí | Patrón `^[0-9]+$`. Código SNOMED CT de un diagnóstico del propio paciente que justifica la prescripción. |
| 2 | `prescripciones[].servicio` | `string` | Sí | Servicio hospitalario prescriptor (ejemplo: `Cardiología`). |
| 2 | `prescripciones[].fecha_inicio` | `string` | Sí | Fecha de inicio del tratamiento en formato `AAAA-MM-DD`. |
| 3 | `prescripciones[].dosis` | `object` | Sí | Pauta posológica estructurada (`valor` numérico mayor que 0, `unidad`, `frecuencia` y `via`). |

Todos los conjuntos de cardinalidad variable se modelan como listas de subdocumentos con nombres de campo fijos, evitando el antipatrón de usar símbolos de genes o identificadores de fármacos como nombres de clave. Esto permite indexar los campos de enlace y ejecutar pipelines de agregación (`$unwind` y `$lookup`) de forma uniforme.

## 4. Enlaces entre colecciones e índices

La colección `pacientes` no duplica las tablas de variantes genómicas ni los textos extensos de las guías clínicas, sino que mantiene referencias ligeras resueltas en tiempo de consulta mediante `$lookup`.

| Campo en `pacientes` | Destino del enlace | Cardinalidad | Uso principal en consultas |
| :--- | :--- | :--- | :--- |
| `genotipos[].gen_ref` | `farmacogenes._id` | N:1 | Enlazar el genotipo del paciente con la ficha completa del gen y sus alelos (T2 `q2` y T3). |
| `prescripciones[].farmaco_ref` | `farmacos._id` | N:1 | Cruzar el fármaco prescrito con `interacciones_pgx[].recomendaciones[]` por fenotipo (T2 `q1`, `q2`, `q3`). |
| `prescripciones[].condicion_snomed_ref` | `condiciones[].code.coding[].code` (mismo documento) | N:1 interna | Asociar sin ambigüedad cada prescripción con el diagnóstico que la motiva para las estadísticas por diagnóstico y servicio (T2 `q3`). |

Para acelerar estos cruces y los filtros por prescripciones activas o diagnósticos, el script de carga crea cuatro índices adicionales sobre la colección además del índice primario `_id_`:

| Nombre del índice | Campo indexado | Tipo | Finalidad |
| :--- | :--- | :--- | :--- |
| `idx_pacientes_gen_ref` | `genotipos.gen_ref` | Multikey ascendente | Búsquedas y cruces por gen farmacogenético. |
| `idx_pacientes_farmaco_ref` | `prescripciones.farmaco_ref` | Multikey ascendente | Búsquedas y cruces con la colección `farmacos`. |
| `idx_pacientes_prescripcion_status` | `prescripciones.status` | Multikey ascendente | Filtrado rápido de prescripciones en estado `active` en el panel de alertas. |
| `idx_pacientes_condicion_codigo` | `condiciones.code.coding.code` | Multikey ascendente | Agrupaciones y filtros por código SNOMED CT o CIE-10. |

## 5. Estrategia de generación y validación

La construcción de la colección sigue un flujo en tres etapas diferenciadas.

En primer lugar, se definió un catálogo cerrado de 18 diagnósticos clínicos frecuentes (infarto agudo de miocardio, fibrilación auricular, hipercolesterolemia, cáncer colorrectal, trastorno depresivo mayor, entre otros) en `docs/catalogo_diagnosticos.json`. El script `src/t1/validar_diagnosticos_snomed.py` validó el 27/11/2026 los 18 códigos SNOMED CT y los 18 códigos CIE-10 OMS contra el endpoint `$lookup` de `tx.fhir.org` (18/18 conformes en ambos sistemas) y cruzó sus fármacos asociados contra `pair_view` de la API de CPIC, cubriendo 33 principios activos distintos de nivel A y 15 farmacogenes.

En segundo lugar, la generación sintética de los pacientes muestrea los diplotipos de cada gen según las frecuencias alélicas reales de CPIC almacenadas en la colección `farmacogenes`, y genera el contexto clínico (diagnósticos, servicios hospitalarios, pautas posológicas y fechas coherentes) a partir de perfiles clínicos revisados y alineados con el catálogo validado. El objetivo de población es de 2.000 pacientes para disponer de suficiente volumen estadístico incluso en fenotipos poco frecuentes (como los metabolizadores lentos de `DPYD` o `TPMT`).

En tercer lugar, se aplica una validación en doble capa. Antes de insertar, se comprueba el esquema y las reglas clínicas mediante `src/t1/validar_contrato.py` y el modo `--solo-validar` de `src/t1/cargar_pacientes.py` (unicidad de `_id` y correspondencia de cada `condicion_snomed_ref` con los códigos SNOMED CT del propio paciente). En el momento de la carga en MongoDB, la colección se crea con el validador nativo `$jsonSchema` en modo estricto (`validationLevel="strict"`, `validationAction="error"`), de modo que el servidor rechaza automáticamente cualquier documento que incumpla el contrato.

## 6. Documento de ejemplo

El siguiente documento procede de [schemas/ejemplos/pacientes_ejemplo.json](../schemas/ejemplos/pacientes_ejemplo.json) y supera tanto `src/t1/validar_contrato.py` como el validador `$jsonSchema` en MongoDB Atlas. Corresponde a un paciente con infarto agudo de miocardio tratado con clopidogrel y diplotipo `CYP2C19 *2/*2` (`Poor Metabolizer`), el caso clínico central de FarmacoGen, junto con hipercolesterolemia tratada con simvastatina y variante de riesgo en `SLCO1B1`.

```json
{
  "_id": "pac-0001",
  "resourceType": "Patient",
  "active": true,
  "gender": "male",
  "birthDate": "1957-03-14",
  "poblacion": "European",
  "condiciones": [
    {
      "resourceType": "Condition",
      "clinicalStatus": "active",
      "code": {
        "text": "Infarto agudo de miocardio",
        "coding": [
          {
            "system": "http://snomed.info/sct",
            "code": "22298006",
            "display": "Myocardial infarction"
          },
          {
            "system": "http://hl7.org/fhir/sid/icd-10",
            "code": "I21",
            "display": "Acute myocardial infarction"
          }
        ]
      },
      "onsetDateTime": "2026-05-02"
    },
    {
      "resourceType": "Condition",
      "clinicalStatus": "active",
      "code": {
        "text": "Hipercolesterolemia",
        "coding": [
          {
            "system": "http://snomed.info/sct",
            "code": "13644009",
            "display": "Hypercholesterolemia"
          },
          {
            "system": "http://hl7.org/fhir/sid/icd-10",
            "code": "E78.0",
            "display": "Pure hypercholesterolaemia"
          }
        ]
      },
      "onsetDateTime": "2024-11-10"
    }
  ],
  "genotipos": [
    {
      "resourceType": "Observation",
      "status": "final",
      "gen_ref": "HGNC:2621",
      "simbolo_gen": "CYP2C19",
      "fecha_analisis": "2026-04-28",
      "resultado": {
        "diplotipo": "*2/*2",
        "fenotipo": "Poor Metabolizer",
        "prioridad_ehr": "Abnormal/Priority/High Risk"
      }
    },
    {
      "resourceType": "Observation",
      "status": "final",
      "gen_ref": "HGNC:10959",
      "simbolo_gen": "SLCO1B1",
      "fecha_analisis": "2026-04-28",
      "resultado": {
        "diplotipo": "*1/*5",
        "fenotipo": "Decreased Function",
        "prioridad_ehr": "Abnormal/Priority/High Risk"
      }
    }
  ],
  "prescripciones": [
    {
      "resourceType": "MedicationRequest",
      "status": "active",
      "intent": "order",
      "farmaco_ref": "RxNorm:32968",
      "nombre_farmaco": "clopidogrel",
      "condicion_snomed_ref": "22298006",
      "servicio": "Cardiología",
      "dosis": {
        "valor": 75,
        "unidad": "mg",
        "frecuencia": "cada 24 horas",
        "via": "oral"
      },
      "fecha_inicio": "2026-05-03"
    },
    {
      "resourceType": "MedicationRequest",
      "status": "active",
      "intent": "order",
      "farmaco_ref": "RxNorm:36567",
      "nombre_farmaco": "simvastatin",
      "condicion_snomed_ref": "13644009",
      "servicio": "Cardiología",
      "dosis": {
        "valor": 40,
        "unidad": "mg",
        "frecuencia": "cada 24 horas",
        "via": "oral"
      },
      "fecha_inicio": "2024-11-12"
    }
  ]
}
```

## 7. Fuentes, estándares y licencias

| Recurso o fuente | Uso en `pacientes` | URL de referencia | Licencia o condiciones de uso |
| :--- | :--- | :--- | :--- |
| HL7 FHIR R4 | Modelo estructural de `Patient`, `Condition`, `Observation`, `MedicationRequest` y `CodeableConcept` | https://hl7.org/fhir/R4/ | CC0 1.0 (dominio público) |
| SNOMED CT | Códigos terminológicos principales de `condiciones[].code.coding[]` | https://tx.fhir.org/r4/CodeSystem/$lookup | Propiedad de SNOMED International; uso académico y en países miembros (España es miembro a través del SNS) |
| CIE-10 (OMS) | Segunda codificación diagnóstica en `condiciones[].code.coding[]` | https://tx.fhir.org/r4/CodeSystem/$lookup | Clasificación de la Organización Mundial de la Salud; uso abierto con fines académicos y estadísticos |
| CPIC (API v1) | Frecuencias alélicas por población, diplotipos, fenotipos y prioridades EHR | https://api.cpicpgx.org/v1/ | CC0 1.0 (dominio público) |
| HGNC | Identificadores `HGNC:<num>` y símbolos oficiales en `genotipos[]` | https://rest.genenames.org/ | CC0 / dominio público |
| RxNorm (vía CPIC) | Identificadores `RxNorm:<num>` en `prescripciones[].farmaco_ref` | https://api.cpicpgx.org/v1/drug | Vocabulario mantenido por la National Library of Medicine (NLM); claves públicas referenciadas desde CPIC |

## 8. Estado de población en MongoDB

La población definitiva de 2.000 pacientes sintéticos se ha generado y cargado en MongoDB Atlas (base de datos `farmacogen`, colección `pacientes`) el 06/12/2026 de forma reproducible mediante los siguientes comandos:

```bash
python src/t1/generar_pacientes.py --n 2000 --semilla 2026 --fecha-referencia 2026-12-06 --salida data/raw/pacientes_2000.json
python src/t1/cargar_pacientes.py --entrada data/raw/pacientes_2000.json --reemplazar
```

Durante la generación se leyeron los 19 genes cargados en `farmacogen.farmacogenes` y se volvieron a validar los 36 códigos terminológicos (18 SNOMED CT y 18 CIE-10 OMS) contra `tx.fhir.org` (36/36 válidos y activos). Todos los documentos superaron la validación local contra `schemas/pacientes.json`, la comprobación previa de unicidad y enlaces internos, y el validador nativo `$jsonSchema` estricto de MongoDB Atlas.

### Resumen cuantitativo de la carga

| Métrica | Valor real en MongoDB Atlas |
| :--- | :--- |
| Documentos cargados en `pacientes` | 2.000 (todos con `active: true`) |
| Diagnósticos (`condiciones[]`) | 3.462 (media de 1,73 por paciente) |
| Codificaciones diagnósticas (`condiciones[].code.coding[]`) | 6.924 (doble codificación SNOMED CT y CIE-10 en todos los diagnósticos) |
| Resultados farmacogenéticos (`genotipos[]`) | 4.777 (media de 2,39 por paciente, repartidos en 13 farmacogenes) |
| Prescripciones (`prescripciones[]`) | 3.462 (repartidas en 33 principios activos distintos de nivel A) |
| Índices activos en la colección | 5 (`_id_` y los 4 índices de enlace definidos en la sección 4) |

### Distribución por sexo, población biogeográfica y estado de prescripción

- Sexo administrativo (`gender`): 1.073 `female` (53,65 %) y 927 `male` (46,35 %).
- Población biogeográfica (`poblacion`): 1.713 `European` (85,65 %), 139 `Latino` (6,95 %), 55 `Sub-Saharan African` (2,75 %), 52 `East Asian` (2,60 %) y 41 `Central/South Asian` (2,05 %).
- Estado de las prescripciones (`prescripciones[].status`): 2.885 `active` (83,33 %), 226 `completed` (6,53 %), 182 `on-hold` (5,26 %) y 169 `stopped` (4,88 %).

### Comprobación de integridad y observaciones

La ejecución final de `src/t1/comprobar_integridad.py` del 13/12/2026 (con las tres colecciones ya cargadas en MongoDB Atlas, ver [T1_integridad_resultados.md](T1_integridad_resultados.md)) devolvió **23 OK, 9 INFO, 1 AVISO y 0 ERROR** (el único aviso corresponde a 36 textos `"n/a"` originales de CPIC en reglas `No Recommendation` de `farmacos`). Para la colección `pacientes` se comprobaron los siguientes puntos:

- El validador `$jsonSchema` activo en Atlas coincide exactamente con `schemas/pacientes.json` y los 4 índices adicionales están creados sobre los campos previstos.
- No hay ningún campo vacío, nulo ni con valores de relleno en los 2.000 documentos. El documento de mayor tamaño es `pac-1578` con 4,0 KB (límite de MongoDB: 16 MB).
- Los 4.777 enlaces `genotipos[].gen_ref` apuntan a 13 documentos existentes de `farmacogenes` sin referencias rotas, y en todos los casos coinciden `simbolo_gen`, `diplotipo`, `fenotipo` y `prioridad_ehr` con la tabla CPIC del gen enlazado.
- Los 3.462 enlaces `prescripciones[].farmaco_ref` apuntan a 33 documentos existentes de `farmacos` sin referencias rotas y con el mismo `nombre_farmaco`.
- Las 3.462 prescripciones tienen un `condicion_snomed_ref` presente en los diagnósticos SNOMED CT del mismo paciente.
- Como casos conocidos del muestreo, `CYP4F2` y `VKORC1` (254 pacientes con warfarina) quedan sin genotipar porque CPIC no publica tabla de diplotipos para esos dos genes (aunque sí tienen documento en `farmacogenes` con `estado_diplotipos: "no_publicada_en_cpic"`), y `SLCO1B1` en población `Latino` (37 casos) junto con `NUDT15` en población `Sub-Saharan African` (2 casos) no disponen de tabla de frecuencias en CPIC para esas combinaciones.
