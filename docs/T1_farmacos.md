# Diseño de la colección `farmacos` (T1)

**Responsables de la colección:** Aixa Hamed Segura y Javier González Ortega.

**Base de datos MongoDB:** `farmacogen`.

**Esquema formal de validación:** [`schemas/farmacos.json`](../schemas/farmacos.json).

**Scripts:** [`src/t1/descargar_farmacos_cpic.py`](https://github.com/farmacogen-uma/farmacogen/blob/fc04fcf535654541865a73472d279191ae32a4a3/src/t1/descargar_farmacos_cpic.py) (descarga) y [`src/t1/cargar_farmacos.py`](https://github.com/farmacogen-uma/farmacogen/blob/fc04fcf535654541865a73472d279191ae32a4a3/src/t1/cargar_farmacos.py) (transformación, validación y carga).

**Versión documentada:** commit [`fc04fcf`](https://github.com/farmacogen-uma/farmacogen/commit/fc04fcf535654541865a73472d279191ae32a4a3), publicado en `t1-cargar-farmacos` el 12 de diciembre de 2026. Aplica el contrato ampliado en la [PR #82](https://github.com/farmacogen-uma/farmacogen/pull/82). La colección se ha cargado en Atlas y la comprobación de integridad ha finalizado con **23 OK, 9 INFO, 1 AVISO y 0 ERROR**.

## 1. Propósito y origen de los datos

La colección `farmacos` está diseñada para almacenar un documento por principio activo con información relevante para la prescripción guiada por el perfil farmacogenético del paciente. Cada documento reúne la identificación del fármaco, su clasificación ATC, las interacciones con los genes implicados, las recomendaciones clínicas simples y condicionadas y las presentaciones disponibles en España.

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
| CPIC | `nivel_cpic`, `estado_recomendaciones`, `recomendaciones[]` y `recomendaciones_condicionadas[]` | Nivel del par, estado explícito, reglas simples por fenotipo o estado alélico y reglas con condiciones conjuntas o puntuación de actividad. Se conservan población, acción, clasificación y guía. |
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
| 2 | `interacciones_pgx[].estado_recomendaciones` | `string` | Sí | `disponible`, `solo_condicionadas` o `sin_tabla_cpic`. |
| 2 | `interacciones_pgx[].motivo_sin_recomendaciones` | `string` | Si la lista de recomendaciones está vacía | Explicación no vacía de su ausencia. |
| 3 | `interacciones_pgx[].recomendaciones[]` | Lista de objetos | Sí | Con `disponible` exige al menos una; en los otros estados exige lista vacía y motivo mediante `oneOf`. |
| 3 | `...recomendaciones[].fenotipo` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].poblacion` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].implicacion` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].accion` | `string` | Sí | Cadena no vacía. |
| 3 | `...recomendaciones[].clasificacion` | `string` | Sí | `Strong`, `Moderate`, `Optional` o `No Recommendation`. |
| 4 | `...recomendaciones[].guia` | `object` | Sí | Contiene `id_cpic`, `nombre` y `url`. |
| 4 | `...guia.id_cpic` | `int` o `string` | Sí | Identificador de la guía. |
| 4 | `...guia.nombre` | `string` | Sí | Cadena no vacía. |
| 4 | `...guia.url` | `string` | Sí | Comienza por `http://` o `https://`. |
| 2 | `recomendaciones_condicionadas[]` | Lista de objetos | Sí | Puede estar vacía; cada elemento conserva una regla completa. |
| 2 | `recomendaciones_condicionadas[].id_cpic` | `int` o `string` | Sí | Identificador de la recomendación CPIC, distinto del identificador de su guía. |
| 2 | `recomendaciones_condicionadas[].poblacion`, `accion`, `clasificacion` | `string` | Sí | Textos de origen; clasificación con los mismos cuatro valores admitidos en las reglas simples. |
| 2 | `recomendaciones_condicionadas[].implicacion` | `string` | No | Implicación publicada, si existe; se identifican los genes si se consolidan varias. |
| 3 | `recomendaciones_condicionadas[].condiciones[]` | Lista de objetos | Sí | Al menos una condición; todas deben cumplirse conjuntamente (AND). |
| 3 | `...condiciones[].gen_ref`, `simbolo_gen` | `string` | Sí | HGNC numérico y símbolo del gen de la condición. |
| 3 | `...condiciones[].tipo_criterio` | `string` | Sí | `fenotipo`, `actividad` o `estado_alelico`. |
| 3 | `...condiciones[].valor` | `string` | Sí | Criterio de CPIC sin valores de relleno. |
| 3 | `recomendaciones_condicionadas[].guia` | `object` | Sí | Identificador, nombre y URL de la guía de origen. |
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

Las condiciones conjuntas se almacenan una sola vez en `recomendaciones_condicionadas`, sin repartir una regla entre genes como si fueran alternativas. Un estado `sin_tabla_cpic` describe la ausencia de filas para el par en la descarga; no significa ausencia de riesgo ni una recomendación de dosis estándar.

Los datos genéticos completos permanecen en `farmacogenes` y se enlazan mediante `gen_ref`. Del mismo modo, las prescripciones de los pacientes guardan `farmaco_ref`, en lugar de copiar el documento completo del fármaco. Las uniones entre colecciones pueden resolverse mediante `$lookup`, tal como establece el [contrato de datos](T1_contrato_de_datos.md).

## 4. Enlaces con otras colecciones e índices

Las relaciones definidas por el modelo son:

| Campo de origen | Campo de destino | Cardinalidad por referencia | Finalidad |
| --- | --- | --- | --- |
| `pacientes.prescripciones[].farmaco_ref` | `farmacos._id` | N:1 | Relacionar una prescripción con su principio activo. |
| `farmacos.interacciones_pgx[].gen_ref` | `farmacogenes._id` | N:1 | Relacionar una interacción farmacogenética con el gen correspondiente. |
| `farmacos.recomendaciones_condicionadas[].condiciones[].gen_ref` | `farmacogenes._id` | N:1 | Relacionar cada criterio de una regla condicionada con su gen. |

El símbolo del gen no sustituye al identificador numérico HGNC. La integridad de las referencias requiere comprobar que los valores de destino existen; esa comprobación no queda resuelta por la expresión regular del esquema.

El [contrato de datos](T1_contrato_de_datos.md) establece índices para las consultas sobre nombre, código ATC y gen asociado. Los índices creados durante la carga son:

| Índice | Campo | Finalidad | Creación y comprobación |
| --- | --- | --- | --- |
| `_id_` | `_id` | Identificar de forma única el principio activo y resolver las referencias RxNorm. | Índice primario automático de MongoDB; no requiere una llamada en el script. |
| `nombre_idx` | `nombre` | Búsquedas por nombre del principio activo. | Creado y comprobado en Atlas. |
| `atc_codigo_idx` | `atc.codigo` | Búsquedas por código ATC. | Creado y comprobado en Atlas. |
| `gen_ref_idx` | `interacciones_pgx.gen_ref` | Buscar fármacos relacionados con un gen. | Creado y comprobado en Atlas; multikey por indexar una lista. |
| `condiciones_gen_ref_idx` | `recomendaciones_condicionadas.condiciones.gen_ref` | Buscar reglas condicionadas relacionadas con un gen. | Creado; su presencia consta en la salida de carga y en `farmacos_informe.json`. |

El cargador confirmó los cinco índices, incluido `_id_`. El comprobador de integridad verificó los tres índices secundarios exigidos por el contrato general; su salida no incluye una comprobación específica del índice adicional de condiciones.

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
| `fenotipo` | Fenotipo de un gen concordante con `lookupkey`, o estado alélico literal de HLA. Cuando la actividad figura como `n/a` y CPIC publica `Indeterminate`, se conserva ese fenotipo explícito. |
| `condiciones[]` | Criterios de `lookupkey` contrastados con `phenotypes`, `activityscore` y `allelestatus`, conservando gen, tipo y valor. |
| `estado_recomendaciones` | `disponible` si hay reglas simples, `solo_condicionadas` si las reglas del par se guardan en la lista conjunta y `sin_tabla_cpic` si no hay filas de origen para el par. |
| `poblacion`, `accion`, `clasificacion` | `population`, `drugrecommendation` y `classification`, respectivamente. |
| `implicacion` | Valor del gen en `implications`, o su texto cuando CPIC publica una cadena para esa recomendación de un solo gen. |
| `guia` | Unión de `recommendation.guidelineid` con `guideline.id`, que aporta `id`, `name` y `url`. |
| `presentaciones_es` | `nregistro`, `nombre`, `labtitular`, nombres de `viasAdministracion` y `formaFarmaceutica.nombre` de CIMA. |
| `fuente.fecha_descarga` | Fecha real registrada en `metadatos.json`. |

Las recomendaciones simples se agrupan por fármaco y gen y se deduplican por todos los campos conservados. Las condicionadas se agrupan por fármaco, conservan `id_cpic` y mantienen juntos todos sus criterios. El informe mantiene los identificadores originales de las recomendaciones, su versión, comentarios y `lookupkey` para revisar su procedencia.

Los textos clínicos y los nombres de fenotipos se conservan en el idioma publicado por CPIC, sin traducirlos. `poblacion` mantiene el contexto de aplicación indicado en `population`; no se interpreta automáticamente como un grupo biogeográfico. El ATC guardado es el primero de la lista de origen, sin asignarle una prioridad clínica, mientras que los demás códigos siguen disponibles en la descarga y en el informe cuando hay varios.

Aunque el contrato denomina al campo `presentaciones_es`, en esta versión cada elemento es un **medicamento identificado por número de registro** de CIMA. No representa cada envase por código nacional, ya que el contrato no incluye ese código. Los medicamentos repetidos entre consultas ATC se deduplican por `nregistro`. Si hay varias vías, sus nombres se unen con punto y coma.

### 5.3. Alcance y exclusiones

La revisión del contrato permite conservar las condiciones de varios genes, las puntuaciones de actividad y los estados alélicos. Abacavir, allopurinol y oxcarbazepina conservan sus estados HLA de un solo gen como reglas simples, con literales como `*57:01 positive`, compatibles con los guardados en pacientes.

El cargador no divide las condiciones AND. Las reglas condicionadas pueden incluir un gen adicional al par de nivel A seleccionado; se conserva ese criterio para no alterar su significado. `No Result` se mantiene cuando forma parte de la condición publicada y no se interpreta como un comodín. Si un criterio figura como `n/a` y CPIC ofrece un fenotipo explícito, se conserva ese fenotipo; si no ofrece ninguno, se registra la omisión en el informe. Una regla que queda sin ningún criterio no se convierte en universal. Un criterio de tipo desconocido detiene la transformación.

Se excluyen seis fármacos sin RxNorm numérico o ATC completo y doce recomendaciones cuya clasificación original es `n/a`, valor no admitido por el contrato. No se asigna `Strong` ni ninguna acción por defecto. La falta de un identificador HGNC o la exclusión de todas las reglas de un par con filas de origen detiene la transformación, evitando etiquetarlo falsamente como `sin_tabla_cpic`.

Warfarina conserva sus tres interacciones con CYP2C9, CYP4F2 y VKORC1, con `sin_tabla_cpic` y una explicación de la ausencia de filas en la descarga. Pitolisant/CYP2D6 e irinotecan/UGT1A1 presentan el mismo estado. No se fabrican instrucciones de dosificación.

La cobertura resultante es de 72 de los 78 fármacos seleccionados y contiene los 33 referenciados por los pacientes. La evaluación de `recomendaciones_condicionadas` y la presentación de los casos «no evaluados» quedan para T2, conforme al acuerdo del coordinador; la carga de T1 no implica que esas reglas ya se estén evaluando en las vistas.

### 5.4. Validación y carga

La validación local utiliza `convertir_bson_a_json_schema`, comprueba el esquema con `Draft4Validator.check_schema` y valida todos los documentos. Los errores incluyen la ruta del campo. Se comprueba también el límite de 16 MiB de cada documento BSON. Una salida de cero documentos se considera un error.

`--sin-cargar` realiza la transformación, validación y exportación sin leer `.env` ni conectarse a MongoDB. El informe se guarda en `data/raw/farmacos_informe.json` y distingue la validación local de la carga efectiva.

Antes de modificar MongoDB, el cargador comprueba que todos los genes de las interacciones y de las condiciones existen y que sus símbolos coinciden. También comprueba que todos los `farmaco_ref` de las prescripciones están cubiertos por la salida. Si falla alguna de estas comprobaciones, se detiene antes de crear o eliminar la colección.

Para la carga, el código utiliza `MONGODB_URI`, crea la colección con `validationLevel="strict"` y `validationAction="error"`, inserta los documentos y crea los índices del apartado 4. Si la colección contiene documentos, exige `--reemplazar` antes de eliminarla y crearla de nuevo; no actualiza documentos individualmente. Cuando hay exclusiones, bloquea la carga salvo que se indique `--aceptar-exclusiones`, opción prevista para utilizarse tras revisar el alcance del subconjunto.

Secuencia de descarga, pruebas, validación, carga y comprobación desde la raíz del repositorio en PowerShell, con el entorno `.venv` y las dependencias instaladas:

```powershell
.\.venv\Scripts\python.exe src/t1/descargar_farmacos_cpic.py
.\.venv\Scripts\python.exe src/t1/cargar_farmacos.py --sin-cargar --salida-json data/raw/farmacos.json
python -m unittest discover -s tests -p test_cargar_farmacos.py
python src/t1/cargar_farmacos.py --aceptar-exclusiones --salida-json data/raw/farmacos.json
python src/t1/comprobar_integridad.py --bd farmacogen --informe data/raw/integridad_farmacos.md
```

La salida local se guarda en `data/raw/farmacos.json`. El informe `data/raw/farmacos_informe.json` permite reproducir los recuentos y revisar los registros excluidos. Una descarga posterior puede producir cifras diferentes si las fuentes se actualizan. Las 19 pruebas de regresión comprueban, entre otros casos, condiciones AND, estados HLA, actividad frente a fenotipo, ausencia de recomendaciones, referencias y bloqueo de escrituras cuando falla la cobertura.

## 6. Documento de ejemplo

Extracto real del JSON de clopidogrel utilizado para la carga del 12 de diciembre de 2026. Se muestra una de sus 24 recomendaciones y uno de sus 36 medicamentos CIMA; se conservan los campos del nuevo contrato. No es un volcado posterior de Atlas.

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
      "estado_recomendaciones": "disponible",
      "recomendaciones": [
        {
          "fenotipo": "Ultrarapid Metabolizer",
          "implicacion": "Increased clopidogrel active metabolite formation; lower on-treatment platelet reactivity; no association with higher bleeding risk",
          "poblacion": "CVI ACS PCI",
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
  "recomendaciones_condicionadas": [],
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

Como ejemplo de la nueva representación, el siguiente fragmento es una entrada real de `recomendaciones_condicionadas` de capecitabina. Es una regla, no un documento completo de fármaco:

```json
{
  "id_cpic": 8738557,
  "poblacion": "general",
  "accion": "Based on genotype, there is no indication to change dose or therapy. Use label-recommended dosage and administration.",
  "clasificacion": "Strong",
  "guia": {
    "id_cpic": 100419,
    "nombre": "DPYD and Fluoropyrimidines",
    "url": "https://www.clinpgx.org/guideline/PA166251462"
  },
  "condiciones": [
    {
      "gen_ref": "HGNC:3012",
      "simbolo_gen": "DPYD",
      "tipo_criterio": "actividad",
      "valor": "2.0"
    }
  ],
  "implicacion": "Normal DPD activity and \"normal\" risk for fluoropyrimidine toxicity"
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

## 8. Resultados de la carga e integridad en MongoDB

Colección cargada en MongoDB Atlas el **12 de diciembre de 2026**, con validación estricta. Las cifras combinan `farmacos_informe.json`, el JSON cargado y el [informe de integridad](T1_integridad_resultados.md), confirmado el 13 de diciembre a las 11:30 con las tres colecciones completas. La comprobación de integridad es de solo lectura.

| Medida | Resultado |
| --- | ---: |
| Pares CPIC de nivel A descargados | 96 |
| Fármacos de origen | 78 |
| Genes de origen | 21 |
| Filas de recomendaciones descargadas | 1092 |
| Guías descargadas | 29 |
| Códigos ATC consultados en CIMA | 118 |
| Documentos de fármacos válidos y cargados | 72 |
| Interacciones conservadas | 90 |
| Recomendaciones simples, tras deduplicar | 208 |
| Recomendaciones condicionadas | 851 |
| Condiciones dentro de las reglas condicionadas | 1447 |
| Registros CIMA en la colección | 1517 |
| Fármacos distintos prescritos cubiertos | 33 |
| Prescripciones con referencia resuelta | 3462 |
| Errores de integridad | 0 |

De las 90 interacciones, 50 tienen estado `disponible`, 35 `solo_condicionadas` y 5 `sin_tabla_cpic`. El documento de mayor tamaño es el de amitriptilina (`RxNorm:704`), con 192,2 KB según el comprobador, por debajo del límite de 16 MB.

### Detalle de los documentos cargados

Los nombres proceden de CPIC. Las cifras CIMA cuentan elementos por número de registro dentro de cada fármaco, no envases comerciales. «Simples» cuenta reglas agrupadas por interacción y «condicionadas» cuenta reglas conjuntas completas.

| Fármaco | `_id` | Genes en interacciones | Simples | Condicionadas | Medicamentos CIMA |
| --- | --- | --- | ---: | ---: | ---: |
| abacavir | `RxNorm:190521` | HLA-B | 2 | 0 | 3 |
| allopurinol | `RxNorm:519` | HLA-B | 2 | 0 | 20 |
| amikacin | `RxNorm:641` | MT-RNR1 | 3 | 0 | 4 |
| amitriptyline | `RxNorm:704` | CYP2C19, CYP2D6 | 0 | 206 | 9 |
| atazanavir | `RxNorm:343047` | UGT1A1 | 4 | 0 | 4 |
| atomoxetine | `RxNorm:38400` | CYP2D6 | 2 | 42 | 22 |
| atorvastatin | `RxNorm:83367` | SLCO1B1 | 6 | 0 | 196 |
| azathioprine | `RxNorm:1256` | NUDT15, TPMT | 0 | 35 | 3 |
| capecitabine | `RxNorm:194000` | DPYD | 0 | 5 | 12 |
| carbamazepine | `RxNorm:2002` | HLA-A, HLA-B | 0 | 24 | 4 |
| celecoxib | `RxNorm:140587` | CYP2C9 | 1 | 5 | 35 |
| citalopram | `RxNorm:2556` | CYP2C19 | 8 | 0 | 38 |
| clopidogrel | `RxNorm:32968` | CYP2C19 | 24 | 0 | 36 |
| codeine | `RxNorm:2670` | CYP2D6 | 1 | 21 | 4 |
| dapsone | `RxNorm:3108` | G6PD | 5 | 0 | 0 |
| desflurane | `RxNorm:27340` | CACNA1S, RYR1 | 0 | 8 | 2 |
| dibekacin | `RxNorm:3328` | MT-RNR1 | 3 | 0 | 0 |
| efavirenz | `RxNorm:195085` | CYP2B6 | 6 | 0 | 2 |
| enflurane | `RxNorm:3920` | CACNA1S, RYR1 | 0 | 8 | 0 |
| escitalopram | `RxNorm:321988` | CYP2C19 | 8 | 0 | 96 |
| fluorouracil | `RxNorm:4492` | DPYD | 0 | 5 | 2 |
| flurbiprofen | `RxNorm:4502` | CYP2C9 | 1 | 5 | 14 |
| fluvastatin | `RxNorm:41127` | CYP2C9, SLCO1B1 | 0 | 45 | 19 |
| fosphenytoin | `RxNorm:72236` | CYP2C9, HLA-B | 0 | 36 | 0 |
| gentamicin | `RxNorm:1596450` | MT-RNR1 | 3 | 0 | 4 |
| halothane | `RxNorm:5095` | CACNA1S, RYR1 | 0 | 8 | 0 |
| hydralazine | `RxNorm:5470` | NAT2 | 4 | 0 | 3 |
| ibuprofen | `RxNorm:5640` | CYP2C9 | 1 | 5 | 142 |
| irinotecan | `RxNorm:51499` | UGT1A1 | 0 | 0 | 0 |
| isoflurane | `RxNorm:6026` | CACNA1S, RYR1 | 0 | 8 | 2 |
| ivacaftor | `RxNorm:1243041` | CFTR | 2 | 0 | 6 |
| kanamycin | `RxNorm:6099` | MT-RNR1 | 3 | 0 | 0 |
| lansoprazole | `RxNorm:17128` | CYP2C19 | 8 | 0 | 70 |
| lornoxicam | `RxNorm:20890` | CYP2C9 | 1 | 5 | 1 |
| lovastatin | `RxNorm:6472` | SLCO1B1 | 6 | 0 | 11 |
| meloxicam | `RxNorm:41493` | CYP2C9 | 1 | 5 | 10 |
| mercaptopurine | `RxNorm:103` | NUDT15, TPMT | 0 | 35 | 3 |
| methoxyflurane | `RxNorm:6857` | CACNA1S, RYR1 | 0 | 8 | 0 |
| neomycin | `RxNorm:7299` | MT-RNR1 | 3 | 0 | 1 |
| netilmicin | `RxNorm:7337` | MT-RNR1 | 3 | 0 | 2 |
| nitrofurantoin | `RxNorm:7454` | G6PD | 5 | 0 | 2 |
| nortriptyline | `RxNorm:7531` | CYP2D6 | 1 | 21 | 2 |
| omeprazole | `RxNorm:7646` | CYP2C19 | 8 | 0 | 80 |
| ondansetron | `RxNorm:26225` | CYP2D6 | 1 | 21 | 32 |
| oxcarbazepine | `RxNorm:32624` | HLA-B | 4 | 0 | 13 |
| pantoprazole | `RxNorm:40790` | CYP2C19 | 8 | 0 | 91 |
| paromomycin | `RxNorm:7934` | MT-RNR1 | 3 | 0 | 1 |
| paroxetine | `RxNorm:32937` | CYP2D6 | 1 | 21 | 35 |
| phenytoin | `RxNorm:8183` | CYP2C9, HLA-B | 0 | 36 | 4 |
| piroxicam | `RxNorm:8356` | CYP2C9 | 1 | 5 | 0 |
| pitavastatin | `RxNorm:861634` | SLCO1B1 | 6 | 0 | 36 |
| pitolisant | `RxNorm:2197878` | CYP2D6 | 0 | 0 | 2 |
| pravastatin | `RxNorm:42463` | SLCO1B1 | 6 | 0 | 54 |
| primaquine | `RxNorm:8687` | G6PD | 5 | 0 | 0 |
| rasburicase | `RxNorm:283821` | G6PD | 5 | 0 | 1 |
| rosuvastatin | `RxNorm:301542` | ABCG2, SLCO1B1 | 0 | 26 | 106 |
| sertraline | `RxNorm:36437` | CYP2C19 | 0 | 62 | 48 |
| sevoflurane | `RxNorm:36453` | CACNA1S, RYR1 | 0 | 8 | 3 |
| simvastatin | `RxNorm:36567` | SLCO1B1 | 6 | 0 | 62 |
| streptomycin | `RxNorm:10109` | MT-RNR1 | 3 | 0 | 1 |
| succinylcholine | `RxNorm:10154` | CACNA1S, RYR1 | 0 | 8 | 2 |
| tacrolimus | `RxNorm:42316` | CYP3A5 | 5 | 0 | 43 |
| tafenoquine | `RxNorm:2054023` | G6PD | 5 | 0 | 0 |
| tamoxifen | `RxNorm:10324` | CYP2D6 | 1 | 21 | 4 |
| tenoxicam | `RxNorm:37790` | CYP2C9 | 1 | 5 | 1 |
| thioguanine | `RxNorm:10485` | NUDT15, TPMT | 0 | 35 | 1 |
| tobramycin | `RxNorm:10627` | MT-RNR1 | 3 | 0 | 10 |
| tramadol | `RxNorm:10689` | CYP2D6 | 1 | 21 | 73 |
| tropisetron | `RxNorm:27392` | CYP2D6 | 1 | 21 | 0 |
| voriconazole | `RxNorm:121243` | CYP2C19 | 16 | 0 | 20 |
| vortioxetine | `RxNorm:1455099` | CYP2D6 | 1 | 21 | 6 |
| warfarin | `RxNorm:11289` | CYP2C9, CYP4F2, VKORC1 | 0 | 0 | 4 |
| **Total: 72 fármacos** | | **21 genes distintos** | **208** | **851** | **1517** |

Doce fármacos tienen `presentaciones_es: []`: las consultas con los ATC y filtros descritos no aportaron medicamentos para esos documentos. Esta lista vacía está admitida por el contrato. No equivale por sí sola a afirmar que el principio activo carezca de cualquier disponibilidad en España.

### Exclusiones documentadas

| Motivo | Registros |
| --- | ---: |
| ATC ausente o no válido: pegloticase, toluidine blue, plazomicin, siponimod y methylene blue | 5 fármacos |
| RxNorm no numérico (`NA`): ribostamycin | 1 fármaco |
| Clasificación original `n/a`, no admitida en la enumeración del contrato | 12 recomendaciones |

Las 18 anotaciones corresponden a seis fármacos y doce recomendaciones; no son 18 fármacos ni errores de validación. Los recuentos se registran en fases distintas de la transformación y no deben sumarse como pérdidas de documentos del mismo nivel.

### Comprobación de integridad y aviso de origen

Resultado del comprobador: **23 OK, 9 INFO, 1 AVISO y 0 ERROR**. El validador de `farmacos` coincide con el esquema aprobado. Se resolvieron los 90 enlaces de las interacciones a los 21 genes, los 4777 enlaces genéticos de pacientes y las 3462 prescripciones a 33 fármacos. Los símbolos y nombres copiados coinciden con los documentos enlazados. La comprobación previa del cargador también incluyó las referencias genéticas de las condiciones; el informe general no presenta una comprobación específica de esa nueva ruta.

El único aviso identifica **36 valores `n/a` en `interacciones_pgx[].recomendaciones[].implicacion`**. Se contrastaron los 36 con sus filas de origen mediante el informe de trazabilidad: todos proceden literalmente de CPIC y todos corresponden a reglas con clasificación `No Recommendation`. Se conservan para no inventar una implicación. No deben interpretarse como ausencia de riesgo ni como una recomendación clínica favorable. Esto es distinto de las doce filas excluidas por tener `n/a` en **clasificación**, campo con una enumeración cerrada.

Las listas vacías permitidas se notifican como INFO. Entre ellas están las recomendaciones simples de 40 interacciones, cuya ausencia se explica con el estado y motivo establecidos por el contrato. La evaluación de las reglas condicionadas en T2 queda pendiente y no forma parte del resultado de integridad de T1.
