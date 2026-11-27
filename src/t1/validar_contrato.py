"""Valida los esquemas $jsonSchema de MongoDB y los documentos de ejemplo."""

import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft4Validator

# Palabras clave válidas dentro del operador $jsonSchema de MongoDB
CLAVES_MONGODB_VALIDAS = {
    "title",
    "description",
    "bsonType",
    "required",
    "properties",
    "additionalProperties",
    "items",
    "minItems",
    "maxItems",
    "uniqueItems",
    "enum",
    "pattern",
    "minLength",
    "maxLength",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "allOf",
    "anyOf",
    "oneOf",
    "not",
}

MAPA_BSON_A_JSON = {
    "object": "object",
    "array": "array",
    "string": "string",
    "bool": "boolean",
    "int": "integer",
    "long": "integer",
    "double": "number",
    "decimal": "number",
    "null": "null",
}

SISTEMA_SNOMED = "http://snomed.info/sct"
SISTEMA_CIE10 = "http://hl7.org/fhir/sid/icd-10"


def analizar_argumentos():
    """Define y lee los argumentos por línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Comprueba la sintaxis $jsonSchema de MongoDB, calcula los niveles de "
            "anidamiento y valida los documentos de ejemplo contra los esquemas."
        )
    )
    parser.add_argument(
        "--dir-schemas",
        type=Path,
        default=Path("schemas"),
        help="Carpeta que contiene los archivos .json del contrato de datos.",
    )
    parser.add_argument(
        "--dir-ejemplos",
        type=Path,
        default=Path("schemas/ejemplos"),
        help="Carpeta que contiene los documentos de ejemplo <coleccion>_ejemplo.json.",
    )
    parser.add_argument(
        "--estricto",
        action="store_true",
        help="Exige que todos los gen_ref y farmaco_ref existan en los ejemplos cargados.",
    )
    return parser.parse_args()


def cargar_json(ruta):
    """Carga un archivo JSON con control de errores claro."""
    try:
        with ruta.open("r", encoding="utf-8") as fichero:
            return json.load(fichero)
    except FileNotFoundError:
        print(f"ERROR: no se encontró el archivo {ruta}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as error:
        print(f"ERROR: JSON mal formado en {ruta}: {error}", file=sys.stderr)
        sys.exit(1)


def comprobar_claves_mongodb(nodo, ruta_actual, errores):
    """Comprueba recursivamente que solo se usan palabras clave de MongoDB $jsonSchema."""
    if not isinstance(nodo, dict):
        return

    for clave, valor in nodo.items():
        if clave not in CLAVES_MONGODB_VALIDAS:
            errores.append(
                f"{ruta_actual}: clave no admitida por MongoDB $jsonSchema: '{clave}'"
            )

        if clave == "properties" and isinstance(valor, dict):
            for nombre_prop, subesquema in valor.items():
                comprobar_claves_mongodb(
                    subesquema, f"{ruta_actual}.{nombre_prop}", errores
                )
        elif clave == "items" and isinstance(valor, dict):
            comprobar_claves_mongodb(valor, f"{ruta_actual}[]", errores)
        elif clave in ("allOf", "anyOf", "oneOf") and isinstance(valor, list):
            for indice, subesquema in enumerate(valor):
                comprobar_claves_mongodb(
                    subesquema, f"{ruta_actual}.{clave}[{indice}]", errores
                )
        elif clave == "not" and isinstance(valor, dict):
            comprobar_claves_mongodb(valor, f"{ruta_actual}.not", errores)


def calcular_profundidad_maxima(nodo, nivel_actual=0, ruta="raíz"):
    """Devuelve la profundidad máxima de objetos anidados y la ruta más profunda."""
    if not isinstance(nodo, dict):
        return nivel_actual, ruta

    tipo_bson = nodo.get("bsonType")
    es_objeto = tipo_bson == "object" or (
        isinstance(tipo_bson, list) and "object" in tipo_bson
    )
    es_lista = tipo_bson == "array" or (
        isinstance(tipo_bson, list) and "array" in tipo_bson
    )

    if es_objeto:
        profundidad_actual = nivel_actual + 1
        mejor_profundidad = profundidad_actual
        mejor_ruta = ruta
        propiedades = nodo.get("properties", {})
        for nombre_prop, subesquema in propiedades.items():
            nueva_ruta = f"{ruta}.{nombre_prop}"
            prof_hija, ruta_hija = calcular_profundidad_maxima(
                subesquema, profundidad_actual, nueva_ruta
            )
            if prof_hija > mejor_profundidad:
                mejor_profundidad = prof_hija
                mejor_ruta = ruta_hija
        return mejor_profundidad, mejor_ruta

    if es_lista:
        subesquema_item = nodo.get("items")
        if isinstance(subesquema_item, dict):
            return calcular_profundidad_maxima(
                subesquema_item, nivel_actual, f"{ruta}[]"
            )

    return nivel_actual, ruta


def convertir_bson_a_json_schema(nodo):
    """Traduce un esquema $jsonSchema de MongoDB a JSON Schema Draft 4 para jsonschema."""
    if not isinstance(nodo, dict):
        return nodo

    resultado = {}
    for clave, valor in nodo.items():
        if clave == "bsonType":
            if isinstance(valor, list):
                tipos_json = []
                for tipo_bson in valor:
                    tipo_traducido = MAPA_BSON_A_JSON.get(tipo_bson, tipo_bson)
                    if tipo_traducido not in tipos_json:
                        tipos_json.append(tipo_traducido)
                resultado["type"] = tipos_json
            else:
                resultado["type"] = MAPA_BSON_A_JSON.get(valor, valor)
        elif clave == "properties" and isinstance(valor, dict):
            nuevas_props = {}
            for nombre_prop, subesquema in valor.items():
                nuevas_props[nombre_prop] = convertir_bson_a_json_schema(subesquema)
            resultado["properties"] = nuevas_props
        elif clave == "items" and isinstance(valor, dict):
            resultado["items"] = convertir_bson_a_json_schema(valor)
        elif clave in ("allOf", "anyOf", "oneOf") and isinstance(valor, list):
            nueva_lista = []
            for subesquema in valor:
                nueva_lista.append(convertir_bson_a_json_schema(subesquema))
            resultado[clave] = nueva_lista
        elif clave == "not" and isinstance(valor, dict):
            resultado["not"] = convertir_bson_a_json_schema(valor)
        else:
            resultado[clave] = valor

    return resultado


def validar_documentos(nombre_coleccion, esquema_mongo, documentos):
    """Valida una lista de documentos contra el esquema traducido a Draft 4."""
    esquema_draft4 = convertir_bson_a_json_schema(esquema_mongo)
    Draft4Validator.check_schema(esquema_draft4)
    validador = Draft4Validator(esquema_draft4)

    errores = []
    for indice, documento in enumerate(documentos):
        doc_id = documento.get("_id", f"indice-{indice}")
        for error in validador.iter_errors(documento):
            ruta_campo = ".".join(str(parte) for parte in error.absolute_path)
            if not ruta_campo:
                ruta_campo = "raíz"
            errores.append(
                f"[{nombre_coleccion}:{doc_id}] {ruta_campo}: {error.message}"
            )
    return errores


def validar_reglas_clinicas_pacientes(pacientes):
    """Comprueba doble codificación SNOMED CT + CIE-10 y coherencia de diagnósticos."""
    errores = []
    for paciente in pacientes:
        pac_id = paciente.get("_id", "sin-id")
        codigos_snomed_paciente = set()

        for indice, condicion in enumerate(paciente.get("condiciones", [])):
            sistemas_presentes = set()
            lista_coding = condicion.get("code", {}).get("coding", [])
            for entrada in lista_coding:
                sistema = entrada.get("system")
                codigo = entrada.get("code")
                if sistema:
                    sistemas_presentes.add(sistema)
                if sistema == SISTEMA_SNOMED and codigo:
                    codigos_snomed_paciente.add(codigo)

            if SISTEMA_SNOMED not in sistemas_presentes:
                errores.append(
                    f"[pacientes:{pac_id}] condiciones[{indice}] sin código SNOMED CT."
                )
            if SISTEMA_CIE10 not in sistemas_presentes:
                errores.append(
                    f"[pacientes:{pac_id}] condiciones[{indice}] sin código CIE-10 OMS."
                )

        for indice, prescripcion in enumerate(paciente.get("prescripciones", [])):
            ref_snomed = prescripcion.get("condicion_snomed_ref")
            if ref_snomed not in codigos_snomed_paciente:
                errores.append(
                    f"[pacientes:{pac_id}] prescripciones[{indice}].condicion_snomed_ref "
                    f"('{ref_snomed}') no coincide con ninguna condición del paciente."
                )

    return errores


def validar_integridad_referencial(farmacogenes, farmacos, pacientes, estricto):
    """Comprueba los enlaces gen_ref y farmaco_ref entre las tres colecciones."""
    ids_genes = set()
    for doc in farmacogenes:
        ids_genes.add(doc["_id"])

    ids_farmacos = set()
    for doc in farmacos:
        ids_farmacos.add(doc["_id"])

    avisos = []
    errores = []

    for farmaco in farmacos:
        fid = farmaco["_id"]
        for interaccion in farmaco.get("interacciones_pgx", []):
            gen_ref = interaccion.get("gen_ref")
            if gen_ref not in ids_genes:
                mensaje = f"farmacos[{fid}].interacciones_pgx.gen_ref='{gen_ref}' no está en farmacogenes."
                if estricto:
                    errores.append(mensaje)
                else:
                    avisos.append(mensaje)

    for paciente in pacientes:
        pid = paciente["_id"]
        for genotipo in paciente.get("genotipos", []):
            gen_ref = genotipo.get("gen_ref")
            if gen_ref not in ids_genes:
                mensaje = f"pacientes[{pid}].genotipos.gen_ref='{gen_ref}' no está en farmacogenes de ejemplo."
                if estricto:
                    errores.append(mensaje)
                else:
                    avisos.append(mensaje)

        for prescripcion in paciente.get("prescripciones", []):
            farmaco_ref = prescripcion.get("farmaco_ref")
            if farmaco_ref not in ids_farmacos:
                mensaje = (
                    f"pacientes[{pid}].prescripciones.farmaco_ref='{farmaco_ref}' "
                    "no está en farmacos de ejemplo."
                )
                if estricto:
                    errores.append(mensaje)
                else:
                    avisos.append(mensaje)

    return errores, avisos


def main():
    """Punto de entrada del validador del contrato de datos."""
    args = analizar_argumentos()
    colecciones = ["farmacogenes", "farmacos", "pacientes"]

    errores_totales = []
    datos_por_coleccion = {}

    print("=== VALIDACIÓN DEL CONTRATO DE DATOS FARMACOGEN ===\n")

    for coleccion in colecciones:
        ruta_schema = args.dir_schemas / f"{coleccion}.json"
        ruta_ejemplo = args.dir_ejemplos / f"{coleccion}_ejemplo.json"

        esquema = cargar_json(ruta_schema)
        documentos = cargar_json(ruta_ejemplo)
        if not isinstance(documentos, list):
            errores_totales.append(
                f"{ruta_ejemplo} debe contener una lista JSON de documentos."
            )
            continue

        datos_por_coleccion[coleccion] = documentos

        errores_claves = []
        comprobar_claves_mongodb(esquema, coleccion, errores_claves)
        profundidad, ruta_profunda = calcular_profundidad_maxima(esquema)
        errores_docs = validar_documentos(coleccion, esquema, documentos)

        errores_totales.extend(errores_claves)
        errores_totales.extend(errores_docs)

        estado_mongo = "OK" if not errores_claves else f"FALLO ({len(errores_claves)})"
        estado_docs = "OK" if not errores_docs else f"FALLO ({len(errores_docs)})"

        print(f"Colección: {coleccion}")
        print(f"  - Sintaxis MongoDB $jsonSchema: {estado_mongo}")
        print(f"  - Niveles de anidamiento: {profundidad} (camino: {ruta_profunda})")
        print(f"  - Documentos de ejemplo validados: {len(documentos)} ({estado_docs})")

        if profundidad < 4:
            errores_totales.append(
                f"La colección '{coleccion}' tiene profundidad {profundidad} (se esperaban 4 niveles)."
            )

    pacientes = datos_por_coleccion.get("pacientes", [])
    errores_clinicos = validar_reglas_clinicas_pacientes(pacientes)
    errores_totales.extend(errores_clinicos)

    errores_ref, avisos_ref = validar_integridad_referencial(
        datos_por_coleccion.get("farmacogenes", []),
        datos_por_coleccion.get("farmacos", []),
        pacientes,
        args.estricto,
    )
    errores_totales.extend(errores_ref)

    print("\nReglas clínicas de pacientes (SNOMED CT + CIE-10 y coherencia interna):")
    if not errores_clinicos:
        print(
            "  - OK: todos los diagnósticos tienen doble codificación y todas las recetas apuntan a una condición del paciente."
        )
    else:
        for err in errores_clinicos:
            print(f"  - ERROR: {err}")

    if avisos_ref:
        print(
            "\nAvisos informativos de integridad referencial sobre ejemplos parciales:"
        )
        for aviso in avisos_ref:
            print(f"  - AVISO: {aviso}")

    if errores_totales:
        print(f"\nRESULTADO FINAL: FALLO ({len(errores_totales)} errores encontrados)")
        for err in errores_totales:
            print(f"  * {err}")
        sys.exit(1)

    print(
        "\nRESULTADO FINAL: OK (3 esquemas $jsonSchema válidos, 4 niveles en cada colección y todos los ejemplos verificados)."
    )


if __name__ == "__main__":
    main()
