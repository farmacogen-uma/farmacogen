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

![Modelo de datos entre las tres colecciones](docs/diagrama_modelo_datos.svg)

## 3. Estructura del repositorio

```text
farmacogen/
- schemas/             Contratos $jsonSchema de las tres colecciones y ejemplos en schemas/ejemplos/
- src/
  - t1/                Scripts de descarga, validación, generación de pacientes, carga e integridad
  - t2/                Script genérico en Python para consultas MongoDB, XML y HTML con XSLT
  - t3/                Script en RDFlib para exportar pacientes desde MongoDB a RDF
- consultas/           Archivos .txt con las consultas de agregación (q1.txt, q2.txt, q3.txt)
- xslt/                Hojas XSLT 1.0 para generar las vistas HTML (q1.xsl, q2.xsl, q3.xsl)
- ontologia/           Ontología OWL v1 (ontologia.owl), muestra Turtle y consultas SPARQL de prueba
- docs/                Fichas de diseño por colección, resultados de integridad, diagramas y capturas en docs/img/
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
- Protégé 5.6 con el razonador HermiT (para el bloque T3).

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

## 6. Comprobaciones, pruebas y formato

Comandos útiles para verificar el contrato de T1, la integridad de MongoDB, el avance de T3, las pruebas unitarias y el estilo del código:

```bash
python src/t1/validar_contrato.py
python src/t1/comprobar_integridad.py
python src/t3/pacientes_a_turtle.py --entrada schemas/ejemplos/pacientes_ejemplo.json --salida data/rdf/ejemplo.ttl
python -m unittest discover -s tests -v
isort src/t2 tests
black src tests
```

En Windows, si `isort` se lanza sobre `src/t1` en una consola sin UTF-8 por defecto, conviene anteponer `$env:PYTHONUTF8=1`.

## 7. Equipo y contribuciones

Cada integrante trabajó en su colección dentro de una pareja y asumió además una parte transversal del proyecto:

| Autor/a | Colección (T1) | Aportación principal hasta T2 y avance de T3 |
| :--- | :--- | :--- |
| Antonio Sánchez Doña (`antoniodoa9`) | `pacientes` (con Ana) | Coordinación del grupo, contrato de datos `$jsonSchema`, validación SNOMED CT y CIE-10, carga de `pacientes`, consulta y vista `q2`, mantenimiento y pruebas de `ejecutar_consulta.py`, gestión de issues, entrega T1 y `README.md`. |
| Ana María Pahontu (`annapahontu`) | `pacientes` (con Antonio) | Generador sintético de los 2.000 pacientes con frecuencias CPIC, enriquecimiento HGNC y carga de `farmacogenes`, consulta `q2` y ontología OWL v1 en Protégé (`ontologia/ontologia.owl`). |
| Benjamín Cortés Fernández (`Benjitox`) | `farmacogenes` (con Nicolás) | Script y auditoría de integridad en Atlas, consulta y vista estadística `q3`, diapositivas de la exposición intermedia y sección de diseño de `farmacogenes` para la memoria. |
| Nicolás Sánchez Alonso (`NicoSA03`) | `farmacogenes` (con Benjamín) | Descarga de `farmacogenes` desde CPIC, consulta y vista `q3`, prototipo RDFlib de pacientes a Turtle (`src/t3/pacientes_a_turtle.py`) y estado del arte sobre estándares clínicos en la memoria. |
| Aixa Hamed Segura (`aixa-04`) | `farmacos` (con Javier) | Descarga, transformación, carga y documentación de `farmacos` desde CPIC y CIMA, consulta y vista del panel de alertas `q1`, plantilla de la memoria en LaTeX e introducción. |
| Javier González Ortega (`JaviGonzOrt`) | `farmacos` (con Aixa) | Organización y repositorio inicial en GitHub, base de descarga y carga de `farmacos`, script genérico de T2 (`src/t2/ejecutar_consulta.py`) y panel de alertas `q1`. |

## 8. Flujo de trabajo en GitHub

1. No se hacen commits directos en `main`. Cada tarea sale en una rama propia desde `main` (por ejemplo `t2-pulir-script` o `docs-readme-t2`).
2. Cada Pull Request enlaza su issue (`Closes #N` o `Refs #N`) y lo revisa otro miembro del grupo antes de fusionarse.
3. El código Python lleva comentarios y docstrings en español, argumentos por consola con `argparse` y formato con `isort` y `black`.
4. Cualquier cambio en `schemas/` se propone por Pull Request para mantener alineadas a las tres parejas.
5. Nunca se suben `.env`, `data/raw/`, `data/rdf/` ni `dist/`.

## 9. Fuentes de datos y estándares

- **CPIC:** https://cpicpgx.org y API https://api.cpicpgx.org/v1/
- **HGNC:** https://www.genenames.org y API REST https://rest.genenames.org
- **PharmVar:** https://www.pharmvar.org
- **CIMA (AEMPS):** https://cima.aemps.es/cima/rest/
- **HL7 FHIR R4:** https://hl7.org/fhir/R4/
- **SNOMED CT:** https://tx.fhir.org/r4/ y navegador del SNS https://snomedsns.es/search
- **Clasificación ATC de la OMS:** https://atcddd.fhi.no/atc_ddd_index/
