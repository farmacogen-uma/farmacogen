# T2 - Consulta 1: panel de alertas del farmacéutico

La consulta une `pacientes`, `farmacos` y `farmacogenes` para revisar las
prescripciones activas de pacientes cuyo registro está activo. Devuelve una fila
por prescripción. La vista XSLT ordena por alerta, servicio, paciente e índice de
la receta; el orden del XML intermedio no está garantizado.
No modifica ninguna colección y no limita la salida a cinco documentos.
La consulta no contiene `$sort`: así evita ordenar documentos intermedios grandes
en MongoDB, operación que superaba el límite de 32 MB del clúster Atlas usado por
el proyecto. La ordenación se realiza localmente durante la transformación XSLT.

## Archivos

| Archivo | Función |
| --- | --- |
| `consultas/q1.txt` | Pipeline de agregación en JSON compatible con el script genérico de T2. |
| `xslt/q1.xsl` | Transformación XSLT 1.0 de `respuesta/item` a HTML. |
| `tests/test_q1.py` | Pruebas de regresión de la consulta y de la transformación. |

Se utiliza `src/t2/ejecutar_consulta.py` del repositorio, sin modificarlo.
La consulta requiere MongoDB 5.0 o posterior por el uso de `$lookup` con
`localField`, `foreignField` y `pipeline` conjuntamente. Se ha probado en MongoDB
Community 8.0.17.

## Ejecución

Desde la raíz del repositorio, con el entorno virtual activado y `.env` configurado:

```powershell
python src/t2/ejecutar_consulta.py --consulta consultas/q1.txt --xslt xslt/q1.xsl --salida dist/q1.html --xml dist/q1.xml --bd farmacogen
```

El script crea `dist/` si hace falta. Para abrir el resultado en Windows:

```powershell
Start-Process .\dist\q1.html
```

El HTML funciona sin conexión una vez generado. Incluye búsqueda por texto,
filtros por estado y servicio, tarjetas de resumen y detalles desplegables. Los
filtros necesitan JavaScript; sin él se muestran todas las filas. Las tarjetas
siempre resumen el conjunto completo; el contador indica las filas filtradas.
Los enlaces a las guías requieren conexión para abrirse.

## Evaluación de recomendaciones

1. Se seleccionan los pacientes activos y se separan sus prescripciones activas.
2. Se enlaza cada receta con `farmacos._id` mediante su identificador RxNorm.
3. Las recomendaciones simples se representan como una regla de un criterio
   de fenotipo; las condicionadas mantienen todos sus criterios originales.
4. Se buscan en `farmacogenes` todos los genes implicados, incluidos los que solo
   aparecen en las reglas condicionadas. Se proyectan únicamente identificador,
   símbolo y nombre para no transportar las tablas completas de diplotipos.
5. Se comparan gen y valor con observaciones `final` o `amended` del paciente.
   Una regla conjunta exige que se cumplan **todos** sus criterios (AND).
6. Se comprueba la población de la regla cuando puede determinarse con los
   campos existentes. Los datos no disponibles no se deducen ni se inventan.

### Criterios genéticos

| Situación | Tratamiento |
| --- | --- |
| Fenotipo | Igualdad literal del valor y coincidencia de `gen_ref`. |
| Estado alélico HLA | Se selecciona el alelo concreto y se compara su resultado literal; no se toma el primer resultado HLA-B. |
| Actividad | No evaluado: ni `pacientes` ni `farmacogenes` almacenan una puntuación numérica de actividad en el contrato actual. No se convierte el fenotipo en una puntuación. |
| Gen ausente del catálogo o resultado final ausente | No evaluado, con motivo explícito. |
| Resultados contradictorios para el mismo criterio | No evaluado. Varios alelos HLA distintos no se consideran contradictorios entre sí. |
| Resultado `No Result` o `Indeterminate` | No evaluado; no funciona como comodín ni activa una alerta. |
| Criterio conocido que no coincide | Descarta la regla, incluso si otro criterio de esa misma regla no es evaluable. |

La prioridad EHR se conserva del resultado del paciente. No se calcula de nuevo
a partir del texto de la recomendación. Dos resultados `final`/`amended`
discordantes se mantienen como ambiguos, sin elegir arbitrariamente el primero
ni el más reciente.

### Población y contexto clínico

- `general`: coincide sin un filtro de población adicional.
- `adults` y `pediatrics`: se utiliza la edad en la fecha de evaluación, calculada
  teniendo en cuenta si ha pasado el cumpleaños. El corte operativo del prototipo
  es 18 años; no pretende sustituir las particularidades de cada guía.
- `child >40kg_adult`: se admite la rama adulta; en menores queda pendiente porque
  el contrato no contiene el peso.
- Otros contextos (`CBZ naive`, `CBZ use >3mos`, `CBZ-no alternatives`, `PHT naive`,
  `CVI ACS PCI`, `NVI`, etc.) quedan sin verificar. No se deduce exposición previa,
  tolerancia, disponibilidad de alternativas ni procedimientos a partir de una
  receta o un código de diagnóstico aislado.

`pacientes.poblacion` es un grupo biogeográfico utilizado para el muestreo de
alelos: **no se compara** con la población clínica de la regla CPIC.

Cuando la genética coincide pero falta verificar el contexto, la recomendación
se muestra aparte como candidata, con su población original. No se cuenta como
recomendación confirmada ni como alerta. También se conserva íntegro el texto
de las acciones para que las condiciones clínicas expresadas en él no se pierdan.

## Estados del panel

| Estado | Significado |
| --- | --- |
| `alerta` | Hay una regla coincidente evaluable, con clasificación distinta de `No Recommendation`, y al menos uno de sus criterios coincidentes tiene prioridad EHR `Abnormal/Priority/High Risk`. |
| `no_evaluado` | No hay alerta confirmada y quedan datos, tablas o contextos por evaluar, CPIC indica `No Recommendation`, o no existe una regla coincidente evaluable. |
| `con_recomendacion` | Hay recomendaciones coincidentes sin prioridad genética alta y no quedan situaciones no evaluadas detectadas por el pipeline. |

Una alerta puede coexistir con `evaluacion_incompleta=true`; el HTML muestra ambos
hechos. La fuerza `Strong`, `Moderate` u `Optional` no se interpreta como gravedad.
El criterio de alerta sigue la prioridad EHR empleada por el proyecto y sirve
para ordenar la revisión. No demuestra por sí solo daño clínico.

La ausencia de alerta **no significa ausencia de riesgo**. No se calculan nuevas
dosis ni se modifican prescripciones. El proyecto utiliza pacientes sintéticos.

### Casos relevantes del conjunto descargado

- Warfarina: las interacciones constan como `sin_tabla_cpic` en esta descarga.
  Se muestran los motivos de origen, sin generar una recomendación inventada.
- Carbamazepina: se evalúan conjuntamente las condiciones HLA de cada regla.
  Una coincidencia genética puede seguir pendiente por el contexto de exposición
  previa o disponibilidad de alternativas.
- Las reglas por actividad se reconocen y se muestran como no evaluadas. Esto
  es una limitación de los datos del contrato, no una recomendación de alterar
  `pacientes` ni el esquema para completar esta vista.

## Verificación realizada

- 32 pruebas de regresión: sintaxis, lectura por el script de Javi, generación
  HTML vacía y escape de texto, coincidencias simples y conjuntas, HLA múltiple,
  referencias ausentes, resultados preliminares y discordantes, actividad no
  disponible, poblaciones, `No Recommendation`, estados mixtos y ausencia de
  límite de cinco resultados y ordenación en HTML sin `$sort` en MongoDB.
- Integración local con los 72 fármacos del JSON descargado y cinco pacientes
  de prueba explícitos: resultados esperados y transformación XML/HTML correctos.
- Prueba local de volumen con 2.000 pacientes de prueba y los 72 fármacos:
  2.000 filas generadas, sin truncamiento. No son las cifras de la base compartida.
- Comprobación visual en navegador y prueba de búsqueda, limpieza y filtro
  por estado.

### Ejecución verificada con MongoDB Atlas (12/12/2026)

La consulta se ejecutó desde el entorno del proyecto y generó `dist/q1.xml` y
`dist/q1.html`. Se comprobó que ambos contienen 2.885 filas y que el HTML ordena
primero las alertas, después los casos no evaluados y finalmente las coincidencias
sin prioridad genética alta.

| Resultado | Conteo |
| --- | ---: |
| Pacientes distintos incluidos | 1.818 |
| Prescripciones activas incluidas | 2.885 |
| Prescripciones con alerta de prioridad genética | 673 |
| Prescripciones no evaluadas por completo, sin alerta confirmada | 1.286 |
| Prescripciones con recomendación y sin prioridad genética alta | 926 |
| Recomendaciones coincidentes | 1.599 |
| Reglas candidatas con contexto clínico pendiente | 313 |

Los tres estados de prescripción suman 2.885. Las cifras de recomendaciones y
candidatas cuentan reglas, no pacientes ni prescripciones. La consulta selecciona
registros de pacientes activos y prescripciones activas; no pretende devolver las
3.462 prescripciones de todos los estados almacenadas en T1.

Los casos no evaluados conservan sus motivos: actividad no almacenada, genotipo
final ausente, contexto clínico no verificable o falta de tabla CPIC en la descarga.
Son limitaciones explícitas de los datos disponibles, no fallos de ejecución ni
una conclusión de ausencia de riesgo.

La primera ejecución encontró el límite de memoria del `$sort` de Atlas. Tras
trasladar la ordenación a XSLT, la ejecución completa y la generación de los dos
archivos finalizaron correctamente. Estas cifras proceden de los archivos
resultantes de Atlas, no de los pacientes utilizados en las pruebas locales.

### Repetir las pruebas de regresión

Las pruebas de base de datos solo aceptan un servidor **local** y crean una base
temporal con nombre aleatorio `q1_test_*`, que eliminan al terminar. No leen `.env`.
Para un MongoDB local ya en ejecución:

```powershell
$env:Q1_TEST_MONGODB_URI = "mongodb://127.0.0.1:27017"
python -m unittest discover -s tests -p test_q1.py -v
```

Sin esa variable, se ejecutan las cuatro pruebas de formato/HTML y se omiten las
de base de datos. No hace falta instalar un servidor local para generar el panel
con Atlas usando el comando normal de T2.

## Entrega

El HTML de Atlas se ha generado y sus conteos están registrados arriba. El código
corresponde a la tarea 32 / issue #35; la captura
del HTML final también sirve para la tarea 39 y la presentación. Mantener el
archivo XML como resultado local de diagnóstico y revisar con el grupo qué
HTML/capturas se incluyen en la entrega. No añadir `.env` ni `data/raw/` al commit.
