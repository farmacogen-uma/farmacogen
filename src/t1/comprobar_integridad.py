"""Comprueba la integridad de la base de datos farmacogen en MongoDB.

IMPORTANTE: este script SOLO LEE la base de datos. No inserta, no modifica y no
borra ningún documento, colección ni índice. Se puede ejecutar tantas veces como
se quiera sin riesgo para los datos del grupo.

Comprobaciones que hace:

1. Validador e índices: cada colección tiene su validador $jsonSchema (y coincide
   con el contrato de schemas/) y los índices en los campos de enlace.
2. Conteos: documentos por colección, elementos en cada nivel de anidamiento y
   tamaño del documento más grande (límite de 16 MB de MongoDB).
3. Campos vacíos: textos en blanco, valores nulos, valores de relleno ("None",
   "N/A"...) y listas vacías. Los campos se leen del contrato de datos, así que si
   el contrato cambia no hace falta tocar el script.
4. Referencias entre colecciones: gen_ref, farmaco_ref y condicion_snomed_ref.
5. Coherencia de los datos enlazados: símbolo del gen, nombre del fármaco y
   diplotipo, fenotipo y prioridad EHR de cada paciente frente a la tabla de CPIC
   (la prioridad se compara ya normalizada con normalizar_prioridad del generador).

Los resultados se clasifican en OK, INFO, AVISO y ERROR. El script termina con
código 1 si hay algún ERROR y con código 0 en caso contrario.

Uso habitual:
    python src/t1/comprobar_integridad.py
    python src/t1/comprobar_integridad.py --informe docs/T1_integridad_resultados.md
"""

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# Se reutiliza la regla del generador de pacientes para no tener dos versiones
from generar_pacientes import normalizar_prioridad
from pymongo import MongoClient
from pymongo.errors import (
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)

COLECCIONES = ("farmacogenes", "farmacos", "pacientes")

SISTEMA_SNOMED = "http://snomed.info/sct"

# Textos que suelen usarse para rellenar un campo cuando no hay dato real.
# Se comparan en minúsculas y sin espacios al principio ni al final.
VALORES_RELLENO = ["none", "null", "nan", "n/a", "na", "-", "?", "unknown"]

# Índices que deberían existir en cada colección: (campo, debe_ser_unico)
INDICES_ESPERADOS = {
    "farmacogenes": [("simbolo", True)],
    "farmacos": [
        ("interacciones_pgx.gen_ref", False),
        ("nombre", False),
        ("atc.codigo", False),
    ],
    "pacientes": [
        ("genotipos.gen_ref", False),
        ("prescripciones.farmaco_ref", False),
        ("prescripciones.status", False),
        ("condiciones.code.coding.code", False),
    ],
}

# Campos sin lista enum en su contrato cuyos valores válidos fija el contrato de
# otra colección. La prioridad EHR de CPIC se guarda tal cual en farmacogenes,
# pero sus valores válidos son los del contrato de pacientes (incluido "None",
# que significa "sin prioridad" y no es un valor de relleno).
ENUM_DE_OTRO_CONTRATO = {
    ("farmacogenes", "diplotipos.prioridad_ehr"): (
        "pacientes",
        "genotipos.resultado.prioridad_ehr",
    ),
}

# Número de ejemplos que se muestran de cada problema encontrado
MAX_EJEMPLOS_POR_DEFECTO = 5


def cantidad(numero, singular, plural):
    """Escribe un número con la palabra en singular o en plural (1 caso, 2 casos)."""
    return f"{numero} {singular if numero == 1 else plural}"


class ErrorIntegridad(Exception):
    """Error controlado que impide terminar las comprobaciones."""


class Informe:
    """Guarda los resultados de cada comprobación y los muestra por pantalla."""

    ETIQUETAS = ("OK", "INFO", "AVISO", "ERROR")

    def __init__(self):
        self.secciones = []
        self.contador = Counter()

    def seccion(self, titulo):
        """Empieza una sección nueva del informe."""
        self.secciones.append((titulo, []))
        print(f"\n{titulo}")
        print("-" * len(titulo))

    def anotar(self, nivel, texto):
        """Añade un resultado (OK, INFO, AVISO o ERROR) a la sección actual."""
        if nivel not in self.ETIQUETAS:
            raise ValueError(f"nivel de resultado desconocido: {nivel}")
        self.secciones[-1][1].append((nivel, texto))
        self.contador[nivel] += 1
        print(f"  [{nivel}] {texto}")

    def a_markdown(self, nombre_bd):
        """Devuelve el informe completo en formato Markdown."""
        fecha = datetime.now().strftime("%d/%m/%Y %H:%M")
        lineas = [
            "# Comprobación de integridad de la base de datos farmacogen",
            "",
            f"- Base de datos: `{nombre_bd}`",
            f"- Fecha de la comprobación: {fecha}",
            "- Script: `src/t1/comprobar_integridad.py` (solo lectura)",
            f"- Resultado: {self.resumen()}",
            "",
        ]
        for titulo, resultados in self.secciones:
            lineas.append(f"## {titulo}")
            lineas.append("")
            for nivel, texto in resultados:
                lineas.append(f"- **{nivel}**: {texto}")
            lineas.append("")
        return "\n".join(lineas)

    def resumen(self):
        """Devuelve una línea con el número de resultados de cada tipo."""
        partes = [f"{self.contador[n]} {n}" for n in self.ETIQUETAS]
        return ", ".join(partes)


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Comprueba (solo lectura) la integridad de las colecciones farmacogenes, "
            "farmacos y pacientes: validador, índices, conteos, campos vacíos, "
            "referencias entre colecciones y coherencia de los datos enlazados."
        )
    )
    parser.add_argument(
        "--env",
        default=".env",
        help="Archivo con la variable MONGODB_URI (por defecto: .env).",
    )
    parser.add_argument(
        "--bd",
        default=None,
        help=(
            "Base de datos a comprobar. Si se omite, se usa la de MONGODB_URI o "
            "'farmacogen'."
        ),
    )
    parser.add_argument(
        "--dir-schemas",
        type=Path,
        default=Path("schemas"),
        help="Carpeta con los contratos $jsonSchema (por defecto: schemas).",
    )
    parser.add_argument(
        "--informe",
        type=Path,
        default=None,
        help="Guarda también el resultado en este fichero Markdown.",
    )
    parser.add_argument(
        "--max-ejemplos",
        type=int,
        default=MAX_EJEMPLOS_POR_DEFECTO,
        help="Ejemplos que se muestran de cada problema (por defecto: 5).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=15000,
        help="Tiempo máximo de espera de la conexión en milisegundos.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Conexión y lectura del contrato
# ---------------------------------------------------------------------------


def conectar(args):
    """Lee MONGODB_URI del archivo .env y devuelve el cliente y la base de datos."""
    ruta_env = Path(args.env)
    if not ruta_env.exists():
        raise ErrorIntegridad(
            f"no se ha encontrado '{ruta_env}'. Copia '.env.example' a '.env' y "
            "rellena MONGODB_URI."
        )
    load_dotenv(dotenv_path=ruta_env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise ErrorIntegridad(f"la variable MONGODB_URI está vacía en '{ruta_env}'.")

    cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout)
    cliente.admin.command("ping")
    if args.bd:
        return cliente, cliente[args.bd]
    try:
        return cliente, cliente.get_default_database()
    except ConfigurationError:
        return cliente, cliente["farmacogen"]


def cargar_esquemas(carpeta):
    """Lee el contrato $jsonSchema de cada colección desde la carpeta schemas/."""
    esquemas = {}
    for coleccion in COLECCIONES:
        ruta = carpeta / f"{coleccion}.json"
        if not ruta.exists():
            raise ErrorIntegridad(f"no se ha encontrado el contrato '{ruta}'.")
        try:
            esquemas[coleccion] = json.loads(ruta.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ErrorIntegridad(f"'{ruta}' no es un JSON válido: {exc}")
    return esquemas


def tipos_bson(nodo):
    """Devuelve la lista de tipos BSON de un nodo del esquema."""
    tipo = nodo.get("bsonType", [])
    return tipo if isinstance(tipo, list) else [tipo]


def recorrer_esquema(nodo, ruta="", listas_padre=()):
    """Recorre el contrato y devuelve los campos de texto y las listas que contiene.

    Cada campo de texto se devuelve como (listas_padre, ruta) y cada lista como
    (listas_padre, ruta, minimo_de_elementos). listas_padre son las listas que hay
    que "desplegar" con $unwind para llegar a ese campo. Por ejemplo, el campo
    alelos[].variantes[].rsid tiene ruta "alelos.variantes.rsid" y listas_padre
    ("alelos", "alelos.variantes").
    """
    campos, listas = [], []
    for nombre, subesquema in nodo.get("properties", {}).items():
        ruta_hija = f"{ruta}.{nombre}" if ruta else nombre
        tipos = tipos_bson(subesquema)
        if "array" in tipos:
            listas.append((listas_padre, ruta_hija, subesquema.get("minItems", 0)))
            elementos = subesquema.get("items", {})
            if "object" in tipos_bson(elementos):
                sub_campos, sub_listas = recorrer_esquema(
                    elementos, ruta_hija, listas_padre + (ruta_hija,)
                )
                campos.extend(sub_campos)
                listas.extend(sub_listas)
            elif "string" in tipos_bson(elementos):
                # Lista de textos, como identificadores.uniprot
                campos.append((listas_padre + (ruta_hija,), ruta_hija))
        elif "object" in tipos:
            sub_campos, sub_listas = recorrer_esquema(
                subesquema, ruta_hija, listas_padre
            )
            campos.extend(sub_campos)
            listas.extend(sub_listas)
        elif "string" in tipos:
            campos.append((listas_padre, ruta_hija))
    return campos, listas


def nombre_legible(ruta, listas):
    """Escribe una ruta marcando las listas con [], por ejemplo alelos[].nombre."""
    partes, acumulada = [], ""
    for segmento in ruta.split("."):
        acumulada = f"{acumulada}.{segmento}" if acumulada else segmento
        partes.append(f"{segmento}[]" if acumulada in listas else segmento)
    return ".".join(partes)


def buscar_enum(esquema, ruta):
    """Devuelve la lista enum de un campo del contrato (ruta con puntos)."""
    nodo = esquema
    for segmento in ruta.split("."):
        nodo = nodo.get("properties", {}).get(segmento, {})
        if "array" in tipos_bson(nodo):
            nodo = nodo.get("items", {})
    return nodo.get("enum", [])


def relleno_del_campo(esquemas, coleccion, ruta):
    """Valores de relleno que se buscan en un campo.

    Un valor que el contrato admite para ese campo (su lista enum) no se cuenta
    como relleno aunque coincida con uno de VALORES_RELLENO, como "None" en
    prioridad_ehr. La comparación se hace en minúsculas.
    """
    origen, ruta_enum = ENUM_DE_OTRO_CONTRATO.get((coleccion, ruta), (coleccion, ruta))
    admitidos = {
        str(v).strip().lower() for v in buscar_enum(esquemas[origen], ruta_enum)
    }
    return [valor for valor in VALORES_RELLENO if valor not in admitidos]


# ---------------------------------------------------------------------------
# 1. Validador e índices
# ---------------------------------------------------------------------------


def comprobar_validador_e_indices(bd, esquemas, informe):
    """Comprueba el validador $jsonSchema y los índices de cada colección."""
    informe.seccion("1. Validador $jsonSchema e índices")
    opciones = {c["name"]: c.get("options", {}) for c in bd.list_collections()}

    for coleccion in COLECCIONES:
        if coleccion not in opciones:
            informe.anotar("AVISO", f"{coleccion}: la colección todavía no existe.")
            continue

        validador = opciones[coleccion].get("validator", {}).get("$jsonSchema")
        if validador is None:
            informe.anotar("ERROR", f"{coleccion}: no tiene validador $jsonSchema.")
        elif validador == esquemas[coleccion]:
            informe.anotar(
                "OK",
                f"{coleccion}: validador activo e igual a schemas/{coleccion}.json.",
            )
        else:
            informe.anotar(
                "AVISO",
                f"{coleccion}: el validador de la base de datos no coincide con "
                f"schemas/{coleccion}.json (hay que recargar la colección o revisar "
                "el contrato).",
            )

        nivel = opciones[coleccion].get("validationLevel", "strict")
        accion = opciones[coleccion].get("validationAction", "error")
        if validador is not None and (nivel, accion) != ("strict", "error"):
            informe.anotar(
                "AVISO",
                f"{coleccion}: validationLevel={nivel} y validationAction={accion} "
                "(se esperaba strict y error).",
            )

        indices = bd[coleccion].index_information()
        for campo, debe_ser_unico in INDICES_ESPERADOS[coleccion]:
            encontrados = [
                (nombre, datos)
                for nombre, datos in indices.items()
                if datos["key"][0][0] == campo
            ]
            if not encontrados:
                informe.anotar(
                    "AVISO", f"{coleccion}: falta un índice en el campo {campo}."
                )
                continue
            nombre, datos = encontrados[0]
            if debe_ser_unico and not datos.get("unique", False):
                informe.anotar(
                    "AVISO",
                    f"{coleccion}: el índice {nombre} en {campo} no es único.",
                )
            else:
                tipo = "único" if datos.get("unique", False) else "normal"
                informe.anotar(
                    "OK", f"{coleccion}: índice {tipo} {nombre} en el campo {campo}."
                )


# ---------------------------------------------------------------------------
# 2 y 3. Conteos por nivel y campos vacíos
# ---------------------------------------------------------------------------


def expresion_texto(ruta):
    """Expresión de agregación: el campo en minúsculas y sin espacios, o None."""
    valor = f"${ruta}"
    return {
        "$cond": [
            {"$eq": [{"$type": valor}, "string"]},
            {"$toLower": {"$trim": {"input": valor}}},
            None,
        ]
    }


def analizar_coleccion(coleccion_mongo, esquemas, coleccion):
    """Cuenta los elementos de cada nivel y los campos vacíos, nulos o de relleno.

    Para cada nivel de anidamiento (raíz, alelos[], alelos[].variantes[]...) se
    lanza una sola agregación que despliega las listas con $unwind y suma, para
    cada campo de ese nivel, cuántos valores están vacíos, son nulos o son de
    relleno. Todo el cálculo se hace en el servidor y solo viaja el resumen.
    """
    campos, listas = recorrer_esquema(esquemas[coleccion])
    rellenos = {
        ruta: relleno_del_campo(esquemas, coleccion, ruta) for _, ruta in campos
    }
    niveles = sorted(
        {()} | {padres for padres, _ in campos} | {padres for padres, _, _ in listas},
        key=lambda nivel: (len(nivel), nivel),
    )
    resultados = {}
    for nivel in niveles:
        campos_nivel = [ruta for padres, ruta in campos if padres == nivel]
        listas_nivel = [
            (ruta, minimo) for padres, ruta, minimo in listas if padres == nivel
        ]

        raices = {ruta.split(".")[0] for ruta in campos_nivel}
        raices |= {ruta.split(".")[0] for ruta, _ in listas_nivel}
        raices |= {lista.split(".")[0] for lista in nivel}
        etapas = [{"$project": {raiz: 1 for raiz in sorted(raices)}}]
        etapas += [{"$unwind": f"${lista}"} for lista in nivel]

        grupo = {"_id": None, "total": {"$sum": 1}}
        for i, ruta in enumerate(campos_nivel):
            texto = expresion_texto(ruta)
            grupo[f"vacio{i}"] = {"$sum": {"$cond": [{"$eq": [texto, ""]}, 1, 0]}}
            grupo[f"relleno{i}"] = {
                "$sum": {"$cond": [{"$in": [texto, rellenos[ruta]]}, 1, 0]}
            }
            grupo[f"nulo{i}"] = {
                "$sum": {"$cond": [{"$eq": [{"$type": f"${ruta}"}, "null"]}, 1, 0]}
            }
        for j, (ruta, _) in enumerate(listas_nivel):
            tamano = {"$cond": [{"$isArray": f"${ruta}"}, {"$size": f"${ruta}"}, -1]}
            grupo[f"lista{j}"] = {"$sum": {"$cond": [{"$eq": [tamano, 0]}, 1, 0]}}

        filas = list(coleccion_mongo.aggregate(etapas + [{"$group": grupo}]))
        fila = filas[0] if filas else {"total": 0}
        resultados[nivel] = {
            "total": fila.get("total", 0),
            "campos": {
                ruta: {
                    "vacio": fila.get(f"vacio{i}", 0),
                    "relleno": fila.get(f"relleno{i}", 0),
                    "nulo": fila.get(f"nulo{i}", 0),
                }
                for i, ruta in enumerate(campos_nivel)
            },
            "listas": {
                ruta: (fila.get(f"lista{j}", 0), minimo)
                for j, (ruta, minimo) in enumerate(listas_nivel)
            },
            "etapas": etapas,
            "rellenos": {ruta: rellenos[ruta] for ruta in campos_nivel},
        }
    return resultados


def valores_de_relleno(coleccion_mongo, etapas, ruta, relleno):
    """Devuelve los valores de relleno concretos de un campo y cuántas veces salen."""
    consulta = etapas + [
        {"$match": {ruta: {"$type": "string"}}},
        {"$group": {"_id": f"${ruta}", "n": {"$sum": 1}}},
    ]
    return {
        fila["_id"]: fila["n"]
        for fila in coleccion_mongo.aggregate(consulta)
        if fila["_id"].strip().lower() in relleno
    }


def documento_mas_grande(coleccion_mongo):
    """Devuelve el _id y el tamaño en bytes del documento más grande."""
    consulta = [
        {"$project": {"tamano": {"$bsonSize": "$$ROOT"}}},
        {"$sort": {"tamano": -1}},
        {"$limit": 1},
    ]
    filas = list(coleccion_mongo.aggregate(consulta))
    return (filas[0]["_id"], filas[0]["tamano"]) if filas else (None, 0)


def comprobar_conteos_y_vacios(bd, esquemas, existentes, informe):
    """Secciones 2 y 3: conteos por nivel y campos vacíos de cada colección."""
    analisis = {}
    informe.seccion("2. Conteos por colección y por nivel de anidamiento")
    for coleccion in COLECCIONES:
        if coleccion not in existentes:
            informe.anotar("INFO", f"{coleccion}: colección no cargada todavía.")
            continue
        resultados = analizar_coleccion(bd[coleccion], esquemas, coleccion)
        analisis[coleccion] = resultados
        listas = {lista for nivel in resultados for lista in nivel}
        documentos = resultados[()]["total"]
        if documentos == 0:
            informe.anotar("AVISO", f"{coleccion}: la colección está vacía.")
            continue

        partes = [
            f"{nombre_legible(nivel[-1], listas)}: {datos['total']}"
            for nivel, datos in resultados.items()
            if nivel
        ]
        informe.anotar(
            "INFO",
            f"{coleccion}: {documentos} documentos; elementos por nivel: "
            + "; ".join(partes)
            + ".",
        )
        doc_id, tamano = documento_mas_grande(bd[coleccion])
        nivel_tamano = "OK" if tamano < 16 * 1024 * 1024 else "ERROR"
        # Los documentos pequeños se muestran en KB para que no salga "0.00 MB"
        legible = (
            f"{tamano / 1e6:.2f} MB" if tamano >= 1e6 else f"{tamano / 1e3:.1f} KB"
        )
        informe.anotar(
            nivel_tamano,
            f"{coleccion}: documento más grande {doc_id} con {legible} "
            "(límite de MongoDB: 16 MB).",
        )

    informe.seccion("3. Campos vacíos, nulos o con valores de relleno")
    for coleccion, resultados in analisis.items():
        listas = {lista for nivel in resultados for lista in nivel}
        problemas = 0
        for nivel, datos in resultados.items():
            for ruta, cuenta in datos["campos"].items():
                nombre = nombre_legible(ruta, listas)
                if cuenta["vacio"]:
                    problemas += 1
                    informe.anotar(
                        "AVISO",
                        f"{coleccion}.{nombre}: {cuenta['vacio']} de "
                        f"{datos['total']} valores están en blanco.",
                    )
                if cuenta["nulo"]:
                    problemas += 1
                    informe.anotar(
                        "AVISO",
                        f"{coleccion}.{nombre}: {cuenta['nulo']} de "
                        f"{datos['total']} valores son nulos.",
                    )
                if cuenta["relleno"]:
                    problemas += 1
                    valores = valores_de_relleno(
                        bd[coleccion], datos["etapas"], ruta, datos["rellenos"][ruta]
                    )
                    detalle = ", ".join(f'"{v}" ({n})' for v, n in valores.items())
                    informe.anotar(
                        "AVISO",
                        f"{coleccion}.{nombre}: {cuenta['relleno']} de "
                        f"{datos['total']} valores son de relleno: {detalle}.",
                    )
            for ruta, (vacias, minimo) in datos["listas"].items():
                if not vacias:
                    continue
                problemas += 1
                nombre = nombre_legible(ruta, listas)
                if minimo > 0:
                    informe.anotar(
                        "ERROR",
                        f"{coleccion}.{nombre}: {vacias} listas vacías y el contrato "
                        f"exige al menos {minimo} elemento.",
                    )
                else:
                    informe.anotar(
                        "INFO",
                        f"{coleccion}.{nombre}: {vacias} de {datos['total']} listas "
                        "están vacías (el contrato lo permite).",
                    )
        if not problemas:
            informe.anotar(
                "OK", f"{coleccion}: ningún campo vacío, nulo ni de relleno."
            )
    return analisis


# ---------------------------------------------------------------------------
# 4. Referencias entre colecciones
# ---------------------------------------------------------------------------


def agrupar_referencias(coleccion_mongo, lista, campo):
    """Agrupa los valores de un campo de enlace con su número de usos.

    Devuelve un diccionario valor: (veces_que_aparece, ejemplos_de_documentos).
    """
    consulta = [
        {"$project": {lista: 1}},
        {"$unwind": f"${lista}"},
        {
            "$group": {
                "_id": f"${lista}.{campo}",
                "n": {"$sum": 1},
                "docs": {"$addToSet": "$_id"},
            }
        },
    ]
    return {
        fila["_id"]: (fila["n"], sorted(fila["docs"]))
        for fila in coleccion_mongo.aggregate(consulta)
    }


def comprobar_enlace(origen, lista, campo, destino, ids_destino, args, bd, informe):
    """Comprueba que cada valor de origen.lista[].campo existe en destino._id."""
    descripcion = f"{origen}.{lista}[].{campo}"
    if ids_destino is None:
        informe.anotar(
            "AVISO",
            f"{descripcion}: no se puede comprobar porque {destino} no está cargada.",
        )
        return
    grupos = agrupar_referencias(bd[origen], lista, campo)
    total = sum(n for n, _ in grupos.values())
    rotas = {
        valor: datos for valor, datos in grupos.items() if valor not in ids_destino
    }
    if not rotas:
        informe.anotar(
            "OK",
            f"{descripcion}: {cantidad(total, 'enlace', 'enlaces')} a "
            f"{cantidad(len(grupos), 'documento', 'documentos distintos')} de "
            f"{destino}, ninguno roto.",
        )
        return
    for valor, (n, docs) in sorted(rotas.items(), key=lambda par: str(par[0])):
        ejemplos = ", ".join(str(d) for d in docs[: args.max_ejemplos])
        informe.anotar(
            "ERROR",
            f"{descripcion} = '{valor}' no existe en {destino}: "
            f"{cantidad(n, 'enlace roto', 'enlaces rotos')} en "
            f"{cantidad(len(docs), 'documento', 'documentos')} "
            f"(por ejemplo {ejemplos}).",
        )


def comprobar_condiciones_de_recetas(bd, args, informe):
    """Cada receta debe apuntar a un diagnóstico SNOMED CT del mismo paciente."""
    codigos_snomed = {
        "$reduce": {
            "input": {"$ifNull": ["$condiciones", []]},
            "initialValue": [],
            "in": {
                "$concatArrays": [
                    "$$value",
                    {
                        "$map": {
                            "input": {
                                "$filter": {
                                    "input": {"$ifNull": ["$$this.code.coding", []]},
                                    "as": "c",
                                    "cond": {"$eq": ["$$c.system", SISTEMA_SNOMED]},
                                }
                            },
                            "as": "c",
                            "in": "$$c.code",
                        }
                    },
                ]
            },
        }
    }
    base = [
        {
            "$project": {
                "prescripciones.condicion_snomed_ref": 1,
                "snomed": codigos_snomed,
            }
        },
        {"$unwind": "$prescripciones"},
        {
            "$addFields": {
                "enlazada": {"$in": ["$prescripciones.condicion_snomed_ref", "$snomed"]}
            }
        },
    ]
    resumen = list(
        bd.pacientes.aggregate(
            base
            + [
                {
                    "$group": {
                        "_id": None,
                        "total": {"$sum": 1},
                        "rotas": {"$sum": {"$cond": ["$enlazada", 0, 1]}},
                    }
                }
            ]
        )
    )
    total = resumen[0]["total"] if resumen else 0
    rotas = resumen[0]["rotas"] if resumen else 0
    descripcion = "pacientes.prescripciones[].condicion_snomed_ref"
    if not rotas:
        informe.anotar(
            "OK",
            f"{descripcion}: las {total} recetas apuntan a un diagnóstico SNOMED CT "
            "del mismo paciente.",
        )
        return
    ejemplos = bd.pacientes.aggregate(
        base + [{"$match": {"enlazada": False}}, {"$limit": args.max_ejemplos}]
    )
    detalle = ", ".join(
        f"{e['_id']} ({e['prescripciones'].get('condicion_snomed_ref')})"
        for e in ejemplos
    )
    informe.anotar(
        "ERROR",
        f"{descripcion}: {rotas} de {total} recetas apuntan a un código SNOMED CT "
        f"que no está entre los diagnósticos del paciente (por ejemplo {detalle}).",
    )


def comprobar_referencias(bd, existentes, ids, args, informe):
    """Sección 4: enlaces gen_ref, farmaco_ref y condicion_snomed_ref."""
    informe.seccion("4. Referencias entre colecciones")
    if "farmacos" in existentes:
        comprobar_enlace(
            "farmacos",
            "interacciones_pgx",
            "gen_ref",
            "farmacogenes",
            ids["farmacogenes"],
            args,
            bd,
            informe,
        )
    else:
        informe.anotar("INFO", "farmacos: colección no cargada todavía.")

    if "pacientes" not in existentes:
        informe.anotar("INFO", "pacientes: colección no cargada todavía.")
        return
    comprobar_enlace(
        "pacientes",
        "genotipos",
        "gen_ref",
        "farmacogenes",
        ids["farmacogenes"],
        args,
        bd,
        informe,
    )
    comprobar_enlace(
        "pacientes",
        "prescripciones",
        "farmaco_ref",
        "farmacos",
        ids["farmacos"],
        args,
        bd,
        informe,
    )
    comprobar_condiciones_de_recetas(bd, args, informe)


# ---------------------------------------------------------------------------
# 5. Coherencia de los datos enlazados
# ---------------------------------------------------------------------------


def comprobar_nombres_copiados(
    bd, origen, lista, campo_ref, campo_copia, nombres, informe
):
    """Comprueba que un nombre copiado (simbolo_gen, nombre_farmaco) es el correcto.

    Se compara sin distinguir mayúsculas de minúsculas.
    """
    consulta = [
        {"$project": {lista: 1}},
        {"$unwind": f"${lista}"},
        {
            "$group": {
                "_id": {
                    "ref": f"${lista}.{campo_ref}",
                    "copia": f"${lista}.{campo_copia}",
                },
                "n": {"$sum": 1},
            }
        },
    ]
    distintos = []
    total = 0
    for fila in bd[origen].aggregate(consulta):
        ref, copia = fila["_id"].get("ref"), fila["_id"].get("copia")
        total += fila["n"]
        if ref not in nombres:
            continue  # el enlace roto ya se ha contado en la sección 4
        if str(copia).strip().lower() != str(nombres[ref]).strip().lower():
            distintos.append((ref, copia, nombres[ref], fila["n"]))
    descripcion = f"{origen}.{lista}[].{campo_copia}"
    if not distintos:
        informe.anotar(
            "OK",
            f"{descripcion}: coincide con el documento enlazado "
            f"({cantidad(total, 'caso', 'casos')} revisados).",
        )
        return
    for ref, copia, correcto, n in distintos:
        informe.anotar(
            "AVISO",
            f"{descripcion}: '{copia}' en {cantidad(n, 'caso', 'casos')} con "
            f"{campo_ref}={ref}, pero el "
            f"documento enlazado dice '{correcto}'.",
        )


def comprobar_genotipos_cpic(bd, args, informe):
    """El diplotipo, el fenotipo y la prioridad EHR de cada paciente deben coincidir
    con la tabla de CPIC (la prioridad, una vez normalizada a los valores del
    contrato de pacientes)."""
    consulta = [
        {"$project": {"genotipos": 1}},
        {"$unwind": "$genotipos"},
        {
            "$group": {
                "_id": {
                    "gen": "$genotipos.gen_ref",
                    "diplotipo": "$genotipos.resultado.diplotipo",
                    "fenotipo": "$genotipos.resultado.fenotipo",
                    "prioridad": "$genotipos.resultado.prioridad_ehr",
                },
                "n": {"$sum": 1},
                "docs": {"$addToSet": "$_id"},
            }
        },
    ]
    por_gen = defaultdict(list)
    for fila in bd.pacientes.aggregate(consulta):
        por_gen[fila["_id"].get("gen")].append(fila)

    total, revisados, problemas = 0, 0, 0
    for gen, filas in por_gen.items():
        total += sum(f["n"] for f in filas)
        diplotipos = sorted({f["_id"].get("diplotipo") for f in filas})
        # Solo se traen de la base de datos las filas de la tabla que hacen falta
        tabla_gen = list(
            bd.farmacogenes.aggregate(
                [
                    {"$match": {"_id": gen}},
                    {
                        "$project": {
                            "simbolo": 1,
                            "tabla": {
                                "$filter": {
                                    "input": "$diplotipos",
                                    "as": "d",
                                    "cond": {"$in": ["$$d.diplotipo", diplotipos]},
                                }
                            },
                        }
                    },
                ]
            )
        )
        if not tabla_gen:
            continue  # gen inexistente: ya es un enlace roto de la sección 4
        simbolo = tabla_gen[0].get("simbolo", gen)
        tabla = {
            d["diplotipo"]: (d.get("fenotipo"), d.get("prioridad_ehr"))
            for d in tabla_gen[0]["tabla"]
        }
        for fila in filas:
            revisados += fila["n"]
            diplotipo = fila["_id"].get("diplotipo")
            fenotipo = fila["_id"].get("fenotipo")
            prioridad = fila["_id"].get("prioridad")
            casos = cantidad(fila["n"], "caso", "casos")
            ejemplos = ", ".join(fila["docs"][: args.max_ejemplos])
            if diplotipo not in tabla:
                problemas += 1
                informe.anotar(
                    "ERROR",
                    f"pacientes.genotipos[]: {simbolo} {diplotipo} no está en la tabla "
                    f"de diplotipos de CPIC ({casos}, por ejemplo {ejemplos}).",
                )
                continue
            fenotipo_cpic, prioridad_cpic = tabla[diplotipo]
            if fenotipo_cpic != fenotipo:
                problemas += 1
                informe.anotar(
                    "ERROR",
                    f"pacientes.genotipos[]: {simbolo} {diplotipo} tiene fenotipo "
                    f"'{fenotipo}' pero CPIC dice '{fenotipo_cpic}' "
                    f"({casos}, por ejemplo {ejemplos}).",
                )
            prioridad_esperada = normalizar_prioridad(prioridad_cpic)
            if prioridad != prioridad_esperada:
                problemas += 1
                origen = f"CPIC dice '{prioridad_cpic}'"
                if prioridad_cpic != prioridad_esperada:
                    origen += f", que normalizada es '{prioridad_esperada}'"
                informe.anotar(
                    "ERROR",
                    f"pacientes.genotipos[]: {simbolo} {diplotipo} tiene prioridad_ehr "
                    f"'{prioridad}' pero {origen} ({casos}, por ejemplo {ejemplos}).",
                )
    if not problemas:
        informe.anotar(
            "OK",
            f"pacientes.genotipos[]: los {revisados} genotipos con gen existente "
            "tienen un diplotipo, un fenotipo y una prioridad EHR que coinciden con "
            "la tabla de CPIC.",
        )


def comprobar_coherencia(bd, esquemas, existentes, ids, args, informe):
    """Sección 5: coherencia entre los datos copiados y los documentos enlazados."""
    informe.seccion("5. Coherencia de los datos enlazados")
    if "farmacos" in existentes and ids["farmacogenes"] is not None:
        comprobar_nombres_copiados(
            bd,
            "farmacos",
            "interacciones_pgx",
            "gen_ref",
            "simbolo_gen",
            ids["farmacogenes"],
            informe,
        )
    if "pacientes" not in existentes:
        informe.anotar(
            "INFO",
            "pacientes: colección no cargada todavía (sin genotipos que revisar).",
        )
        return
    if ids["farmacogenes"] is not None:
        comprobar_nombres_copiados(
            bd,
            "pacientes",
            "genotipos",
            "gen_ref",
            "simbolo_gen",
            ids["farmacogenes"],
            informe,
        )
        comprobar_genotipos_cpic(bd, args, informe)
    if ids["farmacos"] is not None:
        comprobar_nombres_copiados(
            bd,
            "pacientes",
            "prescripciones",
            "farmaco_ref",
            "nombre_farmaco",
            ids["farmacos"],
            informe,
        )


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------


def leer_identificadores(bd, existentes):
    """Devuelve, para cada colección de destino, sus _id con su nombre o símbolo.

    Si la colección no existe se devuelve None para poder avisar de ello.
    """
    ids = {"farmacogenes": None, "farmacos": None}
    if "farmacogenes" in existentes:
        ids["farmacogenes"] = {
            d["_id"]: d.get("simbolo") for d in bd.farmacogenes.find({}, {"simbolo": 1})
        }
    if "farmacos" in existentes:
        ids["farmacos"] = {
            d["_id"]: d.get("nombre") for d in bd.farmacos.find({}, {"nombre": 1})
        }
    return ids


def main():
    """Lanza todas las comprobaciones y muestra el resultado."""
    args = analizar_argumentos()
    cliente = None
    try:
        esquemas = cargar_esquemas(args.dir_schemas)
        cliente, bd = conectar(args)
        print(
            f"Comprobando la integridad de la base de datos '{bd.name}' (solo lectura)"
        )

        informe = Informe()
        existentes = set(bd.list_collection_names())
        comprobar_validador_e_indices(bd, esquemas, informe)
        comprobar_conteos_y_vacios(bd, esquemas, existentes, informe)
        ids = leer_identificadores(bd, existentes)
        comprobar_referencias(bd, existentes, ids, args, informe)
        comprobar_coherencia(bd, esquemas, existentes, ids, args, informe)

        print(f"\nRESULTADO: {informe.resumen()}")
        if args.informe:
            args.informe.parent.mkdir(parents=True, exist_ok=True)
            args.informe.write_text(informe.a_markdown(bd.name), encoding="utf-8")
            print(f"Informe guardado en {args.informe}")
        return 1 if informe.contador["ERROR"] else 0

    except ErrorIntegridad as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OperationFailure as exc:
        print(
            "MongoDB ha rechazado una operación (usuario, contraseña, permisos o "
            f"consulta no admitida). Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except ServerSelectionTimeoutError as exc:
        print(
            "No se ha podido conectar con MongoDB (revisa la conexión a internet y el "
            f"acceso de red de Atlas). Detalle: {exc}",
            file=sys.stderr,
        )
        return 1
    except ConfigurationError as exc:
        print(
            f"MONGODB_URI tiene un formato incorrecto. Detalle: {exc}", file=sys.stderr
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
