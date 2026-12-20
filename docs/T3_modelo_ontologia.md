# Modelo de la ontología OWL de FarmacoGen (T3)

Este documento describe la ontología OWL del proyecto FarmacoGen, implementada en `ontologia/ontologia.owl` y comprobada con el razonador HermiT en Protégé 5.6, junto con las consultas SPARQL y los scripts del reto RDFlib en `src/t3/`.

## 1. Identificador y espacio de nombres

- IRI base de la ontología: `http://farmacogen.uma.es/ontologia`
- Prefijo: `fg: <http://farmacogen.uma.es/ontologia#>`

## 2. Clases del modelo

El modelo define ocho clases base organizadas en tres bloques (clínico, genético y farmacológico), más tres subclases usadas para el razonamiento:

| Bloque | Clase | Subclase de | Descripción |
| :--- | :--- | :--- | :--- |
| Clínica | `Paciente` | `owl:Thing` | Paciente de la cohorte HL7 FHIR R4 (`pac_*`). |
| Clínica | `Diagnostico` | `owl:Thing` | Diagnóstico codificado con SNOMED CT. |
| Clínica | `Prescripcion` | `owl:Thing` | Receta vinculada a un paciente, un fármaco y un diagnóstico. |
| Clínica (inferida) | `PrescripcionDeRiesgo` | `Prescripcion` | Clase definida equivalente para detectar recetas de riesgo con HermiT. |
| Genética | `Gen` | `owl:Thing` | Farmacogén identificado por su código HGNC (`HGNC:*`). |
| Genética | `Alelo` | `owl:Thing` | Alelo estrella asociado a un farmacogén (`*1`, `*2`, etc.). |
| Genética | `Fenotipo` | `owl:Thing` | Fenotipo metabolizador asignado por CPIC. |
| Genética | `FenotipoRiesgo` | `Fenotipo` | Fenotipo con prioridad EHR alta (`Abnormal/Priority/High Risk`). |
| Farmacología | `Farmaco` | `owl:Thing` | Principio activo identificado por su código RxNorm (`RxNorm:*`). |
| Farmacología | `Recomendacion` | `owl:Thing` | Recomendación publicada en las guías CPIC. |
| Farmacología | `RecEvitar` | `Recomendacion` | Recomendación de evitar el fármaco o usar una alternativa. |

## 3. Propiedades de objeto

| Propiedad | Dominio | Rango | Características |
| :--- | :--- | :--- | :--- |
| `tieneDiagnostico` | `Paciente` | `Diagnostico` | Enlaza al paciente con sus diagnósticos. |
| `tienePrescripcion` | `Paciente` | `Prescripcion` | Inversa de `paraPaciente`. |
| `paraPaciente` | `Prescripcion` | `Paciente` | Funcional e inversa de `tienePrescripcion`. |
| `justificadaPor` | `Prescripcion` | `Diagnostico` | Conecta la receta con el diagnóstico SNOMED CT que la motiva. |
| `tieneFenotipo` | `Paciente` | `Fenotipo` | Asocia el fenotipo al paciente. |
| `tieneAlelo` | `Gen` | `Alelo` | Relaciona un farmacogén con sus alelos. |
| `determinaFenotipo` | `Alelo` | `Fenotipo` | Vincula un alelo con los fenotipos en cuyos diplotipos aparece. |
| `prescribeFarmaco` | `Prescripcion` | `Farmaco` | Indica el fármaco recetado. |
| `tieneRecomendacion` | `Farmaco` | `Recomendacion` | Asocia las recomendaciones CPIC del principio activo. |
| `aplicaAFenotipo` | `Recomendacion` | `Fenotipo` | Indica sobre qué fenotipo se aplica la recomendación. |

## 4. Propiedades de datos

| Propiedad | Dominio | Rango XSD | Uso |
| :--- | :--- | :--- | :--- |
| `codigoHGNC` | `Gen` | `xsd:string` | Identificador HGNC del gen (`HGNC:2621`). |
| `codigoRxNorm` | `Farmaco` | `xsd:string` | Identificador RxNorm del principio activo (`RxNorm:32968`). |
| `codigoSNOMED` | `Diagnostico` | `xsd:string` | Código SNOMED CT del diagnóstico (`22298006`). |
| `prioridadEHR` | `Fenotipo` | `xsd:string` | Prioridad EHR publicada por CPIC. |
| `estadoPrescripcion` | `Prescripcion` | `xsd:string` | Estado FHIR de la receta (`active`, `stopped`, etc.). |
| `funcionAlelo` | `Alelo` | `xsd:string` | Función clínica del alelo según CPIC (`Normal function`, `No function`, `Increased function`). |

## 5. Clase definida, individuos y razonamiento con HermiT

La clase `PrescripcionDeRiesgo` se define mediante equivalencia (`owl:equivalentClass`) en sintaxis Manchester de Protégé:

```text
PrescripcionDeRiesgo EquivalentTo:
    Prescripcion
    and (prescribeFarmaco some (Farmaco and (tieneRecomendacion some RecEvitar)))
    and (paraPaciente some (Paciente and (tieneFenotipo some FenotipoRiesgo)))
```

Tras la ampliación de la Tarea 49 (PR #94), `ontologia/ontologia.owl` reúne **50 individuos** basados en datos reales de MongoDB Atlas, CPIC y HGNC (310 tripletas): 5 `Gen`, 6 `Alelo`, 8 `Fenotipo` (6 `FenotipoRiesgo`), 5 `Farmaco`, 6 `Recomendacion` (4 `RecEvitar`), 5 `Diagnostico`, 7 `Paciente` y 8 `Prescripcion`.

Como `paraPaciente` es inversa de `tienePrescripcion`, al ejecutar HermiT en Protégé 5.6 se infieren **6 de las 8 prescripciones** como miembros de `PrescripcionDeRiesgo`:
- `presc_pac0001_clopidogrel`, `presc_pac0470_clopidogrel`, `presc_pac0470_simvastatin`, `presc_pac0870_escitalopram`, `presc_pac0617_simvastatin` y `presc_pac0122_simvastatin`.
- Quedan fuera `presc_control_clopidogrel` (metabolizador normal) y `presc_pac0004_pantoprazole` (el pantoprazol no tiene recomendación de evitar).

## 6. Consultas SPARQL y reto RDFlib

- `ontologia/consultas_demo.sparql`: dos consultas `SELECT DISTINCT` de demostración (6 filas en Demo 1 y 10 filas en Demo 2 sobre `ontologia/ontologia.owl`).
- `ontologia/consultas.txt`: batería de consultas `SELECT DISTINCT` del proyecto por parejas, ejecutable en Protégé 5.6 y con `src/t3/ejecutar_sparql.py`.
- Reto RDFlib en `src/t3/`:
  - `src/t3/pacientes_a_turtle.py`: convierte `pacientes` en individuos de la ontología (muestra de 10 pacientes en `ontologia/pacientes_muestra.ttl`, 305 tripletas; 38.890 tripletas con los 2.000 pacientes de Atlas).
  - `src/t3/farmacos_a_turtle.py`: convierte `farmacogenes` y `farmacos` en individuos de la ontología (10.882 tripletas con Atlas).
  - `src/t3/ejecutar_sparql.py`: une varios grafos `.owl`/`.ttl` y ejecuta las consultas de un fichero `.sparql` o `.txt` desde línea de comandos, con exportación opcional a CSV.
