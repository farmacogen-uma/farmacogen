"""Ejecuta con RDFlib las consultas SPARQL de un fichero sobre uno o varios grafos.

Reto RDFlib de T3 (Tarea 51). Une en un solo grafo la ontología y los grafos que
generan pacientes_a_turtle.py y farmacos_a_turtle.py (o los que se indiquen) y
ejecuta todas las consultas de un fichero .sparql o .txt, como
ontologia/consultas_demo.sparql.

Formato del fichero de consultas: varias consultas seguidas, cada una con sus
líneas PREFIX. Las líneas de comentario (#) que hay justo antes de una consulta se
usan como su título. Una consulta nueva empieza en la primera línea PREFIX o BASE
que aparece después del cuerpo de la anterior.

Uso habitual:
    python src/t3/ejecutar_sparql.py --consultas ontologia/consultas_demo.sparql
    python src/t3/ejecutar_sparql.py --grafo ontologia/ontologia.owl data/rdf/pacientes.ttl data/rdf/farmacos.ttl --consultas ontologia/consultas_demo.sparql
    python src/t3/ejecutar_sparql.py --consultas ontologia/consultas_demo.sparql --numero 1 --csv data/rdf/resultados
"""

import argparse
import csv
import re
import sys
from pathlib import Path

from rdflib import Graph, Literal, URIRef

INICIO_CONSULTA = re.compile(r"^\s*(PREFIX|BASE)\b", re.IGNORECASE)
CUERPO_CONSULTA = re.compile(r"\b(SELECT|ASK|CONSTRUCT|DESCRIBE)\b", re.IGNORECASE)
SEPARADOR = re.compile(r"^[=\-]{5,}$")


class ErrorConsulta(Exception):
    """Error controlado al leer los grafos o las consultas."""


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Carga uno o varios grafos RDF y ejecuta todas las consultas SPARQL de "
            "un fichero."
        )
    )
    parser.add_argument(
        "--grafo",
        type=Path,
        nargs="+",
        default=[Path("ontologia/ontologia.owl")],
        help=(
            "Ficheros RDF que se unen en un solo grafo: .owl (RDF/XML), .ttl o .nt "
            "(por defecto: ontologia/ontologia.owl)."
        ),
    )
    parser.add_argument(
        "--consultas",
        type=Path,
        required=True,
        help="Fichero con las consultas SPARQL (.sparql o .txt).",
    )
    parser.add_argument(
        "--numero",
        type=int,
        default=0,
        help="Ejecuta solo la consulta con este número, contando desde 1 (0 = todas).",
    )
    parser.add_argument(
        "--max-filas",
        type=int,
        default=20,
        help="Filas que se muestran por pantalla de cada consulta (por defecto: 20).",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Carpeta donde se guarda el resultado completo de cada consulta en CSV.",
    )
    return parser.parse_args()


def cargar_grafos(rutas):
    """Une en un solo grafo todos los ficheros RDF indicados."""
    g = Graph()
    for ruta in rutas:
        if not ruta.exists():
            raise ErrorConsulta(f"no se ha encontrado el grafo '{ruta}'.")
        antes = len(g)
        try:
            g.parse(str(ruta))
        except Exception as exc:
            raise ErrorConsulta(f"no se ha podido leer '{ruta}': {exc}")
        print(f"Grafo cargado: {ruta} (+{len(g) - antes} tripletas)")
    return g


def elegir_titulo(comentarios):
    """Elige el título de una consulta entre los comentarios que la preceden.

    Si hay líneas separadoras (# ====), el título es la primera línea con texto
    tras la penúltima separadora (la que abre el bloque de la consulta).
    """
    separadores = [i for i, c in enumerate(comentarios) if SEPARADOR.match(c)]
    inicio = 0
    if len(separadores) >= 2:
        inicio = separadores[-2] + 1
    elif separadores:
        inicio = separadores[-1] + 1
    return next((c for c in comentarios[inicio:] if c and not SEPARADOR.match(c)), "")


def separar_consultas(texto):
    """Divide el fichero en una lista de (título, consulta)."""
    consultas = []
    comentarios, lineas = [], []

    def cerrar():
        if lineas and CUERPO_CONSULTA.search("\n".join(lineas)):
            titulo = elegir_titulo(comentarios) or f"Consulta {len(consultas) + 1}"
            consultas.append((titulo, "\n".join(lineas).strip()))

    for linea in texto.splitlines():
        limpia = linea.strip()
        if limpia.startswith("#"):
            if lineas and CUERPO_CONSULTA.search("\n".join(lineas)):
                cerrar()
                comentarios, lineas = [], []
            comentarios.append(limpia.lstrip("#").strip())
            continue
        if INICIO_CONSULTA.match(linea) and CUERPO_CONSULTA.search("\n".join(lineas)):
            cerrar()
            comentarios, lineas = [], []
        if limpia or lineas:
            lineas.append(linea)
    cerrar()
    return consultas


def texto_valor(valor):
    """Muestra una IRI de la ontología por su nombre corto y un literal por su texto."""
    if valor is None:
        return ""
    if isinstance(valor, URIRef):
        return str(valor).rsplit("#", 1)[-1]
    if isinstance(valor, Literal):
        return str(valor)
    return str(valor)


def mostrar_tabla(columnas, filas, max_filas):
    """Imprime las primeras filas del resultado como una tabla de texto."""
    visibles = filas[:max_filas] if max_filas > 0 else filas
    anchos = [
        max([len(c)] + [len(f[i]) for f in visibles]) for i, c in enumerate(columnas)
    ]
    print("  " + " | ".join(c.ljust(a) for c, a in zip(columnas, anchos)))
    print("  " + "-+-".join("-" * a for a in anchos))
    for fila in visibles:
        print("  " + " | ".join(v.ljust(a) for v, a in zip(fila, anchos)))
    if len(filas) > len(visibles):
        print(f"  ... ({len(filas) - len(visibles)} filas más)")


def ejecutar(g, numero, titulo, consulta, args):
    """Ejecuta una consulta, muestra el resultado y, si se pide, lo guarda en CSV."""
    print(f"\n[{numero}] {titulo}")
    try:
        resultado = g.query(consulta)
    except Exception as exc:
        print(f"  Error en la consulta: {exc}")
        return False
    if resultado.type == "ASK":
        print(f"  Resultado: {bool(resultado.askAnswer)}")
        return True
    if resultado.type in ("CONSTRUCT", "DESCRIBE"):
        print(f"  Tripletas devueltas: {len(resultado.graph)}")
        return True

    columnas = [str(v) for v in resultado.vars]
    filas = [[texto_valor(v) for v in fila] for fila in resultado]
    print(f"  Filas: {len(filas)}")
    if filas:
        mostrar_tabla(columnas, filas, args.max_filas)
    if args.csv:
        args.csv.mkdir(parents=True, exist_ok=True)
        ruta = args.csv / f"consulta_{numero}.csv"
        with ruta.open("w", encoding="utf-8", newline="") as fichero:
            escritor = csv.writer(fichero)
            escritor.writerow(columnas)
            escritor.writerows(filas)
        print(f"  Guardado en: {ruta}")
    return True


def main():
    """Carga los grafos, separa las consultas y las ejecuta una a una."""
    args = analizar_argumentos()
    try:
        g = cargar_grafos(args.grafo)
        if not args.consultas.exists():
            raise ErrorConsulta(f"no se ha encontrado '{args.consultas}'.")
        consultas = separar_consultas(args.consultas.read_text(encoding="utf-8"))
        if not consultas:
            raise ErrorConsulta(f"no hay consultas SPARQL en '{args.consultas}'.")
        if args.numero and not 1 <= args.numero <= len(consultas):
            raise ErrorConsulta(
                f"el fichero tiene {len(consultas)} consultas; --numero debe estar "
                f"entre 1 y {len(consultas)}."
            )
    except ErrorConsulta as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Error de lectura o escritura: {exc}", file=sys.stderr)
        return 1

    print(f"Tripletas en total: {len(g)}")
    print(f"Consultas en {args.consultas}: {len(consultas)}")
    correctas = 0
    for numero, (titulo, consulta) in enumerate(consultas, start=1):
        if args.numero and numero != args.numero:
            continue
        correctas += ejecutar(g, numero, titulo, consulta, args)
    ejecutadas = 1 if args.numero else len(consultas)
    print(f"\nConsultas ejecutadas sin error: {correctas} de {ejecutadas}")
    return 0 if correctas == ejecutadas else 1


if __name__ == "__main__":
    sys.exit(main())
