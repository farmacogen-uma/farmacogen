"""Ejecuta consultas en MongoDB desde ficheros .txt y genera vistas HTML con XSLT.

Carga credenciales desde .env, lee la consulta (colección y pipeline JSON),
ejecuta la agregación en MongoDB, convierte el resultado a XML (<respuesta> con
elementos <item> para las listas) y aplica la plantilla XSLT indicada para
generar el documento HTML de salida.

Uso habitual:
    python src/t2/ejecutar_consulta.py --consulta consultas/q1.txt --xslt xslt/q1.xsl --salida dist/q1.html
    python src/t2/ejecutar_consulta.py -c consultas/q2.txt -x xslt/q2.xsl -o dist/q2.html --xml dist/q2.xml --bd farmacogen --env .env
"""

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path

from bson import ObjectId
from dotenv import load_dotenv
from lxml import etree
from pymongo import MongoClient
from pymongo.errors import ConfigurationError, PyMongoError


def parse_args():
    """Define y analiza los argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta consultas en MongoDB desde un archivo TXT (JSON con "
            "'coleccion' y 'pipeline') y las transforma a HTML con XSLT."
        )
    )
    parser.add_argument(
        "-c",
        "--consulta",
        required=True,
        type=Path,
        help=(
            "Ruta al archivo .txt con la consulta JSON "
            "({'coleccion': ..., 'pipeline': [...]})"
        ),
    )
    parser.add_argument(
        "-x",
        "--xslt",
        required=True,
        type=Path,
        help="Ruta a la plantilla XSLT (ej. xslt/q1.xsl)",
    )
    parser.add_argument(
        "-o",
        "--salida",
        required=True,
        type=Path,
        help="Ruta del HTML de salida (ej. dist/q1.html)",
    )
    parser.add_argument(
        "--xml",
        type=Path,
        default=None,
        help="Ruta opcional para guardar el XML intermedio (ej. dist/q1.xml)",
    )
    parser.add_argument(
        "--bd",
        default=None,
        help=(
            "Nombre de la base de datos a consultar. Si se omite, se usa la "
            "base de datos incluida en MONGODB_URI o 'farmacogen'."
        ),
    )
    parser.add_argument(
        "--env",
        type=Path,
        default=Path(".env"),
        help="Ruta al archivo .env con credenciales (por defecto .env)",
    )
    return parser.parse_args()


def conectar_db(env_path: Path) -> MongoClient:
    """Carga MONGODB_URI desde .env o el entorno y verifica la conexión."""
    if env_path.exists():
        # Prioriza el archivo indicado por --env sobre variables previas del shell
        load_dotenv(dotenv_path=env_path, override=True)

    uri = os.getenv("MONGODB_URI", "").strip()
    if not uri:
        raise ValueError(
            f"No se encontró la variable MONGODB_URI en {env_path} ni en el entorno."
        )

    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        # Ping de prueba para confirmar conexión activa
        client.admin.command("ping")
        return client
    except PyMongoError as err:
        raise RuntimeError(f"Error al conectar con MongoDB: {err}") from err


def obtener_db(client: MongoClient, nombre_bd: str | None):
    """Devuelve la base de datos usando --bd, la URI o el valor por defecto."""
    if nombre_bd:
        return client[nombre_bd]
    try:
        return client.get_default_database()
    except ConfigurationError:
        return client["farmacogen"]


def cargar_consulta(txt_path: Path) -> tuple[str, list[dict]]:
    """Lee el fichero .txt en formato JSON y valida coleccion y pipeline."""
    if not txt_path.is_file():
        raise FileNotFoundError(
            f"El archivo de consulta no existe: {txt_path.resolve()}"
        )

    try:
        with open(txt_path, "r", encoding="utf-8") as f:
            contenido = json.load(f)
    except json.JSONDecodeError as err:
        raise ValueError(
            f"El archivo {txt_path} no contiene un JSON/pipeline válido: {err}"
        ) from err

    if not isinstance(contenido, dict):
        raise ValueError(
            "El fichero .txt debe contener un objeto JSON con 'coleccion' y 'pipeline'."
        )

    coleccion = contenido.get("coleccion")
    pipeline = contenido.get("pipeline")

    if not isinstance(coleccion, str) or not coleccion.strip():
        raise ValueError("El campo 'coleccion' debe ser una cadena de texto no vacía.")

    if not isinstance(pipeline, list):
        raise ValueError(
            "El campo 'pipeline' debe ser una lista de etapas de agregación."
        )

    for indice, etapa in enumerate(pipeline):
        if not isinstance(etapa, dict):
            raise ValueError(
                f"La etapa {indice} del campo 'pipeline' debe ser un objeto JSON."
            )

    return coleccion.strip(), pipeline


def sanear_etiqueta_xml(clave: object) -> str:
    """Convierte una clave de diccionario en un nombre de etiqueta XML válido."""
    texto = str(clave).strip()
    while texto.startswith("_"):
        texto = texto[1:]

    etiqueta = re.sub(r"[^A-Za-z0-9_.-]", "_", texto)
    if not etiqueta:
        return "campo"

    primer_caracter = etiqueta[0]
    if not (primer_caracter.isalpha() or primer_caracter == "_"):
        etiqueta = f"campo_{etiqueta}"

    if etiqueta.lower().startswith("xml"):
        etiqueta = f"campo_{etiqueta}"

    return etiqueta


def limpiar_texto_xml(texto: str) -> str:
    """Elimina caracteres de control no admitidos por el estándar XML 1.0."""
    caracteres_validos = []
    for caracter in texto:
        codigo = ord(caracter)
        if codigo >= 32 or caracter in ("\t", "\n", "\r"):
            caracteres_validos.append(caracter)
    return "".join(caracteres_validos)


def dict_to_xml(data: list | dict, root_tag: str = "respuesta") -> etree._Element:
    """Convierte listas y diccionarios de Python procedentes de MongoDB en XML.

    Serializa tipos especiales (ObjectId, datetime, None y bool) y representa
    cada elemento de una lista con la etiqueta <item>.
    """
    root = etree.Element(sanear_etiqueta_xml(root_tag))

    def _build_xml(parent: etree._Element, elem_data):
        if isinstance(elem_data, dict):
            for key, val in elem_data.items():
                tag_name = sanear_etiqueta_xml(key)
                sub_elem = etree.SubElement(parent, tag_name)
                _build_xml(sub_elem, val)

        elif isinstance(elem_data, list):
            for item in elem_data:
                sub_elem = etree.SubElement(parent, "item")
                _build_xml(sub_elem, item)

        else:
            # Tratamiento de tipos especiales de MongoDB y Python
            if isinstance(elem_data, ObjectId):
                parent.text = str(elem_data)
            elif isinstance(elem_data, (datetime.datetime, datetime.date)):
                parent.text = elem_data.isoformat()
            elif elem_data is None:
                parent.text = ""
            elif isinstance(elem_data, bool):
                parent.text = "true" if elem_data else "false"
            else:
                parent.text = limpiar_texto_xml(str(elem_data))

    _build_xml(root, data)
    return root


def guardar_xml(xml_doc: etree._Element, xml_path: Path) -> None:
    """Guarda el árbol XML en disco en UTF-8 con sangrado legible."""
    xml_path.parent.mkdir(parents=True, exist_ok=True)
    contenido_xml = etree.tostring(
        xml_doc,
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=True,
    )
    with open(xml_path, "wb") as f:
        f.write(contenido_xml)


def aplicar_xslt(xml_doc: etree._Element, xslt_path: Path) -> str:
    """Carga y aplica una plantilla XSLT sobre el árbol XML en memoria."""
    if not xslt_path.is_file():
        raise FileNotFoundError(
            f"No se encontró la plantilla XSLT: {xslt_path.resolve()}"
        )

    try:
        xslt_tree = etree.parse(str(xslt_path))
        transform = etree.XSLT(xslt_tree)
        resultado_tree = transform(xml_doc)
        return str(resultado_tree)
    except etree.LxmlError as err:
        raise RuntimeError(
            f"Error al procesar la plantilla XSLT ({xslt_path}): {err}"
        ) from err


def guardar_html(contenido_html: str, salida_path: Path) -> None:
    """Guarda el resultado HTML asegurando que la carpeta de destino exista."""
    salida_path.parent.mkdir(parents=True, exist_ok=True)
    with open(salida_path, "w", encoding="utf-8") as f:
        f.write(contenido_html)


def main():
    """Punto de entrada principal del script."""
    client = None
    try:
        args = parse_args()

        # Validar existencia de archivos de entrada
        if not args.xslt.is_file():
            raise FileNotFoundError(f"El archivo XSLT no existe: {args.xslt.resolve()}")

        print(f"Cargando consulta desde: {args.consulta}")
        coleccion_nombre, pipeline = cargar_consulta(args.consulta)

        print("Conectando a MongoDB...")
        client = conectar_db(args.env)
        db = obtener_db(client, args.bd)

        print(f"Ejecutando consulta en '{db.name}.{coleccion_nombre}'...")
        coleccion = db[coleccion_nombre]
        resultados = list(coleccion.aggregate(pipeline))
        print(f"Consulta ejecutada con éxito. Documentos devueltos: {len(resultados)}")

        print("Convirtiendo resultados JSON/BSON a XML...")
        xml_doc = dict_to_xml(resultados, root_tag="respuesta")

        if args.xml is not None:
            print(f"Guardando XML intermedio en: {args.xml}")
            guardar_xml(xml_doc, args.xml)

        print(f"Aplicando plantilla XSLT ({args.xslt})...")
        html_salida = aplicar_xslt(xml_doc, args.xslt)

        print(f"Guardando vista HTML en: {args.salida}")
        guardar_html(html_salida, args.salida)

        print("Proceso completado con éxito.")

    except Exception as e:
        print(f"Error durante la ejecución: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    main()
