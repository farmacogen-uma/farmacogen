"""Convierte la colección pacientes de MongoDB en un grafo RDF y lo guarda en Turtle.

Prototipo del reto de T3 (Tarea 37). Cada paciente FHIR de la colección pacientes
se transforma en individuos RDF: el paciente, sus diagnósticos (Condition), sus
resultados farmacogenéticos (Observation) y sus prescripciones (MedicationRequest).
Los genes y los fármacos se enlazan por sus identificadores estándar (HGNC y RxNorm),
que son los mismos _id de las colecciones farmacogenes y farmacos, y cada diagnóstico
apunta a su concepto de SNOMED CT con la IRI oficial http://snomed.info/id/<código>.

Las clases y propiedades usan una IRI base provisional que se puede cambiar con
--base para que coincida con la ontología de Protégé.

Uso habitual:
    python src/t3/pacientes_a_turtle.py --entrada schemas/ejemplos/pacientes_ejemplo.json
    python src/t3/pacientes_a_turtle.py --salida data/rdf/pacientes.ttl
    python src/t3/pacientes_a_turtle.py --limite 50 --formato nt --salida data/rdf/pacientes.nt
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
from rdflib import OWL, RDF, RDFS, XSD, Graph, Literal, Namespace, URIRef

SNOMED = Namespace("http://snomed.info/id/")

CLASES = {
    "Paciente": "Paciente del hospital (recurso Patient de HL7 FHIR R4).",
    "Diagnostico": "Diagnóstico de un paciente (recurso Condition de HL7 FHIR R4).",
    "Genotipo": "Resultado farmacogenético (recurso Observation de HL7 FHIR R4).",
    "Prescripcion": "Orden médica (recurso MedicationRequest de HL7 FHIR R4).",
    "Gen": "Farmacogén identificado por su código HGNC.",
    "Fenotipo": "Fenotipo farmacogenético de CPIC para un gen.",
    "Farmaco": "Principio activo identificado por su código RxNorm.",
}

# Propiedades de objeto: nombre, dominio y rango.
PROPIEDADES_OBJETO = [
    ("tieneDiagnostico", "Paciente", "Diagnostico"),
    ("tieneGenotipo", "Paciente", "Genotipo"),
    ("tienePrescripcion", "Paciente", "Prescripcion"),
    ("analizaGen", "Genotipo", "Gen"),
    ("tieneFenotipo", "Genotipo", "Fenotipo"),
    ("fenotipoDeGen", "Fenotipo", "Gen"),
    ("prescribeFarmaco", "Prescripcion", "Farmaco"),
    ("justificadaPor", "Prescripcion", "Diagnostico"),
]

# Propiedades de datos: nombre, dominio y tipo XSD del literal.
PROPIEDADES_DATOS = [
    ("identificador", None, XSD.string),
    ("activo", "Paciente", XSD.boolean),
    ("sexo", "Paciente", XSD.string),
    ("fechaNacimiento", "Paciente", XSD.date),
    ("poblacion", "Paciente", XSD.string),
    ("nombreDiagnostico", "Diagnostico", XSD.string),
    ("estadoClinico", "Diagnostico", XSD.string),
    ("codigoSnomed", "Diagnostico", XSD.string),
    ("codigoCie10", "Diagnostico", XSD.string),
    ("fechaInicio", None, XSD.date),
    ("estado", None, XSD.string),
    ("fechaAnalisis", "Genotipo", XSD.date),
    ("diplotipo", "Genotipo", XSD.string),
    ("prioridadEhr", "Genotipo", XSD.string),
    ("simboloGen", "Gen", XSD.string),
    ("nombreFenotipo", "Fenotipo", XSD.string),
    ("nombreFarmaco", "Farmaco", XSD.string),
    ("intencion", "Prescripcion", XSD.string),
    ("servicio", "Prescripcion", XSD.string),
    ("dosisValor", "Prescripcion", XSD.decimal),
    ("dosisUnidad", "Prescripcion", XSD.string),
    ("dosisFrecuencia", "Prescripcion", XSD.string),
    ("dosisVia", "Prescripcion", XSD.string),
]

SISTEMA_SNOMED = "http://snomed.info/sct"
SISTEMA_CIE10 = "http://hl7.org/fhir/sid/icd-10"


class ErrorConversion(Exception):
    """Error controlado al leer los pacientes o al escribir el grafo."""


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
        "--base",
        default="http://farmacogen.uma.es/ontologia#",
        help=(
            "IRI base de las clases, propiedades e individuos. Debe coincidir con "
            "la de la ontología de Protégé (por defecto: "
            "http://farmacogen.uma.es/ontologia#)."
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


def declarar_vocabulario(g, fg):
    """Declara clases y propiedades como OWL para que Protégé las reconozca."""
    for clase, comentario in CLASES.items():
        g.add((fg[clase], RDF.type, OWL.Class))
        g.add((fg[clase], RDFS.comment, Literal(comentario, lang="es")))
    for nombre, dominio, rango in PROPIEDADES_OBJETO:
        g.add((fg[nombre], RDF.type, OWL.ObjectProperty))
        g.add((fg[nombre], RDFS.domain, fg[dominio]))
        g.add((fg[nombre], RDFS.range, fg[rango]))
    for nombre, dominio, tipo in PROPIEDADES_DATOS:
        g.add((fg[nombre], RDF.type, OWL.DatatypeProperty))
        if dominio:
            g.add((fg[nombre], RDFS.domain, fg[dominio]))
        g.add((fg[nombre], RDFS.range, tipo))


def anadir_literal(g, sujeto, propiedad, valor, tipo):
    """Añade un literal con su tipo XSD solo si el valor existe."""
    if valor is None or valor == "":
        return
    g.add((sujeto, propiedad, Literal(valor, datatype=tipo)))


def anadir_paciente(g, fg, paciente):
    """Añade al grafo un paciente con sus diagnósticos, genotipos y prescripciones."""
    id_paciente = paciente.get("_id")
    if not id_paciente:
        raise ErrorConversion("hay un paciente sin _id.")
    pid = nombre_local(id_paciente)
    nodo_paciente = fg[f"paciente_{pid}"]

    g.add((nodo_paciente, RDF.type, fg.Paciente))
    g.add((nodo_paciente, RDFS.label, Literal(id_paciente)))
    anadir_literal(g, nodo_paciente, fg.identificador, id_paciente, XSD.string)
    anadir_literal(g, nodo_paciente, fg.activo, paciente.get("active"), XSD.boolean)
    anadir_literal(g, nodo_paciente, fg.sexo, paciente.get("gender"), XSD.string)
    anadir_literal(
        g, nodo_paciente, fg.fechaNacimiento, paciente.get("birthDate"), XSD.date
    )
    anadir_literal(
        g, nodo_paciente, fg.poblacion, paciente.get("poblacion"), XSD.string
    )

    # Diagnósticos (Condition). Se guarda el nodo de cada código SNOMED CT para
    # enlazar después cada prescripción con el diagnóstico que la justifica.
    diagnosticos_por_snomed = {}
    for i, condicion in enumerate(paciente.get("condiciones", []), start=1):
        nodo = fg[f"diagnostico_{pid}_{i}"]
        g.add((nodo, RDF.type, fg.Diagnostico))
        g.add((nodo_paciente, fg.tieneDiagnostico, nodo))
        codigo = condicion.get("code", {})
        anadir_literal(g, nodo, fg.nombreDiagnostico, codigo.get("text"), XSD.string)
        anadir_literal(
            g, nodo, fg.estadoClinico, condicion.get("clinicalStatus"), XSD.string
        )
        anadir_literal(
            g, nodo, fg.fechaInicio, condicion.get("onsetDateTime"), XSD.date
        )
        for coding in codigo.get("coding", []):
            sistema = coding.get("system")
            valor = coding.get("code")
            if sistema == SISTEMA_SNOMED and valor:
                anadir_literal(g, nodo, fg.codigoSnomed, valor, XSD.string)
                g.add((nodo, RDFS.seeAlso, SNOMED[valor]))
                diagnosticos_por_snomed[valor] = nodo
            elif sistema == SISTEMA_CIE10 and valor:
                anadir_literal(g, nodo, fg.codigoCie10, valor, XSD.string)

    # Resultados farmacogenéticos (Observation). El nodo se numera por posición y
    # no por gen, porque un mismo gen puede tener varios resultados (en HLA hay uno
    # por alelo de riesgo) y con el gen en el nombre se fundirían en un solo nodo.
    for i, genotipo in enumerate(paciente.get("genotipos", []), start=1):
        gen_ref = genotipo.get("gen_ref", "")
        gid = nombre_local(gen_ref)
        nodo = fg[f"genotipo_{pid}_{i}"]
        nodo_gen = fg[f"gen_{gid}"]
        resultado = genotipo.get("resultado", {})

        g.add((nodo, RDF.type, fg.Genotipo))
        g.add((nodo_paciente, fg.tieneGenotipo, nodo))
        g.add((nodo, fg.analizaGen, nodo_gen))
        anadir_literal(g, nodo, fg.estado, genotipo.get("status"), XSD.string)
        anadir_literal(
            g, nodo, fg.fechaAnalisis, genotipo.get("fecha_analisis"), XSD.date
        )
        anadir_literal(g, nodo, fg.diplotipo, resultado.get("diplotipo"), XSD.string)
        anadir_literal(
            g, nodo, fg.prioridadEhr, resultado.get("prioridad_ehr"), XSD.string
        )

        g.add((nodo_gen, RDF.type, fg.Gen))
        anadir_literal(g, nodo_gen, fg.identificador, gen_ref, XSD.string)
        anadir_literal(
            g, nodo_gen, fg.simboloGen, genotipo.get("simbolo_gen"), XSD.string
        )

        fenotipo = resultado.get("fenotipo")
        if fenotipo:
            simbolo = nombre_local(genotipo.get("simbolo_gen", gid))
            nodo_fenotipo = fg[f"fenotipo_{simbolo}_{nombre_local(fenotipo)}"]
            g.add((nodo_fenotipo, RDF.type, fg.Fenotipo))
            g.add((nodo, fg.tieneFenotipo, nodo_fenotipo))
            g.add((nodo_fenotipo, fg.fenotipoDeGen, nodo_gen))
            anadir_literal(g, nodo_fenotipo, fg.nombreFenotipo, fenotipo, XSD.string)

    # Prescripciones (MedicationRequest).
    for i, prescripcion in enumerate(paciente.get("prescripciones", []), start=1):
        nodo = fg[f"prescripcion_{pid}_{i}"]
        farmaco_ref = prescripcion.get("farmaco_ref", "")
        nodo_farmaco = fg[f"farmaco_{nombre_local(farmaco_ref)}"]
        dosis = prescripcion.get("dosis", {})

        g.add((nodo, RDF.type, fg.Prescripcion))
        g.add((nodo_paciente, fg.tienePrescripcion, nodo))
        g.add((nodo, fg.prescribeFarmaco, nodo_farmaco))
        anadir_literal(g, nodo, fg.estado, prescripcion.get("status"), XSD.string)
        anadir_literal(g, nodo, fg.intencion, prescripcion.get("intent"), XSD.string)
        anadir_literal(g, nodo, fg.servicio, prescripcion.get("servicio"), XSD.string)
        anadir_literal(
            g, nodo, fg.fechaInicio, prescripcion.get("fecha_inicio"), XSD.date
        )
        anadir_literal(g, nodo, fg.dosisValor, dosis.get("valor"), XSD.decimal)
        anadir_literal(g, nodo, fg.dosisUnidad, dosis.get("unidad"), XSD.string)
        anadir_literal(g, nodo, fg.dosisFrecuencia, dosis.get("frecuencia"), XSD.string)
        anadir_literal(g, nodo, fg.dosisVia, dosis.get("via"), XSD.string)

        diagnostico = diagnosticos_por_snomed.get(
            prescripcion.get("condicion_snomed_ref")
        )
        if diagnostico is not None:
            g.add((nodo, fg.justificadaPor, diagnostico))

        g.add((nodo_farmaco, RDF.type, fg.Farmaco))
        anadir_literal(g, nodo_farmaco, fg.identificador, farmaco_ref, XSD.string)
        anadir_literal(
            g,
            nodo_farmaco,
            fg.nombreFarmaco,
            prescripcion.get("nombre_farmaco"),
            XSD.string,
        )


def construir_grafo(pacientes, base):
    """Crea el grafo RDF con el vocabulario y todos los pacientes."""
    fg = Namespace(base)
    g = Graph()
    g.bind("fg", fg)
    g.bind("snomed", SNOMED)
    g.bind("owl", OWL)
    g.bind("xsd", XSD)

    ontologia = URIRef(base.rstrip("#/"))
    g.add((ontologia, RDF.type, OWL.Ontology))
    declarar_vocabulario(g, fg)
    for paciente in pacientes:
        anadir_paciente(g, fg, paciente)
    return g


def main():
    """Lee los pacientes, construye el grafo y lo guarda en el fichero de salida."""
    args = analizar_argumentos()
    try:
        if args.entrada is not None:
            pacientes = leer_pacientes_fichero(args.entrada, args.limite)
            origen = str(args.entrada)
        else:
            pacientes = leer_pacientes_mongo(args)
            origen = f"MongoDB, colección {args.coleccion}"
        if not pacientes:
            raise ErrorConversion("no hay pacientes que convertir.")

        grafo = construir_grafo(pacientes, args.base)
        args.salida.parent.mkdir(parents=True, exist_ok=True)
        grafo.serialize(destination=str(args.salida), format=args.formato)
    except ErrorConversion as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error al escribir '{args.salida}': {exc}", file=sys.stderr)
        return 1

    print(f"Origen: {origen}")
    print(f"Pacientes convertidos: {len(pacientes)}")
    print(f"Tripletas generadas: {len(grafo)}")
    print(f"Grafo guardado en: {args.salida} ({args.formato})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
