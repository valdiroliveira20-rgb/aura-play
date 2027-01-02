"""Servico de playlist em todos os aparelhos e favoritos da pessoa intactos.

Rode: python3 auraplay/testes/test_playlist_favoritos.py
"""
import importlib.util
import pathlib
import tempfile
import unittest
import xml.etree.ElementTree as ET

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ID = "service.auraplay.playlist"


def modulo():
    spec = importlib.util.spec_from_file_location("playlist_teste", RAIZ / "addons" / ID / "playlist_manager.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class ServicoPlaylist(unittest.TestCase):
    def test_todo_servico_proprio_entra_no_android(self):
        lista = (RAIZ / "cmake/installdata/common/addons.txt").read_text("utf-8")
        manifesto = (RAIZ / "system/addon-manifest.xml").read_text("utf-8")
        proprios = [p.name for p in (RAIZ / "addons").glob("*.auraplay.*")]
        self.assertIn(ID, proprios)
        for nome in proprios:
            self.assertIn(f"addons/{nome}/*", lista)
            self.assertIn(f"<addon>{nome}</addon>", manifesto)

    def test_favoritos_reais_intactos(self):
        m = modulo()
        with tempfile.TemporaryDirectory() as d:
            c = pathlib.Path(d, "favourites.xml")
            bom = ('<favourites>\n<favourite name="A">PlayMedia("x")</favourite>\n'
                   '<favourite name="A de novo">PlayMedia("x")</favourite>\n</favourites>')
            c.write_text(bom, "utf-8")
            self.assertFalse(m.limpar_favoritos(str(c)))
            self.assertEqual(c.read_text("utf-8"), bom)  # nem regrava
            c.write_text(bom.replace("</favourites>", '<favourite name=""></favourite><favourite name="..">..</favourite></favourites>'), "utf-8")
            self.assertTrue(m.limpar_favoritos(str(c)))
            self.assertEqual([f.get("name") for f in ET.parse(c).getroot()], ["A", "A de novo"])

    def test_sem_arquivo_ou_quebrado_nao_mexe(self):
        m = modulo()
        with tempfile.TemporaryDirectory() as d:
            c = pathlib.Path(d, "favourites.xml")
            self.assertFalse(m.limpar_favoritos(str(c)))
            self.assertFalse(c.exists())
            c.write_text("<favourites><quebrado", "utf-8")
            self.assertFalse(m.limpar_favoritos(str(c)))
            self.assertEqual(c.read_text("utf-8"), "<favourites><quebrado")


if __name__ == "__main__":
    unittest.main(verbosity=2)
