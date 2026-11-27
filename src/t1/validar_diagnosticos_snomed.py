"""Valida los diagnósticos SNOMED CT y CIE-10 contra tx.fhir.org y los cruza con CPIC."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import requests

URL_FHIR_LOOKUP = "https://tx.fhir.org/r4/CodeSystem/$lookup"
URL_CPIC_PAIR = "https://api.cpicpgx.org/v1/pair_view"
URL_CPIC_DRUG = "https://api.cpicpgx.org/v1/drug"

SISTEMA_SNOMED = "http://snomed.info/sct"
SISTEMA_CIE10 = "http://hl7.org/fhir/sid/icd-10"

# Lista inicial de 18 diagnósticos candidatos vinculados a fármacos CPIC de nivel A
DIAGNOSTICOS_CANDIDATOS = [
    {
        "id": 1,
        "nombre_es": "Infarto agudo de miocardio",
        "area": "Cardiología",
        "snomed_code": "22298006",
        "cie10_code": "I21",
        "farmacos_cpic": ["clopidogrel"],
    },
    {
        "id": 2,
        "nombre_es": "Fibrilación auricular",
        "area": "Cardiología",
        "snomed_code": "49436004",
        "cie10_code": "I48",
        "farmacos_cpic": ["warfarin"],
    },
    {
        "id": 3,
        "nombre_es": "Trombosis venosa profunda",
        "area": "Medicina Interna / Vascular",
        "snomed_code": "128053003",
        "cie10_code": "I80.2",
        "farmacos_cpic": ["warfarin"],
    },
    {
        "id": 4,
        "nombre_es": "Hipercolesterolemia",
        "area": "Medicina Interna / Cardiología",
        "snomed_code": "13644009",
        "cie10_code": "E78.0",
        "farmacos_cpic": ["simvastatin", "atorvastatin", "rosuvastatin"],
    },
    {
        "id": 5,
        "nombre_es": "Enfermedad por reflujo gastroesofágico",
        "area": "Aparato Digestivo",
        "snomed_code": "235595009",
        "cie10_code": "K21",
        "farmacos_cpic": ["omeprazole", "pantoprazole", "lansoprazole"],
    },
    {
        "id": 6,
        "nombre_es": "Trastorno depresivo mayor",
        "area": "Psiquiatría",
        "snomed_code": "370143000",
        "cie10_code": "F32",
        "farmacos_cpic": ["sertraline", "citalopram", "escitalopram", "amitriptyline"],
    },
    {
        "id": 7,
        "nombre_es": "Dolor agudo postoperatorio",
        "area": "Cirugía / Anestesia",
        "snomed_code": "213299007",
        "cie10_code": "R52.0",
        "farmacos_cpic": ["codeine", "tramadol"],
    },
    {
        "id": 8,
        "nombre_es": "Artrosis (osteoartritis)",
        "area": "Reumatología / Traumatología",
        "snomed_code": "396275006",
        "cie10_code": "M19.9",
        "farmacos_cpic": ["celecoxib", "ibuprofen", "meloxicam"],
    },
    {
        "id": 9,
        "nombre_es": "Cáncer colorrectal",
        "area": "Oncología",
        "snomed_code": "363406005",
        "cie10_code": "C18",
        "farmacos_cpic": ["fluorouracil", "capecitabine"],
    },
    {
        "id": 10,
        "nombre_es": "Cáncer de mama",
        "area": "Oncología",
        "snomed_code": "254837009",
        "cie10_code": "C50",
        "farmacos_cpic": ["tamoxifen", "capecitabine"],
    },
    {
        "id": 11,
        "nombre_es": "Leucemia linfoblástica aguda",
        "area": "Hematología",
        "snomed_code": "91857003",
        "cie10_code": "C91.0",
        "farmacos_cpic": ["mercaptopurine", "thioguanine"],
    },
    {
        "id": 12,
        "nombre_es": "Enfermedad de Crohn",
        "area": "Aparato Digestivo",
        "snomed_code": "34000006",
        "cie10_code": "K50",
        "farmacos_cpic": ["azathioprine"],
    },
    {
        "id": 13,
        "nombre_es": "Gota",
        "area": "Reumatología",
        "snomed_code": "90560007",
        "cie10_code": "M10",
        "farmacos_cpic": ["allopurinol"],
    },
    {
        "id": 14,
        "nombre_es": "Epilepsia",
        "area": "Neurología",
        "snomed_code": "84757009",
        "cie10_code": "G40",
        "farmacos_cpic": ["phenytoin", "carbamazepine", "oxcarbazepine"],
    },
    {
        "id": 15,
        "nombre_es": "Estado postrasplante renal",
        "area": "Nefrología / Trasplantes",
        "snomed_code": "737295003",
        "cie10_code": "Z94.0",
        "farmacos_cpic": ["tacrolimus"],
    },
    {
        "id": 16,
        "nombre_es": "Infección por VIH",
        "area": "Enfermedades Infecciosas",
        "snomed_code": "86406008",
        "cie10_code": "B20",
        "farmacos_cpic": ["abacavir", "efavirenz", "atazanavir"],
    },
    {
        "id": 17,
        "nombre_es": "Náuseas y vómitos por quimioterapia",
        "area": "Oncología",
        "snomed_code": "16932000",
        "cie10_code": "R11",
        "farmacos_cpic": ["ondansetron"],
    },
    {
        "id": 18,
        "nombre_es": "Aspergilosis invasiva",
        "area": "Enfermedades Infecciosas",
        "snomed_code": "65553006",
        "cie10_code": "B44",
        "farmacos_cpic": ["voriconazole"],
    },
]


def consultar_codigo_fhir(sistema, codigo, timeout):
    """Consulta un código en tx.fhir.org mediante CodeSystem/$lookup."""
    parametros = {
        "system": sistema,
        "code": codigo,
        "_format": "json",
    }
    cabeceras = {"Accept": "application/fhir+json"}

    try:
        respuesta = requests.get(
            URL_FHIR_LOOKUP,
            params=parametros,
            headers=cabeceras,
            timeout=timeout,
        )
    except requests.RequestException as error:
        return {
            "valido": False,
            "display": None,
            "version": None,
            "inactivo": None,
            "error": str(error),
        }

    if respuesta.status_code != 200:
        return {
            "valido": False,
            "display": None,
            "version": None,
            "inactivo": None,
            "error": f"HTTP {respuesta.status_code}",
        }

    datos = respuesta.json()
    display = None
    version = None
    inactivo = False

    lista_parametros = datos.get("parameter", [])
    for item in lista_parametros:
        nombre_param = item.get("name")
        if nombre_param == "display":
            display = item.get("valueString")
        elif nombre_param == "version":
            version = item.get("valueString")
        elif nombre_param == "property":
            subpartes = item.get("part", [])
            es_prop_inactive = False
            valor_bool = False
            for sub in subpartes:
                if sub.get("name") == "code" and sub.get("valueCode") == "inactive":
                    es_prop_inactive = True
                if sub.get("name") == "value":
                    valor_bool = bool(sub.get("valueBoolean", False))
            if es_prop_inactive:
                inactivo = valor_bool

    return {
        "valido": display is not None,
        "display": display,
        "version": version,
        "inactivo": inactivo,
        "error": None if display is not None else "Respuesta sin campo display",
    }


def cargar_indice_cpic(timeout):
    """Descarga pares nivel A y catálogo de fármacos de la API de CPIC."""
    try:
        resp_pares = requests.get(
            URL_CPIC_PAIR,
            params={"cpiclevel": "eq.A"},
            timeout=timeout,
        )
        resp_pares.raise_for_status()
        pares = resp_pares.json()

        resp_farmacos = requests.get(URL_CPIC_DRUG, timeout=timeout)
        resp_farmacos.raise_for_status()
        farmacos = resp_farmacos.json()
    except requests.RequestException as error:
        print(f"Error al consultar la API de CPIC: {error}", file=sys.stderr)
        sys.exit(1)

    drugid_por_nombre = {}
    for f in farmacos:
        nombre = str(f.get("name", "")).strip().lower()
        drugid = f.get("drugid")
        if nombre and drugid:
            drugid_por_nombre[nombre] = drugid

    genes_por_farmaco = {}
    for par in pares:
        nombre = str(par.get("drugname", "")).strip().lower()
        gen = par.get("genesymbol")
        drugid = par.get("drugid")
        if nombre and drugid and nombre not in drugid_por_nombre:
            drugid_por_nombre[nombre] = drugid
        if nombre and gen:
            if nombre not in genes_por_farmaco:
                genes_por_farmaco[nombre] = []
            if gen not in genes_por_farmaco[nombre]:
                genes_por_farmaco[nombre].append(gen)

    return drugid_por_nombre, genes_por_farmaco


def escribir_markdown(ruta_md, catalogo, fecha_hoy):
    """Genera una tabla Markdown legible con los diagnósticos validados."""
    lineas = [
        "# Catálogo de diagnósticos SNOMED CT y CIE-10 (colección pacientes)",
        "",
        f"Fecha de validación automática: {fecha_hoy}",
        "",
        "Fuentes consultadas:",
        f"- Servidor FHIR R4: {URL_FHIR_LOOKUP}",
        f"- API de CPIC (nivel A): {URL_CPIC_PAIR}",
        "",
        "| N.º | Diagnóstico (español) | SNOMED CT | Display oficial (tx.fhir.org) | CIE-10 | Fármacos CPIC nivel A (RxNorm) | Genes |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    for d in catalogo:
        farmacos_texto = []
        genes_unicos = []
        for f in d["farmacos"]:
            etiqueta = f"{f['nombre']} ({f['drugid']})"
            farmacos_texto.append(etiqueta)
            for gen in f["genes_nivel_a"]:
                if gen not in genes_unicos:
                    genes_unicos.append(gen)

        snomed = d["snomed"]
        cie10 = d["cie10"]
        display_snomed = snomed["display"] if snomed["display"] else "NO VALIDADO"
        fila = (
            f"| {d['id']} | {d['nombre_es']} | `{snomed['code']}` | "
            f"{display_snomed} | `{cie10['code']}` | "
            f"{', '.join(farmacos_texto)} | {', '.join(genes_unicos)} |"
        )
        lineas.append(fila)

    ruta_md.parent.mkdir(parents=True, exist_ok=True)
    ruta_md.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def analizar_argumentos():
    """Define los argumentos de línea de comandos del script."""
    parser = argparse.ArgumentParser(
        description=(
            "Valida la lista de diagnósticos SNOMED CT y CIE-10 contra tx.fhir.org "
            "y verifica los fármacos asociados contra la API de CPIC."
        )
    )
    parser.add_argument(
        "--salida-json",
        type=Path,
        default=Path("docs/catalogo_diagnosticos.json"),
        help="Ruta del fichero JSON de salida con los diagnósticos validados.",
    )
    parser.add_argument(
        "--salida-md",
        type=Path,
        default=Path("docs/T1_diagnosticos_snomed.md"),
        help="Ruta del fichero Markdown de salida con la tabla resumen.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=20,
        help="Tiempo máximo de espera por petición HTTP en segundos.",
    )
    return parser.parse_args()


def main():
    """Punto de entrada principal del script de validación."""
    args = analizar_argumentos()
    fecha_hoy = date.today().isoformat()

    print("1. Consultando fármacos y pares de nivel A en la API de CPIC...")
    drugid_por_nombre, genes_por_farmaco = cargar_indice_cpic(args.timeout)
    print(f"   Fármacos cargados de CPIC: {len(drugid_por_nombre)}")
    print(f"   Fármacos con al menos un par nivel A: {len(genes_por_farmaco)}")
    print("")
    print("2. Validando los 18 diagnósticos en tx.fhir.org...")

    catalogo_validado = []
    errores_snomed = 0
    errores_cpic = 0

    for item in DIAGNOSTICOS_CANDIDATOS:
        res_snomed = consultar_codigo_fhir(
            SISTEMA_SNOMED, item["snomed_code"], args.timeout
        )
        res_cie10 = consultar_codigo_fhir(
            SISTEMA_CIE10, item["cie10_code"], args.timeout
        )

        if not res_snomed["valido"] or res_snomed["inactivo"]:
            errores_snomed += 1

        lista_farmacos = []
        for nombre_farmaco in item["farmacos_cpic"]:
            clave = nombre_farmaco.lower()
            drugid = drugid_por_nombre.get(clave)
            genes = genes_por_farmaco.get(clave, [])
            if not drugid or not genes:
                errores_cpic += 1
            lista_farmacos.append(
                {
                    "nombre": nombre_farmaco,
                    "drugid": drugid,
                    "genes_nivel_a": genes,
                }
            )

        estado_snomed = (
            "OK" if res_snomed["valido"] and not res_snomed["inactivo"] else "REVISAR"
        )
        estado_cie10 = "OK" if res_cie10["valido"] else "SIN_LOOKUP"

        print(
            f"[{item['id']:02d}] {item['nombre_es']} | "
            f"SNOMED {item['snomed_code']} ({estado_snomed}): {res_snomed['display']} | "
            f"CIE-10 {item['cie10_code']} ({estado_cie10}): {res_cie10['display']}"
        )
        for f in lista_farmacos:
            estado_f = "OK" if f["drugid"] and f["genes_nivel_a"] else "NO_NIVEL_A"
            print(
                f"     - {f['nombre']} ({estado_f}): "
                f"id={f['drugid']}, genes={f['genes_nivel_a']}"
            )

        registro = {
            "id": item["id"],
            "nombre_es": item["nombre_es"],
            "area": item["area"],
            "snomed": {
                "system": SISTEMA_SNOMED,
                "code": item["snomed_code"],
                "display": res_snomed["display"],
                "version": res_snomed["version"],
                "inactivo": res_snomed["inactivo"],
                "valido_tx_fhir": res_snomed["valido"],
            },
            "cie10": {
                "system": SISTEMA_CIE10,
                "code": item["cie10_code"],
                "display": res_cie10["display"],
                "valido_tx_fhir": res_cie10["valido"],
            },
            "farmacos": lista_farmacos,
        }
        catalogo_validado.append(registro)

    salida_final = {
        "fecha_validacion": fecha_hoy,
        "fuentes": {
            "fhir_lookup": URL_FHIR_LOOKUP,
            "cpic_pair_view": URL_CPIC_PAIR,
            "cpic_drug": URL_CPIC_DRUG,
        },
        "diagnosticos": catalogo_validado,
    }

    args.salida_json.parent.mkdir(parents=True, exist_ok=True)
    args.salida_json.write_text(
        json.dumps(salida_final, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    escribir_markdown(args.salida_md, catalogo_validado, fecha_hoy)

    print("")
    print(f"Resumen: errores SNOMED = {errores_snomed}, avisos CPIC = {errores_cpic}")
    print(f"JSON guardado en: {args.salida_json}")
    print(f"Tabla Markdown guardada en: {args.salida_md}")


if __name__ == "__main__":
    main()
