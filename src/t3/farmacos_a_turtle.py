"""Convierte las colecciones farmacogenes y farmacos en individuos de la ontología v1.

Reto RDFlib de T3 (Tarea 51). Completa a pacientes_a_turtle.py con las otras dos
colecciones de MongoDB, usando las clases y propiedades de ontologia/ontologia.owl:

- farmacogenes: cada gen es un individuo Gen (codigoHGNC) enlazado a sus alelos
  (tieneAlelo). Cada Alelo lleva su función CPIC (funcionAlelo) y se enlaza
  (determinaFenotipo) con los fenotipos de los diplotipos CPIC en los que aparece.
  Cada Fenotipo lleva su prioridad EHR (prioridadEHR) y, si es alta, se declara
  además como FenotipoRiesgo.
- farmacos: cada fármaco es un individuo Farmaco (codigoRxNorm) enlazado a sus
  recomendaciones CPIC (tieneRecomendacion). Las recomendaciones de un fármaco se
  agrupan por tipo de acción y cada grupo se enlaza (aplicaAFenotipo) con los
  fenotipos a los que se aplica. El grupo Evitar (evitar el fármaco o usar una
  alternativa) se declara como RecEvitar.

Los nombres siguen los individuos de la ontología: CYP2C19, CYP2C19_star2,
CYP2C19_Poor_Metabolizer, clopidogrel y Rec_Clopidogrel_Evitar. Los genes, fenotipos y
fármacos se nombran igual que en pacientes_a_turtle.py, así que los dos grafos se
pueden unir con la ontología y consultar juntos.

Uso habitual:
    python src/t3/farmacos_a_turtle.py --entrada-farmacogenes schemas/ejemplos/farmacogenes_ejemplo.json --entrada-farmacos schemas/ejemplos/farmacos_ejemplo.json --salida data/rdf/farmacos_ejemplo.ttl
    python src/t3/farmacos_a_turtle.py --salida data/rdf/farmacos.ttl
"""

import argparse
import csv
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from pacientes_a_turtle import (
    FG,
    ErrorConversion,
    anadir_farmaco,
    anadir_fenotipo,
    anadir_gen,
    anadir_texto,
    nombre_local,
)
from pymongo import MongoClient
from pymongo.errors import (
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)
from rdflib import OWL, RDF, RDFS, Graph, Literal

# Vocabulario de la ontología que usa este script: (término, tipo OWL esperado).
VOCABULARIO = [
    ("Gen", OWL.Class),
    ("Alelo", OWL.Class),
    ("Fenotipo", OWL.Class),
    ("FenotipoRiesgo", OWL.Class),
    ("Farmaco", OWL.Class),
    ("Recomendacion", OWL.Class),
    ("RecEvitar", OWL.Class),
    ("tieneAlelo", OWL.ObjectProperty),
    ("determinaFenotipo", OWL.ObjectProperty),
    ("tieneRecomendacion", OWL.ObjectProperty),
    ("aplicaAFenotipo", OWL.ObjectProperty),
    ("codigoHGNC", OWL.DatatypeProperty),
    ("codigoRxNorm", OWL.DatatypeProperty),
    ("prioridadEHR", OWL.DatatypeProperty),
    ("funcionAlelo", OWL.DatatypeProperty),
]

# Tipos de acción de una recomendación CPIC, en orden de comprobación. Se miran en
# la primera frase de la acción, que es la acción principal (las frases siguientes
# suelen ser alternativas para cuando el paciente no responde). Evitar sigue el
# criterio de la Tarea 49: evitar, avoid o usar una alternativa.
TIPOS_PRIMERA_FRASE = [
    (
        "Evitar",
        re.compile(
            r"evitar|avoid|alternativ|not predominantly metaboli|not recommended"
            r"|do not use|should not be used|contraindicated|no se recomienda"
            r"|no utilizar",
            re.IGNORECASE,
        ),
    ),
    ("Aumentar", re.compile(r"increas|aumentar", re.IGNORECASE)),
    ("Reducir", re.compile(r"reduc|decreas|lower|disminuir", re.IGNORECASE)),
    (
        "Estandar",
        re.compile(
            r"standard|recommended starting dose|desired starting dose|label"
            r"|normal dos|estándar",
            re.IGNORECASE,
        ),
    ),
]
SIN_RECOMENDACION = re.compile(r"^\s*no recommendation", re.IGNORECASE)
# Frases de CPIC que nombran "avoid" para decir lo contrario (uso normal).
SIN_MOTIVO_PARA_EVITAR = re.compile(
    r"no reason to avoid|no need to avoid", re.IGNORECASE
)


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Lee las colecciones farmacogenes y farmacos (de MongoDB o de ficheros "
            "JSON) y las convierte en un grafo RDF con los individuos de la ontología."
        )
    )
    parser.add_argument(
        "--env",
        default=".env",
        help="Ruta al archivo con MONGODB_URI (por defecto: .env).",
    )
    parser.add_argument(
        "--bd",
        default=None,
        help=(
            "Base de datos de MongoDB. Si se omite, se usa la de MONGODB_URI o "
            "'farmacogen'."
        ),
    )
    parser.add_argument(
        "--entrada-farmacogenes",
        type=Path,
        default=None,
        help=(
            "Fichero JSON con una lista de farmacogenes. Se usa junto con "
            "--entrada-farmacos y entonces no se conecta a MongoDB."
        ),
    )
    parser.add_argument(
        "--entrada-farmacos",
        type=Path,
        default=None,
        help="Fichero JSON con una lista de fármacos (junto con --entrada-farmacogenes).",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path("data/rdf/farmacos.ttl"),
        help="Fichero de salida del grafo (por defecto: data/rdf/farmacos.ttl).",
    )
    parser.add_argument(
        "--formato",
        choices=["turtle", "nt"],
        default="turtle",
        help="Formato de serialización: turtle o nt (por defecto: turtle).",
    )
    parser.add_argument(
        "--ontologia",
        type=Path,
        default=Path("ontologia/ontologia.owl"),
        help=(
            "Ontología OWL de referencia. Se comprueba que todas las clases y "
            "propiedades usadas están declaradas en ella (por defecto: "
            "ontologia/ontologia.owl)."
        ),
    )
    parser.add_argument(
        "--informe",
        type=Path,
        default=None,
        help=(
            "Fichero CSV opcional con cada recomendación CPIC y el tipo que se le ha "
            "asignado, para revisar la clasificación."
        ),
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=8000,
        help="Tiempo máximo de espera de MongoDB en milisegundos (por defecto: 8000).",
    )
    return parser.parse_args()


def comprobar_ontologia(ruta):
    """Comprueba que la ontología declara todas las clases y propiedades usadas."""
    if not ruta.exists():
        raise ErrorConversion(f"no se ha encontrado la ontología '{ruta}'.")
    ontologia = Graph()
    try:
        ontologia.parse(str(ruta))
    except Exception as exc:
        raise ErrorConversion(f"no se ha podido leer la ontología '{ruta}': {exc}")
    faltan = [
        termino
        for termino, tipo in VOCABULARIO
        if (FG[termino], RDF.type, tipo) not in ontologia
    ]
    if faltan:
        raise ErrorConversion(
            "estos términos no están declarados en la ontología "
            f"'{ruta}': {', '.join(faltan)}."
        )


def leer_fichero(ruta):
    """Lee una lista de documentos desde un fichero JSON."""
    if not ruta.exists():
        raise ErrorConversion(f"no se ha encontrado el fichero '{ruta}'.")
    try:
        with ruta.open(encoding="utf-8") as fichero:
            datos = json.load(fichero)
    except json.JSONDecodeError as exc:
        raise ErrorConversion(f"el fichero '{ruta}' no es un JSON válido: {exc}")
    if isinstance(datos, dict):
        datos = [datos]
    if not isinstance(datos, list):
        raise ErrorConversion(f"el fichero '{ruta}' debe contener una lista.")
    return datos


def leer_mongo(args):
    """Lee las colecciones farmacogenes y farmacos de MongoDB con la URI del .env."""
    ruta_env = Path(args.env)
    if not ruta_env.exists():
        raise ErrorConversion(
            f"no se ha encontrado '{ruta_env}'. Copia '.env.example' a '.env' y "
            "rellena MONGODB_URI."
        )
    load_dotenv(dotenv_path=ruta_env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise ErrorConversion(f"la variable MONGODB_URI está vacía en '{ruta_env}'.")

    cliente = None
    try:
        cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout)
        cliente.admin.command("ping")
        if args.bd:
            bd = cliente[args.bd]
        else:
            try:
                bd = cliente.get_default_database()
            except ConfigurationError:
                bd = cliente["farmacogen"]
        existentes = bd.list_collection_names()
        datos = []
        for coleccion in ("farmacogenes", "farmacos"):
            if coleccion not in existentes:
                raise ErrorConversion(
                    f"la colección '{coleccion}' no existe en la base de datos "
                    f"'{bd.name}'."
                )
            datos.append(list(bd[coleccion].find({}).sort("_id", 1)))
        return datos
    except OperationFailure as exc:
        raise ErrorConversion(
            f"autenticación o permisos incorrectos en MongoDB. Detalle: {exc}"
        )
    except ServerSelectionTimeoutError as exc:
        raise ErrorConversion(
            "no se ha podido contactar con MongoDB (conexión o Network Access). "
            f"Detalle: {exc}"
        )
    except ConfigurationError as exc:
        raise ErrorConversion(f"MONGODB_URI tiene un formato incorrecto. {exc}")
    except PyMongoError as exc:
        raise ErrorConversion(f"error inesperado de MongoDB: {exc}")
    finally:
        if cliente is not None:
            cliente.close()


def normalizar_prioridad(texto):
    """Traduce la prioridad EHR de CPIC a los tres valores del contrato de pacientes.

    Es la misma regla que generar_pacientes.py ('Priority/High-Risk' de HLA-B pasa a
    'Abnormal/Priority/High Risk'), para que los fenotipos de este grafo y los de
    los pacientes tengan el mismo valor.
    """
    valor = str(texto or "").strip().lower()
    if not valor or valor == "none":
        return "None"
    if "abnormal" in valor or "priority" in valor or "high" in valor:
        return "Abnormal/Priority/High Risk"
    return "Normal/Routine/Low Risk"


def nombre_alelo(simbolo, alelo):
    """Nombre del individuo Alelo: CYP2C19_star2 para el alelo *2 de CYP2C19."""
    return f"{nombre_local(simbolo)}_{nombre_local(str(alelo).replace('*', 'star'))}"


def alelos_del_diplotipo(diplotipo, conocidos):
    """Devuelve los alelos conocidos que forman un diplotipo de la tabla CPIC.

    Casos de CPIC: '*1/*2' (dos alelos), 'm.1555A>G' o 'A' (un solo alelo, MT-RNR1 y
    G6PD) y '*57:01 positive' (portador del alelo *57:01 en HLA-A y HLA-B; la fila
    'negative' no corresponde a ningún alelo).
    """
    texto = str(diplotipo).strip()
    if texto in conocidos:
        return [texto]
    if texto.endswith(" positive") and texto[: -len(" positive")] in conocidos:
        return [texto[: -len(" positive")]]
    partes = texto.split("/")
    if len(partes) == 2 and all(parte in conocidos for parte in partes):
        return partes
    # Nombres de alelo que contienen '/': se busca la división que da dos conocidos.
    for posicion in range(1, len(partes)):
        izquierda = "/".join(partes[:posicion])
        derecha = "/".join(partes[posicion:])
        if izquierda in conocidos and derecha in conocidos:
            return [izquierda, derecha]
    return []


def anadir_farmacogen(g, doc, resumen):
    """Añade un gen con sus alelos, sus fenotipos y los enlaces entre ellos."""
    simbolo, gen_ref = doc.get("simbolo"), doc.get("_id")
    if not simbolo:
        raise ErrorConversion(f"el farmacogén '{gen_ref}' no tiene símbolo.")
    nodo_gen = anadir_gen(g, simbolo, gen_ref)

    alelos = {}
    for alelo in doc.get("alelos", []):
        nombre = alelo.get("nombre")
        if not nombre:
            continue
        nodo = FG[nombre_alelo(simbolo, nombre)]
        g.add((nodo, RDF.type, OWL.NamedIndividual))
        g.add((nodo, RDF.type, FG.Alelo))
        g.add((nodo, RDFS.label, Literal(f"{simbolo} {nombre}")))
        anadir_texto(g, nodo, FG.funcionAlelo, alelo.get("funcion"))
        g.add((nodo_gen, FG.tieneAlelo, nodo))
        alelos[nombre] = nodo

    for fila in doc.get("diplotipos", []):
        fenotipo = fila.get("fenotipo")
        if not fenotipo:
            continue
        nodo_fenotipo = anadir_fenotipo(
            g, simbolo, fenotipo, normalizar_prioridad(fila.get("prioridad_ehr"))
        )
        encontrados = alelos_del_diplotipo(fila.get("diplotipo", ""), alelos)
        if not encontrados:
            resumen["diplotipos_sin_alelo"] += 1
        for nombre in encontrados:
            g.add((alelos[nombre], FG.determinaFenotipo, nodo_fenotipo))


def clasificar_accion(accion):
    """Asigna un tipo a la acción de una recomendación CPIC (None si no hay acción)."""
    texto = str(accion or "").strip()
    if not texto or SIN_RECOMENDACION.match(texto):
        return None
    primera_frase = re.split(r"(?<=[.;])\s", texto, maxsplit=1)[0]
    if SIN_MOTIVO_PARA_EVITAR.search(primera_frase):
        return "Estandar"
    for tipo, patron in TIPOS_PRIMERA_FRASE:
        if patron.search(primera_frase):
            return tipo
    return "Otra"


def recomendaciones_del_farmaco(doc, resumen):
    """Lista (gen, fenotipo, población, acción) de las recomendaciones de un fármaco.

    Incluye las recomendaciones por fenotipo y las condicionadas que dependen de una
    sola condición de tipo fenotipo o estado alélico (por ejemplo HLA-B '*57:01
    positive'). Las que dependen de una puntuación de actividad o de varios genes a
    la vez no se pueden expresar con aplicaAFenotipo: se devuelven aparte como
    omitidas (condiciones, población y acción) para el informe.
    """
    filas, omitidas = [], []
    for interaccion in doc.get("interacciones_pgx", []):
        simbolo = interaccion.get("simbolo_gen")
        for rec in interaccion.get("recomendaciones", []):
            filas.append(
                (simbolo, rec.get("fenotipo"), rec.get("poblacion"), rec.get("accion"))
            )
    for rec in doc.get("recomendaciones_condicionadas", []):
        condiciones = rec.get("condiciones", [])
        if len(condiciones) == 1 and condiciones[0].get("tipo_criterio") in (
            "fenotipo",
            "estado_alelico",
        ):
            condicion = condiciones[0]
            filas.append(
                (
                    condicion.get("simbolo_gen"),
                    condicion.get("valor"),
                    rec.get("poblacion"),
                    rec.get("accion"),
                )
            )
        else:
            resumen["condicionadas_omitidas"] += 1
            omitidas.append(
                (
                    "; ".join(
                        f"{c.get('simbolo_gen')} {c.get('tipo_criterio')} "
                        f"{c.get('valor')}"
                        for c in condiciones
                    ),
                    rec.get("poblacion"),
                    rec.get("accion"),
                )
            )
    return filas, omitidas


def anadir_farmaco_con_recomendaciones(g, doc, resumen, informe):
    """Añade un fármaco y sus recomendaciones CPIC agrupadas por tipo de acción."""
    nombre, farmaco_ref = doc.get("nombre"), doc.get("_id")
    if not nombre:
        raise ErrorConversion(f"el fármaco '{farmaco_ref}' no tiene nombre.")
    nodo_farmaco = anadir_farmaco(g, nombre, farmaco_ref)
    local = nombre_local(nombre)
    capitalizado = local[:1].upper() + local[1:]

    filas, omitidas = recomendaciones_del_farmaco(doc, resumen)
    for condiciones, poblacion, accion in omitidas:
        informe.append([nombre, "", condiciones, poblacion, "omitida", accion])
    for simbolo, fenotipo, poblacion, accion in filas:
        tipo = clasificar_accion(accion)
        informe.append([nombre, simbolo, fenotipo, poblacion, tipo or "", accion])
        if tipo is None or not simbolo or not fenotipo:
            resumen["sin_accion"] += 1
            continue
        nodo_rec = FG[f"Rec_{capitalizado}_{tipo}"]
        g.add((nodo_rec, RDF.type, OWL.NamedIndividual))
        g.add(
            (nodo_rec, RDF.type, FG.RecEvitar if tipo == "Evitar" else FG.Recomendacion)
        )
        g.add((nodo_rec, RDFS.label, Literal(f"{nombre}: {tipo.lower()}")))
        g.add((nodo_farmaco, FG.tieneRecomendacion, nodo_rec))
        # El fenotipo ya suele venir de farmacogenes; si no, se crea sin prioridad.
        nodo_fenotipo = FG[f"{nombre_local(simbolo)}_{nombre_local(fenotipo)}"]
        if (nodo_fenotipo, RDF.type, FG.Fenotipo) not in g:
            anadir_fenotipo(g, simbolo, fenotipo, None)
            resumen["fenotipos_solo_en_farmacos"] += 1
        g.add((nodo_rec, FG.aplicaAFenotipo, nodo_fenotipo))


def construir_grafo(farmacogenes, farmacos, resumen, informe):
    """Crea el grafo RDF con los individuos de las dos colecciones."""
    g = Graph()
    g.bind("fg", FG)
    g.bind("owl", OWL)
    for doc in farmacogenes:
        anadir_farmacogen(g, doc, resumen)
    for doc in farmacos:
        anadir_farmaco_con_recomendaciones(g, doc, resumen, informe)
    return g


def guardar_informe(ruta, informe):
    """Guarda en CSV cada recomendación CPIC con el tipo asignado."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8", newline="") as fichero:
        escritor = csv.writer(fichero)
        escritor.writerow(["farmaco", "gen", "fenotipo", "poblacion", "tipo", "accion"])
        escritor.writerows(informe)


def contar(g, clase):
    """Cuenta los individuos de una clase en el grafo."""
    return len(set(g.subjects(RDF.type, FG[clase])))


def main():
    """Lee las dos colecciones, construye el grafo y lo guarda."""
    args = analizar_argumentos()
    resumen = {
        "diplotipos_sin_alelo": 0,
        "condicionadas_omitidas": 0,
        "sin_accion": 0,
        "fenotipos_solo_en_farmacos": 0,
    }
    informe = []
    try:
        comprobar_ontologia(args.ontologia)
        if args.entrada_farmacogenes or args.entrada_farmacos:
            if not (args.entrada_farmacogenes and args.entrada_farmacos):
                raise ErrorConversion(
                    "indica a la vez --entrada-farmacogenes y --entrada-farmacos."
                )
            farmacogenes = leer_fichero(args.entrada_farmacogenes)
            farmacos = leer_fichero(args.entrada_farmacos)
            origen = f"{args.entrada_farmacogenes} y {args.entrada_farmacos}"
        else:
            farmacogenes, farmacos = leer_mongo(args)
            origen = "MongoDB, colecciones farmacogenes y farmacos"
        if not farmacogenes or not farmacos:
            raise ErrorConversion("no hay farmacogenes o fármacos que convertir.")

        grafo = construir_grafo(farmacogenes, farmacos, resumen, informe)
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        grafo.serialize(destination=str(args.salida), format=args.formato)
        if args.informe:
            guardar_informe(args.informe, informe)
    except ErrorConversion as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error al escribir los ficheros de salida: {exc}", file=sys.stderr)
        return 1

    print(f"Origen: {origen}")
    print(f"Ontología comprobada: {args.ontologia}")
    print(f"Farmacogenes: {len(farmacogenes)}, fármacos: {len(farmacos)}")
    clases = (
        "Gen",
        "Alelo",
        "Fenotipo",
        "FenotipoRiesgo",
        "Farmaco",
        "Recomendacion",
        "RecEvitar",
    )
    print("Individuos: " + ", ".join(f"{c} {contar(grafo, c)}" for c in clases))
    print(
        f"Recomendaciones CPIC leídas: {len(informe)} (sin acción: "
        f"{resumen['sin_accion']}; condicionadas omitidas: "
        f"{resumen['condicionadas_omitidas']})"
    )
    print(
        f"Diplotipos sin alelo reconocido: {resumen['diplotipos_sin_alelo']}; "
        f"fenotipos que solo aparecen en farmacos: "
        f"{resumen['fenotipos_solo_en_farmacos']}"
    )
    print(f"Tripletas generadas: {len(grafo)}")
    print(f"Grafo guardado en: {args.salida} ({args.formato})")
    if args.informe:
        print(f"Informe de recomendaciones: {args.informe}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
