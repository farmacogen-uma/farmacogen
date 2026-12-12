"""Transforma la descarga de CPIC/CIMA y valida la colección farmacos.

Entrada: salida de descargar_farmacos_cpic.py en data/raw/farmacos/.
Las exclusiones quedan registradas; no se inventan recomendaciones o identificadores.
Con --sin-cargar solo se trabaja en local, sin leer credenciales ni abrir MongoDB.

Uso habitual:
    python src/t1/cargar_farmacos.py
    python src/t1/cargar_farmacos.py --reemplazar
    python src/t1/cargar_farmacos.py --sin-cargar --salida-json data/raw/farmacos.json
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from bson import BSON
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
        default=Path("data/raw/farmacos"),
        help="Carpeta generada por descargar_farmacos_cpic.py (por defecto: data/raw/farmacos).",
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
    parser.add_argument(
        "--informe",
        type=Path,
        default=Path("data/raw/farmacos_informe.json"),
        help="Informe de conteos, exclusiones y procedencia.",
    )
    parser.add_argument(
        "--aceptar-exclusiones",
        action="store_true",
        help="Permite cargar en MongoDB el subconjunto válido tras revisar las exclusiones.",
    )
    return parser.parse_args()


def cargar_json(ruta: Path):
    """Lee un archivo JSON devolviendo errores descriptivos en caso de fallo."""
    if not ruta.exists():
        raise ErrorCarga(
            f"No se ha encontrado el archivo '{ruta}'. Revisa la descarga de datos."
        )
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ErrorCarga(f"El archivo '{ruta}' no contiene un JSON válido: {exc}")


def texto(valor):
    """Normaliza espacios de un texto de origen, sin sustituir información ausente."""
    return valor.strip() if isinstance(valor, str) else ""


def leer_tabla(carpeta, nombre):
    """Exige una lista de objetos para no aceptar descargas ausentes o erróneas."""
    filas = cargar_json(carpeta / f"{nombre}.json")
    if not isinstance(filas, list) or not all(isinstance(fila, dict) for fila in filas):
        raise ErrorCarga(f"{nombre}.json debe contener una lista de objetos.")
    return filas


def condiciones_cpic(rec, genes, informe):
    """Conserva conjuntamente los criterios de lookupkey y su tipo real.

    Una puntuación no disponible con fenotipo Indeterminate conserva ese
    fenotipo explícito: no se convierte en una regla sin restricciones.
    """
    clave = rec.get("lookupkey")
    if not isinstance(clave, dict) or not clave:
        raise ErrorCarga(f"Recomendación {rec.get('id')}: falta lookupkey.")
    condiciones = []
    for simbolo, original in sorted(clave.items()):
        valor = texto(original)
        fenotipo = texto((rec.get("phenotypes") or {}).get(simbolo))
        actividad = texto((rec.get("activityscore") or {}).get(simbolo))
        alelico = texto((rec.get("allelestatus") or {}).get(simbolo))
        if valor.lower() in {"", "n/a", "none"}:
            if fenotipo and fenotipo.lower() not in {"n/a", "none"}:
                valor, tipo = fenotipo, "fenotipo"
                informe["avisos"].append(
                    {
                        "id_cpic": rec["id"],
                        "simbolo_gen": simbolo,
                        "motivo": "Criterio no disponible: se conserva el fenotipo explícito de CPIC.",
                        "valor_original": original,
                        "fenotipo": fenotipo,
                    }
                )
            else:
                # Sin un criterio publicado no se crea un valor de relleno.
                informe["avisos"].append(
                    {
                        "id_cpic": rec["id"],
                        "simbolo_gen": simbolo,
                        "motivo": "CPIC no proporciona criterio para este gen; condición omitida.",
                        "valor_original": original,
                    }
                )
                continue
        elif valor == fenotipo:
            tipo = "fenotipo"
        elif valor == actividad:
            tipo = "actividad"
        elif alelico in {valor, simbolo + valor} or (
            valor == "No Result" and alelico == f"No {simbolo} Result"
        ):
            tipo = "estado_alelico"
        else:
            raise ErrorCarga(
                f"Recomendación {rec.get('id')}: criterio de {simbolo} sin tipo reconocido."
            )
        hgnc = texto(genes.get(simbolo, {}).get("hgncid"))
        if not re.fullmatch(r"HGNC:[0-9]+", hgnc):
            raise ErrorCarga(f"Recomendación {rec.get('id')}: falta HGNC de {simbolo}.")
        condiciones.append(
            {
                "gen_ref": hgnc,
                "simbolo_gen": simbolo,
                "tipo_criterio": tipo,
                "valor": valor,
            }
        )
    return condiciones


def normalizar_recomendaciones(recomendaciones, genes, guias, pares_validos, informe):
    """Separa reglas simples y condicionadas sin dividir las condiciones AND."""
    simples, condicionadas = defaultdict(list), defaultdict(list)
    farmacos_nivel_a = {drugid for drugid, _ in pares_validos}
    for rec in recomendaciones:
        if rec.get("drugid") not in farmacos_nivel_a:
            continue
        guia = guias.get(rec.get("guidelineid"), {})
        comun = {
            "poblacion": texto(rec.get("population")),
            "accion": texto(rec.get("drugrecommendation")),
            "clasificacion": texto(rec.get("classification")),
            "guia": {
                "id_cpic": guia.get("id"),
                "nombre": texto(guia.get("name")),
                "url": texto(guia.get("url")),
            },
        }
        if (
            not comun["poblacion"]
            or not comun["accion"]
            or comun["clasificacion"]
            not in {"Strong", "Moderate", "Optional", "No Recommendation"}
            or not guia.get("id")
            or not comun["guia"]["nombre"]
            or not re.match(r"^https?://", comun["guia"]["url"])
        ):
            informe["exclusiones"].append(
                {
                    "tipo": "recomendacion",
                    "id": rec.get("id"),
                    "motivo": "Faltan campos obligatorios o la clasificación original no está admitida por el contrato.",
                }
            )
            continue
        condiciones = condiciones_cpic(rec, genes, informe)
        if not condiciones:
            informe["exclusiones"].append(
                {
                    "tipo": "recomendacion",
                    "id": rec.get("id"),
                    "motivo": "No queda ningún criterio explícito; no se genera una recomendación universal.",
                }
            )
            continue
        implicaciones = rec.get("implications") or {}
        # Solo se considera simple si la clave original también era de un gen.
        # Omitir un criterio vacío de una regla conjunta no la convierte en simple.
        primera = condiciones[0]
        simbolo = primera["simbolo_gen"]
        implicacion = (
            texto(implicaciones.get(simbolo))
            if isinstance(implicaciones, dict)
            else texto(implicaciones)
        )
        if (
            len(rec["lookupkey"]) == 1
            and len(condiciones) == 1
            and primera["tipo_criterio"] in {"fenotipo", "estado_alelico"}
            and (rec["drugid"], simbolo) in pares_validos
            and implicacion
        ):
            normalizada = {
                "fenotipo": primera["valor"],
                "implicacion": implicacion,
                **comun,
            }
            simples[(rec["drugid"], simbolo)].append((normalizada, rec))
        else:
            normalizada = {"id_cpic": rec["id"], **comun, "condiciones": condiciones}
            if isinstance(implicaciones, dict):
                consolidada = "; ".join(
                    f"{gen}: {texto(valor)}"
                    for gen, valor in sorted(implicaciones.items())
                    if texto(valor)
                )
            else:
                consolidada = texto(implicaciones)
            if consolidada:
                normalizada["implicacion"] = consolidada
            condicionadas[rec["drugid"]].append((normalizada, rec))
    return simples, condicionadas


def transformar_farmacos(carpeta_entrada: Path, informe=None) -> list[dict]:
    """Cruza tablas reales y conserva solo información representable por el contrato.

    Aplica el contrato ampliado en la PR #82: estados explícitos, reglas simples
    y condiciones conjuntas. No convierte reglas AND en recomendaciones por gen.
    """
    if informe is None:
        informe = {}
    informe.update(
        {"exclusiones": [], "avisos": [], "trazabilidad_recomendaciones": []}
    )

    def excluir(tipo, identificador, motivo):
        informe["exclusiones"].append(
            {"tipo": tipo, "id": identificador, "motivo": motivo}
        )

    meta = cargar_json(carpeta_entrada / "metadatos.json")
    if not isinstance(meta, dict) or meta.get("completa") is not True:
        raise ErrorCarga(
            "La descarga no está completa. Ejecuta descargar_farmacos_cpic.py."
        )
    fecha = texto(meta.get("fecha_descarga"))
    try:
        date.fromisoformat(fecha)
    except ValueError as exc:
        raise ErrorCarga("La fecha de descarga no es válida.") from exc
    informe["descarga"] = meta
    pares = leer_tabla(carpeta_entrada, "pair_view")
    farmacos = {fila["drugid"]: fila for fila in leer_tabla(carpeta_entrada, "drug")}
    genes = {fila["symbol"]: fila for fila in leer_tabla(carpeta_entrada, "gene")}
    guias = {fila["id"]: fila for fila in leer_tabla(carpeta_entrada, "guideline")}
    recomendaciones = leer_tabla(carpeta_entrada, "recommendation")
    cima = cargar_json(carpeta_entrada / "cima_por_atc.json")
    if not isinstance(cima, dict):
        raise ErrorCarga("cima_por_atc.json debe ser un objeto por código ATC.")
    por_farmaco = defaultdict(list)
    por_gen_farmaco = defaultdict(list)
    for par in pares:
        if par.get("cpiclevel") == "A":
            por_farmaco[par.get("drugid")].append(par)
    if not por_farmaco:
        raise ErrorCarga("No hay pares de nivel A en la entrada.")
    pares_validos = {
        (pid, par.get("genesymbol"))
        for pid, filas in por_farmaco.items()
        for par in filas
    }
    por_gen_farmaco, por_farmaco_condicionadas = normalizar_recomendaciones(
        recomendaciones, genes, guias, pares_validos, informe
    )

    documentos = []
    ids_usados = set()
    for drugid, filas in sorted(por_farmaco.items()):
        origen = farmacos.get(drugid, {})
        rxnorm = texto(origen.get("rxnormid"))
        if not rxnorm and re.fullmatch(r"RxNorm:[0-9]+", str(drugid)):
            rxnorm = drugid.split(":", 1)[1]
        if rxnorm.startswith("RxNorm:"):
            rxnorm = rxnorm.split(":", 1)[1]
        codigos = list(
            dict.fromkeys(
                c
                for c in (origen.get("atcid") or [])
                if isinstance(c, str)
                and re.fullmatch(r"[A-Z][0-9]{2}[A-Z]{2}[0-9]{2}", c)
            )
        )
        nombre = texto(origen.get("name"))
        if not re.fullmatch(r"[0-9]+", rxnorm) or not nombre or not codigos:
            excluir(
                "farmaco",
                drugid,
                "Falta un RxNorm numérico, nombre o código ATC completo en drug.",
            )
            continue
        interacciones = []
        trazabilidad = []
        condicionadas = []
        ids_condicionadas = set()
        for normalizada, rec in por_farmaco_condicionadas[drugid]:
            if rec["id"] in ids_condicionadas:
                raise ErrorCarga(f"Recomendación CPIC repetida: {rec['id']}.")
            ids_condicionadas.add(rec["id"])
            condicionadas.append(normalizada)
            trazabilidad.append(
                {
                    "farmaco_ref": f"RxNorm:{rxnorm}",
                    "id_cpic": rec["id"],
                    "destino": "recomendaciones_condicionadas",
                    "version": rec.get("version"),
                    "comentarios": rec.get("comments"),
                    "lookupkey": rec["lookupkey"],
                }
            )
        for simbolo in sorted({par.get("genesymbol") for par in filas}):
            hgnc = texto(genes.get(simbolo, {}).get("hgncid"))
            candidatas = por_gen_farmaco[(drugid, simbolo)]
            if not re.fullmatch(r"HGNC:[0-9]+", hgnc):
                raise ErrorCarga(f"Falta HGNC numérico para {drugid}/{simbolo}.")
            unicas = {}
            for recomendacion, rec in candidatas:
                firma = json.dumps(recomendacion, sort_keys=True, ensure_ascii=False)
                unicas.setdefault(firma, recomendacion)
                trazabilidad.append(
                    {
                        "farmaco_ref": f"RxNorm:{rxnorm}",
                        "simbolo_gen": simbolo,
                        "destino": "interacciones_pgx.recomendaciones",
                        "id_cpic": rec["id"],
                        "version": rec.get("version"),
                        "comentarios": rec.get("comments"),
                        "lookupkey": rec["lookupkey"],
                    }
                )
            interaccion = {
                "gen_ref": hgnc,
                "simbolo_gen": simbolo,
                "nivel_cpic": "A",
                "estado_recomendaciones": "disponible",
                "recomendaciones": list(unicas.values()),
            }
            if not unicas:
                tiene_condicionadas = any(
                    simbolo in rec["lookupkey"]
                    for _, rec in por_farmaco_condicionadas[drugid]
                )
                if tiene_condicionadas:
                    interaccion["estado_recomendaciones"] = "solo_condicionadas"
                    interaccion["motivo_sin_recomendaciones"] = (
                        "Las reglas de CPIC para este par se conservan en "
                        "recomendaciones_condicionadas con todos sus criterios."
                    )
                else:
                    filas_originales = [
                        rec
                        for rec in recomendaciones
                        if rec.get("drugid") == drugid
                        and simbolo in (rec.get("lookupkey") or {})
                    ]
                    if filas_originales:
                        raise ErrorCarga(
                            f"{drugid}/{simbolo}: todas las reglas fueron excluidas; "
                            "no se puede declarar sin_tabla_cpic. Revisa las exclusiones."
                        )
                    interaccion["estado_recomendaciones"] = "sin_tabla_cpic"
                    interaccion["motivo_sin_recomendaciones"] = (
                        "No hay filas para este par en la tabla recommendation "
                        "de la descarga CPIC indicada en fuente. No implica ausencia de riesgo."
                    )
            interacciones.append(interaccion)
        codigo = codigos[0]
        if len(codigos) > 1:
            informe["avisos"].append(
                {
                    "farmaco": drugid,
                    "atc_conservado": codigo,
                    "atc_origen": codigos,
                    "motivo": "El contrato permite un solo ATC; se conserva el primero publicado por CPIC y CIMA se consulta por todos.",
                }
            )
        presentaciones = {}
        vtm = set()
        for atc in codigos:
            if atc not in cima or not isinstance(cima[atc], list):
                raise ErrorCarga(
                    f"Falta la descarga de CIMA para {atc}; no se puede asumir que no haya medicamentos."
                )
            for med in cima[atc]:
                if med.get("comerc") is not True:
                    continue
                vias = "; ".join(
                    texto(v.get("nombre"))
                    for v in med.get("viasAdministracion", [])
                    if texto(v.get("nombre"))
                )
                presentacion = {
                    "nregistro": texto(med.get("nregistro")),
                    "nombre": texto(med.get("nombre")),
                    "laboratorio": texto(med.get("labtitular")),
                    "via": vias,
                    "forma": texto((med.get("formaFarmaceutica") or {}).get("nombre")),
                }
                if not all(presentacion.values()):
                    excluir(
                        "medicamento_cima",
                        med.get("nregistro"),
                        "Faltan campos obligatorios del medicamento en CIMA.",
                    )
                    continue
                presentaciones[presentacion["nregistro"]] = presentacion
                codigo_vtm = str((med.get("vtm") or {}).get("id", ""))
                if re.fullmatch(r"[0-9]+", codigo_vtm):
                    vtm.add(codigo_vtm)
        identificadores = {}
        if re.fullmatch(r"DB[0-9]+", texto(origen.get("drugbankid"))):
            identificadores["drugbank"] = origen["drugbankid"]
        if texto(origen.get("clinpgxid")):
            identificadores["clinpgx"] = origen["clinpgxid"]
        if len(vtm) == 1:
            identificadores["snomed_vtm"] = next(iter(vtm))
        elif len(vtm) > 1:
            informe["avisos"].append(
                {
                    "farmaco": drugid,
                    "vtm_candidatos": sorted(vtm),
                    "motivo": "Varios VTM entre los medicamentos: no se asigna un identificador SNOMED único.",
                }
            )
        doc_id = f"RxNorm:{rxnorm}"
        if doc_id in ids_usados:
            raise ErrorCarga(
                f"Varias filas drug resuelven al mismo identificador {doc_id}; revisar antes de cargar."
            )
        ids_usados.add(doc_id)
        documentos.append(
            {
                "_id": doc_id,
                "nombre": nombre.lower(),
                "atc": {
                    "codigo": codigo,
                    "jerarquia": {
                        "grupo_anatomico": codigo[:1],
                        "subgrupo_terapeutico": codigo[:3],
                        "subgrupo_farmacologico": codigo[:4],
                        "subgrupo_quimico": codigo[:5],
                    },
                },
                "identificadores": identificadores,
                "interacciones_pgx": interacciones,
                "recomendaciones_condicionadas": condicionadas,
                "presentaciones_es": [
                    presentaciones[k] for k in sorted(presentaciones)
                ],
                "fuente": {
                    "nombre": "CPIC / CIMA AEMPS",
                    "url": "https://api.cpicpgx.org/v1/",
                    "fecha_descarga": fecha,
                },
            }
        )
        informe["trazabilidad_recomendaciones"].extend(trazabilidad)
    informe["resumen"] = {
        "pares_nivel_a": sum(len(v) for v in por_farmaco.values()),
        "farmacos_origen": len(por_farmaco),
        "farmacos_generados": len(documentos),
        "interacciones": sum(len(d["interacciones_pgx"]) for d in documentos),
        "recomendaciones": sum(
            len(i["recomendaciones"])
            for d in documentos
            for i in d["interacciones_pgx"]
        ),
        "recomendaciones_condicionadas": sum(
            len(d["recomendaciones_condicionadas"]) for d in documentos
        ),
        "estados_interacciones": {
            estado: sum(
                i["estado_recomendaciones"] == estado
                for d in documentos
                for i in d["interacciones_pgx"]
            )
            for estado in ("disponible", "solo_condicionadas", "sin_tabla_cpic")
        },
        "medicamentos_cima": sum(len(d["presentaciones_es"]) for d in documentos),
        "exclusiones": len(informe["exclusiones"]),
    }
    return documentos


def comprobar_cobertura(documentos, genes, farmacos_prescritos):
    """Exige referencias y símbolos coherentes antes de modificar MongoDB."""
    ids_farmacos = {doc["_id"] for doc in documentos}
    referencias = [
        (i["gen_ref"], i["simbolo_gen"])
        for doc in documentos
        for i in doc["interacciones_pgx"]
    ] + [
        (c["gen_ref"], c["simbolo_gen"])
        for doc in documentos
        for r in doc["recomendaciones_condicionadas"]
        for c in r["condiciones"]
    ]
    ausentes = sorted({ref for ref, _ in referencias} - genes.keys())
    if ausentes:
        raise ErrorCarga("Faltan genes en MongoDB: " + ", ".join(ausentes))
    discordantes = sorted(
        {ref for ref, simbolo in referencias if genes[ref] != simbolo}
    )
    if discordantes:
        raise ErrorCarga("Símbolos de genes discordantes: " + ", ".join(discordantes))
    faltan_farmacos = sorted(set(farmacos_prescritos) - ids_farmacos)
    if faltan_farmacos:
        raise ErrorCarga(
            "Hay fármacos prescritos que faltan en la carga: "
            + ", ".join(faltan_farmacos)
        )
    return len({ref for ref, _ in referencias}), len(set(farmacos_prescritos))


def cargar_en_mongodb(
    documentos: list[dict], esquema: dict, args
) -> tuple[int, list[str]]:
    """Crea la colección con $jsonSchema estricto, inserta los datos y genera índices."""
    ruta_env = Path(args.env)
    if not ruta_env.exists():
        raise ErrorCarga(
            f"No se ha encontrado '{ruta_env}'. Copia .env.example a .env."
        )

    load_dotenv(dotenv_path=ruta_env)
    uri = os.environ.get("MONGODB_URI", "").strip()
    if not uri:
        raise ErrorCarga(f"La variable MONGODB_URI está vacía en '{ruta_env}'.")

    cliente = None
    try:
        cliente = MongoClient(uri, serverSelectionTimeoutMS=args.timeout * 1000)
        bd = cliente[args.bd]

        existentes_colecciones = bd.list_collection_names()
        genes = {
            gen["_id"]: gen.get("simbolo")
            for gen in bd["farmacogenes"].find({}, {"_id": 1, "simbolo": 1})
        }
        prescritos = (
            bd["pacientes"].distinct("prescripciones.farmaco_ref")
            if "pacientes" in existentes_colecciones
            else []
        )
        numero_genes, numero_prescritos = comprobar_cobertura(
            documentos, genes, prescritos
        )
        print(
            f"   Cobertura previa: {numero_genes} genes enlazados y "
            f"{numero_prescritos} fármacos prescritos cubiertos."
        )

        if args.coleccion in existentes_colecciones:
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
        coleccion.create_index(
            [("interacciones_pgx.gen_ref", ASCENDING)], name="gen_ref_idx"
        )
        coleccion.create_index(
            [("recomendaciones_condicionadas.condiciones.gen_ref", ASCENDING)],
            name="condiciones_gen_ref_idx",
        )

        return coleccion.count_documents({}), sorted(coleccion.index_information())

    except OperationFailure as exc:
        raise ErrorCarga(
            f"MongoDB ha rechazado la operación (validador o permisos): {exc.details or exc}"
        )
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
        if args.timeout < 1:
            raise ErrorCarga("--timeout debe ser positivo.")
        print("1. Leyendo datos crudos y cargando esquema...")
        esquema = cargar_json(args.esquema)
        informe = {}
        documentos = transformar_farmacos(args.entrada, informe)
        args.informe.parent.mkdir(parents=True, exist_ok=True)
        args.informe.write_text(
            json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if not documentos:
            raise ErrorCarga(
                f"No se ha generado ningún documento válido. Revisa {args.informe}."
            )

        print(f"   Fármacos transformados: {len(documentos)}")

        print("2. Validando documentos contra el contrato $jsonSchema...")
        esquema_json = convertir_bson_a_json_schema(esquema)
        Draft4Validator.check_schema(esquema_json)
        validador = Draft4Validator(esquema_json)
        for doc in documentos:
            errores = list(validador.iter_errors(doc))
            if errores:
                detalle = "; ".join(
                    f"{'.'.join(map(str, error.absolute_path)) or '<raíz>'}: {error.message}"
                    for error in errores[:5]
                )
                raise ErrorCarga(
                    f"El fármaco {doc.get('_id')} no cumple el contrato: {detalle}"
                )
            if len(BSON.encode(doc)) > 16 * 1024 * 1024:
                raise ErrorCarga(f"{doc['_id']} supera el límite de 16 MiB de BSON.")

        print("   ✓ Todos los documentos son válidos.")

        if args.salida_json:
            args.salida_json.parent.mkdir(parents=True, exist_ok=True)
            args.salida_json.write_text(
                json.dumps(documentos, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(f"   Copia local guardada en {args.salida_json}")

        informe["validacion_local"] = {
            "documentos_validos": len(documentos),
            "errores": 0,
            "limite_bson_comprobado": True,
        }
        print(f"   Exclusiones: {len(informe['exclusiones'])}. Informe: {args.informe}")
        informe["carga_mongodb"] = "no ejecutada"
        args.informe.write_text(
            json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if args.sin_cargar:
            print("3. Carga en MongoDB OMITIDA (--sin-cargar).")
            return 0

        if informe["exclusiones"] and not args.aceptar_exclusiones:
            raise ErrorCarga(
                "Hay exclusiones. Revisa el informe antes de cargar y usa --aceptar-exclusiones solo si aceptas ese alcance."
            )

        print(f"3. Cargando en MongoDB Atlas ({args.bd}.{args.coleccion})...")
        total, indices = cargar_en_mongodb(documentos, esquema, args)
        informe["carga_mongodb"] = {
            "base": args.bd,
            "coleccion": args.coleccion,
            "documentos": total,
            "indices": indices,
        }
        args.informe.write_text(
            json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"   ✓ Documentos cargados con éxito: {total}")
        print(f"   ✓ Índices creados: {', '.join(indices)}")
        return 0

    except (ErrorCarga, OSError, KeyError) as exc:
        print(f"❌ Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
