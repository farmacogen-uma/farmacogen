"""Regresión de q1 sobre un MongoDB local aislado; nunca usa .env ni Atlas.

Ejecutar: python -m unittest discover -s tests -p test_q1.py -v
Requiere Q1_TEST_MONGODB_URI apuntando a localhost. Sin ella se omiten las
pruebas de base de datos. Cada ejecución crea y elimina su propia BD temporal.
"""

import copy
import importlib.util
import json
import os
import unittest
from pathlib import Path
from uuid import uuid4

from lxml import etree, html
from pymongo import MongoClient
from pymongo.uri_parser import parse_uri

ROOT = Path(__file__).resolve().parents[1]
PIPELINE = json.loads((ROOT / "consultas/q1.txt").read_text(encoding="utf-8"))[
    "pipeline"
]
HIGH = "Abnormal/Priority/High Risk"
LOW = "Normal/Routine/Low Risk"


def genotype(gen="HGNC:1", phenotype="Poor Metabolizer", priority=HIGH, status="final"):
    return {
        "gen_ref": gen,
        "simbolo_gen": gen,
        "status": status,
        "resultado": {
            "diplotipo": "*1/*2",
            "fenotipo": phenotype,
            "prioridad_ehr": priority,
        },
    }


def criterion(gen="HGNC:1", value="Poor Metabolizer", kind="fenotipo"):
    return {"gen_ref": gen, "simbolo_gen": gen, "tipo_criterio": kind, "valor": value}


def rule(conditions=None, population="general", classification="Strong"):
    return {
        "id_cpic": 7,
        "poblacion": population,
        "clasificacion": classification,
        "accion": "Texto de prueba, sin uso clinico.",
        "implicacion": "Implicacion de prueba.",
        "guia": {
            "id_cpic": 1,
            "nombre": "Guia de prueba",
            "url": "https://example.org/guia",
        },
        "condiciones": [criterion()] if conditions is None else conditions,
    }


def drug(conditional=False):
    r = rule()
    simple = {k: v for k, v in r.items() if k not in ("condiciones", "id_cpic")}
    simple["fenotipo"] = "Poor Metabolizer"
    return {
        "_id": "RxNorm:1",
        "nombre": "farmaco de prueba",
        "atc": {"codigo": "A01AA01"},
        "interacciones_pgx": [
            {
                "gen_ref": "HGNC:1",
                "simbolo_gen": "GEN1",
                "estado_recomendaciones": (
                    "solo_condicionadas" if conditional else "disponible"
                ),
                "recomendaciones": [] if conditional else [simple],
            }
        ],
        "recomendaciones_condicionadas": [r] if conditional else [],
    }


def patient(g=None):
    return {
        "_id": "pac-test",
        "active": True,
        "birthDate": "1990-01-01",
        "genotipos": [genotype()] if g is None else g,
        "condiciones": [
            {
                "code": {
                    "text": "Diagnostico de prueba",
                    "coding": [{"system": "http://snomed.info/sct", "code": "123"}],
                }
            }
        ],
        "prescripciones": [
            {
                "farmaco_ref": "RxNorm:1",
                "nombre_farmaco": "farmaco de prueba",
                "status": "active",
                "servicio": "Servicio de prueba",
                "condicion_snomed_ref": "123",
                "fecha_inicio": "2026-01-01",
                "dosis": {
                    "valor": 1,
                    "unidad": "unidad",
                    "frecuencia": "diaria",
                    "via": "oral",
                },
            }
        ],
    }


@unittest.skipUnless(
    os.environ.get("Q1_TEST_MONGODB_URI"),
    "Definir URI de MongoDB local para las pruebas",
)
class QueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        uri = os.environ["Q1_TEST_MONGODB_URI"]
        parsed = parse_uri(uri)
        if any(
            host not in ("localhost", "127.0.0.1", "::1")
            for host, _ in parsed["nodelist"]
        ):
            raise RuntimeError("Estas pruebas solo admiten MongoDB local, nunca Atlas")
        cls.client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        cls.client.admin.command("ping")
        cls.db = cls.client["q1_test_" + uuid4().hex]

    @classmethod
    def tearDownClass(cls):
        cls.client.drop_database(cls.db.name)
        cls.client.close()

    def setUp(self):
        for name in ("pacientes", "farmacos", "farmacogenes"):
            self.db[name].delete_many({})
        self.db.farmacogenes.insert_many(
            [
                {"_id": "HGNC:1", "simbolo": "GEN1", "nombre": "Gen 1"},
                {"_id": "HGNC:2", "simbolo": "GEN2", "nombre": "Gen 2"},
            ]
        )

    def run_query(self, p=None, d=None):
        self.db.pacientes.insert_one(patient() if p is None else p)
        if d is not False:
            self.db.farmacos.insert_one(drug() if d is None else d)
        return list(self.db.pacientes.aggregate(PIPELINE))

    def test_simple_high_priority(self):
        r = self.run_query()[0]
        self.assertEqual(r["estado"], "alerta")
        self.assertEqual(len(r["recomendaciones"]), 1)
        self.assertFalse(r["evaluacion_incompleta"])
        self.assertEqual(r["diagnostico"], "Diagnostico de prueba")

    def test_strong_is_not_severity(self):
        r = self.run_query(patient([genotype(priority=LOW)]))[0]
        self.assertEqual(r["estado"], "con_recomendacion")
        self.assertFalse(r["alerta"])

    def test_missing_result(self):
        r = self.run_query(patient([]))[0]
        self.assertEqual(r["estado"], "no_evaluado")
        self.assertEqual(r["recomendaciones"], [])

    def test_preliminary_excluded(self):
        self.assertEqual(
            self.run_query(patient([genotype(status="preliminary")]))[0]["estado"],
            "no_evaluado",
        )

    def test_missing_gene_catalog(self):
        self.db.farmacogenes.delete_one({"_id": "HGNC:1"})
        self.assertEqual(self.run_query()[0]["estado"], "no_evaluado")

    def test_missing_drug(self):
        self.assertIn(
            "Farmaco no encontrado en el catalogo",
            self.run_query(d=False)[0]["motivos"],
        )

    def test_no_cpic_table(self):
        d = drug()
        i = d["interacciones_pgx"][0]
        i.update(
            estado_recomendaciones="sin_tabla_cpic",
            recomendaciones=[],
            motivo_sin_recomendaciones="Sin tabla en descarga",
        )
        self.assertEqual(self.run_query(d=d)[0]["estado"], "no_evaluado")

    def test_all_conditions_required(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"].append(
            criterion("HGNC:2", "Normal Metabolizer")
        )
        p = patient([genotype(), genotype("HGNC:2", "Normal Metabolizer", LOW)])
        self.assertEqual(self.run_query(p, d)[0]["estado"], "alerta")

    def test_missing_second_condition(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"].append(
            criterion("HGNC:2", "Normal Metabolizer")
        )
        r = self.run_query(d=d)[0]
        self.assertEqual(r["estado"], "no_evaluado")
        self.assertEqual(r["recomendaciones"], [])

    def test_wrong_second_condition(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"].append(
            criterion("HGNC:2", "Normal Metabolizer")
        )
        r = self.run_query(
            patient([genotype(), genotype("HGNC:2", "Poor Metabolizer")]), d
        )[0]
        self.assertFalse(r["alerta"])
        self.assertEqual(r["total_reglas_no_evaluadas"], 0)

    def test_activity_unknown(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"] = [
            criterion(value="1.0", kind="actividad")
        ]
        r = self.run_query(d=d)[0]
        self.assertFalse(r["alerta"])
        self.assertEqual(r["total_reglas_no_evaluadas"], 1)

    def test_known_false_overrides_unknown_activity(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"] = [
            criterion(value="Normal Metabolizer"),
            criterion("HGNC:2", "1.0", "actividad"),
        ]
        r = self.run_query(d=d)[0]
        self.assertEqual(r["total_reglas_no_evaluadas"], 0)
        self.assertFalse(r["alerta"])

    def test_hla_does_not_take_first_result(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"] = [
            criterion(value="*15:02 positive", kind="estado_alelico")
        ]
        p = patient(
            [
                genotype(phenotype="*57:01 negative", priority=LOW),
                genotype(phenotype="*15:02 positive"),
            ]
        )
        self.assertEqual(self.run_query(p, d)[0]["estado"], "alerta")

    def test_hla_other_allele_is_not_negative(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"] = [
            criterion(value="*15:02 positive", kind="estado_alelico")
        ]
        r = self.run_query(
            patient([genotype(phenotype="*57:01 negative", priority=LOW)]), d
        )[0]
        self.assertEqual(r["total_reglas_no_evaluadas"], 1)
        self.assertFalse(r["alerta"])

    def test_hla_distinct_alleles_are_not_discordant_for_no_result_rule(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"] = [
            criterion(value="No Result", kind="estado_alelico")
        ]
        p = patient(
            [
                genotype(phenotype="*15:02 negative"),
                genotype(phenotype="*57:01 negative"),
            ]
        )
        r = self.run_query(p, d)[0]
        self.assertEqual(r["total_reglas_no_evaluadas"], 0)
        self.assertFalse(any("discordantes" in m for m in r["motivos"]))
        self.assertFalse(r["alerta"])

    def test_discordant_results(self):
        r = self.run_query(
            patient([genotype(), genotype(phenotype="Normal Metabolizer")])
        )[0]
        self.assertEqual(r["estado"], "no_evaluado")

    def test_unknown_is_not_wildcard(self):
        r = self.run_query(patient([genotype(phenotype="No Result")]))[0]
        self.assertEqual(r["estado"], "no_evaluado")
        self.assertEqual(r["recomendaciones"], [])

    def test_empty_conditions_not_universal(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["condiciones"] = []
        self.assertEqual(self.run_query(d=d)[0]["estado"], "no_evaluado")

    def test_clinical_context_pending(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["poblacion"] = "CBZ naive"
        r = self.run_query(d=d)[0]
        self.assertFalse(r["alerta"])
        self.assertEqual(len(r["candidatas_contexto"]), 1)

    def test_no_recommendation_is_not_alert(self):
        d = drug()
        d["interacciones_pgx"][0]["recomendaciones"][0][
            "clasificacion"
        ] = "No Recommendation"
        r = self.run_query(d=d)[0]
        self.assertFalse(r["alerta"])
        self.assertEqual(r["total_sin_recomendacion_cpic"], 1)

    def test_adult_population(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["poblacion"] = "adults"
        self.assertEqual(self.run_query(d=d)[0]["estado"], "alerta")

    def test_pediatric_rule_does_not_apply_to_adult(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["poblacion"] = "pediatrics"
        r = self.run_query(d=d)[0]
        self.assertEqual(r["total_reglas_no_evaluadas"], 0)
        self.assertFalse(r["alerta"])

    def test_child_population(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["poblacion"] = "pediatrics"
        p = patient()
        p["birthDate"] = "2020-01-01"
        self.assertEqual(self.run_query(p, d)[0]["estado"], "alerta")

    def test_child_weight_unknown(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["poblacion"] = "child >40kg_adult"
        p = patient()
        p["birthDate"] = "2020-01-01"
        self.assertEqual(self.run_query(p, d)[0]["estado"], "no_evaluado")

    def test_invalid_birth_date(self):
        d = drug(True)
        d["recomendaciones_condicionadas"][0]["poblacion"] = "adults"
        p = patient()
        p["birthDate"] = "invalid"
        r = self.run_query(p, d)[0]
        self.assertIsNone(r["edad"])
        self.assertEqual(r["estado"], "no_evaluado")

    def test_active_prescriptions_only_and_no_limit(self):
        p = patient()
        p["prescripciones"] = [copy.deepcopy(p["prescripciones"][0]) for _ in range(8)]
        p["prescripciones"][-1]["status"] = "stopped"
        self.assertEqual(len(self.run_query(p)), 7)

    def test_inactive_patient_excluded(self):
        p = patient()
        p["active"] = False
        self.assertEqual(self.run_query(p), [])

    def test_alert_and_incomplete_can_coexist(self):
        d = drug()
        d["recomendaciones_condicionadas"] = [
            rule([criterion("HGNC:2", "1", "actividad")])
        ]
        r = self.run_query(d=d)[0]
        self.assertTrue(r["alerta"])
        self.assertTrue(r["evaluacion_incompleta"])


class FormatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repo = Path(os.environ.get("FARMACOGEN_REPO", str(ROOT)))
        spec = importlib.util.spec_from_file_location(
            "t2", repo / "src/t2/ejecutar_consulta.py"
        )
        cls.t2 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.t2)

    def test_javi_script_accepts_query(self):
        collection, pipeline = self.t2.cargar_consulta(ROOT / "consultas/q1.txt")
        self.assertEqual(collection, "pacientes")
        self.assertEqual(pipeline, PIPELINE)
        self.assertFalse(
            any(
                "$out" in x or "$merge" in x or "$limit" in x or "$sort" in x
                for x in pipeline
            )
        )

    def test_sorting_in_html_without_database_sort(self):
        def row(pid, state, service, index=0):
            return {
                "paciente_id": pid,
                "estado": state,
                "servicio": service,
                "indice_prescripcion": index,
            }

        rows = [
            row("normal", "con_recomendacion", "A"),
            row("pendiente", "no_evaluado", "A"),
            row("alerta-z", "alerta", "Z"),
            row("alerta-a", "alerta", "A", 2),
            row("alerta-a", "alerta", "A", 1),
        ]
        output = self.t2.aplicar_xslt(self.t2.dict_to_xml(rows), ROOT / "xslt/q1.xsl")
        document = html.fromstring(output)
        self.assertEqual(
            document.xpath("//tbody/tr/td[1]/strong/text()"),
            ["alerta-a", "alerta-a", "alerta-z", "pendiente", "normal"],
        )

    def test_empty_view(self):
        output = self.t2.aplicar_xslt(self.t2.dict_to_xml([]), ROOT / "xslt/q1.xsl")
        document = html.fromstring(output)
        self.assertEqual(len(document.xpath("//tbody/tr")), 0)
        self.assertNotIn("hidden", document.get_element_by_id("vacio").attrib)

    def test_html_escapes_data_and_links(self):
        row = {
            "paciente_id": "<script>bad()</script>",
            "estado": "no_evaluado",
            "servicio": "Prueba",
            "motivos": ["<b>literal</b>"],
            "recomendaciones": [
                {"guia": {"nombre": "Guia", "url": "javascript:bad()"}}
            ],
        }
        output = self.t2.aplicar_xslt(self.t2.dict_to_xml([row]), ROOT / "xslt/q1.xsl")
        document = html.fromstring(output)
        self.assertEqual(len(document.xpath("//tbody/tr")), 1)
        self.assertFalse(document.xpath('//a[starts-with(@href,"javascript:")]'))
        self.assertIn("&lt;script&gt;bad()", output)


if __name__ == "__main__":
    unittest.main()
