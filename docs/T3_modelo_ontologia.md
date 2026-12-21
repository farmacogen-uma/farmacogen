# Modelo de la ontología OWL de FarmacoGen (T3)

Este documento describe la ontología OWL del proyecto FarmacoGen, implementada en `ontologia/ontologia.owl` y razonada con HermiT en Protégé 5.6 (`ontologia/ontologia_reasoned.owl`), junto con las consultas SPARQL y los scripts del reto RDFlib en `src/t3/`.

## 1. Identificador y espacio de nombres

- IRI base de la ontología: `http://farmacogen.uma.es/ontologia`
- Prefijo: `fg: <http://farmacogen.uma.es/ontologia#>`

## 2. Clases del modelo

El modelo define ocho clases base organizadas en tres bloques (clínico, genético y farmacológico), más cuatro subclases usadas para el razonamiento y las recomendaciones condicionadas:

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
| Farmacología | `RecomendacionCondicionada` | `Recomendacion` | Recomendación de CPIC que no se puede reducir a un único fenotipo, porque depende de una puntuación de actividad o de dos genes a la vez. Declarada disjunta de `RecEvitar`. |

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
| `requiereFenotipo` | `RecomendacionCondicionada` | `Fenotipo` | Cada uno de los fenotipos que la regla exige a la vez. Hacen falta todos, no basta con uno. |

## 4. Propiedades de datos

| Propiedad | Dominio | Rango XSD | Uso |
| :--- | :--- | :--- | :--- |
| `codigoHGNC` | `Gen` | `xsd:string` | Identificador HGNC del gen (`HGNC:2621`). |
| `codigoRxNorm` | `Farmaco` | `xsd:string` | Identificador RxNorm del principio activo (`RxNorm:32968`). |
| `codigoSNOMED` | `Diagnostico` | `xsd:string` | Código SNOMED CT del diagnóstico (`22298006`). |
| `prioridadEHR` | `Fenotipo` | `xsd:string` | Prioridad EHR publicada por CPIC. |
| `estadoPrescripcion` | `Prescripcion` | `xsd:string` | Estado FHIR de la receta (`active`, `stopped`, etc.). |
| `funcionAlelo` | `Alelo` | `xsd:string` | Función clínica del alelo según CPIC (`Normal function`, `No function`, `Increased function`). |
| `idCPIC` | `RecomendacionCondicionada` | `xsd:string` | Identificador de la fila de la tabla `recommendation` de CPIC. |
| `criterioCPIC` | `RecomendacionCondicionada` | `xsd:string` | Criterio original de CPIC (campo `lookupkey`) que impide reducir la regla a un fenotipo. |

## 5. Clase definida, individuos y razonamiento con HermiT

La clase `PrescripcionDeRiesgo` se define mediante equivalencia (`owl:equivalentClass`) en sintaxis Manchester de Protégé:

```text
PrescripcionDeRiesgo EquivalentTo:
    Prescripcion
    and (prescribeFarmaco some (Farmaco and (tieneRecomendacion some RecEvitar)))
    and (paraPaciente some (Paciente and (tieneFenotipo some FenotipoRiesgo)))
```

Tras las ampliaciones de las Tareas 49 y 50 (PR #94 y PR #105), `ontologia/ontologia.owl` reúne **68 individuos** (406 tripletas): 6 `Gen`, 8 `Alelo`, 12 `Fenotipo` (9 `FenotipoRiesgo` y 3 de riesgo bajo), 7 `Farmaco`, 10 `Recomendacion` (5 `RecEvitar`, 3 `RecomendacionCondicionada` y 2 generales), 6 `Diagnostico`, 9 `Paciente` y 10 `Prescripcion`.

Como `paraPaciente` es inversa de `tienePrescripcion`, al ejecutar HermiT en Protégé 5.6 (exportado en `ontologia/ontologia_reasoned.owl`, 440 tripletas) se infieren **7 de las 10 prescripciones** como miembros de `PrescripcionDeRiesgo`:
- `presc_pac0001_clopidogrel`, `presc_pac0470_clopidogrel`, `presc_pac0470_simvastatin`, `presc_pac0870_escitalopram`, `presc_pac0617_simvastatin`, `presc_pac0122_simvastatin` y `presc_caso_dpyd_fluorouracil`.
- Quedan fuera `presc_control_clopidogrel` (metabolizador normal), `presc_pac0004_pantoprazole` (el pantoprazol no tiene recomendación de evitar) y `presc_caso_amitriptilina_amitriptyline` (su regla es `RecomendacionCondicionada`, disjunta de `RecEvitar`).

## 5 bis. Recomendaciones condicionadas y límites de OWL 2

De las recomendaciones de CPIC descargadas para el proyecto, 851 no dependen de un único fenotipo de un único gen: 255 se formulan sobre una puntuación de actividad y 596 sobre los fenotipos de dos genes a la vez. Por eso 38 de los 72 fármacos de la colección `farmacos` no llegan al grafo con ninguna recomendación.

Estas reglas se modelan con la clase `RecomendacionCondicionada` y la propiedad `requiereFenotipo`, que enumera todos los fenotipos que la regla exige. La detección del riesgo, en cambio, no se puede hacer con el razonador. Una clase definida solo puede exigir que exista algún valor de una propiedad (`∃ requiereFenotipo.Fenotipo`), no que todos los fenotipos exigidos por la recomendación coincidan con los que tiene el paciente. Esa condición es un cruce entre dos individuos distintos, la recomendación y el paciente, y OWL 2 no la puede expresar. Si se declararan estas reglas como `RecEvitar`, HermiT marcaría como `PrescripcionDeRiesgo` a cualquier paciente con un solo fenotipo de riesgo y se producirían falsos positivos, así que `RecomendacionCondicionada` se declara disjunta de `RecEvitar` y el cruce se resuelve con SPARQL (Demo 3).

Dos ejemplos reales de CPIC quedan recogidos en la ontología. El primero es el fluorouracilo con DPYD, que es el segundo caso de la motivación del proyecto: las dos filas del metabolizador lento (puntuaciones de actividad 0,5 y 0,0) recomiendan las dos evitar el fármaco, así que esa parte sí se puede expresar sobre el fenotipo con `RecEvitar`, mientras que las dos filas del metabolizador intermedio (puntuaciones 1,5 y 1,0) comparten fenotipo pero no acción y quedan como condicionadas. El segundo es la amitriptilina, cuya regla exige a la vez el metabolizador lento de CYP2D6 y el normal de CYP2C19.

Los dos casos usan pacientes construidos a propósito (`pac_caso_dpyd` y `pac_caso_amitriptilina`), señalados como tales con un `rdfs:comment`. La razón es que la deficiencia completa de DPD es muy rara y la cohorte sintética, generada con las frecuencias reales de CPIC, no contiene ningún metabolizador lento de DPYD con una fluoropirimidina activa.

## 6. Consultas SPARQL y reto RDFlib

- `ontologia/consultas_demo.sparql`: cuatro consultas `SELECT DISTINCT` verificadas con `rdflib`:
  1. **Demo 1** (7 filas): prescripciones activas con alerta `RecEvitar` coincidente con el fenotipo del paciente, dejando fuera a `pac_control` y `pac_0004`.
  2. **Demo 2** (11 filas): cruce de farmacogenes, códigos HGNC, alelos y fenotipos de prioridad EHR alta vinculados a `RecEvitar`.
  3. **Demo 3** (1 fila): recomendaciones condicionadas que se cumplen por completo en un paciente mediante doble negación `FILTER NOT EXISTS` (devuelve el caso de amitriptilina y deja fuera a `pac_caso_dpyd`).
  4. **Demo 4** (0 filas en `ontologia.owl`, 7 filas en `ontologia_reasoned.owl`): consulta directa de las inferencias de HermiT usando la clase `PrescripcionDeRiesgo` y la inversa `paraPaciente`, sin reescribir las condiciones de riesgo a mano.
- `ontologia/consultas.txt`: las 6 consultas `SELECT DISTINCT` del proyecto (dos por pareja), ejecutables en Protégé 5.6 y con `src/t3/ejecutar_sparql.py`:
  - C1 y C2 (`farmacogenes`): 8 y 6 filas sobre `ontologia_reasoned.owl` (450 y 42 sobre el grafo de Atlas).
  - C3 y C4 (`pacientes`): 7 y 6 filas sobre `ontologia_reasoned.owl` (71 y 18 sobre Atlas).
  - C5 y C6 (`farmacos`): 15 y 4 filas sobre `ontologia_reasoned.owl` (156 y 4 sobre Atlas; C6 devuelve 0 filas sobre `ontologia.owl` sin razonar).
- Reto RDFlib en `src/t3/`:
  - `src/t3/pacientes_a_turtle.py`: convierte `pacientes` en individuos de la ontología (muestra de 10 pacientes en `ontologia/pacientes_muestra.ttl`, 305 tripletas; 38.890 tripletas con los 2.000 pacientes de Atlas).
  - `src/t3/farmacos_a_turtle.py`: convierte `farmacogenes` y `farmacos` en individuos de la ontología (10.882 tripletas con Atlas).
  - `src/t3/ejecutar_sparql.py`: une varios grafos `.owl`/`.ttl` (49.630 tripletas sin duplicados al unir `ontologia_reasoned.owl`, `pacientes.ttl` y `farmacos.ttl`) y ejecuta las consultas de un fichero `.sparql` o `.txt` desde línea de comandos (las 6 consultas en menos de nueve segundos), con exportación opcional a CSV.
