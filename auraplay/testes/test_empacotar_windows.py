"""Pacote PC: add-on novo completo entra mesmo partindo do pacote anterior.

Rode: python3 auraplay/testes/test_empacotar_windows.py
"""
import importlib.util
import pathlib
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("empacotar_windows", RAIZ / "auraplay/empacotar_windows.py")
empacotar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(empacotar)


def gravar(base, rel, texto="x"):
    f = base / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(texto, encoding="utf-8")
    return f


class TestEmpacotarWindows(unittest.TestCase):
    def test_addon_novo_entra_e_definicao_nao_sobrescreve(self):
        with tempfile.TemporaryDirectory() as td:
            base, projeto = pathlib.Path(td) / "base", pathlib.Path(td) / "projeto"
            # Pacote anterior: sem o servico novo, com binario proprio.
            gravar(base, "AuraPlay.exe")
            gravar(base, "addons/service.auraplay.atualizador/addon.xml")
            gravar(base, "addons/kodi.binary.global.main/addon.xml", "binario-da-base")
            gravar(base, "system/addon-manifest.xml",
                   "<addons>\n  <addon>service.auraplay.atualizador</addon>\n</addons>\n")
            # Repositorio: servico novo completo + definicao sem codigo.
            gravar(projeto, "addons/service.auraplay.addons/addon.xml")
            gravar(projeto, "addons/service.auraplay.addons/atualizar_addons.py")
            gravar(projeto, "addons/kodi.binary.global.main/addon.xml", "definicao")

            arquivos, novos = empacotar.coletar_arquivos(base, projeto)

            self.assertEqual(novos, ["service.auraplay.addons"])
            self.assertIn("addons/service.auraplay.addons/addon.xml", arquivos)
            self.assertIn("addons/service.auraplay.addons/atualizar_addons.py", arquivos)
            self.assertEqual(
                arquivos["addons/kodi.binary.global.main/addon.xml"].read_text(encoding="utf-8"),
                "binario-da-base")
            manifesto = arquivos["system/addon-manifest.xml"]
            manifesto = manifesto.decode("utf-8") if isinstance(manifesto, bytes) else manifesto.read_text(encoding="utf-8")
            self.assertIn("<addon>service.auraplay.addons</addon>", manifesto)


if __name__ == "__main__":
    unittest.main(verbosity=2)
