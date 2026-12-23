# FarmacoGen

Prototipo de alertas farmacogenéticas para el servicio de farmacia de un hospital, desarrollado en grupo para la asignatura **Estándares de Datos Abiertos e Integración de Datos** del Grado en Ingeniería de la Salud (Universidad de Málaga, curso 2026-2027).

## 1. Descripción del proyecto

En la práctica clínica, la información necesaria para ajustar un tratamiento según la genética del paciente suele estar repartida en tres sitios distintos: los resultados genéticos en el laboratorio, las prescripciones en la historia clínica y las recomendaciones en guías farmacogenómicas externas.

FarmacoGen reúne esas tres fuentes en MongoDB. Cruza genes reales, medicamentos afectados y pacientes sintéticos con formato clínico estándar para detectar recetas que conviene revisar según el fenotipo del paciente (por ejemplo, clopidogrel con `CYP2C19` o fluoropirimidinas con `DPYD`).

![Arquitectura general de FarmacoGen](docs/img/sf2_arquitectura_farmacogen.png)

## 2. Base de datos y colecciones (T1)

La base de datos `farmacogen` se aloja en MongoDB (clúster compartido en Atlas) y tiene tres colecciones enlazadas entre sí, cada una con cuatro niveles de anidamiento y esquema de validación `$jsonSchema`:

- `farmacogenes` (21 documentos de genes con nivel A en CPIC): recoge los 1.377 alelos estrella, su función clínica, 1.963 variantes sobre GRCh38, 2.949 frecuencias alélicas por población y 112.880 entradas de diplotipo a fenotipo. Datos tomados de CPIC y HGNC. La clave `_id` usa el código HGNC (por ejemplo, `HGNC:2621`).
- `farmacos` (72 principios activos de nivel A): incluye 90 interacciones gen-fármaco, 208 recomendaciones simples, 851 recomendaciones condicionadas y 1.517 presentaciones comercializadas en España. Datos de CPIC y CIMA (AEMPS), con códigos ATC, RxNorm, DrugBank, ClinPGx y VTM de SNOMED CT. La clave `_id` usa el código RxNorm (por ejemplo, `RxNorm:32968`).
- `pacientes` (2.000 pacientes sintéticos): sigue la estructura de recursos HL7 FHIR R4 (`Patient`, `Condition`, `Observation` y `MedicationRequest`). Contiene 3.462 diagnósticos con doble código SNOMED CT y CIE-10 OMS comprobados en `tx.fhir.org`, 4.777 genotipos sorteados a partir de las frecuencias reales de CPIC y 3.462 prescripciones con dosis y servicio hospitalario.

Los enlaces entre colecciones (`pacientes.genotipos.gen_ref` y `farmacos.interacciones_pgx.gen_ref` hacia `farmacogenes._id`, y `pacientes.prescripciones.farmaco_ref` hacia `farmacos._id`) cuentan con índices en MongoDB y se consultan mediante `$lookup`.

![Modelo de datos entre las tres colecciones](docs/img/fig_modelo_datos.png)

## 3. Estructura del repositorio

```text
farmacogen/
- schemas/             Contratos $jsonSchema de las tres colecciones y ejemplos en schemas/ejemplos/
- src/
  - t1/                Scripts de descarga, validación, generación de pacientes, carga e integridad
  - t2/                Script genérico en Python para consultas MongoDB, XML y HTML con XSLT
  - t3/                Scripts en RDFlib para exportar MongoDB a Turtle y ejecutar consultas SPARQL
- consultas/           Archivos .txt con las consultas de agregación (q1.txt, q2.txt, q3.txt)
- xslt/                Hojas XSLT 1.0 para generar las vistas HTML (q1.xsl, q2.xsl, q3.xsl)
- ontologia/           Ontología OWL (ontologia.owl), versión razonada (ontologia_reasoned.owl), muestra Turtle y consultas SPARQL
- docs/                Fichas de diseño por colección, resultados de integridad, modelo de ontología, diagramas y capturas en docs/img/
- tests/               Pruebas unitarias y de regresión
- memoria/             Plantilla de memoria en formato TFG de la UMA y capítulos en LaTeX
- docker-compose.yml   Respaldo local opcional de MongoDB 7 con Docker
- .env.example         Plantilla de variables de entorno (sin credenciales)
- .gitignore           Exclusiones de Git (.env, .venv, data/raw/, data/rdf/ y dist/)
- pyproject.toml       Configuración de Black e isort
- requirements.txt     Dependencias de Python
```

Los datos crudos descargados de las APIs se guardan en local dentro de `data/raw/` y las credenciales en `.env`. Ninguno de los dos se sube al repositorio.

## 4. Instalación y configuración

### Requisitos

- Python 3.11 o superior.
- Git.
- Acceso a la base de datos compartida en MongoDB Atlas (o Docker para una copia local).
- Protégé 5.6 con el razonador HermiT (para inspeccionar y razonar la ontología de T3).
- Distribución LaTeX (`pdflatex` y `biber`, con MiKTeX o TeX Live) o cuenta de Overleaf (solo para compilar la memoria).

### Puesta en marcha en local

1. Clonar el repositorio:
   ```bash
   git clone https://github.com/farmacogen-uma/farmacogen.git
   cd farmacogen
   ```

2. Crear y activar el entorno virtual:
   - En Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   - En Linux o macOS:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. Instalar las dependencias:
   ```bash
   pip install -r requirements.txt
   ```

4. Configurar `.env` a partir de la plantilla:
   - En Windows (PowerShell):
     ```powershell
     Copy-Item .env.example .env
     ```
   - En Linux o macOS:
     ```bash
     cp .env.example .env
     ```
   Abrir `.env` y escribir la cadena de conexión real en `MONGODB_URI`.

5. Comprobar la conexión con MongoDB:
   ```bash
   python src/t1/comprobar_conexion.py
   ```

### Opción local con Docker

Para trabajar en local sin Atlas, el repositorio incluye `docker-compose.yml` con MongoDB 7:

```bash
docker compose up -d
```

En ese caso basta poner `MONGODB_URI=mongodb://localhost:27017/farmacogen` en `.env`.

## 5. Consultas a MongoDB, XML y vistas HTML (T2)

El script [src/t2/ejecutar_consulta.py](src/t2/ejecutar_consulta.py) conecta a MongoDB, lee una consulta desde un archivo `.txt`, convierte los documentos devueltos a XML y aplica una hoja XSLT para guardar una página HTML. No lleva consultas ni credenciales dentro del código, así que funciona con cualquier base de datos, consulta y plantilla XSLT que coincidan entre sí.

### Argumentos del script

- `-c`, `--consulta` (obligatorio): ruta al fichero `.txt` con la consulta.
- `-x`, `--xslt` (obligatorio): ruta a la plantilla XSLT 1.0.
- `-o`, `--salida` (obligatorio): ruta donde se guarda el HTML generado.
- `--xml` (opcional): ruta para guardar en disco el XML intermedio.
- `--bd` (opcional): nombre de la base de datos. Si no se indica, usa la base de datos de `MONGODB_URI` o `farmacogen`.
- `--env` (opcional): ruta al fichero `.env` con `MONGODB_URI` (por defecto `.env`).

### Formato del fichero `.txt` y del XML intermedio

El fichero `.txt` contiene un objeto JSON con dos claves: `"coleccion"` (nombre de la colección sobre la que se lanza la agregación) y `"pipeline"` (lista de etapas del pipeline de MongoDB).

```json
{
  "coleccion": "pacientes",
  "pipeline": [
    { "$match": { "_id": "pac-0470" } }
  ]
}
```

La conversión a XML genera siempre un nodo raíz `<respuesta>`. Los elementos de las listas pasan a etiquetas `<item>`, los tipos `ObjectId` y fechas se pasan a texto, los valores nulos quedan vacíos y las claves que empiezan por `_`, dígitos o `xml` se adaptan a nombres XML válidos (por ejemplo, `_id` pasa a `<id>`).

### Las tres vistas del proyecto

1. **Panel de alertas del farmacéutico (`q1`):** cruza `pacientes`, `farmacos` y `farmacogenes` sobre las prescripciones activas (2.885 filas en la base actual) y clasifica cada receta según su estado farmacogenético.
   ```bash
   python src/t2/ejecutar_consulta.py -c consultas/q1.txt -x xslt/q1.xsl -o dist/q1.html --xml dist/q1.xml
   ```

   ![Panel de alertas del farmacéutico (q1)](docs/img/cap_q1.png)

2. **Ficha farmacogenética del paciente (`q2`):** reúne en una ficha los datos FHIR del paciente `pac-0470`, sus diagnósticos SNOMED CT y CIE-10, sus genotipos con enlace a HGNC/PharmVar y las alertas de sus prescripciones.
   ```bash
   python src/t2/ejecutar_consulta.py -c consultas/q2.txt -x xslt/q2.xsl -o dist/q2.html --xml dist/q2.xml
   ```

   ![Ficha farmacogenética del paciente pac-0470 (q2)](docs/img/cap_q2.png)

3. **Estadística del servicio (`q3`):** calcula el porcentaje de pacientes y prescripciones con alerta por fármaco, diagnóstico SNOMED CT y servicio hospitalario.
   ```bash
   python src/t2/ejecutar_consulta.py -c consultas/q3.txt -x xslt/q3.xsl -o dist/q3.html --xml dist/q3.xml
   ```

   ![Estadística del servicio de farmacia (q3)](docs/img/cap_q3.png)

## 6. Ontología OWL, consultas SPARQL y reto RDFlib (T3)

El bloque semántico traslada el núcleo de decisión farmacogenética a OWL 2 y SPARQL dentro de `ontologia/` y `src/t3/`, con el espacio de nombres `http://farmacogen.uma.es/ontologia#` (prefijo `fg:`). El diseño completo se detalla en [docs/T3_modelo_ontologia.md](docs/T3_modelo_ontologia.md).

![Ontología OWL de FarmacoGen](docs/img/fig_ontologia_owl.png)

### Ontología y razonamiento

- `ontologia/ontologia.owl`: ontología en formato RDF/XML (406 tripletas). Define 12 clases (8 base: `Gen`, `Alelo`, `Fenotipo`, `Farmaco`, `Recomendacion`, `Paciente`, `Diagnostico`, `Prescripcion`; y 4 subclases: `FenotipoRiesgo`, `RecEvitar`, `RecomendacionCondicionada` y la clase definida `PrescripcionDeRiesgo`), 11 propiedades de objeto (con la pareja inversa `tienePrescripcion` y `paraPaciente`), 8 propiedades de datos y 68 individuos reales y casos de prueba (`CYP2C19`, `SLCO1B1`, `DPYD` y el caso multigénico de amitriptilina con `CYP2C19` y `CYP2D6`). `RecEvitar` y `RecomendacionCondicionada` son disjuntas.
- `ontologia/ontologia_reasoned.owl`: versión con axiomas inferidos exportada desde Protégé 5.6 tras ejecutar HermiT (440 tripletas). El razonador clasifica automáticamente 7 de las 10 prescripciones como `PrescripcionDeRiesgo` y deja fuera los tres casos de control (`pac_control`, `pac_0004` y `pac_caso_amitriptilina`).
- `ontologia/pacientes_muestra.ttl`: muestra en Turtle con los primeros 10 pacientes exportados desde MongoDB (305 tripletas).

### Consultas SPARQL

- `ontologia/consultas.txt`: las 6 consultas oficiales del proyecto preparadas con `SELECT DISTINCT` para Protégé 5.6 y RDFlib. Incluye Consultas 1 y 2 (pareja `farmacogenes`: 8 y 6 filas sobre la ontología; 450 y 42 sobre el grafo de Atlas), Consultas 3 y 4 (pareja `pacientes`: 7 y 6 filas; 71 y 18 sobre Atlas) y Consultas 5 y 6 (pareja `farmacos`: 15 y 4 filas sobre `ontologia_reasoned.owl`; 156 y 4 sobre Atlas). La Consulta 6 consulta directamente la clase definida `PrescripcionDeRiesgo` y la propiedad inversa `paraPaciente` inferidas por HermiT, por lo que devuelve 0 filas sobre `ontologia.owl` sin razonar.
- `ontologia/consultas_demo.sparql`: 4 consultas de demostración sobre el modelo OWL (recomendaciones `RecEvitar`, genes con prioridad EHR alta, reglas condicionadas resueltas con doble `FILTER NOT EXISTS` y consulta directa sobre `PrescripcionDeRiesgo` en `ontologia_reasoned.owl`).

### Reto RDFlib (exportación desde MongoDB y ejecución SPARQL)

Los tres scripts de `src/t3/` convierten las colecciones de MongoDB en grafos RDF alineados con `ontologia/ontologia.owl` y permiten ejecutar las consultas desde terminal:

1. Exportar `pacientes` a Turtle (38.890 tripletas sobre Atlas, o bien usando el ejemplo local o un límite de pacientes):
   ```bash
   python src/t3/pacientes_a_turtle.py --entrada schemas/ejemplos/pacientes_ejemplo.json --salida data/rdf/ejemplo.ttl
   python src/t3/pacientes_a_turtle.py --limite 10 --salida ontologia/pacientes_muestra.ttl
   python src/t3/pacientes_a_turtle.py --salida data/rdf/pacientes.ttl
   ```

2. Exportar `farmacogenes` y `farmacos` a Turtle (10.882 tripletas sobre Atlas, o con los ejemplos locales):
   ```bash
   python src/t3/farmacos_a_turtle.py --entrada-farmacogenes schemas/ejemplos/farmacogenes_ejemplo.json --entrada-farmacos schemas/ejemplos/farmacos_ejemplo.json --salida data/rdf/farmacos_ejemplo.ttl
   python src/t3/farmacos_a_turtle.py --salida data/rdf/farmacos.ttl
   ```

3. Lanzar las consultas SPARQL sobre la ontología razonada o sobre el grafo completo (49.630 tripletas únicas al unir `ontologia_reasoned.owl`, `pacientes.ttl` y `farmacos.ttl`, tras fusionar los individuos compartidos entre grafos):
   ```bash
   python src/t3/ejecutar_sparql.py --grafo ontologia/ontologia_reasoned.owl --consultas ontologia/consultas.txt
   python src/t3/ejecutar_sparql.py --grafo ontologia/ontologia_reasoned.owl --consultas ontologia/consultas_demo.sparql
   python src/t3/ejecutar_sparql.py --grafo ontologia/ontologia_reasoned.owl data/rdf/pacientes.ttl data/rdf/farmacos.ttl --consultas ontologia/consultas.txt --csv data/rdf/resultados_atlas
   ```

El script `ejecutar_sparql.py` admite `--numero N` para ejecutar una sola consulta, `--max-filas` para limitar lo que se imprime por pantalla y `--csv CARPETA` para guardar los resultados completos en CSV.

## 7. Memoria del proyecto en LaTeX

La carpeta `memoria/` parte de la plantilla oficial de TFG de la ETSII (Universidad de Málaga) y organiza el documento en `memoria/main.tex`, los metadatos en `memoria/datos.tex`, los capítulos en `memoria/pages/` y la bibliografía `biblatex` en cuatro archivos por capítulo (`memoria/pages/*.bib`).

### Compilación en local

Desde la carpeta `memoria/`, con MiKTeX o TeX Live instalados (`pdflatex` y `biber`):

```bash
cd memoria
pdflatex main.tex
biber main
pdflatex main.tex
pdflatex main.tex
```

La primera pasada genera los archivos auxiliares, `biber` resuelve las citas de `memoria/pages/*.bib` y las dos pasadas siguientes actualizan el índice y las referencias cruzadas para obtener `memoria/main.pdf`. Los archivos temporales de LaTeX están excluidos en `.gitignore`.

### Compilación en Overleaf

Para trabajar en Overleaf basta subir el contenido de la carpeta `memoria/` en un proyecto nuevo y compilar con el motor **pdfLaTeX** (que ejecuta `biber` automáticamente al detectar `biblatex`). En el plan gratuito (límite de 10 s por compilación), se puede descomentar la línea `\includeonly{...}` de `memoria/main.tex` para compilar un capítulo cada vez manteniendo la numeración del documento completo.

## 8. Comprobaciones, pruebas y formato

Comandos útiles para verificar el contrato de T1, la integridad de MongoDB, las consultas de T3, las pruebas unitarias y el estilo del código:

```bash
python src/t1/validar_contrato.py
python src/t1/comprobar_integridad.py
python src/t3/pacientes_a_turtle.py --entrada schemas/ejemplos/pacientes_ejemplo.json --salida data/rdf/ejemplo.ttl
python src/t3/ejecutar_sparql.py --grafo ontologia/ontologia_reasoned.owl --consultas ontologia/consultas.txt
python -m unittest discover -s tests -v
isort src/t2 src/t3 tests
black src tests
```

En Windows, si `isort` se lanza sobre `src/t1` en una consola sin UTF-8 por defecto, conviene anteponer `$env:PYTHONUTF8=1`.

## 9. Equipo y contribuciones

Cada integrante trabajó en su colección dentro de una pareja y asumió además una parte transversal del proyecto:

| Autor/a | Colección (T1) | Aportación principal (T1, T2, T3 y memoria) |
| :--- | :--- | :--- |
| Antonio Sánchez Doña (`antoniodoa9`) | `pacientes` (con Ana) | Coordinación del grupo, contrato `$jsonSchema`, validación SNOMED CT y CIE-10, carga de `pacientes`, vista `q2`, mantenimiento y pruebas de `ejecutar_consulta.py`, entregas T1, T2 y T3, Consultas 3 y 4 y optimización SPARQL de T3, figuras vectoriales, capítulos de metodología, pacientes, cierre del capítulo 6 y conclusiones de la memoria y `README.md`. |
| Ana María Pahontu (`annapahontu`) | `pacientes` (con Antonio) | Generador sintético de los 2.000 pacientes con frecuencias CPIC, enriquecimiento HGNC y carga de `farmacogenes`, vista `q2`, ontología OWL y versión razonada con HermiT (`ontologia.owl` y `ontologia_reasoned.owl`), entrega T3, estado del arte de farmacogenómica y actualización del capítulo 6. |
| Benjamín Cortés Fernández (`Benjitox`) | `farmacogenes` (con Nicolás) | Script y auditoría de integridad en Atlas, consulta y vista estadística `q3`, diapositivas de la exposición intermedia, Consultas 1 y 2 de T3, sección de diseño de `farmacogenes` y capítulo 7 (resultados) de la memoria. |
| Nicolás Sánchez Alonso (`NicoSA03`) | `farmacogenes` (con Benjamín) | Descarga de `farmacogenes` desde CPIC, vista `q3`, scripts del reto RDFlib (`pacientes_a_turtle.py`, `farmacos_a_turtle.py` y `ejecutar_sparql.py`), Consultas 1 y 2 de T3, estado del arte de estándares clínicos y capítulo 6 (ontología y SPARQL) de la memoria. |
| Aixa Hamed Segura (`aixa-04`) | `farmacos` (con Javier) | Descarga, transformación, carga y documentación de `farmacos` desde CPIC y CIMA, vista del panel de alertas `q1`, Consultas 5 y 6 de T3, plantilla y organización de la memoria en LaTeX, introducción y diseño de `farmacos`. |
| Javier González Ortega (`JaviGonzOrt`) | `farmacos` (con Aixa) | Organización y repositorio inicial en GitHub, base de descarga y carga de `farmacos`, script genérico de T2 (`src/t2/ejecutar_consulta.py`), panel de alertas `q1`, Consultas 5 y 6 de T3 y capítulo 5 de la memoria. |

## 10. Flujo de trabajo en GitHub

1. No se hacen commits directos en `main`. Cada tarea sale en una rama propia desde `main` (por ejemplo `t2-pulir-script` o `docs-readme-t3-memoria`).
2. Cada Pull Request enlaza su issue (`Closes #N` o `Refs #N`) y lo revisa otro miembro del grupo antes de fusionarse.
3. El código Python lleva comentarios y docstrings en español, argumentos por consola con `argparse` y formato con `isort` y `black`.
4. Cualquier cambio en `schemas/` se propone por Pull Request para mantener alineadas a las tres parejas.
5. Nunca se suben `.env`, `data/raw/`, `data/rdf/` ni `dist/`.

## 11. Fuentes de datos y estándares

- **CPIC:** https://cpicpgx.org y API https://api.cpicpgx.org/v1/
- **HGNC:** https://www.genenames.org y API REST https://rest.genenames.org
- **PharmVar:** https://www.pharmvar.org
- **CIMA (AEMPS):** https://cima.aemps.es/cima/rest/
- **HL7 FHIR R4:** https://hl7.org/fhir/R4/
- **SNOMED CT:** https://tx.fhir.org/r4/ y navegador del SNS https://snomedsns.es/search
- **Clasificación ATC de la OMS:** https://atcddd.fhi.no/atc_ddd_index/
