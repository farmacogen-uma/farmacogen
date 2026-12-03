"""Carga la colección de pacientes en MongoDB aplicando el validador $jsonSchema e índices.

El script lee un fichero JSON (lista de documentos) o JSON Lines (un documento por línea)
con pacientes sintéticos conformes a schemas/pacientes.json, comprueba en local los
identificadores y la coherencia entre diagnósticos SNOMED CT y prescripciones, crea o
actualiza la colección en MongoDB con validación estricta ($jsonSchema), inserta los
documentos por lotes y crea los índices definidos en el contrato de datos.

Uso habitual:
    python src/t1/cargar_pacientes.py --entrada schemas/ejemplos/pacientes_ejemplo.json --solo-validar
    python src/t1/cargar_pacientes.py --entrada data/raw/pacientes_sinteticos.json --reemplazar
    python src/t1/cargar_pacientes.py --entrada schemas/ejemplos/pacientes_ejemplo.json --coleccion pacientes_prueba --reemplazar
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import ASCENDING, MongoClient
from pymongo.errors import (
    BulkWriteError,
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

SISTEMA_SNOMED = "http://snomed.info/sct"

INDICES_PACIENTES = [
    ("genotipos.gen_ref", "idx_pacientes_gen_ref"),
    ("prescripciones.farmaco_ref", "idx_pacientes_farmaco_ref"),
    ("prescripciones.status", "idx_pacientes_prescripcion_status"),
    ("condiciones.code.coding.code", "idx_pacientes_condicion_codigo"),
]


class ErrorCarga(Exception):
    """Error controlado durante la lectura, validación o carga de pacientes."""


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Carga documentos de la colección pacientes en MongoDB con validador "
            "$jsonSchema estricto e índices de enlace."
        )
    )
    parser.add_argument(
        "--entrada",
        type=Path,
        default=Path("data/raw/pacientes_sinteticos.json"),
        help=(
            "Ruta al archivo JSON o JSON Lines con los pacientes a cargar "
            "(por defecto: data/raw/pacientes_sinteticos.json)."
        ),
    )
    parser.add_argument(
        "--esquema",
        type=Path,
        default=Path("schemas/pacientes.json"),
        help=(
            "Ruta al contrato $jsonSchema de pacientes "
            "(por defecto: schemas/pacientes.json)."
        ),
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=Path(".env"),
        help="Ruta al archivo de variables de entorno (por defecto: .env).",
    )
    parser.add_argument(
        "--bd",
        default=None,
        help=(
            "Nombre de la base de datos. Si se omite, se usa la base de datos "
            "indicada en MONGODB_URI o 'farmacogen'."
        ),
    )
    parser.add_argument(
        "--coleccion",
        default="pacientes",
        help="Nombre de la colección de destino en MongoDB (por defecto: pacientes).",
    )
    parser.add_argument(
        "--tamano-lote",
        type=int,
        default=500,
        help="Número de documentos por lote en insert_many (por defecto: 500).",
    )
    parser.add_argument(
        "--reemplazar",
        action="store_true",
        help=(
            "Si la colección ya existe, la elimina antes de volver a crearla con "
            "el validador $jsonSchema y cargar los documentos."
        ),
    )
    parser.add_argument(
        "--solo-validar",
        action="store_true",
        help=(
            "Lee el archivo de entrada y comprueba la coherencia en local sin "
            "conectar ni escribir en MongoDB."
        ),
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=10000,
        help="Tiempo máximo de espera de conexión en milisegundos (por defecto: 10000).",
    )
    return parser.parse_args()


def cargar_json_esquema(ruta_esquema):
    """Lee el contrato $jsonSchema desde disco y comprueba que sea un objeto JSON."""
    if not ruta_esquema.exists():
        raise ErrorCarga(f"No se ha encontrado el archivo de esquema '{ruta_esquema}'.")

    try:
        with ruta_esquema.open("r", encoding="utf-8") as fichero:
            esquema = json.load(fichero)
    except OSError as exc:
        raise ErrorCarga(
            f"No se ha podido leer el archivo de esquema '{ruta_esquema}': {exc}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ErrorCarga(
            f"El archivo de esquema '{ruta_esquema}' no es un JSON válido: {exc}"
        ) from exc

    if not isinstance(esquema, dict):
        raise ErrorCarga(
            f"El archivo de esquema '{ruta_esquema}' debe contener un objeto JSON."
        )
    return esquema


def cargar_pacientes_desde_archivo(ruta_entrada):
    """Lee los pacientes desde una lista JSON estándar o desde JSON Lines (NDJSON)."""
    if not ruta_entrada.exists():
        raise ErrorCarga(f"No se ha encontrado el archivo de entrada '{ruta_entrada}'.")

    try:
        contenido = ruta_entrada.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ErrorCarga(
            f"No se ha podido leer el archivo de entrada '{ruta_entrada}': {exc}"
        ) from exc

    if not contenido:
        raise ErrorCarga(f"El archivo de entrada '{ruta_entrada}' está vacío.")

    pacientes = []
    if contenido.startswith("["):
        try:
            datos = json.loads(contenido)
        except json.JSONDecodeError as exc:
            raise ErrorCarga(
                f"El archivo '{ruta_entrada}' no contiene una lista JSON válida: {exc}"
            ) from exc
        if not isinstance(datos, list):
            raise ErrorCarga(
                f"El archivo '{ruta_entrada}' debe contener una lista de pacientes."
            )
        pacientes = datos
    else:
        lineas = contenido.splitlines()
        for numero_linea, linea in enumerate(lineas, start=1):
            texto_linea = linea.strip()
            if not texto_linea:
                continue
            try:
                registro = json.loads(texto_linea)
            except json.JSONDecodeError as exc:
                raise ErrorCarga(
                    f"JSON inválido en la línea {numero_linea} de '{ruta_entrada}': {exc}"
                ) from exc
            pacientes.append(registro)

    if not pacientes:
        raise ErrorCarga(
            f"No se ha encontrado ningún paciente en el archivo '{ruta_entrada}'."
        )

    for indice, doc in enumerate(pacientes):
        if not isinstance(doc, dict):
            raise ErrorCarga(
                f"El elemento en la posición {indice} de '{ruta_entrada}' no es un objeto JSON."
            )

    return pacientes


def validar_coherencia_local(pacientes):
    """Comprueba identificadores únicos y enlaces internos SNOMED antes de cargar."""
    errores = []
    ids_vistos = set()

    for indice, paciente in enumerate(pacientes):
        id_paciente = paciente.get("_id")
        if not isinstance(id_paciente, str) or not id_paciente.strip():
            errores.append(
                f"Registro {indice}: falta el campo '_id' o no es una cadena válida."
            )
            etiqueta = f"registro #{indice}"
        else:
            etiqueta = id_paciente
            if id_paciente in ids_vistos:
                errores.append(
                    f"Paciente '{id_paciente}': el identificador '_id' está repetido."
                )
            ids_vistos.add(id_paciente)

        codigos_snomed = set()
        condiciones = paciente.get("condiciones")
        if isinstance(condiciones, list):
            for condicion in condiciones:
                if not isinstance(condicion, dict):
                    continue
                bloque_code = condicion.get("code")
                if not isinstance(bloque_code, dict):
                    continue
                codificaciones = bloque_code.get("coding")
                if not isinstance(codificaciones, list):
                    continue
                for codificacion in codificaciones:
                    if not isinstance(codificacion, dict):
                        continue
                    if codificacion.get("system") == SISTEMA_SNOMED:
                        codigo = codificacion.get("code")
                        if isinstance(codigo, str) and codigo:
                            codigos_snomed.add(codigo)

        prescripciones = paciente.get("prescripciones")
        if isinstance(prescripciones, list):
            for idx_presc, prescripcion in enumerate(prescripciones):
                if not isinstance(prescripcion, dict):
                    continue
                ref_snomed = prescripcion.get("condicion_snomed_ref")
                if not isinstance(ref_snomed, str) or ref_snomed not in codigos_snomed:
                    errores.append(
                        f"Paciente '{etiqueta}', prescripción #{idx_presc}: "
                        f"condicion_snomed_ref '{ref_snomed}' no aparece en sus condiciones."
                    )

    return errores


def obtener_base_de_datos(cliente, nombre_bd):
    """Devuelve la base de datos indicada por parámetro, por URI o 'farmacogen'."""
    if nombre_bd:
        return cliente[nombre_bd]
    try:
        return cliente.get_default_database()
    except ConfigurationError:
        return cliente["farmacogen"]


def preparar_coleccion(bd, nombre_coleccion, esquema, reemplazar):
    """Crea la colección con validador $jsonSchema estricto o actualiza el validador."""
    colecciones_existentes = bd.list_collection_names()
    existe = nombre_coleccion in colecciones_existentes

    if existe and reemplazar:
        print(f"Eliminando colección existente '{nombre_coleccion}'...")
        bd[nombre_coleccion].drop()
        existe = False

    if not existe:
        print(
            f"Creando colección '{nombre_coleccion}' con validador $jsonSchema estricto..."
        )
        return bd.create_collection(
            nombre_coleccion,
            validator={"$jsonSchema": esquema},
            validationLevel="strict",
            validationAction="error",
        )

    print(
        f"La colección '{nombre_coleccion}' ya existe; actualizando su validador $jsonSchema..."
    )
    bd.command(
        "collMod",
        nombre_coleccion,
        validator={"$jsonSchema": esquema},
        validationLevel="strict",
        validationAction="error",
    )
    return bd[nombre_coleccion]


def insertar_por_lotes(coleccion, pacientes, tamano_lote):
    """Inserta los documentos de pacientes en lotes y detalla cualquier error."""
    total = len(pacientes)
    insertados = 0
    numero_lote = 0

    for inicio in range(0, total, tamano_lote):
        numero_lote += 1
        fin = inicio + tamano_lote
        lote = pacientes[inicio:fin]
        try:
            resultado = coleccion.insert_many(lote, ordered=True)
        except BulkWriteError as exc:
            errores_escritura = exc.details.get("writeErrors", [])
            lineas_detalle = []
            for err in errores_escritura[:5]:
                posicion = inicio + err.get("index", 0)
                codigo = err.get("code", "desconocido")
                mensaje = err.get("errmsg", "sin detalle")
                lineas_detalle.append(
                    f"  - Documento en posición {posicion} (código {codigo}): {mensaje}"
                )
            detalle = "\n".join(lineas_detalle)
            raise ErrorCarga(
                f"MongoDB ha rechazado el lote {numero_lote} al validar o insertar:\n{detalle}"
            ) from exc

        insertados += len(resultado.inserted_ids)
        print(f"  Lote {numero_lote}: {insertados} de {total} pacientes insertados.")

    return insertados


def crear_indices(coleccion):
    """Crea los índices de enlace recomendados en el contrato de datos."""
    print("Creando índices de enlace en la colección...")
    for campo, nombre_indice in INDICES_PACIENTES:
        coleccion.create_index([(campo, ASCENDING)], name=nombre_indice)
    return sorted(coleccion.index_information().keys())


def mostrar_resumen(coleccion):
    """Muestra conteos básicos de verificación sobre la colección cargada."""
    total_docs = coleccion.count_documents({})
    genes_distintos = sorted(coleccion.distinct("genotipos.simbolo_gen"))
    farmacos_distintos = sorted(coleccion.distinct("prescripciones.nombre_farmaco"))

    pipeline_prescripciones = [
        {"$unwind": "$prescripciones"},
        {
            "$group": {
                "_id": "$prescripciones.status",
                "total": {"$sum": 1},
            }
        },
        {"$sort": {"_id": 1}},
    ]
    resumen_estados = list(coleccion.aggregate(pipeline_prescripciones))

    print("\nResumen final de la colección:")
    print(f"  Colección: {coleccion.name}")
    print(f"  Total de pacientes: {total_docs}")
    print(f"  Genes distintos en genotipos: {len(genes_distintos)}")
    print(f"  Fármacos distintos en prescripciones: {len(farmacos_distintos)}")
    if resumen_estados:
        print("  Prescripciones por estado:")
        for fila in resumen_estados:
            print(f"    - {fila['_id']}: {fila['total']}")


def main():
    """Orquesta la lectura, validación, carga en MongoDB y creación de índices."""
    args = analizar_argumentos()

    if args.tamano_lote < 1:
        print("Error: --tamano-lote debe ser mayor que 0.", file=sys.stderr)
        return 1
    if args.timeout < 1:
        print("Error: --timeout debe ser mayor que 0.", file=sys.stderr)
        return 1

    try:
        esquema = cargar_json_esquema(args.esquema)
        pacientes = cargar_pacientes_desde_archivo(args.entrada)
    except ErrorCarga as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Esquema cargado: {args.esquema}")
    print(f"Pacientes leídos desde '{args.entrada}': {len(pacientes)}")

    errores_locales = validar_coherencia_local(pacientes)
    if errores_locales:
        print(
            f"Error: se han encontrado {len(errores_locales)} problemas de coherencia en local:",
            file=sys.stderr,
        )
        for error in errores_locales[:10]:
            print(f"  - {error}", file=sys.stderr)
        if len(errores_locales) > 10:
            print(
                f"  ... y {len(errores_locales) - 10} errores más.",
                file=sys.stderr,
            )
        return 1

    print("Comprobación previa en local (_id únicos y enlaces SNOMED): OK")

    if args.solo_validar:
        print("Modo --solo-validar activo: no se han realizado cambios en MongoDB.")
        return 0

    if not args.env.exists():
        print(
            f"Error: no se ha encontrado el archivo '{args.env}'. "
            "Copia '.env.example' a '.env' y configura MONGODB_URI.",
            file=sys.stderr,
        )
        return 1

    load_dotenv(dotenv_path=args.env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        print(
            f"Error: la variable MONGODB_URI está vacía en '{args.env}'.",
            file=sys.stderr,
        )
        return 1

    cliente = None
    try:
        cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout)
        cliente.admin.command("ping")
        bd = obtener_base_de_datos(cliente, args.bd)
        print(f"Conexión a MongoDB Atlas/local: OK (base de datos '{bd.name}')")

        coleccion = preparar_coleccion(bd, args.coleccion, esquema, args.reemplazar)
        insertar_por_lotes(coleccion, pacientes, args.tamano_lote)
        indices = crear_indices(coleccion)

        print(f"Índices activos ({len(indices)}): {', '.join(indices)}")
        mostrar_resumen(coleccion)
        return 0

    except ErrorCarga as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OperationFailure as exc:
        print(
            "Error de operación o permisos en MongoDB. "
            f"Revisa credenciales o el esquema $jsonSchema. Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except ServerSelectionTimeoutError as exc:
        print(
            "Error de conexión o tiempo de espera agotado al contactar con MongoDB. "
            f"Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except ConfigurationError as exc:
        print(
            f"Error en el formato de MONGODB_URI en '{args.env}'. Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except PyMongoError as exc:
        print(f"Error inesperado de MongoDB: {exc}", file=sys.stderr)
        return 1
    finally:
        if cliente is not None:
            cliente.close()


if __name__ == "__main__":
    sys.exit(main())
