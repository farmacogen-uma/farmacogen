# FarmacoGen

Prototipo de integración de datos para alertas farmacogenéticas en la prescripción hospitalaria, desarrollado para la asignatura **Estándares de Datos Abiertos e Integración de Datos** del Grado en Ingeniería de la Salud (Universidad de Málaga, curso 2026-2027).

## 1. Descripción del proyecto

La respuesta de cada paciente a un mismo medicamento depende en gran medida de su perfil genético. En la práctica clínica, esta información suele estar fragmentada en tres fuentes independientes: los resultados genéticos en el laboratorio, las prescripciones en la historia clínica electrónica y las recomendaciones clínicas en guías farmacogenómicas externas.

FarmacoGen plantea un prototipo de integración orientado al servicio de farmacia de un hospital. El sistema une datos reales de farmacogenes y fármacos con pacientes sintéticos estructurados según estándares clínicos internacionales, con el fin de detectar prescripciones que requieren ajuste de dosis o cambio de principio activo según el fenotipo metabolizador del paciente (por ejemplo, CYP2C19 con clopidogrel o DPYD con fluoropirimidinas).

## 2. Arquitectura, colecciones y estándares

La base de datos se implementa en **MongoDB** (nombre de base de datos: `farmacogen`) con tres colecciones interconectadas mediante identificadores estándar, validadas con `$jsonSchema` y con al menos tres niveles de anidamiento en cada colección:

- `farmacogenes` (datos reales): genes con evidencia farmacogenética de nivel A (alelos estrella, función clínica, variantes definitorias, frecuencias alélicas por población y tabla de conversión de diplotipo a fenotipo). Fuentes: API de CPIC, nomenclatura PharmVar y API REST de HGNC. Clave primaria `_id` basada en HGNC (por ejemplo `HGNC:2621`).
- `farmacos` (datos reales): principios activos afectados, clasificación ATC jerárquica, identificadores cruzados (RxNorm, DrugBank, ClinPGx y código VTM de SNOMED CT), recomendaciones clínicas por fenotipo y presentaciones comercializadas en España. Fuentes: API de CPIC y API CIMA de la AEMPS. Clave primaria `_id` basada en RxNorm (por ejemplo `RxNorm:32968`).
- `pacientes` (datos sintéticos): registros estructurados siguiendo recursos de HL7 FHIR R4 (`Patient`, `Condition`, `Observation` y `MedicationRequest`) con diagnósticos codificados en SNOMED CT. Los genotipos se muestrean mediante script de Python respetando las frecuencias alélicas reales publicadas por CPIC, y los códigos SNOMED CT se validan contra el servidor de terminologías `tx.fhir.org`.

Los enlaces entre colecciones (`pacientes.genotipos.gen_ref` y `farmacos.interacciones_pgx.gen_ref` hacia `farmacogenes._id`, y `pacientes.prescripciones.farmaco_ref` hacia `farmacos._id`) se resuelven mediante agregaciones `$lookup` y cuentan con índices dedicados.

## 3. Entregas y componentes del sistema

El proyecto se organiza en cuatro bloques principales:

1. **T1 (Base de datos MongoDB):** diseño del contrato de datos en JSON Schema, scripts de descarga y enriquecimiento de datos reales, generador de pacientes sintéticos, carga con validación y comprobación de integridad.
2. **T2 (Consultas, XML y vistas HTML con XSLT):** script genérico en Python que recibe credenciales, un archivo `.txt` con la consulta a MongoDB y una hoja XSLT, transforma el resultado JSON a XML y genera las vistas HTML:
   - Panel de alertas del farmacéutico (`q1`).
   - Ficha farmacogenética de un paciente (`q2`).
   - Estadística del servicio por fármaco y diagnóstico SNOMED CT (`q3`).
3. **T3 (Ontología OWL y consultas SPARQL):** ontología en Protégé 5.6 razonada con HermiT (incluyendo la clase definida `PrescripcionDeRiesgo`), 6 consultas SPARQL con `SELECT DISTINCT` y script en Python con RDFlib para poblar el grafo desde MongoDB y ejecutar las consultas.
4. **Memoria final y presentación:** memoria técnica en formato TFG de la Universidad de Málaga (plantilla en Overleaf) y presentación intermedia del prototipo.

## 4. Estructura del repositorio

```text
farmacogen/
- schemas/        Contratos de datos en JSON Schema de las tres colecciones
- src/
  - t1/           Scripts de descarga, generación sintética, carga y validación en MongoDB
  - t2/           Script genérico en Python de consulta a MongoDB, conversión a XML y XSLT
  - t3/           Script del reto en Python con RDFlib
- consultas/      Especificaciones de consultas a MongoDB en formato .txt (q1, q2, q3)
- xslt/           Hojas de transformación XSLT 1.0 para generar las vistas HTML
- ontologia/      Ontología OWL, versión inferida con HermiT y fichero consultas.txt (SPARQL)
- docs/           Documentos de diseño por colección (T1_<coleccion>.md) y diagramas
- docker-compose.yml  Respaldo local opcional de MongoDB 7 con Docker
- .env.example    Plantilla de variables de entorno (sin credenciales reales)
- .gitignore      Exclusiones de Git (incluye .env, .venv y data/raw/)
- pyproject.toml  Configuración de formato con Black e isort
- README.md       Documentación principal del repositorio
```

Los datos crudos descargados de las APIs se almacenan localmente en `data/raw/` y las credenciales en `.env`. Ninguno de los dos debe subirse nunca al repositorio; cualquier persona del equipo puede regenerar los datos ejecutando los scripts de `src/t1/`.

## 5. Instalación y configuración del entorno

### Requisitos previos

- Python 3.11 o superior.
- Git.
- Acceso a la instancia compartida de MongoDB (o una instancia local para pruebas).
- Protégé 5.6 con el razonador HermiT (para el bloque T3).

### Puesta en marcha en local

1. Clonar el repositorio:
   ```bash
   git clone https://github.com/farmacogen-uma/farmacogen.git
   cd farmacogen
   ```

2. Crear y activar el entorno virtual de Python:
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

3. Instalar las dependencias del proyecto:
   ```bash
   pip install -r requirements.txt
   ```

4. Configurar las variables de entorno copiando la plantilla:
   - En Windows (PowerShell):
     ```powershell
     Copy-Item .env.example .env
     ```
   - En Linux o macOS:
     ```bash
     cp .env.example .env
     ```
   Abrir `.env` y rellenar `MONGODB_URI` con la cadena de conexión compartida del grupo (MongoDB Atlas, plan gratuito M0).

5. Verificar que la conexión con MongoDB funciona correctamente:
   ```bash
   python src/t1/comprobar_conexion.py
   ```

### Respaldo local opcional con Docker

La base de datos principal compartida por los seis integrantes es **MongoDB Atlas (M0)**, lo que permite trabajar sobre los mismos datos sin resincronizar copias locales. De forma opcional, para pruebas sin conexión o reproducibilidad a largo plazo, se incluye `docker-compose.yml`:

```bash
docker compose up -d
```

Si se usa esta instancia local, basta con indicar `MONGODB_URI=mongodb://localhost:27017/farmacogen` en `.env` y ejecutar de nuevo `python src/t1/comprobar_conexion.py`.

## 6. Normas de contribución y flujo de trabajo en GitHub

Para mantener el repositorio limpio y trazable durante todo el proyecto, todos los miembros siguen estas reglas:

1. **Rama `main` protegida:** nunca se hacen commits directos en `main`.
2. **Una rama por tarea:** crear siempre una rama desde `main` actualizada con un nombre descriptivo (por ejemplo `t1-farmacos-descarga`, `t1-pacientes-fhir`, `t2-vista-alertas` o `docs-diseno-farmacogenes`).
3. **Issues y Pull Requests:** cada tarea del calendario tiene su issue asignado. Al abrir un Pull Request, incluir en la descripción `Closes #N` (donde `N` es el número de issue) para enlazarlo automáticamente.
4. **Revisión por pares:** otro miembro del grupo revisa el Pull Request antes de integrarlo en `main`.
5. **Formato de código:** todo el código Python debe llevar comentarios y docstrings en español, parámetros por línea de comandos con `argparse` (sin credenciales ni consultas fijas dentro del código) y formatearse antes del commit:
   ```bash
   isort .
   black .
   ```
6. **Contrato de datos:** cualquier modificación en los esquemas de `schemas/` afecta a las tres parejas, por lo que debe proponerse mediante Pull Request y ser revisada por el coordinador antes de fusionarse.
7. **Datos sensibles y ficheros pesados:** nunca subir `.env` ni la carpeta `data/raw/`.

## 7. Equipo y reparto

| Miembro | Colección asignada (T1) | Rol transversal | Vista HTML (T2) |
| :--- | :--- | :--- | :--- |
| Antonio Sánchez Doña | `pacientes` (junto a Ana María) | Coordinación, contrato de datos, issues y README | Ficha farmacogenética del paciente |
| Ana María Pahontu | `pacientes` (junto a Antonio) | Ontología en Protégé (T3) | Ficha farmacogenética del paciente |
| Benjamín Cortés Fernández | `farmacogenes` (junto a Nicolás) | Calidad de datos y coordinación de presentación | Estadística del servicio |
| Nicolás Sánchez Alonso | `farmacogenes` (junto a Benjamín) | Reto RDFlib (T3) | Estadística del servicio |
| Aixa Hamed Segura | `farmacos` (junto a Javier) | Coordinación y maquetación de la memoria | Panel de alertas del farmacéutico |
| Javier González Ortega | `farmacos` (junto a Aixa) | Script genérico de T2 y repositorio GitHub | Panel de alertas del farmacéutico |

## 8. Fuentes de datos y estándares de referencia

- **CPIC (Clinical Pharmacogenetics Implementation Consortium):** https://cpicpgx.org y API pública https://api.cpicpgx.org/v1/
- **HGNC (HUGO Gene Nomenclature Committee):** https://www.genenames.org y API REST https://rest.genenames.org
- **PharmVar (Pharmacogene Variation Consortium):** https://www.pharmvar.org
- **CIMA (Centro de Información de Medicamentos de la AEMPS):** https://cima.aemps.es/cima/rest/
- **HL7 FHIR R4:** https://hl7.org/fhir/R4/
- **SNOMED CT (validación terminológica):** https://tx.fhir.org/r4/ y navegador del SNS https://snomedsns.es/search
- **Clasificación ATC de la OMS:** https://atcddd.fhi.no/atc_ddd_index/
