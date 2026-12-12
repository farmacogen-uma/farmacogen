# Diseño de la colección `farmacos` (T1)

**Responsables de la colección:** Aixa Hamed Segura y Javier González Ortega.

**Base de datos MongoDB:** `farmacogen`.

**Esquema formal de validación:** [`schemas/farmacos.json`](../schemas/farmacos.json).

**Scripts:** [`src/t1/descargar_farmacos_cpic.py`](https://github.com/farmacogen-uma/farmacogen/blob/16c057db3b2e9f4e78e7368481168d0dfa7359c9/src/t1/descargar_farmacos_cpic.py) (descarga) y [`src/t1/cargar_farmacos.py`](https://github.com/farmacogen-uma/farmacogen/blob/16c057db3b2e9f4e78e7368481168d0dfa7359c9/src/t1/cargar_farmacos.py) (transformación, validación y carga).

**Versión documentada:** commit [`16c057d`](https://github.com/farmacogen-uma/farmacogen/commit/16c057db3b2e9f4e78e7368481168d0dfa7359c9), publicado en `t1-cargar-farmacos` el 12 de diciembre de 2026. La descarga, transformación y validación local se han ejecutado correctamente. La carga en MongoDB y la comprobación de integridad sobre la base compartida siguen pendientes.

## 1. Propósito y origen de los datos

La colección `farmacos` está diseñada para almacenar un documento por principio activo con información relevante para la prescripción guiada por el perfil farmacogenético del paciente. Cada documento reúne la identificación del fármaco, su clasificación ATC, las interacciones con los genes implicados, las recomendaciones clínicas por fenotipo y las presentaciones disponibles en España.

Las fuentes utilizadas para construir los documentos son:

- **CPIC (Clinical Pharmacogenetics Implementation Consortium):** proporciona los pares gen-fármaco, los identificadores de los principios activos y las recomendaciones clínicas asociadas a los distintos fenotipos, junto con su fuerza de recomendación y la referencia a la guía correspondiente. El proyecto selecciona los pares gen-fármaco de nivel A; la cobertura obtenida tras la transformación se detalla en los apartados 5 y 8.
- **CIMA de la Agencia Española de Medicamentos y Productos Sanitarios (AEMPS):** permite completar la información con los medicamentos comercializados en España, incluyendo su número de registro, nombre, laboratorio, vía de administración y forma farmacéutica.

En FarmacoGen, esta colección conecta las prescripciones de los pacientes con el conocimiento farmacogenético de las guías clínicas. Las prescripciones de `pacientes` referencian al principio activo mediante su identificador RxNorm, mientras que las interacciones de `farmacos` referencian a los genes de `farmacogenes` mediante identificadores HGNC.

Esta integración permite consultar las recomendaciones aplicables al perfil farmacogenético de cada paciente y constituye la base del panel de alertas, la ficha farmacogenética individual y las estadísticas del servicio previstas para T2.

## 2. Estándares e identificadores del modelo

La siguiente tabla recoge la representación definida en el contrato de datos. Los identificadores cruzados son opcionales y solo se incluyen cuando están disponibles en las fuentes.

| Estándar o fuente | Campo | Representación en el contrato |
| --- | --- | --- |
| RxNorm | `_id` | Cadena con formato `RxNorm:<identificador numérico>`. Es la clave a la que apuntan las prescripciones. |
| ATC | `atc.codigo` y `atc.jerarquia` | Código de siete caracteres y cuatro prefijos jerárquicos: grupo anatómico y subgrupos terapéutico, farmacológico y químico. |
| HGNC | `interacciones_pgx[].gen_ref` y `simbolo_gen` | Identificador numérico con prefijo `HGNC:` y símbolo del gen en campos separados. |
| CPIC | `nivel_cpic` y `recomendaciones[]` | Nivel del par gen-fármaco, fenotipo, población, implicación, acción, clasificación de la recomendación y guía de procedencia. |
| DrugBank y ClinPGx | `identificadores.drugbank` y `identificadores.clinpgx` | Identificadores cruzados opcionales. |
| SNOMED CT | `identificadores.snomed_vtm` | Código VTM obtenido de CIMA cuando los medicamentos asociados proporcionan un único valor. |
| CIMA | `presentaciones_es[]` | Número de registro y datos de cada medicamento comercializado; no se desglosan los envases por código nacional. |

El alcance de nivel A pertenece al criterio de selección del proyecto. El esquema admite los valores `A`, `A/B`, `B`, `C` y `D`, por lo que la validación del esquema, por sí sola, no garantiza que todos los registros seleccionados sean de nivel A.

## 3. Estructura documental y niveles de anidamiento

Se considera nivel 1 el documento raíz; los subdocumentos de sus campos, incluidos los elementos de listas, forman los niveles siguientes. El esquema prohíbe propiedades adicionales en los objetos definidos.

| Nivel | Ruta | Tipo BSON | Obligatorio | Restricción principal |
| --- | --- | --- | --- | --- |
| 1 | `_id` | `string` | Sí | Patrón `^RxNorm:[0-9]+$`. |
| 1 | `nombre` | `string` | Sí | Cadena no vacía. |
| 2 | `atc` | `object` | Sí | Contiene `codigo` y `jerarquia`. |
| 2 | `atc.codigo` | `string` | Sí | Patrón de código ATC completo de siete caracteres. |
| 3 | `atc.jerarquia` | `object` | Sí | Contiene los cuatro campos siguientes. |
| 3 | `atc.jerarquia.grupo_anatomico` | `string` | Sí | Una letra mayúscula. |
| 3 | `atc.jerarquia.subgrupo_terapeutico` | `string` | Sí | Una letra y dos dígitos. |
| 3 | `atc.jerarquia.subgrupo_farmacologico` | `string` | Sí | Una letra, dos dígitos y una letra. |
| 3 | `atc.jerarquia.subgrupo_quimico` | `string` | Sí | Una letra, dos dígitos y dos letras. |
| 2 | `identificadores` | `object` | Sí | El objeto es obligatorio; sus tres campos son opcionales. |
| 2 | `identificadores.drugbank` | `string` | No | Patrón `^DB[0-9]+$`. |
| 2 | `identificadores.clinpgx` | `string` | No | Cadena no vacía. |
| 2 | `identificadores.snomed_vtm` | `string` | No | Cadena de dígitos. |
| 2 | `interacciones_pgx[]` | Lista de objetos | Sí | Al menos una interacción. |
| 2 | `interacciones_pgx[].gen_ref` | `string` | Sí | Patrón `^HGNC:[0-9]+$`. |
| 2 | `interacciones_pgx[].simbolo_gen` | `string` | Sí | Cadena no vacía. |
| 2 | `interacciones_pgx[].nivel_cpic` | `string` | Sí | `A`, `A/B`, `B`, `C` o `D`. |
| 3 | `interacciones_pgx[].recomendaciones[]` | Lista de objetos | Sí | Al menos una recomendación por interacción. |
| 3 | `...recomendaciones[].fenotipo` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].poblacion` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].implicacion` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].accion` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].clasificacion` | `string` | Sí | `Strong`, `Moderate`, `Optional` o `No Recommendation`. |
| 4 | `...recomendaciones[].guia` | `object` | Sí | Contiene `id_cpic`, `nombre` y `url`. |
| 4 | `...guia.id_cpic` | `int` o `string` | Sí | Identificador de la guía. |
| 4 | `...guia.nombre` | `string` | Sí | Cadena no vacía. |
| 4 | `...guia.url` | `string` | Sí | Comienza por `http://` o `https://`. |
| 2 | `presentaciones_es[]` | Lista de objetos | Sí | El campo es obligatorio, pero el esquema permite una lista vacía. |
| 2 | `presentaciones_es[].nregistro`, `nombre`, `laboratorio`, `via`, `forma` | `string` | Sí, en cada presentación | Los cinco campos deben ser cadenas no vacías. |
| 2 | `fuente` | `object` | Sí | Contiene `nombre`, `url` y `fecha_descarga`. |
| 2 | `fuente.nombre` | `string` | Sí | Cadena no vacía. |
| 2 | `fuente.url` | `string` | Sí | Comienza por `http://` o `https://`. |
| 2 | `fuente.fecha_descarga` | `string` | Sí | Formato `AAAA-MM-DD`. |

El cuarto nivel se alcanza en la ruta `interacciones_pgx[].recomendaciones[].guia`. El patrón de fecha comprueba el formato, pero no la validez de una fecha de calendario. Del mismo modo, los patrones de identificadores comprueban su forma, no su existencia en la fuente externa.

### Decisiones de diseño

La unidad del documento es el principio activo. Las presentaciones comerciales se agrupan en `presentaciones_es`, de modo que distintos medicamentos con el mismo principio activo no requieren duplicar toda su información farmacogenética.

Las interacciones y recomendaciones se guardan como listas de subdocumentos con campos fijos. Esta estructura permite representar varios genes por fármaco y varios fenotipos por interacción, así como recorrerlos con `$unwind` en las consultas de T2. La guía se conserva dentro de cada recomendación para mantener junto al texto clínico su referencia de procedencia; este es el propósito del cuarto nivel de anidamiento.

Los datos genéticos completos permanecen en `farmacogenes` y se enlazan mediante `gen_ref`. Del mismo modo, las prescripciones de los pacientes guardan `farmaco_ref`, en lugar de copiar el documento completo del fármaco. Las uniones entre colecciones pueden resolverse mediante `$lookup`, tal como establece el [contrato de datos](T1_contrato_de_datos.md).

## 4. Enlaces con otras colecciones e índices

Las relaciones definidas por el modelo son:

| Campo de origen | Campo de destino | Cardinalidad por referencia | Finalidad |
| --- | --- | --- | --- |
| `pacientes.prescripciones[].farmaco_ref` | `farmacos._id` | N:1 | Relacionar una prescripción con su principio activo. |
| `farmacos.interacciones_pgx[].gen_ref` | `farmacogenes._id` | N:1 | Relacionar una interacción farmacogenética con el gen correspondiente. |

El símbolo del gen no sustituye al identificador numérico HGNC. La integridad de las referencias requiere comprobar que los valores de destino existen; esa comprobación no queda resuelta por la expresión regular del esquema.

El [contrato de datos](T1_contrato_de_datos.md) establece índices para las consultas sobre nombre, código ATC y gen asociado. El estado que puede deducirse del código es:

| Índice | Campo | Finalidad | Estado en el código revisado |
| --- | --- | --- | --- |
| `_id_` | `_id` | Identificar de forma única el principio activo y resolver las referencias RxNorm. | Índice primario automático de MongoDB; no requiere una llamada en el script. |
| `nombre_idx` | `nombre` | Búsquedas por nombre del principio activo. | Declarado como ascendente en `cargar_en_mongodb`. |
| `atc_codigo_idx` | `atc.codigo` | Búsquedas por código ATC. | Declarado como ascendente en `cargar_en_mongodb`. |
| `gen_ref_idx` | `interacciones_pgx.gen_ref` | Buscar fármacos relacionados con un gen. | Declarado como ascendente en `cargar_en_mongodb`; es multikey por indexar una lista. |

No se ha comprobado la creación efectiva de estos índices en Atlas ni el conjunto final de índices de la colección.

## 5. Proceso de obtención, transformación y validación

### 5.1. Descarga de CPIC y CIMA

`descargar_farmacos_cpic.py` consulta `pair_view` con `cpiclevel=eq.A`. Para los fármacos y genes seleccionados descarga `drug`, `gene` y `recommendation`, además de la tabla `guideline`. Las peticiones CPIC usan paginación y un orden estable. La tabla `gene` proporciona el identificador `hgncid`; este no se construye a partir del símbolo del gen.

Para cada ATC completo de `drug.atcid`, el script consulta CIMA con `comerc=1` y `npactiv=1`, obteniendo medicamentos comercializados de un único principio activo. Recorre todas las páginas y conserva las respuestas agrupadas por código ATC. Una consulta correcta sin resultados se distingue de una descarga ausente o fallida.

Los ficheros se guardan en `data/raw/farmacos/`, separados de los datos de `farmacogenes`: `pair_view.json`, `drug.json`, `gene.json`, `recommendation.json`, `guideline.json`, `cima_por_atc.json` y `metadatos.json`. Los metadatos conservan las fechas, los filtros y los recuentos, y marcan si la descarga terminó. Una descarga incompleta no se acepta para la transformación. La carpeta `data/raw/` está excluida del repositorio mediante `.gitignore`.

### 5.2. Correspondencia con los campos de origen

| Campo de destino | Origen y transformación |
| --- | --- |
| `_id` | `drug.rxnormid` numérico; si falta, se admite `drugid` únicamente cuando ya tiene formato `RxNorm:<número>`. |
| `nombre` | `drug.name`, en minúsculas y sin espacios en los extremos. |
| `atc.codigo` | Primer ATC completo publicado en `drug.atcid`. Cuando hay varios, todos se conservan en el informe y se utilizan para consultar CIMA. |
| `atc.jerarquia` | Prefijos de 1, 3, 4 y 5 caracteres del ATC seleccionado. |
| `identificadores` | `drug.drugbankid`, `drug.clinpgxid` y `vtm.id` de CIMA cuando hay un único VTM entre los medicamentos asociados. |
| `gen_ref` y `simbolo_gen` | `gene.hgncid` y `pair_view.genesymbol`. |
| `nivel_cpic` | `A`, después de seleccionar explícitamente los pares con ese nivel. |
| `fenotipo` | `recommendation.phenotypes[gen]`, comprobando que coincide con la condición de `lookupkey`. |
| `poblacion`, `accion`, `clasificacion` | `population`, `drugrecommendation` y `classification`, respectivamente. |
| `implicacion` | Valor del gen en `implications`, o su texto cuando CPIC publica una cadena para esa recomendación de un solo gen. |
| `guia` | Unión de `recommendation.guidelineid` con `guideline.id`, que aporta `id`, `name` y `url`. |
| `presentaciones_es` | `nregistro`, `nombre`, `labtitular`, nombres de `viasAdministracion` y `formaFarmaceutica.nombre` de CIMA. |
| `fuente.fecha_descarga` | Fecha real registrada en `metadatos.json`. |

Las recomendaciones se agrupan por fármaco y gen. Se eliminan duplicados que coinciden en todos los campos conservados. El informe mantiene los identificadores originales de las recomendaciones, su versión, comentarios y `lookupkey` para revisar su procedencia.

Los textos clínicos y los nombres de fenotipos se conservan en el idioma publicado por CPIC, sin traducirlos. `poblacion` mantiene el contexto de aplicación indicado en `population`; no se interpreta automáticamente como un grupo biogeográfico. El ATC guardado es el primero de la lista de origen, sin asignarle una prioridad clínica, mientras que los demás códigos siguen disponibles en la descarga y en el informe cuando hay varios.

Aunque el contrato denomina al campo `presentaciones_es`, en esta versión cada elemento es un **medicamento identificado por número de registro** de CIMA. No representa cada envase por código nacional, ya que el contrato no incluye ese código. Los medicamentos repetidos entre consultas ATC se deduplican por `nregistro`. Si hay varias vías, sus nombres se unen con punto y coma.

### 5.3. Alcance y exclusiones

El contrato contiene un solo `fenotipo` dentro de una interacción asociada a un gen. CPIC también publica recomendaciones que requieren varios genes simultáneamente, puntuaciones de actividad o estados alélicos. Para conservar el significado de las condiciones, esta versión incorpora solo recomendaciones cuyo `lookupkey` tiene un gen y coincide con su fenotipo publicado. Las demás se registran como exclusiones; no se convierten en recomendaciones independientes por gen.

También se excluyen fármacos sin RxNorm numérico o ATC completo, interacciones sin HGNC numérico y recomendaciones sin los campos obligatorios. No se asignan por defecto niveles de evidencia, fuerza `Strong`, fenotipos normales ni acciones de uso estándar. Si un fármaco no conserva ninguna interacción válida, queda fuera de la salida.

La colección generada es, por tanto, un **subconjunto explícito de los fármacos CPIC de nivel A**. Las exclusiones se detallan en el informe. Para ampliar la cobertura de condiciones conjuntas o puntuaciones de actividad será necesario acordar cómo representarlas en el contrato y utilizarlas en las consultas de T2.

### 5.4. Validación y carga

La validación local utiliza `convertir_bson_a_json_schema`, comprueba el esquema con `Draft4Validator.check_schema` y valida todos los documentos. Los errores incluyen la ruta del campo. Se comprueba también el límite de 16 MiB de cada documento BSON. Una salida de cero documentos se considera un error.

`--sin-cargar` realiza la transformación, validación y exportación sin leer `.env` ni conectarse a MongoDB. El informe se guarda en `data/raw/farmacos_informe.json` y distingue la validación local de la carga efectiva.

Para la carga, el código utiliza `MONGODB_URI`, crea la colección con `validationLevel="strict"` y `validationAction="error"`, inserta los documentos y crea los índices del apartado 4. Si la colección contiene documentos, exige `--reemplazar` antes de eliminarla y crearla de nuevo; no actualiza documentos individualmente. Cuando hay exclusiones, bloquea la carga salvo que se indique `--aceptar-exclusiones`, opción prevista para utilizarse tras revisar el alcance del subconjunto.

Comandos utilizados desde la raíz del repositorio en PowerShell, con el entorno `.venv` y las dependencias instaladas:

```powershell
.\.venv\Scripts\python.exe src/t1/descargar_farmacos_cpic.py
.\.venv\Scripts\python.exe src/t1/cargar_farmacos.py --sin-cargar --salida-json data/raw/farmacos.json
```

La salida local se guarda en `data/raw/farmacos.json`. El informe `data/raw/farmacos_informe.json` permite reproducir los recuentos y revisar los registros excluidos. Una descarga posterior puede producir cifras diferentes si las fuentes se actualizan.

## 6. Documento de ejemplo

Extracto real del documento de clopidogrel generado y validado localmente el 12 de diciembre de 2026. Se muestra una de sus 24 recomendaciones y uno de sus 36 medicamentos de CIMA. No es un volcado de MongoDB.

```json
{
  "_id": "RxNorm:32968",
  "nombre": "clopidogrel",
  "atc": {
    "codigo": "B01AC04",
    "jerarquia": {
      "grupo_anatomico": "B",
      "subgrupo_terapeutico": "B01",
      "subgrupo_farmacologico": "B01A",
      "subgrupo_quimico": "B01AC"
    }
  },
  "identificadores": {
    "drugbank": "DB00758",
    "clinpgx": "PA449053",
    "snomed_vtm": "108979001"
  },
  "interacciones_pgx": [
    {
      "gen_ref": "HGNC:2621",
      "simbolo_gen": "CYP2C19",
      "nivel_cpic": "A",
      "recomendaciones": [
        {
          "fenotipo": "Ultrarapid Metabolizer",
          "poblacion": "CVI ACS PCI",
          "implicacion": "Increased clopidogrel active metabolite formation; lower on-treatment platelet reactivity; no association with higher bleeding risk",
          "accion": "If considering clopidogrel, use at standard dose (75 mg/day)",
          "clasificacion": "Strong",
          "guia": {
            "id_cpic": 100411,
            "nombre": "CYP2C19 and Clopidogrel",
            "url": "https://www.clinpgx.org/guideline/PA166251443"
          }
        }
      ]
    }
  ],
  "presentaciones_es": [
    {
      "nregistro": "109540011",
      "nombre": "CLOPIDOGREL TEVA 75 MG COMPRIMIDOS RECUBIERTOS CON PELICULA EFG",
      "laboratorio": "Teva B.V.",
      "via": "VÍA ORAL",
      "forma": "COMPRIMIDO RECUBIERTO CON PELÍCULA"
    }
  ],
  "fuente": {
    "nombre": "CPIC / CIMA AEMPS",
    "url": "https://api.cpicpgx.org/v1/",
    "fecha_descarga": "2026-12-12"
  }
}
```

## 7. Fuentes, condiciones de uso y referencias del diseño

| Fuente consultada | Uso en la colección | Condiciones publicadas |
| --- | --- | --- |
| [API de CPIC](https://api.cpicpgx.org/v1/) | Pares gen-fármaco, identificadores cruzados, fenotipos, recomendaciones y guías. | El contenido curado por CPIC se publica bajo CC0 1.0. CPIC solicita citar su procedencia y las publicaciones correspondientes, e indicar que el contenido puede actualizarse. Véanse sus [condiciones de uso](https://www.clinpgx.org/page/cpicLicensing). |
| [CIMA, AEMPS](https://cima.aemps.es/cima/) | Medicamentos comercializados, números de registro, laboratorio, vía, forma y códigos VTM. | El [aviso legal de la AEMPS](https://www.aemps.gob.es/aviso-legal/) autoriza reproducir contenidos citando expresamente su origen y exige mencionar la fecha de última actualización de los documentos reutilizados. |

Los códigos RxNorm, ATC, HGNC, DrugBank, ClinPGx y VTM se reciben a través de estas fuentes; el proceso no descarga por separado las bases completas de esas terminologías. `fuente.fecha_descarga` registra el día de consulta, que no equivale a la fecha de actualización de cada registro. Las respuestas originales y los metadatos de la descarga se conservan localmente.

Referencias técnicas:

- [Contrato `farmacos.json`](../schemas/farmacos.json) y [contrato general de datos](T1_contrato_de_datos.md).
- [Diseño de `farmacogenes`](T1_farmacogenes.md), utilizado como referencia de organización documental.
- [Versión de carga de Javier, `428d531`](https://github.com/farmacogen-uma/farmacogen/commit/428d531aaa6c90b58102a1bf89d8451a4873685e), y [correcciones y descarga CPIC-CIMA incorporadas por Aixa, `16c057d`](https://github.com/farmacogen-uma/farmacogen/commit/16c057db3b2e9f4e78e7368481168d0dfa7359c9).
- [API y descripción OpenAPI de CPIC](https://api.cpicpgx.org/v1/), para pares, identificadores, recomendaciones y guías.
- [Documentación oficial de CIMA REST API](https://cima.aemps.es/cima/resources/docs/CIMA_REST_API.pdf), para filtros, paginación y campos de las respuestas.

## 8. Resultados locales y estado en MongoDB

Descarga y validación local realizadas el **12 de diciembre de 2026**. Las cifras proceden de `farmacos_informe.json` y de la salida validada, sin consultar ni modificar la base compartida.

| Medida | Resultado |
| --- | ---: |
| Pares CPIC de nivel A descargados | 96 |
| Fármacos de origen | 78 |
| Genes de origen | 21 |
| Filas de recomendaciones descargadas | 1092 |
| Guías descargadas | 29 |
| Códigos ATC consultados en CIMA | 118 |
| Documentos de fármacos generados y válidos | 31 |
| Interacciones conservadas | 31 |
| Recomendaciones conservadas, tras deduplicar | 183 |
| Registros CIMA en la salida | 874 |
| Errores de validación local | 0 |

### Detalle de los documentos generados

Los nombres se muestran tal como quedan normalizados desde CPIC. Las cifras de CIMA cuentan medicamentos por número de registro, no envases comerciales.

| Fármaco | `_id` | Gen | Recomendaciones | Medicamentos CIMA |
| --- | --- | --- | ---: | ---: |
| amikacin | `RxNorm:641` | MT-RNR1 | 3 | 4 |
| atazanavir | `RxNorm:343047` | UGT1A1 | 4 | 4 |
| atorvastatin | `RxNorm:83367` | SLCO1B1 | 6 | 196 |
| citalopram | `RxNorm:2556` | CYP2C19 | 8 | 38 |
| clopidogrel | `RxNorm:32968` | CYP2C19 | 24 | 36 |
| dapsone | `RxNorm:3108` | G6PD | 5 | 0 |
| dibekacin | `RxNorm:3328` | MT-RNR1 | 3 | 0 |
| efavirenz | `RxNorm:195085` | CYP2B6 | 6 | 2 |
| escitalopram | `RxNorm:321988` | CYP2C19 | 8 | 96 |
| gentamicin | `RxNorm:1596450` | MT-RNR1 | 3 | 4 |
| hydralazine | `RxNorm:5470` | NAT2 | 4 | 3 |
| ivacaftor | `RxNorm:1243041` | CFTR | 2 | 6 |
| kanamycin | `RxNorm:6099` | MT-RNR1 | 3 | 0 |
| lansoprazole | `RxNorm:17128` | CYP2C19 | 8 | 70 |
| lovastatin | `RxNorm:6472` | SLCO1B1 | 6 | 11 |
| neomycin | `RxNorm:7299` | MT-RNR1 | 3 | 1 |
| netilmicin | `RxNorm:7337` | MT-RNR1 | 3 | 2 |
| nitrofurantoin | `RxNorm:7454` | G6PD | 5 | 2 |
| omeprazole | `RxNorm:7646` | CYP2C19 | 8 | 80 |
| pantoprazole | `RxNorm:40790` | CYP2C19 | 8 | 91 |
| paromomycin | `RxNorm:7934` | MT-RNR1 | 3 | 1 |
| pitavastatin | `RxNorm:861634` | SLCO1B1 | 6 | 36 |
| pravastatin | `RxNorm:42463` | SLCO1B1 | 6 | 54 |
| primaquine | `RxNorm:8687` | G6PD | 5 | 0 |
| rasburicase | `RxNorm:283821` | G6PD | 5 | 1 |
| simvastatin | `RxNorm:36567` | SLCO1B1 | 6 | 62 |
| streptomycin | `RxNorm:10109` | MT-RNR1 | 3 | 1 |
| tacrolimus | `RxNorm:42316` | CYP3A5 | 5 | 43 |
| tafenoquine | `RxNorm:2054023` | G6PD | 5 | 0 |
| tobramycin | `RxNorm:10627` | MT-RNR1 | 3 | 10 |
| voriconazole | `RxNorm:121243` | CYP2C19 | 16 | 20 |
| **Total: 31 fármacos** | | **9 genes distintos** | **183** | **874** |

Un valor de cero en CIMA indica que las consultas realizadas con los ATC y filtros descritos no aportaron medicamentos para ese documento. La lista vacía está admitida por el contrato y no impide conservar sus recomendaciones CPIC.

### Exclusiones y comprobaciones pendientes
Exclusiones registradas:

| Motivo | Registros |
| --- | ---: |
| La consulta requiere puntuación de actividad, estado alélico u otra condición distinta del fenotipo del contrato. | 280 |
| Condición conjunta de varios genes o clave de consulta ausente; no representable por el contrato actual. | 608 |
| Falta un RxNorm numérico, nombre o código ATC completo en drug. | 6 |
| Falta HGNC numérico o no hay recomendaciones representables con todos los campos obligatorios. | 59 |
| No conserva ninguna interacción válida para el contrato. | 41 |

Las 994 anotaciones corresponden a niveles distintos: 888 recomendaciones, 59 interacciones y 47 fármacos. No son 994 fármacos ni errores de validación. De los 78 fármacos de origen se conservan 31: seis no tienen identificadores o ATC compatibles con el contrato y otros 41 no conservan una interacción representable. Las exclusiones de recomendaciones se registran antes de descartar los fármacos, por lo que estos recuentos no son sumables como pérdidas independientes.

La salida contiene nueve genes distintos: CFTR, CYP2B6, CYP2C19, CYP3A5, G6PD, MT-RNR1, NAT2, SLCO1B1 y UGT1A1. La validez formal de sus identificadores no demuestra que existan en la instancia compartida. Tampoco garantiza que todos los fármacos prescritos a los pacientes sintéticos estén incluidos entre los 31 documentos; esa cobertura debe comprobarse al integrar las colecciones.

**Estado en MongoDB: carga no ejecutada en esta prueba.** Queda pendiente comprobar la inserción, los índices efectivos y los enlaces con `farmacogenes` y las prescripciones de `pacientes`. El informe local no sustituye esas comprobaciones.
