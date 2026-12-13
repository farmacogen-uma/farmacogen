# Modelo de la ontología OWL de FarmacoGen (v1)

Este documento describe la versión inicial (`v1`) de la ontología OWL del proyecto FarmacoGen, implementada en `ontologia/ontologia.owl` y probada con el razonador HermiT en Protégé 5.6. Sirve como base para la demostración del 16/12 y para la ampliación de enero (incorporación de 5 a 10 individuos por clase, generación de `ontologia_reasoned.owl` y batería completa de 6 consultas SPARQL).

## 1. Identificador y espacio de nombres

- IRI base de la ontología: `http://farmacogen.uma.es/ontologia`
- Prefijo: `fg: <http://farmacogen.uma.es/ontologia#>`

## 2. Clases del modelo

El modelo define ocho clases base organizadas en tres bloques (clínico, genético y farmacológico), más tres subclases especializadas para el razonamiento automático:

| Bloque | Clase | Subclase de | Descripción |
| :--- | :--- | :--- | :--- |
| Clínica | `Paciente` | `owl:Thing` | Paciente de la cohorte HL7 FHIR R4 (`pac-*`). |
| Clínica | `Diagnostico` | `owl:Thing` | Diagnóstico clínico codificado con SNOMED CT. |
| Clínica | `Prescripcion` | `owl:Thing` | Receta activa o histórica vinculada a un paciente, un fármaco y un diagnóstico. |
| Clínica (inferida) | `PrescripcionDeRiesgo` | `Prescripcion` | Clase definida equivalente para detectar recetas de riesgo mediante HermiT. |
| Genética | `Gen` | `owl:Thing` | Farmacogén identificado por su código HGNC (`HGNC:*`). |
| Genética | `Alelo` | `owl:Thing` | Alelo estrella asociado a un farmacogén (`*1`, `*2`, etc.). |
| Genética | `Fenotipo` | `owl:Thing` | Fenotipo metabolizador asignado por CPIC. |
| Genética | `FenotipoRiesgo` | `Fenotipo` | Fenotipo con prioridad EHR alta (`Abnormal/Priority/High Risk`). |
| Farmacología | `Farmaco` | `owl:Thing` | Principio activo identificado por su código RxNorm (`RxNorm:*`). |
| Farmacología | `Recomendacion` | `owl:Thing` | Recomendación clínica publicada en las guías CPIC. |
| Farmacología | `RecEvitar` | `Recomendacion` | Recomendación de evitar el fármaco estándar o usar alternativa terapéutica. |

## 3. Propiedades de objeto

| Propiedad | Dominio | Rango | Características |
| :--- | :--- | :--- | :--- |
| `tieneDiagnostico` | `Paciente` | `Diagnostico` | Enlaza al paciente con sus condiciones codificadas. |
| `tienePrescripcion` | `Paciente` | `Prescripcion` | Inversa de `paraPaciente`. |
| `paraPaciente` | `Prescripcion` | `Paciente` | Funcional e inversa de `tienePrescripcion`. |
| `justificadaPor` | `Prescripcion` | `Diagnostico` | Conecta la receta con el diagnóstico SNOMED CT que la motiva. |
| `tieneFenotipo` | `Paciente` | `Fenotipo` | Asocia el resultado fenotípico al paciente. |
| `tieneAlelo` | `Gen` | `Alelo` | Relaciona un farmacogén con sus alelos. |
| `determinaFenotipo` | `Alelo` | `Fenotipo` | Vincula un alelo con el fenotipo resultante. |
| `prescribeFarmaco` | `Prescripcion` | `Farmaco` | Indica el fármaco recetado. |
| `tieneRecomendacion` | `Farmaco` | `Recomendacion` | Asocia las recomendaciones CPIC del principio activo. |
| `aplicaAFenotipo` | `Recomendacion` | `Fenotipo` | Indica sobre qué fenotipo se aplica la recomendación. |

## 4. Propiedades de datos

| Propiedad | Dominio | Rango XSD | Uso |
| :--- | :--- | :--- | :--- |
| `codigoHGNC` | `Gen` | `xsd:string` | Identificador oficial del gen (`HGNC:2621`). |
| `codigoRxNorm` | `Farmaco` | `xsd:string` | Identificador RxNorm del principio activo (`RxNorm:32968`). |
| `codigoSNOMED` | `Diagnostico` | `xsd:string` | Código SNOMED CT del diagnóstico (`22298006`). |
| `prioridadEHR` | `Fenotipo` | `xsd:string` | Prioridad EHR publicada por CPIC. |
| `estadoPrescripcion` | `Prescripcion` | `xsd:string` | Estado FHIR de la receta (`active`, `stopped`, etc.). |

## 5. Clase definida y razonamiento con HermiT

La clase `PrescripcionDeRiesgo` se define mediante equivalencia (`owl:equivalentClass`) como:

```text
PrescripcionDeRiesgo ≡ Prescripcion
  ⊓ ∃ prescribeFarmaco.(Farmaco ⊓ ∃ tieneRecomendacion.RecEvitar)
  ⊓ ∃ paraPaciente.(Paciente ⊓ ∃ tieneFenotipo.FenotipoRiesgo)
```

Como `paraPaciente` está declarada como inversa de `tienePrescripcion`, al activar el razonador HermiT en Protégé 5.6 sobre los individuos reales de T1 (`pac_0001`, `pac_0470` y `pac_control`, todos con clopidogrel por infarto agudo de miocardio `22298006`), HermiT infiere automáticamente:

- `presc_pac0001_clopidogrel` (`CYP2C19_Poor_Metabolizer`) es miembro de `PrescripcionDeRiesgo`.
- `presc_pac0470_clopidogrel` (`CYP2C19_Intermediate_Metabolizer`) es miembro de `PrescripcionDeRiesgo`.
- `presc_control_clopidogrel` (`CYP2C19_Normal_Metabolizer`) queda fuera de `PrescripcionDeRiesgo`.

## 6. Consultas SPARQL de demostración

El archivo `ontologia/consultas_demo.sparql` incluye dos consultas `SELECT DISTINCT` verificadas con `rdflib` sobre `ontologia/ontologia.owl`:

1. **Demo 1:** localiza las prescripciones activas con riesgo farmacogenético (`pac_0001` y `pac_0470`), devolviendo paciente, prescripción, fármaco, código RxNorm, fenotipo y código SNOMED CT, y dejando fuera a `pac_control`.
2. **Demo 2:** cruza farmacogenes, códigos HGNC, alelos y fenotipos con `prioridadEHR = "Abnormal/Priority/High Risk"` vinculados a una recomendación `RecEvitar` (`CYP2C19` / `HGNC:2621` / `CYP2C19_star2` sobre `clopidogrel`).
