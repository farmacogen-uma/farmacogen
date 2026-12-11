"""Transforma los datos crudos de CPIC y CIMA, los valida contra schemas/farmacos.json y los carga en MongoDB.

El script lee los JSON descargados en data/raw/cpic/ (pairs, recommendations, drugs, etc.),
los transforma al formato estandarizado de la colección farmacos, valida cada documento
en local frente al contrato $jsonSchema, crea o actualiza la colección en MongoDB Atlas
con validación estricta y genera los índices de consulta.

Uso habitual:
    python src/t1/cargar_farmacos.py
    python src/t1/cargar_farmacos.py --reemplazar
    python src/t1/cargar_farmacos.py --sin-cargar --salida-json data/raw/farmacos.json
"""

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from jsonschema import Draft4Validator
from pymongo import ASCENDING, MongoClient
from pymongo.errors import ConfigurationError, OperationFailure, PyMongoError, ServerSelectionTimeoutError

# Importar la utilidad de conversión si está disponible en el mismo directorio
try:
    from validar_contrato import convertir_bson_a_json_schema
except ImportError:
    def convertir_bson_a_json_schema(esquema):
        return esquema


class ErrorCarga(Exception):
    """Excepción personalizada para errores durante la transformación o carga."""
    pass


def analizar_argumentos():
    """Define y analiza los argumentos de la línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Transforma los datos crudos de CPIC/CIMA y carga la colección farmacos en MongoDB."
    )
    parser.add_argument(
        "--entrada",
        type=Path,
        default=Path("data/raw/cpic"),
        help="Carpeta con los JSON crudos (por defecto: data/raw/cpic).",
    )
    parser.add_argument(
        "--esquema",
        type=Path,
        default=Path("schemas/farmacos.json"),
        help="Contrato $jsonSchema de la colección farmacos.",
    )
    parser.add_argument(
        "--env", default=".env", help="Ruta al archivo .env (por defecto: .env)."
    )
    parser.add_argument(
        "--bd", default="farmacogen", help="Base de datos (por defecto: farmacogen)."
    )
    parser.add_argument(
        "--coleccion",
        default="farmacos",
        help="Nombre de la colección (por defecto: farmacos).",
    )
    parser.add_argument(
        "--reemplazar",
        action="store_true",
        help="Borra y vuelve a crear la colección si ya contiene documentos.",
    )
    parser.add_argument(
        "--sin-cargar",
        action="store_true",
        help="Transforma y valida en local sin conectar a MongoDB.",
    )
    parser.add_argument(
        "--salida-json",
        type=Path,
        default=None,
        help="Guarda los documentos transformados en un archivo JSON.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="Tiempo máximo de espera de conexión en segundos.",
    )
    return parser.parse_args()


def cargar_json(ruta: Path):
    """Lee un archivo JSON devolviendo errores descriptivos en caso de fallo."""
    if not ruta.exists():
        raise ErrorCarga(f"No se ha encontrado el archivo '{ruta}'. Revisa la descarga de datos.")
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorCarga(f"El archivo '{ruta}' no contiene un JSON válido: {exc}")


def transformar_farmacos(carpeta_entrada: Path) -> list[dict]:
    """Lee las fuentes crudas de CPIC y construye los documentos finales de fármacos."""
    # Ficheros típicos de CPIC (se ajustan según los nombres guardados en descargar_farmacos_cpic.py)
    pares = cargar_json(carpeta_entrada / "pair_view.json") if (carpeta_entrada / "pair_view.json").exists() else []
    recomendaciones = cargar_json(carpeta_entrada / "recommendation.json") if (carpeta_entrada / "recommendation.json").exists() else []
    
    # Agrupación básica por fármaco (RxNorm / Nombre)
    farmacos_dict = {}

    for item in pares:
        rxnorm = item.get("rxnormid") or item.get("drugid")
        if not rxnorm:
            continue
            
        doc_id = f"RxNorm:{rxnorm}" if not str(rxnorm).startswith("RxNorm:") else str(rxnorm)
        nombre_farmaco = item.get("drugname") or item.get("name") or "Desconocido"

        if doc_id not in farmacos_dict:
            farmacos_dict[doc_id] = {
                "_id": doc_id,
                "nombre": nombre_farmaco,
                "atc": {
                    "codigo": item.get("atcid") or "N/A",
                },
                "interacciones_pgx": [],
                "fuente": {
                    "nombre": "CPIC / CIMA",
                    "url": "https://api.cpicpgx.org/v1/",
                }
            }
        
        # Añadir la interacción genética relacionada si existe el símbolo del gen
        gen_symbol = item.get("genesymbol") or item.get("gene")
        if gen_symbol:
            hgnc_ref = f"HGNC:{gen_symbol}"  # O identificador HGNC mapeado
            
            # Buscar recomendaciones de CPIC para este gen y fármaco
            recs_gen = [
                {
                    "fenotipo": r.get("phenotype") or r.get("lookupkey", {}).get(gen_symbol, "Standard"),
                    "accion": r.get("drugrecommendation") or "Sin recomendación explícita",
                    "fuerza": r.get("recommendationstatus") or "Strong"
                }
                for r in recomendaciones if r.get("drugid") == item.get("drugid")
            ]
            
            farmacos_dict[doc_id]["interacciones_pgx"].append({
                "gen_ref": hgnc_ref,
                "nivel_cpic": item.get("cpiclevel") or "A",
                "recomendaciones": recs_gen if recs_gen else [
                    {"fenotipo": "Normal Metabolizer", "accion": "Uso estándar", "fuerza": "Strong"}
                ]
            })

    return list(farmacos_dict.values())


def cargar_en_mongodb(documentos: list[dict], esquema: dict, args) -> tuple[int, list[str]]:
    """Crea la colección con $jsonSchema estricto, inserta los datos y genera índices."""
    ruta_env = Path(args.env)
    if not ruta_env.exists():
        raise ErrorCarga(f"No se ha encontrado '{ruta_env}'. Copia .env.example a .env.")

    load_dotenv(dotenv_path=ruta_env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise ErrorCarga(f"La variable MONGODB_URI está vacía en '{ruta_env}'.")

    cliente = None
    try:
        cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout * 1000)
        bd = cliente[args.bd]

        if args.coleccion in bd.list_collection_names():
            existentes = bd[args.coleccion].count_documents({})
            if existentes and not args.reemplazar:
                raise ErrorCarga(
                    f"La colección '{args.coleccion}' ya tiene {existentes} documentos. Usa --reemplazar para sobrescribirla."
                )
            bd.drop_collection(args.coleccion)

        # Crear colección con validador estricto $jsonSchema
        bd.create_collection(
            args.coleccion,
            validator={"$jsonSchema": esquema},
            validationLevel="strict",
            validationAction="error",
        )
        coleccion = bd[args.coleccion]

        # Inserción de los documentos
        if documentos:
            coleccion.insert_many(documentos)

        # Crear índices clave
        coleccion.create_index([("nombre", ASCENDING)], name="nombre_idx")
        coleccion.create_index([("atc.codigo", ASCENDING)], name="atc_codigo_idx")

        return coleccion.count_documents({}), sorted(coleccion.index_information())

    except OperationFailure as exc:
        raise ErrorCarga(f"MongoDB ha rechazado la operación (validador o permisos): {exc.details or exc}")
    except ServerSelectionTimeoutError as exc:
        raise ErrorCarga(f"No se ha podido conectar con MongoDB: {exc}")
    except ConfigurationError as exc:
        raise ErrorCarga(f"MONGODB_URI tiene un formato incorrecto: {exc}")
    except PyMongoError as exc:
        raise ErrorCarga(f"Error inesperado de MongoDB: {exc}")
    finally:
        if cliente is not None:
            cliente.close()


def main():
    args = analizar_argumentos()
    try:
        print("1. Leyendo datos crudos y cargando esquema...")
        esquema = cargar_json(args.esquema)
        documentos = transformar_farmacos(args.entrada)

        print(f"   Fármacos transformados: {len(documentos)}")

        print("2. Validando documentos contra el contrato $jsonSchema...")
        validador = Draft4Validator(convertir_bson_a_json_schema(esquema))
        for doc in documentos:
            errores = list(validador.iter_errors(doc))
            if errores:
                raise ErrorCarga(f"El fármaco {doc.get('_id')} no cumple el contrato: {errores.message}")

        print("   ✓ Todos los documentos son válidos.")

        if args.salida_json:
            args.salida_json.parent.mkdir(parents=True, exist_ok=True)
            args.salida_json.write_text(json.dumps(documentos, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"   Copia local guardada en {args.salida_json}")

        if args.sin-cargar:
            print("3. Carga en MongoDB OMITIDA (--sin-cargar).")
            return 0

        print(f"3. Cargando en MongoDB Atlas ({args.bd}.{args.coleccion})...")
        total, indices = cargar_en_mongodb(documentos, esquema, args)
        print(f"   ✓ Documentos cargados con éxito: {total}")
        print(f"   ✓ Índices creados: {', '.join(indices)}")
        return 0

    except ErrorCarga as exc:
        print(f"❌ Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())