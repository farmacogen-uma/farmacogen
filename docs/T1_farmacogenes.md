# Diseño de la colección `farmacogenes` (T1)

Responsables de la colección: Benjamín Cortés Fernández y Nicolás Sánchez Alonso.  
Base de datos MongoDB: `farmacogen`.  
Esquema formal de validación: [schemas/farmacogenes.json](../schemas/farmacogenes.json).  
Scripts: [src/t1/descargar_farmacogenes_cpic.py](../src/t1/descargar_farmacogenes_cpic.py) (descarga) y [src/t1/cargar_farmacogenes.py](../src/t1/cargar_farmacogenes.py) (transformación, enriquecimiento con HGNC y carga).

## 1. Propósito y origen de los datos

La colección `farmacogenes` es la colección de datos reales del proyecto. Guarda un documento por cada gen con evidencia farmacogenética de nivel A según CPIC (Clinical Pharmacogenetics Implementation Consortium): su identificación oficial, sus alelos estrella con la función clínica, las variantes que definen cada alelo con su posición en el genoma, las frecuencias alélicas por población y la tabla que traduce cada diplotipo a un fenotipo clínico.

En el flujo de FarmacoGen es la colección de referencia genética. Los genotipos de `pacientes` y las interacciones de `farmacos` apuntan a ella, y la generación sintética de pacientes muestrea sus diplotipos a partir de las frecuencias reales que contiene. Ningún dato de esta colección es inventado: todo procede de las API públicas de CPIC y de HGNC.

## 2. Estándares y nomenclaturas implementados

### Identificación del gen (HGNC)

La clave primaria `_id` es el identificador oficial del HUGO Gene Nomenclature Committee con el formato `HGNC:<número>` (por ejemplo `HGNC:2621` para CYP2C19). El símbolo, el nombre oficial y la banda citogenética se toman de la API REST de HGNC, que es la autoridad internacional en nomenclatura de genes humanos. Además se guardan los identificadores cruzados de Ensembl (`ENSG...`) y UniProt.

### Alelos, diplotipos y fenotipos (CPIC y PharmVar)

Los alelos siguen la nomenclatura de alelos estrella (`*1`, `*2`, `*17`...) que mantienen PharmVar y CPIC. La función de cada alelo (`No function`, `Decreased function`, `Normal function`...) y la traducción de diplotipo a fenotipo (`Poor Metabolizer`, `Intermediate Metabolizer`...) usan el vocabulario estandarizado de CPIC, el mismo que emplean las guías clínicas y los sistemas de historia clínica electrónica. Los textos se copian tal cual los publica CPIC, sin traducir, para no perder la correspondencia con las guías.

### Variantes (dbSNP, HGVS y GRCh38)

Cada variante se identifica con su rsID de dbSNP cuando existe y con su notación HGVS genómica sobre la secuencia de referencia RefSeq del cromosoma (por ejemplo `NC_000010.11:g.94781859G>A`). Las coordenadas se expresan en el ensamblado GRCh38 del genoma humano, en formato `chrN` y con posición 1-based.

## 3. Estructura documental y niveles de anidamiento

El diseño implementa 4 niveles reales de anidamiento, por encima del mínimo de 3 exigido en el proyecto: documento del gen (nivel 1), lista de alelos (nivel 2), variantes y frecuencias de cada alelo (nivel 3) y ubicación genómica de cada variante (nivel 4). Todos los objetos de `schemas/farmacogenes.json` fijan `additionalProperties: false`.

| Nivel | Ruta del campo | Tipo BSON | Obligatorio | Restricciones y descripción |
| :--- | :--- | :--- | :--- | :--- |
| 1 (raíz) | `_id` | `string` | Sí | Patrón `^HGNC:[0-9]+$` (ejemplo: `HGNC:2621`). Clave primaria del gen. |
| 1 (raíz) | `simbolo` | `string` | Sí | Símbolo oficial HGNC (ejemplo: `CYP2C19`). Índice único `simbolo_unico`. |
| 1 (raíz) | `nombre` | `string` | Sí | Nombre oficial completo según HGNC. |
| 1 (raíz) | `cromosoma` | `string` | Sí | Banda citogenética según HGNC (ejemplo: `10q23.33`). |
| 2 | `identificadores` | `object` | Sí | Identificadores externos del gen. |
| 2 | `identificadores.ensembl` | `string` | Sí | Patrón `^ENSG[0-9]+$`. Gen en Ensembl. |
| 2 | `identificadores.uniprot` | `array` de `string` | No | Accesiones de proteína en UniProt. |
| 2 | `identificadores.pharmvar` | `string` | No | Referencia en PharmVar. Previsto en el contrato; la carga actual no lo rellena. |
| 2 | `alelos[]` | `array` de `object` | Sí | Mínimo 1 elemento. Alelos estrella del gen. |
| 2 | `alelos[].nombre` | `string` | Sí | Nombre del alelo (ejemplo: `*2`). |
| 2 | `alelos[].funcion` | `string` | Sí | Función clínica de CPIC. Si CPIC no la asigna, `Unknown function`. |
| 3 | `alelos[].variantes[]` | `array` de `object` | Sí | Variantes que definen el alelo. Puede estar vacía (alelo de referencia o genes HLA). |
| 3 | `alelos[].variantes[].rsid` | `string` | No | Patrón `^rs[0-9]+$`. Se omite si dbSNP no tiene identificador. |
| 3 | `alelos[].variantes[].hgvs` | `string` | No | Notación HGVS genómica sobre RefSeq (ejemplo: `NC_000010.11:g.94781859G>A`). |
| 4 | `alelos[].variantes[].ubicacion` | `object` | Sí | Coordenadas genómicas de la variante. |
| 4 | `alelos[].variantes[].ubicacion.cromosoma` | `string` | Sí | Patrón `^chr([0-9]{1,2}\|X\|Y\|M)$` (ejemplo: `chr10`). |
| 4 | `alelos[].variantes[].ubicacion.posicion` | `int` | No | Posición 1-based, mínimo 1. |
| 4 | `alelos[].variantes[].ubicacion.ensamblado` | `string` | Sí | Enumeración `GRCh38` o `GRCh37`. Todas las variantes cargadas usan `GRCh38`. |
| 4 | `alelos[].variantes[].ubicacion.referencia` | `string` | No | Base de referencia. |
| 4 | `alelos[].variantes[].ubicacion.alternativo` | `string` | No | Base alternativa que define el alelo. |
| 3 | `alelos[].frecuencias[]` | `array` de `object` | Sí | Frecuencia del alelo por grupo biogeográfico de CPIC. |
| 3 | `alelos[].frecuencias[].poblacion` | `string` | Sí | Grupo de CPIC (ejemplo: `European`). |
| 3 | `alelos[].frecuencias[].frecuencia` | `double` o `int` | Sí | Valor entre 0 y 1. |
| 1 (raíz) | `estado_diplotipos` | `string` | Sí | Enumeración `disponible` o `no_publicada_en_cpic`. Controlado con `oneOf` junto a `diplotipos[]`. |
| 2 | `diplotipos[]` | `array` de `object` | Sí | Tabla de diplotipo a fenotipo de CPIC. Exige al menos 1 elemento si `estado_diplotipos` es `disponible` y 0 elementos si es `no_publicada_en_cpic`. |
| 2 | `diplotipos[].diplotipo` | `string` | Sí | Pareja de alelos (ejemplo: `*2/*2`). |
| 2 | `diplotipos[].fenotipo` | `string` | Sí | Fenotipo de CPIC (ejemplo: `Poor Metabolizer`). |
| 2 | `diplotipos[].prioridad_ehr` | `string` | Sí | Prioridad en historia clínica electrónica según CPIC. Si CPIC no la da, `None`. |
| 2 | `fuente` | `object` | Sí | Trazabilidad: `nombre` (`CPIC y HGNC`), `url` (patrón `^https?://`) y `fecha_descarga` (`AAAA-MM-DD`). |

Igual que en el resto de colecciones, los conjuntos de tamaño variable se modelan como listas de subdocumentos con nombres de campo fijos y nunca como claves con el nombre del alelo o de la población. Así se pueden usar `$unwind`, `$lookup` y `$filter` de forma uniforme en T2.

## 4. Enlaces con otras colecciones e índices

`farmacogenes` no guarda referencias hacia fuera: son las otras dos colecciones las que apuntan a ella por `_id`.

| Campo de origen | Destino del enlace | Cardinalidad | Uso principal en consultas |
| :--- | :--- | :--- | :--- |
| `pacientes.genotipos[].gen_ref` | `farmacogenes._id` | N:1 | Ficha genética del paciente: completar su genotipo con la función de cada alelo y la tabla de fenotipos (T2 y T3). |
| `farmacos.interacciones_pgx[].gen_ref` | `farmacogenes._id` | N:1 | Relacionar cada recomendación de un fármaco con el gen que la condiciona. |

Índices de la colección:

| Nombre del índice | Campo indexado | Tipo | Finalidad |
| :--- | :--- | :--- | :--- |
| `_id_` | `_id` | Primario único | Resolver los `$lookup` desde `pacientes` y `farmacos` por código HGNC. |
| `simbolo_unico` | `simbolo` | Único ascendente | Búsquedas por símbolo (ejemplo: `CYP2C19`) e impedir genes duplicados. |

Consecuencia para T2: los documentos son grandes (RYR1 ocupa unos 7,9 MB por sus 60.378 diplotipos), así que en los `$lookup` hacia `farmacogenes` hay que proyectar solo los campos necesarios (por ejemplo `simbolo` y el diplotipo buscado con `$filter`) en lugar de traer el documento entero.

## 5. Proceso de obtención, transformación y validación

La construcción de la colección sigue tres etapas, todas reproducibles con los scripts del repositorio.

**Descarga (Tarea 11).** `src/t1/descargar_farmacogenes_cpic.py` obtiene de la API de CPIC los genes con pares gen-fármaco de nivel A (`pair_view`, 21 genes) y descarga para ellos las tablas `gene`, `allele`, `allele_definition`, `allele_location_value`, `sequence_location`, `diplotype` y `population_frequency_view`. Usa paginación, reintentos ante errores de red y guarda los JSON sin transformar en `data/raw/cpic/`, junto con `metadatos.json` (fecha de descarga y filas por tabla). Los datos crudos no se suben al repositorio.

**Transformación y enriquecimiento (Tareas 14 y 19).** `src/t1/cargar_farmacogenes.py` construye un documento por gen. De HGNC toma el `_id`, el nombre, la banda cromosómica, Ensembl y UniProt, y guarda las respuestas en `data/raw/hgnc/` para no repetir consultas. De CPIC toma los alelos con su función y sus frecuencias por población, y la tabla de diplotipos. Para las variantes cruza `allele_location_value` con `sequence_location` y solo conserva las posiciones que realmente definen el alelo: descarta las que tienen la base de referencia y los códigos IUPAC ambiguos (por ejemplo `R`), que en CPIC indican que esa posición no distingue el alelo.

**Validación en doble capa.** Antes de insertar, cada documento se valida en local contra el contrato (con la conversión de `src/t1/validar_contrato.py`) y se comprueba que no supera el límite de 16 MB de un documento BSON. Después, la colección se crea con el validador `$jsonSchema` en modo estricto (`validationLevel="strict"`, `validationAction="error"`), de modo que MongoDB rechaza cualquier documento que incumpla el contrato, y se crea el índice único `simbolo_unico`. La opción `--sin-cargar` permite repetir la transformación y la validación sin conectarse a la base de datos.

### Decisiones de diseño sobre los datos reales

- **CYP4F2 y VKORC1 incluidos con estado explícito.** CPIC no publica tabla de diplotipos para estos dos genes, pero sí aparecen como pares de nivel A en warfarina (`HGNC:2645` y `HGNC:23663`). Tras la revisión del contrato del 12/12/2026, se cargan en la colección con sus alelos y variantes reales, `estado_diplotipos: "no_publicada_en_cpic"` y `diplotipos: []`, de modo que `farmacogenes` contiene los 21 genes de nivel A completos y todos los enlaces desde `farmacos` se resuelven sin referencias rotas.
- **Variantes sin rsID.** Algunas variantes de CPIC no tienen identificador de dbSNP (sobre todo en G6PD, RYR1 y MT-RNR1). Como el contrato solo exige `ubicacion`, se cargan sin el campo `rsid` y se identifican por su HGVS y su posición.
- **Genes HLA.** Los alelos de HLA-A y HLA-B (por ejemplo `*57:01`) se definen por tipado de alelos y no por variantes puntuales, así que su lista `variantes` está vacía.
- **Valores originales de CPIC.** La función clínica y la prioridad EHR se guardan con los textos de CPIC. La prioridad presenta variantes de escritura según la guía (`Normal/Routine/Low Risk`, `Normal Risk`, `none`...), que se respetan para no alterar el dato de origen; cuando CPIC no da valor se escribe `None`. Los alelos sin función asignada llevan `Unknown function`.
- **Frecuencias.** Se toman del resumen por grupo biogeográfico que CPIC incluye en la tabla `allele` (9 grupos, por ejemplo `European` o `East Asian`).

## 6. Documento de ejemplo

Extracto real del documento de CYP2C19 generado por `src/t1/cargar_farmacogenes.py`. Para que se pueda leer se muestran solo 2 de sus 49 alelos, 3 de sus 666 diplotipos y 3 de los 9 grupos de población de cada alelo.

```json
{
  "_id": "HGNC:2621",
  "simbolo": "CYP2C19",
  "nombre": "cytochrome P450 family 2 subfamily C member 19",
  "cromosoma": "10q23.33",
  "identificadores": {
    "ensembl": "ENSG00000165841",
    "uniprot": ["P33261"]
  },
  "alelos": [
    {
      "nombre": "*1",
      "funcion": "Normal function",
      "variantes": [
        {
          "rsid": "rs3758581",
          "hgvs": "NC_000010.11:g.94842866A>G",
          "ubicacion": {
            "cromosoma": "chr10",
            "ensamblado": "GRCh38",
            "posicion": 94842866,
            "referencia": "A",
            "alternativo": "G"
          }
        }
      ],
      "frecuencias": [
        { "poblacion": "East Asian", "frecuencia": 0.59554905 },
        { "poblacion": "European", "frecuencia": 0.62514144 },
        { "poblacion": "Sub-Saharan African", "frecuencia": 0.55150676 }
      ]
    },
    {
      "nombre": "*2",
      "funcion": "No function",
      "variantes": [
        {
          "rsid": "rs4244285",
          "hgvs": "NC_000010.11:g.94781859G>A",
          "ubicacion": {
            "cromosoma": "chr10",
            "ensamblado": "GRCh38",
            "posicion": 94781859,
            "referencia": "G",
            "alternativo": "A"
          }
        }
      ],
      "frecuencias": [
        { "poblacion": "East Asian", "frecuencia": 0.28352264 },
        { "poblacion": "European", "frecuencia": 0.14685704 },
        { "poblacion": "Sub-Saharan African", "frecuencia": 0.15684253 }
      ]
    }
  ],
  "estado_diplotipos": "disponible",
  "diplotipos": [
    {
      "diplotipo": "*1/*1",
      "fenotipo": "Normal Metabolizer",
      "prioridad_ehr": "Normal/Routine/Low Risk"
    },
    {
      "diplotipo": "*1/*2",
      "fenotipo": "Intermediate Metabolizer",
      "prioridad_ehr": "Abnormal/Priority/High Risk"
    },
    {
      "diplotipo": "*2/*2",
      "fenotipo": "Poor Metabolizer",
      "prioridad_ehr": "Abnormal/Priority/High Risk"
    }
  ],
  "fuente": {
    "nombre": "CPIC y HGNC",
    "url": "https://api.cpicpgx.org/v1/",
    "fecha_descarga": "2026-11-28"
  }
}
```

El alelo `*1` lleva una variante porque CPIC define CYP2C19 sobre una secuencia de referencia que corresponde al alelo `*38`, y `*1` se distingue de ella en la posición `rs3758581`.

## 7. Fuentes, estándares y licencias

| Recurso o fuente | Uso en `farmacogenes` | URL de referencia | Licencia o condiciones de uso |
| :--- | :--- | :--- | :--- |
| CPIC (API v1) | Genes de nivel A, alelos y función, variantes, frecuencias, diplotipos, fenotipos y prioridad EHR | https://api.cpicpgx.org/v1/ | CC0 1.0 (dominio público) |
| HGNC (API REST) | `_id`, símbolo, nombre, banda cromosómica, Ensembl y UniProt | https://rest.genenames.org/ | Datos de libre uso sin restricciones (HGNC) |
| PharmVar | Nomenclatura de alelos estrella (a través de CPIC) | https://www.pharmvar.org | Uso libre citando la fuente |
| dbSNP (NCBI) | Identificadores `rs` de las variantes (a través de CPIC) | https://www.ncbi.nlm.nih.gov/snp/ | Dominio público (NCBI) |
| Ensembl | Identificadores `ENSG` (a través de HGNC) | https://www.ensembl.org | Uso libre sin restricciones |
| UniProt | Accesiones de proteína (a través de HGNC) | https://www.uniprot.org | CC BY 4.0 |
| GRCh38 y HGVS | Ensamblado de referencia y notación de variantes | https://www.ncbi.nlm.nih.gov/grc y https://hgvs-nomenclature.org | Estándares abiertos |

## 8. Estado de población en MongoDB

Colección recargada en MongoDB Atlas el 12/12/2026 con validador `$jsonSchema` estricto e índice único `simbolo_unico` tras incorporar `CYP4F2` y `VKORC1` con `estado_diplotipos: "no_publicada_en_cpic"`. Comprobado con `src/t1/comprobar_integridad.py`: 21 documentos válidos, 0 errores.

Contenido por gen según la descarga de CPIC del 12/12/2026 cargada en Atlas, reproducible con `src/t1/descargar_farmacogenes_cpic.py` y `src/t1/cargar_farmacogenes.py --reemplazar`:

| Gen | `_id` | Cromosoma | Alelos | Variantes | Sin rsID | Diplotipos | Estado diplotipos |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| ABCG2 | HGNC:74 | chr4 | 2 | 1 | 0 | 3 | `disponible` |
| CACNA1S | HGNC:1397 | chr1 | 3 | 2 | 0 | 6 | `disponible` |
| CFTR | HGNC:1884 | chr7 | 104 | 104 | 2 | 5.460 | `disponible` |
| CYP2B6 | HGNC:2615 | chr19 | 49 | 88 | 1 | 1.176 | `disponible` |
| CYP2C19 | HGNC:2621 | chr10 | 49 | 89 | 0 | 666 | `disponible` |
| CYP2C9 | HGNC:2623 | chr10 | 94 | 99 | 10 | 2.850 | `disponible` |
| CYP2D6 | HGNC:2625 | chr22 | 208 | 596 | 17 | 16.836 | `disponible` |
| CYP3A5 | HGNC:2638 | chr7 | 8 | 7 | 0 | 21 | `disponible` |
| CYP4F2 | HGNC:2645 | chr19 | 23 | 24 | 0 | 0 | `no_publicada_en_cpic` |
| DPYD | HGNC:3012 | chr1 | 84 | 84 | 0 | 3.570 | `disponible` |
| G6PD | HGNC:4057 | chrX | 187 | 207 | 109 | 17.765 | `disponible` |
| HLA-A | HGNC:4931 | chr6 | 1 | 0 | 0 | 2 | `disponible` |
| HLA-B | HGNC:4932 | chr6 | 3 | 0 | 0 | 6 | `disponible` |
| MT-RNR1 | HGNC:7470 | chrM | 25 | 24 | 12 | 24 | `disponible` |
| NAT2 | HGNC:7646 | chr8 | 60 | 125 | 0 | 1.830 | `disponible` |
| NUDT15 | HGNC:23063 | chr13 | 23 | 22 | 2 | 276 | `disponible` |
| RYR1 | HGNC:10483 | chr19 | 347 | 346 | 70 | 60.378 | `disponible` |
| SLCO1B1 | HGNC:10959 | chr12 | 47 | 83 | 0 | 741 | `disponible` |
| TPMT | HGNC:12014 | chr6 | 49 | 51 | 7 | 1.225 | `disponible` |
| UGT1A1 | HGNC:12530 | chr2 | 9 | 10 | 0 | 45 | `disponible` |
| VKORC1 | HGNC:23663 | chr16 | 2 | 1 | 0 | 0 | `no_publicada_en_cpic` |
| **Total (21 genes)** | | | **1.377** | **1.963** | **230** | **112.880** | |

Los 21 genes de nivel A de CPIC quedan cargados en MongoDB Atlas (19 con tabla de diplotipos y 2 con `estado_diplotipos: "no_publicada_en_cpic"`). Los diplotipos de la colección usan 33 fenotipos distintos de CPIC y las frecuencias cubren 9 grupos biogeográficos: African American/Afro-Caribbean, American, Central/South Asian, East Asian, European, Latino, Near Eastern, Oceanian y Sub-Saharan African.
