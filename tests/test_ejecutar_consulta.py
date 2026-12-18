"""Pruebas unitarias para el script genérico de T2 (ejecutar_consulta.py)."""

import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from bson import ObjectId
from lxml import etree

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src" / "t2"))

import ejecutar_consulta


class TestEjecutarConsulta(unittest.TestCase):
    """Comprueba validación de consultas, conversión a XML, XSLT y errores."""

    def test_sanear_etiqueta_xml(self):
        self.assertEqual(ejecutar_consulta.sanear_etiqueta_xml("_id"), "id")
        self.assertEqual(
            ejecutar_consulta.sanear_etiqueta_xml("nombre completo"),
            "nombre_completo",
        )
        self.assertEqual(
            ejecutar_consulta.sanear_etiqueta_xml("123campo"), "campo_123campo"
        )
        self.assertEqual(
            ejecutar_consulta.sanear_etiqueta_xml("xml_version"),
            "campo_xml_version",
        )
        self.assertEqual(ejecutar_consulta.sanear_etiqueta_xml("___"), "campo")

    def test_limpiar_texto_xml_quita_caracteres_de_control(self):
        texto_sucio = "Hola\x00\x07 mundo\n\tfin"
        limpio = ejecutar_consulta.limpiar_texto_xml(texto_sucio)
        self.assertEqual(limpio, "Hola mundo\n\tfin")

    def test_dict_to_xml_tipos_especiales_y_listas(self):
        oid = ObjectId("65f1a2b3c4d5e6f7a8b9c0d1")
        fecha = datetime.datetime(2026, 12, 18, 10, 30, 0)
        datos = [
            {
                "_id": oid,
                "fecha": fecha,
                "activo": True,
                "vacio": None,
                "etiquetas": ["uno", "dos"],
                "nota": "Texto\x00 limpio",
            }
        ]

        raiz = ejecutar_consulta.dict_to_xml(datos)
        self.assertEqual(raiz.tag, "respuesta")
        item = raiz.find("item")
        self.assertIsNotNone(item)
        self.assertEqual(item.findtext("id"), str(oid))
        self.assertEqual(item.findtext("fecha"), "2026-12-18T10:30:00")
        self.assertEqual(item.findtext("activo"), "true")
        self.assertEqual(item.findtext("vacio"), "")
        self.assertEqual(item.findtext("nota"), "Texto limpio")

        etiquetas = []
        for elem in item.findall("etiquetas/item"):
            etiquetas.append(elem.text)
        self.assertEqual(etiquetas, ["uno", "dos"])

    def test_cargar_consulta_valida_y_errores(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)

            # Archivo inexistente
            with self.assertRaises(FileNotFoundError):
                ejecutar_consulta.cargar_consulta(carpeta / "no_existe.txt")

            # JSON inválido
            ruta_mal_json = carpeta / "mal.txt"
            ruta_mal_json.write_text("{no valido", encoding="utf-8")
            with self.assertRaises(ValueError):
                ejecutar_consulta.cargar_consulta(ruta_mal_json)

            # Falta coleccion
            ruta_sin_col = carpeta / "sin_col.txt"
            ruta_sin_col.write_text(
                json.dumps({"coleccion": "", "pipeline": []}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                ejecutar_consulta.cargar_consulta(ruta_sin_col)

            # Pipeline no es lista
            ruta_mal_pipe = carpeta / "mal_pipe.txt"
            ruta_mal_pipe.write_text(
                json.dumps({"coleccion": "libros", "pipeline": {}}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                ejecutar_consulta.cargar_consulta(ruta_mal_pipe)

            # Consulta válida genérica (ajena a FarmacoGen)
            ruta_ok = carpeta / "ok.txt"
            contenido = {
                "coleccion": "libros",
                "pipeline": [{"$match": {"anio": 2025}}],
            }
            ruta_ok.write_text(json.dumps(contenido), encoding="utf-8")
            coleccion, pipeline = ejecutar_consulta.cargar_consulta(ruta_ok)
            self.assertEqual(coleccion, "libros")
            self.assertEqual(pipeline, [{"$match": {"anio": 2025}}])

    def test_conectar_db_env_override_y_error_sin_uri(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            env_a = carpeta / "a.env"
            env_b = carpeta / "b.env"
            env_a.write_text(
                "MONGODB_URI=mongodb://servidor-a:27017/bd_a\n", encoding="utf-8"
            )
            env_b.write_text(
                "MONGODB_URI=mongodb://servidor-b:27017/bd_b\n", encoding="utf-8"
            )

            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError):
                    ejecutar_consulta.conectar_db(carpeta / "inexistente.env")

                with patch.object(ejecutar_consulta, "MongoClient") as mock_client:
                    instancia = MagicMock()
                    mock_client.return_value = instancia

                    ejecutar_consulta.conectar_db(env_a)
                    ejecutar_consulta.conectar_db(env_b)

                    self.assertEqual(
                        mock_client.call_args_list[0].args[0],
                        "mongodb://servidor-a:27017/bd_a",
                    )
                    self.assertEqual(
                        mock_client.call_args_list[1].args[0],
                        "mongodb://servidor-b:27017/bd_b",
                    )

    def test_flujo_generico_otra_bd_y_xslt(self):
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp)
            ruta_xslt = carpeta / "catalogo.xsl"
            ruta_xslt.write_text(
                """<?xml version="1.0" encoding="UTF-8"?>
<xsl:stylesheet version="1.0" xmlns:xsl="http://www.w3.org/1999/XSL/Transform">
  <xsl:output method="html" encoding="UTF-8"/>
  <xsl:template match="/">
    <html>
      <body>
        <h1>Catálogo genérico</h1>
        <ul>
          <xsl:for-each select="respuesta/item">
            <li><xsl:value-of select="titulo"/> (<xsl:value-of select="autor"/>)</li>
          </xsl:for-each>
        </ul>
      </body>
    </html>
  </xsl:template>
</xsl:stylesheet>
""",
                encoding="utf-8",
            )

            datos_genericos = [
                {
                    "_id": ObjectId("65f1a2b3c4d5e6f7a8b9c0d2"),
                    "titulo": "Libro A",
                    "autor": "Ana",
                },
                {
                    "_id": ObjectId("65f1a2b3c4d5e6f7a8b9c0d3"),
                    "titulo": "Libro B",
                    "autor": "Luis",
                },
            ]
            xml_doc = ejecutar_consulta.dict_to_xml(datos_genericos)
            ruta_xml = carpeta / "salida.xml"
            ejecutar_consulta.guardar_xml(xml_doc, ruta_xml)
            self.assertTrue(ruta_xml.is_file())
            parsed = etree.parse(str(ruta_xml))
            self.assertEqual(len(parsed.findall("item")), 2)

            html_texto = ejecutar_consulta.aplicar_xslt(xml_doc, ruta_xslt)
            ruta_html = carpeta / "salida.html"
            ejecutar_consulta.guardar_html(html_texto, ruta_html)
            contenido = ruta_html.read_text(encoding="utf-8")
            self.assertIn("Libro A (Ana)", contenido)
            self.assertIn("Libro B (Luis)", contenido)


if __name__ == "__main__":
    unittest.main()
