"""Sem ideia do que assistir: sorteio leve e favoritos, sem Kodi.

python -m unittest discover -s auraplay/testes
"""
import importlib.util
import json
import pathlib
import re
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET

RAIZ = pathlib.Path(__file__).resolve().parents[2]
ADDON = RAIZ / "addons/plugin.video.auraplay.links"
sys.path.insert(0, str(ADDON / "resources/lib"))
import reconhecer as r  # noqa: E402
import sugerir as s  # noqa: E402


def item(nome, grupo, url=None):
    return {"nome": nome, "grupo": grupo, "url": url or "https://a/%s.mp4" % nome,
            "logo": "https://a/%s.png" % nome, "ajustes": {}}


CATALOGO = ([item("Canal %d" % i, "TV Aberta") for i in range(5)]
            + [item("Gospel %d" % i, "Filmes Gospel") for i in range(20)]
            + [item("Serie %d" % i, "Séries Comédia") for i in range(20)]
            + [item("gospel 0", "Filmes Família", "https://a/outro.mp4")])


class Sorteio(unittest.TestCase):
    def test_so_filmes_e_series(self):
        sorteados = s.sortear(CATALOGO, semente="x")
        self.assertEqual(len(sorteados), 12)
        self.assertTrue(all(x["grupo"].startswith(("Filmes", "Séries")) for x in sorteados))

    def test_doze_sem_repetir_titulo(self):
        for vez in range(30):
            nomes = [x["nome"].casefold() for x in s.sortear(CATALOGO, semente=vez)]
            self.assertEqual(len(nomes), len(set(nomes)), vez)

    def test_filtro_por_grupo(self):
        self.assertTrue(all(x["grupo"] == "Filmes Gospel"
                            for x in s.sortear(CATALOGO, "Filmes Gospel", semente=1)))
        self.assertTrue(all(x["grupo"].startswith("Séries")
                            for x in s.sortear(CATALOGO, "Séries", semente=1)))
        # Canal ao vivo nunca entra, nem pedindo o grupo dele.
        self.assertEqual(s.sortear(CATALOGO, "TV Aberta", semente=1), [])

    def test_pool_menor_que_doze(self):
        poucos = [item("Um", "Filmes Gospel"), item("Dois", "Filmes Gospel")]
        self.assertEqual({x["nome"] for x in s.sortear(poucos, semente=1)}, {"Um", "Dois"})

    def test_vez_muda_o_sorteio(self):
        a = [x["nome"] for x in s.sortear(CATALOGO, semente="vez-a")]
        b = [x["nome"] for x in s.sortear(CATALOGO, semente="vez-b")]
        self.assertNotEqual(a, b)


class Favoritos(unittest.TestCase):
    def test_guardar_listar_remover(self):
        favoritos, guardou = s.guardar_favorito([], CATALOGO[5])
        self.assertTrue(guardou)
        self.assertEqual([x["nome"] for x in favoritos], ["Gospel 0"])
        favoritos, removeu = s.remover_favorito(favoritos, CATALOGO[5]["url"])
        self.assertTrue(removeu)
        self.assertEqual(favoritos, [])

    def test_repetido_nao_duplica(self):
        favoritos, _ = s.guardar_favorito([], CATALOGO[5])
        de_novo, guardou = s.guardar_favorito(favoritos, CATALOGO[5])
        self.assertFalse(guardou)
        self.assertEqual(len(de_novo), 1)

    def test_remover_inexistente(self):
        favoritos, removeu = s.remover_favorito([], "https://a/nada.mp4")
        self.assertFalse(removeu)
        self.assertEqual(favoritos, [])


class CatalogoReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.itens = r.ler_lista((RAIZ / "auraplay/canais.m3u").read_text("utf-8"), "https://a/")

    def test_lista_intacta(self):
        self.assertEqual(len(self.itens), 246)
        self.assertEqual(len({x["grupo"] for x in self.itens}), 19)

    def test_pool_com_capa(self):
        pool = s.pool(self.itens)
        self.assertEqual(len(pool), 200)
        self.assertTrue(all(x["logo"] for x in pool))

    def test_cada_filtro_sorteia_doze(self):
        for rotulo, filtro in s.FILTROS:
            sorteados = s.sortear(self.itens, filtro, semente="prova")
            self.assertEqual(len(sorteados), 12, rotulo)
            self.assertTrue(all(x["grupo"] == filtro or x["grupo"].startswith(filtro)
                                for x in sorteados), rotulo)


class TelaInicial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = (RAIZ / "addons/skin.estuary/xml/Home.xml").read_text("utf-8")
        cls.arvore = ET.fromstring(cls.home)

    def test_xml_bem_formado(self):
        ET.parse(ADDON / "addon.xml")  # levanta se estiver quebrado

    def test_botao_sugerir_ao_lado_do_volume(self):
        botoes = {c.get("id"): c for c in self.arvore.iter("control") if c.get("type") == "button"}
        self.assertIn("12998", botoes)
        self.assertIn("12999", botoes)  # Volume continua
        onclick = botoes["12998"].findtext("onclick")
        self.assertEqual(onclick, "ActivateWindow(Videos,plugin://plugin.video.auraplay.links/?acao=sugerir,return)")
        self.assertIn("Sem ideia do que assistir?", botoes["12998"].findtext("label"))

    def test_ids_unicos(self):
        ids = [c.get("id") for c in self.arvore.iter("control") if c.get("id")]
        self.assertEqual(len(ids), len(set(ids)))

    def test_fileiras_leves_continuam(self):
        # Regressao 21.3.7: 24 fileiras com limite=15 e nada a mais na Home.
        self.assertEqual(self.home.count("acao=categoria&amp;limite=15"), 24)


class PluginComStubs(unittest.TestCase):
    """principal.py inteiro, com xbmc* de mentira: telas e favoritos."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.telas, cls.avisos = [], []

        class Tag:
            def __init__(self):
                self.valores = {}

            # So o que existe de verdade no programa: setGenre (sem s) passava aqui e quebrava no aparelho.
            existe = {n for a in ("Video", "Music") for n in re.findall(
                r"\b(set\w+)\(", (RAIZ / f"xbmc/interfaces/legacy/InfoTag{a}.h").read_text("utf-8"))}

            def __getattr__(self, nome):
                if nome not in self.existe:
                    raise AttributeError(nome)
                return lambda v: self.valores.__setitem__(nome, v)

        class ListItem:
            def __init__(self, rotulo=""):
                self.rotulo, self.rotulo2, self.menu = rotulo, "", []
                self.tag = Tag()

            def setArt(self, arte):
                self.arte = arte

            def setProperty(self, k, v):
                pass

            def setLabel2(self, v):
                self.rotulo2 = v

            def setMimeType(self, v):
                pass

            def setContentLookup(self, v):
                pass

            def getVideoInfoTag(self):
                return self.tag

            def getMusicInfoTag(self):
                return self.tag

            def addContextMenuItems(self, menu):
                self.menu = menu

        class Dialog:
            def notification(self, titulo, texto, icone=None):
                cls.avisos.append(texto)

            def ok(self, *a):
                pass

        xbmc = types.ModuleType("xbmc")
        xbmc.log = lambda *a: None
        xbmc.LOGERROR = xbmc.LOGWARNING = 0
        xbmc.getUserAgent = lambda: "teste"
        xbmc.getCondVisibility = lambda c: False
        xbmc.executebuiltin = lambda c: None
        xbmcaddon = types.ModuleType("xbmcaddon")
        xbmcaddon.Addon = lambda: types.SimpleNamespace(
            getAddonInfo=lambda k: cls.tmp.name if k == "profile" else str(ADDON))
        xbmcgui = types.ModuleType("xbmcgui")
        xbmcgui.ListItem, xbmcgui.Dialog = ListItem, Dialog
        xbmcgui.NOTIFICATION_INFO = 0
        xbmcgui.Window = lambda i: types.SimpleNamespace(setProperty=lambda k, v: None)
        xbmcplugin = types.ModuleType("xbmcplugin")
        xbmcplugin.SORT_METHOD_UNSORTED = xbmcplugin.SORT_METHOD_LABEL_IGNORE_THE = 0
        xbmcplugin.setPluginCategory = lambda h, t: cls.telas.append([t, []])
        xbmcplugin.addDirectoryItems = lambda h, itens, n: cls.telas[-1][1].extend(itens)
        xbmcplugin.addSortMethod = lambda h, m: None
        xbmcplugin.endOfDirectory = lambda h, **kw: None
        xbmcvfs = types.ModuleType("xbmcvfs")
        xbmcvfs.translatePath = lambda p: p
        for nome, modulo in (("xbmc", xbmc), ("xbmcaddon", xbmcaddon), ("xbmcgui", xbmcgui),
                             ("xbmcplugin", xbmcplugin), ("xbmcvfs", xbmcvfs)):
            sys.modules[nome] = modulo
        sys.path.insert(0, str(ADDON))
        argv = sys.argv
        sys.argv = ["plugin://plugin.video.auraplay.links/", "1", "?acao=guardados"]
        try:
            spec = importlib.util.spec_from_file_location("principal_teste", ADDON / "principal.py")
            cls.p = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.p)
        finally:
            sys.argv = argv
        cls.p.itens_oficiais = lambda: CATALOGO

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ultima_tela(self):
        titulo, linhas = self.telas[-1]
        return titulo, [(li.rotulo, li, pasta) for _, li, pasta in linhas]

    def test_tela_sugerir(self):
        self.p.sugerir_tela(vez="prova")
        titulo, linhas = self.ultima_tela()
        self.assertEqual(titulo, "Sem ideia do que assistir?")
        rotulos = [r for r, _, _ in linhas]
        self.assertEqual(rotulos[0], "Sortear outros 12")
        self.assertTrue(rotulos[1].startswith("Minha lista de favoritos ("))
        for rotulo_filtro, _grupo in s.FILTROS:
            self.assertIn("Só " + rotulo_filtro, rotulos)
        sugestoes = [(r, li) for r, li, pasta in linhas if not pasta]
        self.assertEqual(len(sugestoes), 12)
        for rotulo, li in sugestoes:
            self.assertTrue(li.rotulo2.startswith(("Filmes", "Séries")), rotulo)
            self.assertIn("Toque para assistir agora", li.tag.valores["setPlot"])
            self.assertEqual(li.menu[0][0], "Guardar nos favoritos")

    def test_tela_sugerir_filtrada(self):
        self.p.sugerir_tela("Séries Comédia", vez="prova")
        titulo, linhas = self.ultima_tela()
        self.assertIn("Séries Comédia", titulo)
        self.assertTrue(all(li.rotulo2 == "Séries Comédia"
                            for _, li, pasta in linhas if not pasta))

    def test_primeiro_item_de_links(self):
        self.p.inicio(False)
        _, linhas = self.ultima_tela()
        self.assertEqual(linhas[0][0], "Sem ideia do que assistir?")
        self.assertEqual(linhas[1][0], "Adicionar link")

    def test_favoritos_guardar_repetido_remover(self):
        url = CATALOGO[5]["url"]
        self.p.guardar_favorito_acao(url)
        self.p.guardar_favorito_acao(url)
        guardados = json.loads(pathlib.Path(self.p.FAVORITOS).read_text("utf-8"))
        self.assertEqual([x["nome"] for x in guardados], ["Gospel 0"])
        self.assertIn("Já está na sua lista de favoritos.", self.avisos)
        self.assertIn("Guardado em Favoritos › Filmes › Filmes Gospel.", self.avisos)
        self.p.favoritos_tela()
        titulo, linhas = self.ultima_tela()
        self.assertEqual(titulo, "Minha lista de favoritos")
        self.assertEqual([x[0] for x in linhas[1:]], ["Canais (0)", "Filmes (1)", "Séries (0)"])
        self.p.favoritos_tela("Filmes")
        self.assertEqual([x[0] for x in self.ultima_tela()[1]], ["Filmes Gospel (1)"])
        self.p.favoritos_tela("Filmes", "Filmes Gospel")
        titulo, linhas = self.ultima_tela()
        favoritos = [(r, li) for r, li, pasta in linhas if not pasta]
        self.assertEqual([r for r, _ in favoritos], ["Gospel 0"])
        self.assertEqual(favoritos[0][1].menu[0][0], "Remover dos favoritos")
        self.p.remover_favorito_acao(url)
        self.assertEqual(self.p.carregar_favoritos(), [])
        self.p.favoritos_tela()
        self.assertEqual([x[0] for x in self.ultima_tela()[1][1:]], ["Canais (0)", "Filmes (0)", "Séries (0)"])

    def test_cada_favorito_na_sua_pasta(self):
        self.assertEqual([s.secao(g) for g in ("TV Aberta", "Notícias", "Filmes Livres", "Séries de Guerra", "")],
                         ["Canais", "Canais", "Filmes", "Séries", ""])
        for nome, acao, grupo in (
                ("Canal 1", 'PlayMedia("https://a/Canal 1.mp4")', "TV Aberta"),
                ("Canal 2", 'PlayMedia("pvr://channels/tv/All channels@-1/9@55_1.pvr")', "TV Aberta"),
                ("x", 'PlayMedia("pvr://channels/tv/S%C3%A9ries Com%C3%A9dia@5/9@55_1.pvr")', "Séries Comédia"),
                ("Outro canal", 'PlayMedia("pvr://channels/tv/Tudo@-1/9@5_1.pvr")', "TV"),
                ("Radio", 'PlayMedia("pvr://channels/radio/Tudo@-1/9@5_1.pvr")', "Rádio"),
                ("Cat", 'ActivateWindow(10025,"plugin://plugin.video.auraplay.links/?acao=categoria&grupo=Filmes%20Gospel",return)', "Filmes Gospel"),
                ("Ajustes", "ActivateWindow(Settings)", "")):
            self.assertEqual(s.grupo_da_acao(nome, acao, CATALOGO), grupo, nome)

    def test_favoritos_defeituoso_nao_apaga(self):
        pathlib.Path(self.p.FAVORITOS).write_text("{quebrado", "utf-8")
        self.assertEqual(self.p.carregar_favoritos(), [])
        self.assertTrue(pathlib.Path(self.p.FAVORITOS + ".defeito").exists())

    def test_categoria_limite_e_ver_todos(self):
        # Regressao 21.3.7 na tela de categoria.
        self.p.categoria("Filmes Gospel", limite=15)
        _, linhas = self.ultima_tela()
        self.assertEqual(len(linhas), 16)
        self.assertEqual(linhas[-1][0], "Ver todos os 20")
        self.assertTrue(linhas[-1][2])


if __name__ == "__main__":
    unittest.main()
