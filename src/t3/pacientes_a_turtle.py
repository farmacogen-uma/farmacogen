"""Convierte la colección pacientes de MongoDB en individuos RDF de la ontología v1.

Reto RDFlib de T3 (Tareas 37 y 51). Cada paciente FHIR de la colección pacientes se
transforma en individuos de las clases de ontologia/ontologia.owl (v1):

- Paciente, enlazado a sus diagnósticos (tieneDiagnostico), a sus prescripciones
  (tienePrescripcion y su inversa paraPaciente) y a sus fenotipos (tieneFenotipo).
- Diagnostico, uno por código SNOMED CT (codigoSNOMED), compartido por todos los
  pacientes con ese diagnóstico.
- Prescripcion, con su estado FHIR (estadoPrescripcion), el fármaco recetado
  (prescribeFarmaco) y el diagnóstico que la justifica (justificadaPor).
- Gen (codigoHGNC), Fenotipo (prioridadEHR) y Farmaco (codigoRxNorm). Un fenotipo con
  prioridad EHR alta se declara además como FenotipoRiesgo.

Los nombres de los individuos siguen el estilo de la ontología: pac_0001,
presc_pac0001_clopidogrel, CYP2C19, CYP2C19_Poor_Metabolizer y clopidogrel. Los
diagnósticos que ya existen en la ontología conservan su nombre (diag_IAM_22298006) y
los demás se llaman diag_<código SNOMED CT>. Antes de guardar se comprueba que todas las clases y propiedades usadas existen en la
ontología indicada con --ontologia.

Uso habitual:
    python src/t3/pacientes_a_turtle.py --entrada schemas/ejemplos/pacientes_ejemplo.json
    python src/t3/pacientes_a_turtle.py --salida data/rdf/pacientes.ttl
    python src/t3/pacientes_a_turtle.py --limite 10 --salida ontologia/pacientes_muestra.ttl
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import (
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)
from rdflib import OWL, RDF, RDFS, Graph, Literal, Namespace

FG = Namespace("http://farmacogen.uma.es/ontologia#")

SISTEMA_SNOMED = "http://snomed.info/sct"
PRIORIDAD_ALTA = "Abnormal/Priority/High Risk"

# Vocabulario de la ontología v1 que usa este script: (término, tipo OWL esperado).
VOCABULARIO = [
    ("Paciente", OWL.Class),
    ("Diagnostico", OWL.Class),
    ("Prescripcion", OWL.Class),
    ("Gen", OWL.Class),
    ("Fenotipo", OWL.Class),
    ("FenotipoRiesgo", OWL.Class),
    ("Farmaco", OWL.Class),
    ("tieneDiagnostico", OWL.ObjectProperty),
    ("tienePrescripcion", OWL.ObjectProperty),
    ("paraPaciente", OWL.ObjectProperty),
    ("justificadaPor", OWL.ObjectProperty),
    ("tieneFenotipo", OWL.ObjectProperty),
    ("prescribeFarmaco", OWL.ObjectProperty),
    ("codigoHGNC", OWL.DatatypeProperty),
    ("codigoRxNorm", OWL.DatatypeProperty),
    ("codigoSNOMED", OWL.DatatypeProperty),
    ("prioridadEHR", OWL.DatatypeProperty),
    ("estadoPrescripcion", OWL.DatatypeProperty),
]


class ErrorConversion(Exception):
    """Error controlado al leer los pacientes, la ontología o al escribir el grafo."""


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Lee la colección pacientes (de MongoDB o de un fichero JSON) y la "
            "convierte en un grafo RDF serializado en Turtle o N-Triples."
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
        "--coleccion",
        default="pacientes",
        help="Colección de MongoDB que se convierte (por defecto: pacientes).",
    )
    parser.add_argument(
        "--entrada",
        type=Path,
        default=None,
        help=(
            "Fichero JSON con una lista de pacientes. Si se indica, no se conecta a "
            "MongoDB (útil para probar con schemas/ejemplos/pacientes_ejemplo.json)."
        ),
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path("data/rdf/pacientes.ttl"),
        help="Fichero de salida del grafo (por defecto: data/rdf/pacientes.ttl).",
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
            "Ontología OWL de referencia. Antes de guardar se comprueba que todas "
            "las clases y propiedades usadas están declaradas en ella (por "
            "defecto: ontologia/ontologia.owl)."
        ),
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=0,
        help="Número máximo de pacientes que se convierten (0 = todos).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=8000,
        help="Tiempo máximo de espera de MongoDB en milisegundos (por defecto: 8000).",
    )
    return parser.parse_args()


def leer_pacientes_fichero(ruta, limite):
    """Lee una lista de pacientes desde un fichero JSON."""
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
        raise ErrorConversion("el JSON debe contener un paciente o una lista.")
    return datos[:limite] if limite > 0 else datos


def leer_pacientes_mongo(args):
    """Lee los pacientes de MongoDB con la URI del archivo .env."""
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
        if args.coleccion not in bd.list_collection_names():
            raise ErrorConversion(
                f"la colección '{args.coleccion}' no existe en la base de datos "
                f"'{bd.name}'."
            )
        cursor = bd[args.coleccion].find({}).sort("_id", 1)
        if args.limite > 0:
            cursor = cursor.limit(args.limite)
        return list(cursor)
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


def nombre_local(texto):
    """Convierte un texto en un fragmento de IRI seguro (letras, números, _ y -)."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(texto)).strip("_")


def leer_ontologia(ruta):
    """Lee la ontología y comprueba que las clases y propiedades usadas existen.

    Devuelve un diccionario de código SNOMED CT a la IRI del diagnóstico que ya
    exista en la ontología (por ejemplo diag_IAM_22298006), para reutilizar ese
    mismo individuo en lugar de crear otro con un nombre distinto.
    """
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
    return {
        str(codigo): diagnostico
        for diagnostico in ontologia.subjects(RDF.type, FG.Diagnostico)
        for codigo in ontologia.objects(diagnostico, FG.codigoSNOMED)
    }


def anadir_texto(g, sujeto, propiedad, valor):
    """Añade un literal de texto sin tipo, igual que en la ontología, si existe."""
    if valor is None or valor == "":
        return
    g.add((sujeto, propiedad, Literal(str(valor))))


def anadir_gen(g, simbolo, gen_ref):
    """Añade el individuo Gen nombrado por su símbolo HGNC (CYP2C19)."""
    nodo = FG[nombre_local(simbolo)]
    g.add((nodo, RDF.type, OWL.NamedIndividual))
    g.add((nodo, RDF.type, FG.Gen))
    anadir_texto(g, nodo, FG.codigoHGNC, gen_ref)
    return nodo


def anadir_fenotipo(g, simbolo, fenotipo, prioridad):
    """Añade el fenotipo de un gen (CYP2C19_Poor_Metabolizer) con su prioridad EHR."""
    nodo = FG[f"{nombre_local(simbolo)}_{nombre_local(fenotipo)}"]
    g.add((nodo, RDF.type, OWL.NamedIndividual))
    g.add((nodo, RDF.type, FG.Fenotipo))
    g.add((nodo, RDFS.label, Literal(f"{simbolo} {fenotipo}")))
    anadir_texto(g, nodo, FG.prioridadEHR, prioridad)
    if prioridad == PRIORIDAD_ALTA:
        g.add((nodo, RDF.type, FG.FenotipoRiesgo))
    return nodo


def anadir_farmaco(g, nombre, farmaco_ref):
    """Añade el individuo Farmaco nombrado por su principio activo (clopidogrel)."""
    nodo = FG[nombre_local(nombre)]
    g.add((nodo, RDF.type, OWL.NamedIndividual))
    g.add((nodo, RDF.type, FG.Farmaco))
    anadir_texto(g, nodo, FG.codigoRxNorm, farmaco_ref)
    return nodo


def anadir_paciente(g, paciente, diagnosticos_ontologia):
    """Añade un paciente con sus diagnósticos, fenotipos y prescripciones."""
    id_paciente = paciente.get("_id")
    if not id_paciente:
        raise ErrorConversion("hay un paciente sin _id.")
    pid = nombre_local(id_paciente).replace("-", "_")
    nodo_paciente = FG[pid]
    g.add((nodo_paciente, RDF.type, OWL.NamedIndividual))
    g.add((nodo_paciente, RDF.type, FG.Paciente))
    g.add((nodo_paciente, RDFS.label, Literal(id_paciente)))

    # Diagnósticos (Condition): un individuo por código SNOMED CT, compartido entre
    # pacientes. Si la ontología ya tiene ese diagnóstico (diag_IAM_22298006) se usa
    # el mismo individuo; si no, se crea diag_<código>.
    diagnosticos = {}
    for condicion in paciente.get("condiciones", []):
        codigo = condicion.get("code", {})
        for coding in codigo.get("coding", []):
            valor = coding.get("code")
            if coding.get("system") == SISTEMA_SNOMED and valor:
                nodo = (
                    diagnosticos_ontologia.get(valor)
                    or FG[f"diag_{nombre_local(valor)}"]
                )
                g.add((nodo, RDF.type, OWL.NamedIndividual))
                g.add((nodo, RDF.type, FG.Diagnostico))
                anadir_texto(g, nodo, FG.codigoSNOMED, valor)
                anadir_texto(g, nodo, RDFS.label, codigo.get("text"))
                g.add((nodo_paciente, FG.tieneDiagnostico, nodo))
                diagnosticos[valor] = nodo

    # Resultados farmacogenéticos (Observation): en la ontología v1 el paciente se
    # enlaza directamente con el fenotipo de cada gen.
    for genotipo in paciente.get("genotipos", []):
        simbolo = genotipo.get("simbolo_gen")
        resultado = genotipo.get("resultado", {})
        if not simbolo or not resultado.get("fenotipo"):
            continue
        anadir_gen(g, simbolo, genotipo.get("gen_ref"))
        nodo_fenotipo = anadir_fenotipo(
            g, simbolo, resultado["fenotipo"], resultado.get("prioridad_ehr")
        )
        g.add((nodo_paciente, FG.tieneFenotipo, nodo_fenotipo))

    # Prescripciones (MedicationRequest): presc_pac0001_clopidogrel. Si el paciente
    # tiene el mismo fármaco más de una vez, se añade un número al final.
    usados = set()
    for prescripcion in paciente.get("prescripciones", []):
        nombre = prescripcion.get("nombre_farmaco") or prescripcion.get("farmaco_ref")
        base = f"presc_{pid.replace('_', '')}_{nombre_local(nombre)}"
        local, n = base, 2
        while local in usados:
            local, n = f"{base}_{n}", n + 1
        usados.add(local)

        nodo = FG[local]
        nodo_farmaco = anadir_farmaco(g, nombre, prescripcion.get("farmaco_ref"))
        g.add((nodo, RDF.type, OWL.NamedIndividual))
        g.add((nodo, RDF.type, FG.Prescripcion))
        g.add((nodo_paciente, FG.tienePrescripcion, nodo))
        g.add((nodo, FG.paraPaciente, nodo_paciente))
        g.add((nodo, FG.prescribeFarmaco, nodo_farmaco))
        anadir_texto(g, nodo, FG.estadoPrescripcion, prescripcion.get("status"))
        diagnostico = diagnosticos.get(prescripcion.get("condicion_snomed_ref"))
        if diagnostico is not None:
            g.add((nodo, FG.justificadaPor, diagnostico))


def construir_grafo(pacientes, diagnosticos_ontologia):
    """Crea el grafo RDF con los individuos de todos los pacientes."""
    g = Graph()
    g.bind("fg", FG)
    g.bind("owl", OWL)
    for paciente in pacientes:
        anadir_paciente(g, paciente, diagnosticos_ontologia)
    return g


def contar(g, clase):
    """Cuenta los individuos de una clase en el grafo."""
    return len(set(g.subjects(RDF.type, FG[clase])))


def main():
    """Lee los pacientes, construye el grafo y lo guarda en el fichero de salida."""
    args = analizar_argumentos()
    try:
        diagnosticos_ontologia = leer_ontologia(args.ontologia)
        if args.entrada is not None:
            pacientes = leer_pacientes_fichero(args.entrada, args.limite)
            origen = str(args.entrada)
        else:
            pacientes = leer_pacientes_mongo(args)
            origen = f"MongoDB, colección {args.coleccion}"
        if not pacientes:
            raise ErrorConversion("no hay pacientes que convertir.")

        grafo = construir_grafo(pacientes, diagnosticos_ontologia)
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        grafo.serialize(destination=str(args.salida), format=args.formato)
    except ErrorConversion as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error al escribir '{args.salida}': {exc}", file=sys.stderr)
        return 1

    print(f"Origen: {origen}")
    print(f"Ontología comprobada: {args.ontologia}")
    print(f"Pacientes convertidos: {len(pacientes)}")
    resumen = ", ".join(
        f"{clase} {contar(grafo, clase)}"
        for clase in (
            "Diagnostico",
            "Prescripcion",
            "Gen",
            "Fenotipo",
            "FenotipoRiesgo",
            "Farmaco",
        )
    )
    print(f"Individuos: {resumen}")
    print(f"Tripletas generadas: {len(grafo)}")
    print(f"Grafo guardado en: {args.salida} ({args.formato})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
