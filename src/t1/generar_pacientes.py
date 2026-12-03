"""Genera pacientes sintéticos HL7 FHIR R4 para la colección pacientes de FarmacoGen.

El generador combina tres fuentes:

1. Genotipos: se sortean con las frecuencias alélicas reales de CPIC que guarda la
   colección farmacogenes (alelos[].frecuencias[]) y se traducen a fenotipo con su
   tabla diplotipos[], de modo que cada fenotipo aparece con su proporción real.
2. Contexto clínico: diagnósticos, comorbilidades, prescripciones y dosis
   salen del catálogo docs/perfiles_clinicos.json, hecho con IA generativa.
3. Terminologías: los códigos SNOMED CT y CIE-10 se toman de
   docs/catalogo_diagnosticos.json y se vuelven a validar contra tx.fhir.org antes
   de generar nada.

Cada paciente se valida contra schemas/pacientes.json antes de guardarlo.

Uso habitual:
    python src/t1/generar_pacientes.py --n 500
    python src/t1/generar_pacientes.py --n 2000 --semilla 7 --salida data/raw/pacientes_2000.json

Prueba sin MongoDB, leyendo los farmacogenes de un fichero JSON:
    python src/t1/generar_pacientes.py --n 20 \
        --fichero-farmacogenes schemas/ejemplos/farmacogenes_ejemplo.json
"""

import argparse
import json
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
from jsonschema import Draft4Validator
from pymongo import MongoClient
from pymongo.errors import (
    ConfigurationError,
    OperationFailure,
    PyMongoError,
    ServerSelectionTimeoutError,
)
from validar_contrato import convertir_bson_a_json_schema
from validar_diagnosticos_snomed import (
    SISTEMA_CIE10,
    SISTEMA_SNOMED,
    consultar_codigo_fhir,
)

# Número máximo de sorteos de una pareja de alelos antes de dar el gen por perdido
MAX_INTENTOS_DIPLOTIPO = 50

# Probabilidad de que el estudio genético se haga antes de prescribir (preventivo)
PROB_GENOTIPADO_PREVENTIVO = 0.4

# Nombres que usa CPIC para el alelo de referencia (sin variantes)
ALELOS_REFERENCIA = ("*1", "Reference")


class ErrorGenerador(Exception):
    """Error controlado del generador con un mensaje claro para el usuario."""


# ---------------------------------------------------------------------------
# Argumentos
# ---------------------------------------------------------------------------


def analizar_argumentos():
    """Define y analiza los parámetros de línea de comandos."""
    parser = argparse.ArgumentParser(
        description=(
            "Genera pacientes sintéticos HL7 FHIR R4 con genotipos muestreados con "
            "frecuencias CPIC y contexto clínico de un catálogo generado con IA."
        )
    )
    parser.add_argument(
        "--n", type=int, default=500, help="Número de pacientes (por defecto: 500)."
    )
    parser.add_argument(
        "--semilla",
        type=int,
        default=2026,
        help="Semilla aleatoria para que el resultado sea reproducible.",
    )
    parser.add_argument(
        "--primer-id",
        type=int,
        default=1,
        help="Número del primer identificador (por defecto 1, es decir pac-0001).",
    )
    parser.add_argument(
        "--fecha-referencia",
        type=date.fromisoformat,
        default=date.today(),
        help="Fecha 'de hoy' para las fechas clínicas, en formato AAAA-MM-DD.",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path("data/raw/pacientes_generados.json"),
        help="Fichero JSON de salida (data/raw/ no se sube a GitHub).",
    )
    parser.add_argument(
        "--perfiles",
        type=Path,
        default=Path("docs/perfiles_clinicos.json"),
        help="Catálogo de perfiles clínicos generado con IA.",
    )
    parser.add_argument(
        "--catalogo-diagnosticos",
        type=Path,
        default=Path("docs/catalogo_diagnosticos.json"),
        help="Catálogo de diagnósticos SNOMED CT y CIE-10 con sus fármacos CPIC.",
    )
    parser.add_argument(
        "--esquema",
        type=Path,
        default=Path("schemas/pacientes.json"),
        help="Contrato $jsonSchema de la colección pacientes.",
    )
    parser.add_argument(
        "--genes-panel",
        default="CYP2C19",
        help=(
            "Genes que se analizan siempre a todos los pacientes, separados por "
            "comas (por defecto: CYP2C19)."
        ),
    )
    parser.add_argument(
        "--fichero-farmacogenes",
        type=Path,
        default=None,
        help=(
            "Lee los farmacogenes de un fichero JSON en lugar de MongoDB. "
            "Solo para pruebas sin conexión."
        ),
    )
    parser.add_argument(
        "--env", default=".env", help="Archivo con MONGODB_URI (por defecto: .env)."
    )
    parser.add_argument(
        "--bd", default="farmacogen", help="Base de datos (por defecto: farmacogen)."
    )
    parser.add_argument(
        "--coleccion-farmacogenes",
        default="farmacogenes",
        help="Colección de la que se leen los genes (por defecto: farmacogenes).",
    )
    parser.add_argument(
        "--sin-validar-snomed",
        action="store_true",
        help="No consulta tx.fhir.org (solo para pruebas sin internet).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=20,
        help="Tiempo máximo de espera de cada petición o conexión, en segundos.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Lectura de ficheros y de MongoDB
# ---------------------------------------------------------------------------


def cargar_json(ruta):
    """Lee un fichero JSON y lanza un error claro si no existe o está mal formado."""
    if not ruta.exists():
        raise ErrorGenerador(f"no se ha encontrado el fichero '{ruta}'.")
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErrorGenerador(f"el fichero '{ruta}' no es un JSON válido: {exc}")


def leer_farmacogenes_mongodb(args):
    """Descarga todos los documentos de la colección farmacogenes."""
    ruta_env = Path(args.env)
    if not ruta_env.exists():
        raise ErrorGenerador(
            f"no se ha encontrado '{ruta_env}'. Copia .env.example a .env y "
            "rellena MONGODB_URI."
        )
    load_dotenv(dotenv_path=ruta_env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise ErrorGenerador(f"la variable MONGODB_URI está vacía en '{ruta_env}'.")

    cliente = None
    try:
        cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout * 1000)
        coleccion = cliente[args.bd][args.coleccion_farmacogenes]
        genes = list(coleccion.find({}))
    except OperationFailure as exc:
        raise ErrorGenerador(f"error de autenticación o permisos en MongoDB: {exc}")
    except ServerSelectionTimeoutError as exc:
        raise ErrorGenerador(
            "no se ha podido conectar con MongoDB (revisa internet y Network "
            f"Access en Atlas): {exc}"
        )
    except ConfigurationError as exc:
        raise ErrorGenerador(f"MONGODB_URI tiene un formato incorrecto: {exc}")
    except PyMongoError as exc:
        raise ErrorGenerador(f"error inesperado de MongoDB: {exc}")
    finally:
        if cliente is not None:
            cliente.close()

    if not genes:
        raise ErrorGenerador(
            f"la colección '{args.bd}.{args.coleccion_farmacogenes}' está vacía. "
            "Hay que cargar antes farmacogenes (Benji y Nico) o usar "
            "--fichero-farmacogenes para probar."
        )
    return genes


# ---------------------------------------------------------------------------
# Preparación de los datos de entrada
# ---------------------------------------------------------------------------


def normalizar_prioridad(texto):
    """Traduce la prioridad EHR de CPIC a uno de los tres valores del contrato.

    CPIC no escribe siempre igual este campo (por ejemplo 'Normal/Routine/ Low Risk'
    con un espacio, 'Priority/High-Risk' en HLA-B o 'none' en minúscula), y el
    contrato de pacientes solo admite tres valores fijos.
    """
    valor = str(texto or "").strip().lower()
    if not valor or valor == "none":
        return "None"
    if "abnormal" in valor or "priority" in valor or "high" in valor:
        return "Abnormal/Priority/High Risk"
    return "Normal/Routine/Low Risk"


def preparar_genes(documentos_genes):
    """Organiza cada gen por símbolo con sus frecuencias y su tabla de diplotipos.

    Devuelve un diccionario simbolo: {"gen_ref", "frecuencias", "diplotipos",
    "portador"}, donde frecuencias es poblacion: [(alelo, frecuencia), ...],
    diplotipos es diplotipo: (fenotipo, prioridad_ehr) y portador indica si el gen
    se informa como presencia o ausencia de un alelo de riesgo (caso de HLA-A y
    HLA-B, cuya tabla CPIC usa entradas como '*57:01 positive').
    """
    genes = {}
    for doc in documentos_genes:
        simbolo = doc.get("simbolo")
        if not simbolo:
            continue
        diplotipos = {
            d["diplotipo"]: (d["fenotipo"], normalizar_prioridad(d["prioridad_ehr"]))
            for d in doc.get("diplotipos", [])
        }
        portador = bool(diplotipos) and all(
            clave.endswith((" positive", " negative")) for clave in diplotipos
        )
        frecuencias = defaultdict(list)
        for alelo in doc.get("alelos", []):
            for f in alelo.get("frecuencias", []):
                valor = f.get("frecuencia")
                if isinstance(valor, (int, float)) and valor > 0:
                    frecuencias[f["poblacion"]].append((alelo["nombre"], float(valor)))

        # CPIC no siempre da la frecuencia del alelo de referencia (por ejemplo en
        # DPYD). Si falta y las demás no suman 1, se le asigna lo que queda.
        if not portador:
            en_tabla = {a for clave in diplotipos for a in clave.split("/")}
            referencia = next((a for a in ALELOS_REFERENCIA if a in en_tabla), None)
            for lista in frecuencias.values():
                resto = 1.0 - sum(f for _, f in lista)
                nombres = {a for a, _ in lista}
                if referencia and referencia not in nombres and resto > 0:
                    lista.append((referencia, resto))

        genes[simbolo] = {
            "gen_ref": doc["_id"],
            "frecuencias": dict(frecuencias),
            "diplotipos": diplotipos,
            "portador": portador,
        }
    return genes


def preparar_diagnosticos(catalogo, perfiles):
    """Une cada perfil clínico con su diagnóstico y los fármacos del catálogo CPIC.

    Comprueba que cada fármaco del perfil existe en el catálogo de diagnósticos para
    reutilizar su identificador RxNorm y sus genes de nivel A.
    """
    por_snomed = {d["snomed"]["code"]: d for d in catalogo["diagnosticos"]}
    diagnosticos = {}
    for perfil in perfiles["perfiles"]:
        codigo = perfil["snomed"]
        if codigo not in por_snomed:
            raise ErrorGenerador(
                f"el perfil con SNOMED {codigo} no está en el catálogo de diagnósticos."
            )
        diag = por_snomed[codigo]
        farmacos_catalogo = {f["nombre"]: f for f in diag["farmacos"]}
        prescripciones = []
        for p in perfil["prescripciones"]:
            f = farmacos_catalogo.get(p["farmaco"])
            if f is None or not f.get("drugid"):
                raise ErrorGenerador(
                    f"el fármaco '{p['farmaco']}' del perfil {codigo} no está en el "
                    "catálogo de diagnósticos o no tiene identificador RxNorm."
                )
            prescripciones.append(
                {
                    "nombre": p["farmaco"],
                    "drugid": f["drugid"],
                    "genes": f["genes_nivel_a"],
                    "peso": p["peso"],
                    "dosis": p["dosis"],
                }
            )
        diagnosticos[codigo] = {
            "perfil": perfil,
            "nombre_es": diag["nombre_es"],
            "snomed": diag["snomed"],
            "cie10": diag["cie10"],
            "prescripciones": prescripciones,
        }
    return diagnosticos


def validar_terminologias(diagnosticos, timeout):
    """Valida en tx.fhir.org cada código SNOMED CT y CIE-10 y fija su display oficial.

    Si un código no existe o está inactivo se detiene el generador, porque no se
    pueden cargar pacientes con códigos inventados.
    """
    errores = []
    for codigo, d in diagnosticos.items():
        for sistema, coding in (
            (SISTEMA_SNOMED, d["snomed"]),
            (SISTEMA_CIE10, d["cie10"]),
        ):
            res = consultar_codigo_fhir(sistema, coding["code"], timeout)
            error = str(res["error"] or "")
            if error and not error.startswith(("HTTP ", "Respuesta")):
                raise ErrorGenerador(
                    f"no se ha podido contactar con tx.fhir.org ({res['error']}). "
                    "Revisa la conexión o usa --sin-validar-snomed para probar."
                )
            if not res["valido"] or res["inactivo"]:
                errores.append(f"{sistema} {coding['code']} ({res['error']})")
            else:
                coding["display"] = res["display"]
    if errores:
        raise ErrorGenerador(
            "códigos no válidos o inactivos en tx.fhir.org: " + "; ".join(errores)
        )
    return len(diagnosticos) * 2


# ---------------------------------------------------------------------------
# Sorteos auxiliares
# ---------------------------------------------------------------------------


def elegir_ponderado(rng, elementos, clave_peso):
    """Elige un elemento de una lista según el peso guardado en clave_peso."""
    pesos = [e[clave_peso] for e in elementos]
    return rng.choices(elementos, weights=pesos, k=1)[0]


def fecha_aleatoria(rng, inicio, fin):
    """Devuelve una fecha uniforme entre inicio y fin (ambas incluidas)."""
    if fin <= inicio:
        return inicio
    return inicio + timedelta(days=rng.randint(0, (fin - inicio).days))


def restar_anios(fecha, anios):
    """Resta años a una fecha evitando el problema del 29 de febrero."""
    try:
        return fecha.replace(year=fecha.year - anios)
    except ValueError:
        return fecha.replace(year=fecha.year - anios, day=28)


def sortear_portador(rng, gen, poblacion):
    """Sortea la presencia de cada alelo de riesgo en los genes HLA.

    Con una frecuencia alélica f, la probabilidad de llevar al menos una copia es
    1 - (1 - f)^2. Se devuelve un resultado por cada alelo de riesgo que CPIC
    informa para esa población (por ejemplo '*57:01 negative').
    """
    resultados = []
    for alelo, frecuencia in gen["frecuencias"].get(poblacion, []):
        positivo = rng.random() < 1 - (1 - frecuencia) ** 2
        clave = f"{alelo} {'positive' if positivo else 'negative'}"
        if clave in gen["diplotipos"]:
            fenotipo, prioridad = gen["diplotipos"][clave]
            resultados.append((clave, fenotipo, prioridad))
    return resultados


def sortear_diplotipo(rng, gen, poblacion):
    """Sortea dos alelos con las frecuencias CPIC y busca su fenotipo.

    Los dos alelos se sortean de forma independiente (equilibrio de Hardy-Weinberg).
    Si la pareja no aparece en la tabla de diplotipos de CPIC se repite el sorteo.
    Devuelve una lista de tuplas (diplotipo, fenotipo, prioridad_ehr), vacía si no
    se consigue. Es una lista porque en HLA hay un resultado por alelo de riesgo.
    """
    if gen["portador"]:
        return sortear_portador(rng, gen, poblacion)
    alelos = gen["frecuencias"].get(poblacion)
    if not alelos:
        return []
    nombres = [a for a, _ in alelos]
    pesos = [f for _, f in alelos]
    for _ in range(MAX_INTENTOS_DIPLOTIPO):
        a1, a2 = rng.choices(nombres, weights=pesos, k=2)
        for candidato in (f"{a1}/{a2}", f"{a2}/{a1}"):
            if candidato in gen["diplotipos"]:
                fenotipo, prioridad = gen["diplotipos"][candidato]
                return [(candidato, fenotipo, prioridad)]
    return []


# ---------------------------------------------------------------------------
# Construcción de un paciente
# ---------------------------------------------------------------------------


def crear_condicion(rng, diag, nacimiento, fecha_ref):
    """Crea un recurso Condition con doble codificación SNOMED CT y CIE-10."""
    perfil = diag["perfil"]
    min_anios, max_anios = perfil["anios_desde_inicio"]
    inicio_posible = max(
        restar_anios(fecha_ref, max_anios), nacimiento + timedelta(days=365)
    )
    fin_posible = restar_anios(fecha_ref, min_anios)
    inicio = fecha_aleatoria(rng, inicio_posible, fin_posible)

    # Los procesos agudos pasados pueden estar resueltos; los crónicos siguen activos
    estado = "active"
    if not perfil["cronico"] and (fecha_ref - inicio).days > 90:
        estado = rng.choice(["active", "resolved"])

    condicion = {
        "resourceType": "Condition",
        "clinicalStatus": estado,
        "code": {
            "text": diag["nombre_es"],
            "coding": [
                {
                    "system": SISTEMA_SNOMED,
                    "code": diag["snomed"]["code"],
                    "display": diag["snomed"]["display"],
                },
                {
                    "system": SISTEMA_CIE10,
                    "code": diag["cie10"]["code"],
                    "display": diag["cie10"]["display"],
                },
            ],
        },
        "onsetDateTime": inicio.isoformat(),
    }
    return condicion, inicio


def crear_prescripcion(rng, diag, condicion, inicio, fecha_ref, usados):
    """Crea un MedicationRequest coherente con el diagnóstico, sin repetir fármaco."""
    opciones = [p for p in diag["prescripciones"] if p["drugid"] not in usados]
    if not opciones:
        return None, None
    elegido = elegir_ponderado(rng, opciones, "peso")
    fecha_inicio = min(inicio + timedelta(days=rng.randint(0, 14)), fecha_ref)

    if condicion["clinicalStatus"] == "resolved":
        estado = "completed"
    else:
        estado = rng.choices(
            ["active", "on-hold", "stopped"], weights=[0.9, 0.05, 0.05], k=1
        )[0]

    prescripcion = {
        "resourceType": "MedicationRequest",
        "status": estado,
        "intent": "order",
        "farmaco_ref": elegido["drugid"],
        "nombre_farmaco": elegido["nombre"],
        "condicion_snomed_ref": diag["snomed"]["code"],
        "servicio": diag["perfil"]["servicio"],
        "dosis": dict(elegido["dosis"]),
        "fecha_inicio": fecha_inicio.isoformat(),
    }
    return prescripcion, elegido


def es_compatible(perfil, edad, genero):
    """Indica si una comorbilidad encaja con la edad y el sexo del paciente."""
    edad_min, edad_max = perfil["edad"]
    if not edad_min <= edad <= edad_max:
        return False
    if genero == "male" and perfil["prob_mujer"] >= 0.95:
        return False
    if genero == "female" and perfil["prob_mujer"] <= 0.05:
        return False
    return True


def generar_paciente(rng, numero, contexto, avisos):
    """Genera un paciente completo o devuelve None si no se le puede genotipar."""
    diagnosticos = contexto["diagnosticos"]
    perfiles = contexto["perfiles"]
    genes = contexto["genes"]
    fecha_ref = contexto["fecha_ref"]

    # 1. Diagnóstico principal, edad, sexo y población
    principal = elegir_ponderado(
        rng, [d["perfil"] for d in diagnosticos.values()], "peso_principal"
    )
    edad = rng.randint(*principal["edad"])
    genero = "female" if rng.random() < principal["prob_mujer"] else "male"
    nacimiento = restar_anios(fecha_ref, edad) - timedelta(days=rng.randint(0, 364))
    poblacion = elegir_ponderado(rng, contexto["poblaciones"], "peso")["poblacion"]

    # 2. Comorbilidades compatibles con la edad y el sexo
    num_extra = elegir_ponderado(rng, perfiles["num_comorbilidades"], "peso")["numero"]
    candidatos = [
        c
        for c in principal["comorbilidades"]
        if es_compatible(diagnosticos[c]["perfil"], edad, genero)
    ]
    rng.shuffle(candidatos)
    codigos = [principal["snomed"]] + candidatos[:num_extra]

    # 3. Condiciones y una prescripción por condición
    condiciones, prescripciones, genes_necesarios, usados = [], [], [], set()
    for codigo in codigos:
        diag = diagnosticos[codigo]
        condicion, inicio = crear_condicion(rng, diag, nacimiento, fecha_ref)
        prescripcion, elegido = crear_prescripcion(
            rng, diag, condicion, inicio, fecha_ref, usados
        )
        condiciones.append(condicion)
        if prescripcion is None:
            continue
        prescripciones.append(prescripcion)
        usados.add(elegido["drugid"])
        genes_necesarios.extend(elegido["genes"])

    # 4. Genotipos: genes del panel fijo y genes de nivel A de los fármacos recetados
    fechas_receta = [date.fromisoformat(p["fecha_inicio"]) for p in prescripciones]
    primera_receta = min(fechas_receta)
    if rng.random() < PROB_GENOTIPADO_PREVENTIVO:
        fecha_analisis = fecha_aleatoria(
            rng, max(nacimiento, primera_receta - timedelta(days=365)), primera_receta
        )
    else:
        fecha_analisis = fecha_aleatoria(
            rng, primera_receta, min(primera_receta + timedelta(days=30), fecha_ref)
        )

    genotipos = []
    for simbolo in dict.fromkeys(contexto["genes_panel"] + genes_necesarios):
        gen = genes.get(simbolo)
        if gen is None:
            avisos["gen_no_cargado"][simbolo] += 1
            continue
        resultados = sortear_diplotipo(rng, gen, poblacion)
        if not resultados:
            avisos["sin_diplotipo"][f"{simbolo} ({poblacion})"] += 1
            continue
        for diplotipo, fenotipo, prioridad in resultados:
            genotipos.append(
                {
                    "resourceType": "Observation",
                    "status": "final",
                    "gen_ref": gen["gen_ref"],
                    "simbolo_gen": simbolo,
                    "fecha_analisis": fecha_analisis.isoformat(),
                    "resultado": {
                        "diplotipo": diplotipo,
                        "fenotipo": fenotipo,
                        "prioridad_ehr": prioridad,
                    },
                }
            )

    if not genotipos:
        return None

    return {
        "_id": f"pac-{numero:04d}",
        "resourceType": "Patient",
        "active": True,
        "gender": genero,
        "birthDate": nacimiento.isoformat(),
        "poblacion": poblacion,
        "condiciones": condiciones,
        "genotipos": genotipos,
        "prescripciones": prescripciones,
    }


# ---------------------------------------------------------------------------
# Resumen y programa principal
# ---------------------------------------------------------------------------


def imprimir_resumen(pacientes, avisos):
    """Muestra la distribución de fenotipos, diagnósticos y fármacos generados."""
    fenotipos = defaultdict(Counter)
    diagnosticos = Counter()
    farmacos = Counter()
    for p in pacientes:
        for g in p["genotipos"]:
            fenotipos[g["simbolo_gen"]][g["resultado"]["fenotipo"]] += 1
        for c in p["condiciones"]:
            diagnosticos[c["code"]["text"]] += 1
        for r in p["prescripciones"]:
            farmacos[r["nombre_farmaco"]] += 1

    print("\nFenotipos por gen (porcentaje sobre los resultados de cada gen):")
    for simbolo in sorted(fenotipos):
        total = sum(fenotipos[simbolo].values())
        print(f"  {simbolo} ({total} resultados)")
        for fenotipo, n in fenotipos[simbolo].most_common():
            print(f"    - {fenotipo}: {n} ({100 * n / total:.1f} %)")

    print("\nDiagnósticos más frecuentes:")
    for nombre, n in diagnosticos.most_common(8):
        print(f"  - {nombre}: {n}")
    print("\nFármacos más prescritos:")
    for nombre, n in farmacos.most_common(8):
        print(f"  - {nombre}: {n}")

    if avisos["gen_no_cargado"]:
        print(
            "\nAVISO: genes necesarios que no están en farmacogenes (no genotipados):"
        )
        for simbolo, n in avisos["gen_no_cargado"].most_common():
            print(f"  - {simbolo}: {n} veces")
    if avisos["sin_diplotipo"]:
        print(
            "\nAVISO: genes sin frecuencias para la población o con diplotipos que "
            "no aparecen en su tabla CPIC:"
        )
        for clave, n in avisos["sin_diplotipo"].most_common():
            print(f"  - {clave}: {n} veces")


def main():
    """Carga las entradas, genera los pacientes, los valida y los guarda."""
    args = analizar_argumentos()
    rng = random.Random(args.semilla)

    try:
        print("1. Leyendo catálogos y contrato de datos...")
        perfiles = cargar_json(args.perfiles)
        catalogo = cargar_json(args.catalogo_diagnosticos)
        esquema = cargar_json(args.esquema)
        diagnosticos = preparar_diagnosticos(catalogo, perfiles)
        validador = Draft4Validator(convertir_bson_a_json_schema(esquema))
        print(f"   Perfiles clínicos: {len(diagnosticos)}")

        print("2. Leyendo farmacogenes...")
        if args.fichero_farmacogenes:
            documentos = cargar_json(args.fichero_farmacogenes)
            print(f"   Origen: fichero {args.fichero_farmacogenes} (modo prueba)")
        else:
            documentos = leer_farmacogenes_mongodb(args)
            print(f"   Origen: MongoDB {args.bd}.{args.coleccion_farmacogenes}")
        genes = preparar_genes(documentos)
        print(f"   Genes disponibles: {len(genes)} ({', '.join(sorted(genes))})")

        # Solo se usan poblaciones que tengan frecuencias en al menos un gen
        con_datos = {p for g in genes.values() for p in g["frecuencias"]}
        poblaciones = [
            p for p in perfiles["poblaciones"] if p["poblacion"] in con_datos
        ]
        descartadas = [
            p["poblacion"]
            for p in perfiles["poblaciones"]
            if p["poblacion"] not in con_datos
        ]
        if not poblaciones:
            raise ErrorGenerador(
                "ninguna población del catálogo tiene frecuencias en farmacogenes."
            )
        if descartadas:
            print(f"   AVISO: poblaciones sin frecuencias, se omiten: {descartadas}")

        if args.sin_validar_snomed:
            print("3. Validación en tx.fhir.org OMITIDA (--sin-validar-snomed).")
        else:
            print("3. Validando códigos SNOMED CT y CIE-10 en tx.fhir.org...")
            total = validar_terminologias(diagnosticos, args.timeout)
            print(f"   Códigos válidos y activos: {total}")

        print(f"4. Generando {args.n} pacientes (semilla {args.semilla})...")
        contexto = {
            "diagnosticos": diagnosticos,
            "perfiles": perfiles,
            "genes": genes,
            "genes_panel": [
                g.strip() for g in args.genes_panel.split(",") if g.strip()
            ],
            "poblaciones": poblaciones,
            "fecha_ref": args.fecha_referencia,
        }
        avisos = {"gen_no_cargado": Counter(), "sin_diplotipo": Counter()}
        pacientes, descartados = [], 0
        numero = args.primer_id
        while len(pacientes) < args.n:
            paciente = generar_paciente(rng, numero, contexto, avisos)
            if paciente is None:
                descartados += 1
                if descartados > args.n * 5:
                    raise ErrorGenerador(
                        "demasiados pacientes sin ningún genotipo; revisa que "
                        "farmacogenes tenga frecuencias y diplotipos."
                    )
                continue
            errores = sorted(validador.iter_errors(paciente), key=str)
            if errores:
                raise ErrorGenerador(
                    f"el paciente {paciente['_id']} no cumple el contrato: "
                    f"{errores[0].message} (en {list(errores[0].path)})"
                )
            pacientes.append(paciente)
            numero += 1

        args.salida.parent.mkdir(parents=True, exist_ok=True)
        args.salida.write_text(
            json.dumps(pacientes, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"   Pacientes válidos contra {args.esquema}: {len(pacientes)}")
        if descartados:
            print(f"   Pacientes descartados por no poder genotiparse: {descartados}")
        imprimir_resumen(pacientes, avisos)
        print(f"\nFichero guardado en: {args.salida}")
        return 0

    except ErrorGenerador as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
