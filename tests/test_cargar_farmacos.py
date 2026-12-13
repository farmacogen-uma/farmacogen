"""Pruebas de regresión de la carga: contrato, ausencia de datos y modo local.

Los datos mínimos de estas pruebas son sintéticos y no son recomendaciones reales.
"""

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src" / "t1"))

import cargar_farmacos as carga
from jsonschema import Draft4Validator


class PruebasCarga(unittest.TestCase):
    def setUp(self):
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.carpeta = Path(self.temporal.name)
        self.tablas = {
            "metadatos": {"completa": True, "fecha_descarga": "2026-12-12"},
            "pair_view": [
                {"drugid": "RxNorm:123", "genesymbol": "GEN1", "cpiclevel": "A"}
            ],
            "drug": [
                {
                    "drugid": "RxNorm:123",
                    "rxnormid": "123",
                    "name": "Prueba",
                    "atcid": ["A01AA01"],
                }
            ],
            "gene": [{"symbol": "GEN1", "hgncid": "HGNC:123"}],
            "guideline": [
                {"id": 1, "name": "Guía de prueba", "url": "https://example.org/guia"}
            ],
            "recommendation": [
                {
                    "id": 1,
                    "guidelineid": 1,
                    "drugid": "RxNorm:123",
                    "lookupkey": {"GEN1": "Fenotipo de prueba"},
                    "phenotypes": {"GEN1": "Fenotipo de prueba"},
                    "implications": {"GEN1": "Implicación de prueba"},
                    "drugrecommendation": "Texto sintético de prueba",
                    "classification": "Strong",
                    "population": "Población de prueba",
                }
            ],
            "cima_por_atc": {"A01AA01": []},
        }
        self.guardar()

    def guardar(self):
        for nombre, datos in self.tablas.items():
            (self.carpeta / f"{nombre}.json").write_text(
                json.dumps(datos), encoding="utf-8"
            )

    def test_salida_cumple_el_contrato_real(self):
        documentos = carga.transformar_farmacos(self.carpeta)
        esquema = carga.cargar_json(RAIZ / "schemas" / "farmacos.json")
        validador = Draft4Validator(carga.convertir_bson_a_json_schema(esquema))
        self.assertEqual(len(documentos), 1)
        self.assertEqual(list(validador.iter_errors(documentos[0])), [])
        self.assertEqual(documentos[0]["interacciones_pgx"][0]["gen_ref"], "HGNC:123")

    def test_ausencia_de_archivo_no_se_interpreta_como_carga_vacia_valida(self):
        (self.carpeta / "pair_view.json").unlink()
        with self.assertRaises(carga.ErrorCarga):
            carga.transformar_farmacos(self.carpeta)

    def test_sin_recomendaciones_no_se_inventa_uso_estandar(self):
        self.tablas["recommendation"] = []
        self.guardar()
        informe = {}
        doc = carga.transformar_farmacos(self.carpeta, informe)[0]
        interaccion = doc["interacciones_pgx"][0]
        self.assertEqual(interaccion["estado_recomendaciones"], "sin_tabla_cpic")
        self.assertEqual(interaccion["recomendaciones"], [])
        self.assertTrue(interaccion["motivo_sin_recomendaciones"])
        self.assertEqual(doc["recomendaciones_condicionadas"], [])

    def test_condicion_de_dos_genes_no_se_separa(self):
        rec = self.tablas["recommendation"][0]
        rec["lookupkey"]["GEN2"] = "Segundo fenotipo"
        rec["phenotypes"]["GEN2"] = "Segundo fenotipo"
        self.tablas["gene"].append({"symbol": "GEN2", "hgncid": "HGNC:456"})
        self.guardar()
        doc = carga.transformar_farmacos(self.carpeta)[0]
        self.assertEqual(doc["interacciones_pgx"][0]["recomendaciones"], [])
        self.assertEqual(
            doc["interacciones_pgx"][0]["estado_recomendaciones"], "solo_condicionadas"
        )
        self.assertEqual(len(doc["recomendaciones_condicionadas"]), 1)
        condiciones = doc["recomendaciones_condicionadas"][0]["condiciones"]
        self.assertEqual({c["gen_ref"] for c in condiciones}, {"HGNC:123", "HGNC:456"})

    def test_activity_score_no_se_confunde_con_fenotipo(self):
        self.tablas["recommendation"][0]["lookupkey"]["GEN1"] = "1.5"
        self.tablas["recommendation"][0]["activityscore"] = {"GEN1": "1.5"}
        self.guardar()
        doc = carga.transformar_farmacos(self.carpeta)[0]
        self.assertEqual(doc["interacciones_pgx"][0]["recomendaciones"], [])
        condicion = doc["recomendaciones_condicionadas"][0]["condiciones"][0]
        self.assertEqual(condicion["tipo_criterio"], "actividad")
        self.assertEqual(condicion["valor"], "1.5")

    def test_implicacion_en_texto_publicada_por_cpic(self):
        self.tablas["recommendation"][0]["implications"] = "Implicación de prueba"
        self.guardar()
        documentos = carga.transformar_farmacos(self.carpeta)
        self.assertEqual(
            documentos[0]["interacciones_pgx"][0]["recomendaciones"][0]["implicacion"],
            "Implicación de prueba",
        )

    def test_clasificacion_ausente_no_se_convierte_en_strong(self):
        self.tablas["recommendation"][0]["classification"] = None
        self.guardar()
        with self.assertRaises(carga.ErrorCarga):
            carga.transformar_farmacos(self.carpeta)

    def test_cima_no_descargada_no_equivale_a_cero_presentaciones(self):
        self.tablas["cima_por_atc"] = {}
        self.guardar()
        with self.assertRaises(carga.ErrorCarga):
            carga.transformar_farmacos(self.carpeta)

    def test_hla_conserva_literal_de_pacientes_en_regla_simple(self):
        rec = self.tablas["recommendation"][0]
        rec["lookupkey"] = {"GEN1": "*57:01 positive"}
        rec["phenotypes"] = {}
        rec["allelestatus"] = {"GEN1": "GEN1*57:01 positive"}
        self.guardar()
        doc = carga.transformar_farmacos(self.carpeta)[0]
        self.assertEqual(doc["recomendaciones_condicionadas"], [])
        simple = doc["interacciones_pgx"][0]["recomendaciones"][0]
        self.assertEqual(simple["fenotipo"], "*57:01 positive")

    def test_no_result_es_una_condicion_y_no_un_comodin(self):
        rec = self.tablas["recommendation"][0]
        rec["lookupkey"]["GEN2"] = "No Result"
        rec["phenotypes"]["GEN2"] = "No Result"
        self.tablas["gene"].append({"symbol": "GEN2", "hgncid": "HGNC:456"})
        self.guardar()
        doc = carga.transformar_farmacos(self.carpeta)[0]
        condiciones = doc["recomendaciones_condicionadas"][0]["condiciones"]
        self.assertEqual(len(condiciones), 2)
        self.assertEqual(condiciones[1]["valor"], "No Result")

    def test_actividad_no_disponible_conserva_indeterminate_publicado(self):
        rec = self.tablas["recommendation"][0]
        rec["lookupkey"] = {"GEN1": "n/a"}
        rec["activityscore"] = {"GEN1": "n/a"}
        rec["phenotypes"] = {"GEN1": "Indeterminate"}
        self.guardar()
        doc = carga.transformar_farmacos(self.carpeta)[0]
        self.assertEqual(
            doc["interacciones_pgx"][0]["recomendaciones"][0]["fenotipo"],
            "Indeterminate",
        )

    def test_no_se_inventa_tipo_para_clave_desconocida(self):
        self.tablas["recommendation"][0]["lookupkey"] = {"GEN1": "desconocido"}
        self.guardar()
        with self.assertRaises(carga.ErrorCarga):
            carga.transformar_farmacos(self.carpeta)

    def test_no_se_acepta_regla_sin_ningun_criterio(self):
        rec = self.tablas["recommendation"][0]
        rec["lookupkey"] = {"GEN1": "n/a"}
        rec["phenotypes"] = {}
        self.guardar()
        with self.assertRaises(carga.ErrorCarga):
            carga.transformar_farmacos(self.carpeta)

    def test_cobertura_detecta_farmaco_prescrito_ausente(self):
        docs = carga.transformar_farmacos(self.carpeta)
        with self.assertRaisesRegex(carga.ErrorCarga, "prescritos"):
            carga.comprobar_cobertura(docs, {"HGNC:123": "GEN1"}, ["RxNorm:999"])

    def test_cobertura_incluye_genes_de_reglas_condicionadas(self):
        docs = carga.transformar_farmacos(self.carpeta)
        docs[0]["recomendaciones_condicionadas"] = [
            {"condiciones": [{"gen_ref": "HGNC:456", "simbolo_gen": "GEN2"}]}
        ]
        with self.assertRaisesRegex(carga.ErrorCarga, "HGNC:456"):
            carga.comprobar_cobertura(docs, {"HGNC:123": "GEN1"}, ["RxNorm:123"])

    def test_contrato_exige_motivo_si_no_hay_tabla(self):
        self.tablas["recommendation"] = []
        self.guardar()
        doc = carga.transformar_farmacos(self.carpeta)[0]
        esquema = carga.cargar_json(RAIZ / "schemas" / "farmacos.json")
        validador = Draft4Validator(carga.convertir_bson_a_json_schema(esquema))
        self.assertFalse(list(validador.iter_errors(doc)))
        del doc["interacciones_pgx"][0]["motivo_sin_recomendaciones"]
        self.assertTrue(list(validador.iter_errors(doc)))

    def test_carga_bloqueada_no_borra_la_coleccion_existente(self):
        docs = carga.transformar_farmacos(self.carpeta)
        env = self.carpeta / "prueba.env"
        env.write_text("", encoding="utf-8")
        args = SimpleNamespace(
            env=env, timeout=1, bd="pruebas", coleccion="farmacos", reemplazar=True
        )
        with (
            patch.object(carga, "MongoClient") as mongo,
            patch.object(carga, "load_dotenv"),
            patch.dict(carga.os.environ, {"MONGODB_URI": "mongodb://localhost:27017"}),
        ):
            bd = mongo.return_value.__getitem__.return_value
            bd.list_collection_names.return_value = [
                "farmacos",
                "farmacogenes",
                "pacientes",
            ]
            bd.__getitem__.return_value.find.return_value = [
                {"_id": "HGNC:123", "simbolo": "GEN1"}
            ]
            bd.__getitem__.return_value.distinct.return_value = ["RxNorm:999"]
            with self.assertRaisesRegex(carga.ErrorCarga, "prescritos"):
                carga.cargar_en_mongodb(docs, {}, args)
            bd.drop_collection.assert_not_called()
            bd.create_collection.assert_not_called()
            bd.__getitem__.return_value.insert_many.assert_not_called()

    def argumentos(self):
        return [
            "cargar_farmacos.py",
            "--entrada",
            str(self.carpeta),
            "--esquema",
            str(RAIZ / "schemas" / "farmacos.json"),
            "--salida-json",
            str(self.carpeta / "salida.json"),
            "--informe",
            str(self.carpeta / "informe.json"),
            "--sin-cargar",
        ]

    def test_cli_sin_cargar_no_lee_env_ni_abre_mongodb(self):
        with (
            patch.object(sys, "argv", self.argumentos()),
            patch.object(carga, "MongoClient") as mongo,
            patch.object(carga, "load_dotenv") as entorno,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(carga.main(), 0)
            mongo.assert_not_called()
            entorno.assert_not_called()
        informe = carga.cargar_json(self.carpeta / "informe.json")
        self.assertEqual(informe["carga_mongodb"], "no ejecutada")

    def test_error_de_validacion_muestra_ruta_y_no_attribute_error(self):
        documentos = carga.transformar_farmacos(self.carpeta)
        documentos[0]["_id"] = "ID incorrecto"
        stderr = io.StringIO()
        with (
            patch.object(sys, "argv", self.argumentos()),
            patch.object(carga, "transformar_farmacos", return_value=documentos),
            redirect_stdout(io.StringIO()),
            redirect_stderr(stderr),
        ):
            self.assertEqual(carga.main(), 1)
        self.assertIn("_id", stderr.getvalue())
        self.assertIn("no cumple el contrato", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
