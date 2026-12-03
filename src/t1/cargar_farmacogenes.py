"""Transforma los datos crudos de CPIC, los enriquece con HGNC y carga farmacogenes.

Parte de los JSON que deja src/t1/descargar_farmacogenes_cpic.py en data/raw/cpic/
y construye un documento por gen con el formato de schemas/farmacogenes.json:

- Identificación del gen (HGNC): _id, nombre oficial, banda cromosómica, Ensembl y
  UniProt, consultados en la API REST de HGNC y guardados en data/raw/hgnc/.
- alelos[]: nombre, función clínica de CPIC, frecuencias por población y variantes
  que definen el alelo, con su posición GRCh38 y su notación HGVS genómica.
- diplotipos[]: tabla de traducción de diplotipo a fenotipo de CPIC.

Cada documento se valida contra el contrato y se comprueba que no pasa del límite de
16 MB de MongoDB. Después se crea la colección con el validador $jsonSchema, se
insertan los documentos y se crea el índice único en simbolo.

Uso habitual:
    python src/t1/cargar_farmacogenes.py
    python src/t1/cargar_farmacogenes.py --reemplazar
    python src/t1/cargar_farmacogenes.py --sin-cargar --salida-json data/raw/farmacogenes.json
"""

import argparse
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import bson
import requests
from dotenv import load_dotenv
from jsonschema import Draft4Validator
from pymongo import ASCENDING, MongoClient
from pymongo.errors import (
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)
from validar_contrato import convertir_bson_a_json_schema

URL_HGNC = "https://rest.genenames.org/fetch/symbol/{simbolo}"
URL_CPIC = "https://api.cpicpgx.org/v1/"

# Límite de tamaño de un documento BSON en MongoDB (16 MB)
LIMITE_DOCUMENTO = 16 * 1024 * 1024

# Texto para los alelos sin función clínica asignada en CPIC (vocabulario de CPIC)
FUNCION_DESCONOCIDA = "Unknown function"

# Variante simple de un nucleótido en notación HGVS genómica, por ejemplo g.94781859G>A
PATRON_SNV = re.compile(r"^[gm]\.(\d+)([ACGT]+)>([ACGT]+)$")

# Códigos IUPAC de ambigüedad: en CPIC indican que esa posición no define el alelo
CODIGOS_AMBIGUOS = set("RYSWKMBDHVN")


class ErrorCarga(Exception):
    """Error controlado durante la transformación o la carga de farmacogenes."""


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Transforma los datos crudos de CPIC, los enriquece con HGNC y carga la "
            "colección farmacogenes en MongoDB con su validador."
        )
    )
    parser.add_argument(
        "--entrada",
        type=Path,
        default=Path("data/raw/cpic"),
        help="Carpeta con los JSON crudos de CPIC (por defecto: data/raw/cpic).",
    )
    parser.add_argument(
        "--cache-hgnc",
        type=Path,
        default=Path("data/raw/hgnc"),
        help="Carpeta donde se guardan las respuestas de HGNC (por defecto: data/raw/hgnc).",
    )
    parser.add_argument(
        "--esquema",
        type=Path,
        default=Path("schemas/farmacogenes.json"),
        help="Contrato $jsonSchema de la colección farmacogenes.",
    )
    parser.add_argument(
        "--env", default=".env", help="Archivo con MONGODB_URI (por defecto: .env)."
    )
    parser.add_argument(
        "--bd", default="farmacogen", help="Base de datos (por defecto: farmacogen)."
    )
    parser.add_argument(
        "--coleccion",
        default="farmacogenes",
        help="Nombre de la colección (por defecto: farmacogenes).",
    )
    parser.add_argument(
        "--reemplazar",
        action="store_true",
        help="Borra y vuelve a crear la colección si ya tiene documentos.",
    )
    parser.add_argument(
        "--sin-cargar",
        action="store_true",
        help="Solo transforma y valida, sin conectarse a MongoDB.",
    )
    parser.add_argument(
        "--salida-json",
        type=Path,
        default=None,
        help="Guarda también los documentos transformados en este fichero JSON.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Tiempo máximo de espera de cada petición o conexión, en segundos.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Lectura de datos
# ---------------------------------------------------------------------------


def cargar_json(ruta):
    """Lee un fichero JSON con mensajes claros si falta o está mal formado."""
    if not ruta.exists():
        raise ErrorCarga(
            f"no se ha encontrado '{ruta}'. Ejecuta antes "
            "src/t1/descargar_farmacogenes_cpic.py."
        )
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorCarga(f"'{ruta}' no es un JSON válido: {exc}")


def consultar_hgnc(simbolo, carpeta_cache, timeout):
    """Devuelve la ficha HGNC de un gen, usando la copia local si ya existe.

    La respuesta completa se guarda en data/raw/hgnc/<simbolo>.json para que la
    carga se pueda repetir sin volver a consultar la API.
    """
    ruta = carpeta_cache / f"{simbolo}.json"
    if ruta.exists():
        datos = cargar_json(ruta)
    else:
        for intento in range(1, 4):
            try:
                respuesta = requests.get(
                    URL_HGNC.format(simbolo=simbolo),
                    headers={"Accept": "application/json"},
                    timeout=timeout,
                )
                respuesta.raise_for_status()
                datos = respuesta.json()
                break
            except (requests.RequestException, ValueError) as exc:
                if intento == 3:
                    raise ErrorCarga(
                        f"no se ha podido consultar HGNC para {simbolo}: {exc}"
                    )
                time.sleep(2**intento)
        carpeta_cache.mkdir(parents=True, exist_ok=True)
        ruta.write_text(
            json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    documentos = datos.get("response", {}).get("docs", [])
    if not documentos:
        raise ErrorCarga(f"HGNC no devuelve ninguna ficha para el símbolo {simbolo}.")
    return documentos[0]


# ---------------------------------------------------------------------------
# Transformación
# ---------------------------------------------------------------------------


def construir_variante(ubicacion, valor, gen):
    """Construye una variante del contrato o devuelve None si no define el alelo.

    En allele_location_value CPIC da la base de cada alelo en cada posición. Si la
    base es la de referencia o un código IUPAC ambiguo (por ejemplo R), esa posición
    no define el alelo y se descarta.
    """
    texto = ubicacion.get("chromosomelocation") or ""
    alternativo = (valor or "").strip()
    if not alternativo or alternativo in CODIGOS_AMBIGUOS:
        return None

    snv = PATRON_SNV.match(texto)
    referencia = snv.group(2) if snv else None
    if referencia and alternativo == referencia:
        return None

    datos_ubicacion = {"cromosoma": gen["chr"], "ensamblado": "GRCh38"}
    if isinstance(ubicacion.get("position"), int) and ubicacion["position"] > 0:
        datos_ubicacion["posicion"] = ubicacion["position"]
    if referencia:
        datos_ubicacion["referencia"] = referencia
    datos_ubicacion["alternativo"] = alternativo

    variante = {}
    # El rsID es opcional en el contrato: si CPIC no lo da, el campo se omite
    rsid = ubicacion.get("dbsnpid")
    if isinstance(rsid, str) and re.fullmatch(r"rs[0-9]+", rsid):
        variante["rsid"] = rsid
    if texto and gen.get("chromosequenceid"):
        variante["hgvs"] = f"{gen['chromosequenceid']}:{texto}"
    variante["ubicacion"] = datos_ubicacion
    return variante


def construir_alelos(simbolo, gen, tablas):
    """Construye la lista alelos[] de un gen con funciones, frecuencias y variantes."""
    alelos = []
    for alelo in tablas["alelos_por_gen"].get(simbolo, []):
        definicion = tablas["definiciones"].get(alelo.get("definitionid"), {})
        variantes = []
        if not definicion.get("matchesreferencesequence", False):
            vistos = set()
            for valor in tablas["valores_por_definicion"].get(
                alelo.get("definitionid"), []
            ):
                ubicacion = tablas["ubicaciones"].get(valor["locationid"])
                if ubicacion is None or valor["locationid"] in vistos:
                    continue
                variante = construir_variante(
                    ubicacion, valor.get("variantallele"), gen
                )
                if variante:
                    vistos.add(valor["locationid"])
                    variantes.append(variante)

        frecuencias = [
            {"poblacion": poblacion, "frecuencia": float(valor)}
            for poblacion, valor in sorted((alelo.get("frequency") or {}).items())
            if isinstance(valor, (int, float)) and 0 <= valor <= 1
        ]
        alelos.append(
            {
                "nombre": alelo["name"],
                "funcion": alelo.get("clinicalfunctionalstatus") or FUNCION_DESCONOCIDA,
                "variantes": variantes,
                "frecuencias": frecuencias,
            }
        )
    return alelos


def construir_diplotipos(simbolo, tablas):
    """Copia la tabla de diplotipos de CPIC con sus textos originales."""
    return [
        {
            "diplotipo": fila["diplotype"],
            "fenotipo": fila["generesult"],
            "prioridad_ehr": fila.get("ehrpriority") or "None",
        }
        for fila in tablas["diplotipos_por_gen"].get(simbolo, [])
        if fila.get("diplotype") and fila.get("generesult")
    ]


def preparar_tablas(carpeta):
    """Lee las tablas crudas de CPIC y las indexa para acceder rápido por gen."""
    tablas = {
        "metadatos": cargar_json(carpeta / "metadatos.json"),
        "genes": {g["symbol"]: g for g in cargar_json(carpeta / "gene.json")},
        "definiciones": {
            d["id"]: d for d in cargar_json(carpeta / "allele_definition.json")
        },
        "ubicaciones": {
            u["id"]: u for u in cargar_json(carpeta / "sequence_location.json")
        },
        "alelos_por_gen": defaultdict(list),
        "valores_por_definicion": defaultdict(list),
        "diplotipos_por_gen": defaultdict(list),
    }
    for alelo in cargar_json(carpeta / "allele.json"):
        tablas["alelos_por_gen"][alelo["genesymbol"]].append(alelo)
    for valor in cargar_json(carpeta / "allele_location_value.json"):
        tablas["valores_por_definicion"][valor["alleledefinitionid"]].append(valor)
    print("   Leyendo diplotype.json (es grande, puede tardar unos segundos)...")
    for fila in cargar_json(carpeta / "diplotype.json"):
        tablas["diplotipos_por_gen"][fila["genesymbol"]].append(fila)
    return tablas


def construir_documento(simbolo, tablas, args):
    """Construye el documento completo de un gen con datos de CPIC y HGNC."""
    gen = tablas["genes"].get(simbolo)
    if gen is None:
        raise ErrorCarga(f"el gen {simbolo} no está en gene.json de CPIC.")
    hgnc = consultar_hgnc(simbolo, args.cache_hgnc, args.timeout)

    if gen.get("hgncid") and gen["hgncid"] != hgnc["hgnc_id"]:
        print(
            f"   AVISO: {simbolo} tiene {gen['hgncid']} en CPIC y "
            f"{hgnc['hgnc_id']} en HGNC; se usa el de HGNC."
        )
    ensembl = hgnc.get("ensembl_gene_id") or gen.get("ensemblid")
    if not ensembl:
        raise ErrorCarga(f"no hay identificador Ensembl para {simbolo}.")

    identificadores = {"ensembl": ensembl}
    if hgnc.get("uniprot_ids"):
        identificadores["uniprot"] = list(hgnc["uniprot_ids"])

    fecha = tablas["metadatos"].get("fecha_descarga", "")
    return {
        "_id": hgnc["hgnc_id"],
        "simbolo": simbolo,
        "nombre": hgnc["name"],
        "cromosoma": hgnc.get("location") or gen["chr"],
        "identificadores": identificadores,
        "alelos": construir_alelos(simbolo, gen, tablas),
        "diplotipos": construir_diplotipos(simbolo, tablas),
        "fuente": {
            "nombre": "CPIC y HGNC",
            "url": URL_CPIC,
            "fecha_descarga": fecha,
        },
    }


# ---------------------------------------------------------------------------
# Carga en MongoDB
# ---------------------------------------------------------------------------


def cargar_en_mongodb(documentos, esquema, args):
    """Crea la colección con su validador, inserta los genes y crea los índices."""
    ruta_env = Path(args.env)
    if not ruta_env.exists():
        raise ErrorCarga(
            f"no se ha encontrado '{ruta_env}'. Copia .env.example a .env."
        )
    load_dotenv(dotenv_path=ruta_env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise ErrorCarga(f"la variable MONGODB_URI está vacía en '{ruta_env}'.")

    cliente = None
    try:
        cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout * 1000)
        bd = cliente[args.bd]
        if args.coleccion in bd.list_collection_names():
            existentes = bd[args.coleccion].count_documents({})
            if existentes and not args.reemplazar:
                raise ErrorCarga(
                    f"la colección '{args.coleccion}' ya tiene {existentes} documentos. "
                    "Usa --reemplazar si quieres volver a cargarla."
                )
            bd.drop_collection(args.coleccion)

        bd.create_collection(
            args.coleccion,
            validator={"$jsonSchema": esquema},
            validationLevel="strict",
            validationAction="error",
        )
        coleccion = bd[args.coleccion]
        # Se insertan de uno en uno porque algunos genes (RYR1) ocupan varios MB
        for doc in documentos:
            coleccion.insert_one(doc)
        coleccion.create_index(
            [("simbolo", ASCENDING)], unique=True, name="simbolo_unico"
        )
        return coleccion.count_documents({}), sorted(coleccion.index_information())

    except OperationFailure as exc:
        raise ErrorCarga(
            "MongoDB ha rechazado la operación (permisos o validador $jsonSchema). "
            f"Detalle: {exc.details or exc}"
        )
    except ServerSelectionTimeoutError as exc:
        raise ErrorCarga(f"no se ha podido conectar con MongoDB: {exc}")
    except ConfigurationError as exc:
        raise ErrorCarga(f"MONGODB_URI tiene un formato incorrecto: {exc}")
    except PyMongoError as exc:
        raise ErrorCarga(f"error inesperado de MongoDB: {exc}")
    finally:
        if cliente is not None:
            cliente.close()


def main():
    """Transforma, valida y carga la colección farmacogenes."""
    args = analizar_argumentos()
    try:
        print("1. Leyendo datos crudos de CPIC y el contrato...")
        tablas = preparar_tablas(args.entrada)
        esquema = cargar_json(args.esquema)
        validador = Draft4Validator(convertir_bson_a_json_schema(esquema))
        simbolos = tablas["metadatos"]["genes"]
        print(
            f"   Genes de nivel {tablas['metadatos'].get('nivel_cpic')}: {len(simbolos)}"
        )

        print("2. Construyendo documentos y consultando HGNC...")
        documentos, omitidos, sin_rsid = [], [], 0
        for simbolo in simbolos:
            doc = construir_documento(simbolo, tablas, args)
            # El contrato exige al menos un diplotipo. CPIC no publica tabla de
            # diplotipos para algunos genes (CYP4F2 y VKORC1), así que se omiten.
            if not doc["diplotipos"]:
                omitidos.append(simbolo)
                print(f"   {simbolo:8} OMITIDO: CPIC no tiene tabla de diplotipos.")
                continue
            errores = sorted(validador.iter_errors(doc), key=str)
            if errores:
                raise ErrorCarga(
                    f"{simbolo} no cumple el contrato: {errores[0].message} "
                    f"(en {list(errores[0].path)})"
                )
            tamano = len(bson.encode(doc))
            if tamano > LIMITE_DOCUMENTO:
                raise ErrorCarga(
                    f"{simbolo} ocupa {tamano / 1e6:.1f} MB y supera el límite de 16 MB."
                )
            variantes = [v for a in doc["alelos"] for v in a["variantes"]]
            sin_rsid += sum(1 for v in variantes if "rsid" not in v)
            print(
                f"   {simbolo:8} {doc['_id']:11} alelos={len(doc['alelos']):4} "
                f"variantes={len(variantes):4} diplotipos={len(doc['diplotipos']):6} "
                f"tamaño={tamano / 1e6:5.2f} MB"
            )
            documentos.append(doc)
        print(
            f"   Documentos válidos: {len(documentos)} (variantes sin rsID: {sin_rsid})"
        )
        if omitidos:
            print(f"   Genes omitidos por no tener diplotipos: {', '.join(omitidos)}")

        if args.salida_json:
            args.salida_json.parent.mkdir(parents=True, exist_ok=True)
            args.salida_json.write_text(
                json.dumps(documentos, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(f"   Copia guardada en {args.salida_json}")

        if args.sin_cargar:
            print("3. Carga en MongoDB OMITIDA (--sin-cargar).")
            return 0

        print(f"3. Cargando en MongoDB {args.bd}.{args.coleccion}...")
        total, indices = cargar_en_mongodb(documentos, esquema, args)
        print(f"   Documentos cargados: {total}")
        print(f"   Índices: {', '.join(indices)}")
        return 0

    except ErrorCarga as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
