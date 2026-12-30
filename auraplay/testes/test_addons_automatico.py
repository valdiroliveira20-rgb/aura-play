"""Add-ons atualizam sozinhos em todos os aparelhos, sem sobrescrever os proprios.

Rode: python3 auraplay/testes/test_addons_automatico.py
"""
import pathlib
import unittest
import xml.etree.ElementTree as ET

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SERVICO = RAIZ / "addons/service.auraplay.addons"


def ler(caminho):
    return (RAIZ / caminho).read_text(encoding="utf-8")


class TestAddonsAutomatico(unittest.TestCase):
    def test_servico_existe_e_eh_de_todos_os_aparelhos(self):
        addon = ET.parse(SERVICO / "addon.xml").getroot()
        self.assertEqual(addon.get("id"), "service.auraplay.addons")
        extensao = addon.find("extension[@point='xbmc.service']")
        self.assertIsNotNone(extensao)
        self.assertTrue((SERVICO / extensao.get("library")).exists())
        plataforma = addon.find("extension[@point='xbmc.addon.metadata']/platform")
        self.assertEqual(plataforma.text, "all")

    def test_servico_liga_automatico_e_confere_repositorios(self):
        codigo = (SERVICO / "atualizar_addons.py").read_text(encoding="utf-8")
        self.assertIn('"general.addonupdates", LIGADO', codigo)
        self.assertIn("LIGADO = 0", codigo)  # AUTO_UPDATES_ON, nunca 2 (never)
        self.assertIn("UpdateAddonRepos", codigo)
        self.assertIn("waitForAbort", codigo)  # nao trava a abertura

    def test_servico_entra_no_android_e_no_pc(self):
        self.assertIn("<addon>service.auraplay.addons</addon>",
                      ler("system/addon-manifest.xml"))
        self.assertIn("addons/service.auraplay.addons/*",
                      ler("cmake/installdata/common/addons.txt"))
        self.assertIn('addons/service.auraplay.addons"',
                      ler("auraplay/montar_windows.py"))

    def test_proprios_protegidos_da_sobrescrita(self):
        regras = ler("xbmc/addons/AddonUpdateRules.cpp")
        for addon_id in ("skin.estuary", "resource.language.pt_br",
                         "plugin.video.auraplay.links", "service.auraplay.addons",
                         "service.auraplay.atualizador", "pvr.iptvsimple",
                         "inputstream.adaptive"):
            self.assertIn(f'"{addon_id}"', regras)


if __name__ == "__main__":
    unittest.main(verbosity=2)
