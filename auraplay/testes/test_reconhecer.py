"""python -m unittest discover -s auraplay/testes"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "addons/plugin.video.auraplay.links/resources/lib"))
import reconhecer as r  # noqa: E402


class Endereco(unittest.TestCase):
    def test_arruma(self):
        for entra, sai in {
            "site.com/v.mp4": "https://site.com/v.mp4",
            "https://https://site.com/a": "https://site.com/a",
            "https://http://site.com/a": "http://site.com/a",
            " HTTPS://Site.com/a b ": "https://Site.com/ab",
            "https://rtmp://s.com/live": "rtmp://s.com/live",
            "https://site.com/ver?u=https://outro.com/x": "https://site.com/ver?u=https://outro.com/x",
            "https://10.0.0.2:8080/l.m3u": "https://10.0.0.2:8080/l.m3u",
        }.items():
            self.assertEqual(r.arrumar(entra), sai, entra)

    def test_recusa(self):
        for u in ("", "https://", "file:///c:/x", "special://home/x", "plugin://x/", "javascript:alert(1)", "https://abc", "https://s.com:porta/"):
            self.assertRaises(r.Invalido, r.arrumar, u)

    def test_nome(self):
        self.assertEqual(r.nome_sugerido("https://a.com/Meu%20Video_1.mp4"), "Meu Video 1")
        self.assertEqual(r.nome_sugerido("https://www.canal.com/live/index.m3u8"), "canal.com")
        self.assertEqual(r.nome_sugerido("https://a.com", b"<html><title> TV &amp; R\xc3\xa1dio </title>"), "TV & Rádio")


class Tipo(unittest.TestCase):
    def test_tipos(self):
        ts = (b"\x47" + b"\0" * 187) * 3
        for dados, u, tipo in (
            (b"\0\0\0\x20ftypisom", "https://a/x", "video"),
            (b"\0\0\0\x20ftypM4A ", "https://a/x", "audio"),
            (b"\x1aE\xdf\xa3....", "https://a/x", "video"),
            (ts, "https://a/x", "video"),
            (b"ID3\x04", "https://a/x", "audio"),
            (b"\xff\xfb\x90\x00", "https://a/x", "audio"),
            (b"\xff\xf1\x50\x80", "https://a/x", "audio"),
            (b"\x89PNG\r\n\x1a\n", "https://a/x", "imagem"),
            (b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\na.m3u8", "https://a/x", "hls"),
            (b"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\na.ts", "https://a/x", "hls"),
            (b"\xef\xbb\xbf#EXTM3U\n#EXTINF:-1,Canal\nhttps://a/b", "https://a/x.php", "lista"),
            (b"#EXTM3U\n#EXTINF:-1,F\n#EXT-X-PLAYLIST-TYPE:VOD\nhttps://a/b.mp4", "https://a/x", "lista"),
            (b"[playlist]\nFile1=https://a/b", "https://a/x.pls", "lista"),
            (b"<?xml version='1.0'?><MPD xmlns='x'>", "https://a/x", "dash"),
            (b"<?xml version='1.0'?>\n<rss version='2.0'>", "https://a/x", "podcast"),
            (b"<html><head><title>Index of /v</title>", "https://a/v/", "pasta"),
            (b"<!DOCTYPE html><html>", "https://a/x.mp4", "pagina"),
            (b"{\"erro\":1}", "https://a/x.mp4", None),
            (b"", "https://a/x.mp4", None),
        ):
            self.assertEqual(r.reconhecer(u, dados), tipo, dados[:40])

    def test_informado(self):
        self.assertEqual(r.reconhecer("https://a/x", b"", "audio/mpeg"), "audio")
        self.assertEqual(r.reconhecer("https://a/x", b"\x01\x02\0\0", "video/mp2t"), "video")
        self.assertEqual(r.reconhecer("https://a/x", b"<html>", "video/mp4"), "pagina")
        self.assertIsNone(r.reconhecer("https://a/x", b"", "application/octet-stream"))

    def test_acentos(self):
        self.assertEqual(r.texto_de("ação".encode("cp1252")), "ação")
        self.assertEqual(r.texto_de("aç".encode()[:-1]), "a")


class Listas(unittest.TestCase):
    def test_m3u(self):
        itens = r.ler_lista('#EXTM3U\n#EXTINF:-1 tvg-logo="https://a/l.png" group-title="Um, dois",Canal, 1\n'
                            '#KODIPROP:inputstream=inputstream.adaptive\n#KODIPROP:inputstream=outro\n'
                            '#EXTVLCOPT:http-user-agent=X Y\nhttps://a/1.m3u8\n'
                            '#EXTINF:-1,Relativo\nv/2.mp4\n#EXTINF:-1,Ruim\nplugin://mal/\n#EXTINF:-1,Ruim2\nfile:///etc/x\nhttps://a/semnome.mp4\n',
                            "https://s.com/l/lista.m3u")
        self.assertEqual([x["nome"] for x in itens], ["Canal, 1", "Relativo", "semnome"])
        self.assertEqual(itens[0]["grupo"], "Um, dois")
        self.assertEqual(itens[0]["ajustes"], {"inputstream": "inputstream.adaptive", "cabecalho:User-Agent": "X Y"})
        self.assertEqual(itens[1]["url"], "https://s.com/l/v/2.mp4")
        self.assertEqual(itens[1]["ajustes"], {})

    def test_projeto(self):
        raiz = pathlib.Path(__file__).resolve().parents[1]
        itens = r.ler_lista((raiz / "canais.m3u").read_text("utf-8"), "https://a/")
        esperados = (raiz / "canais.m3u").read_text("utf-8").count("#EXTINF")
        self.assertGreater(esperados, 0)
        self.assertEqual(len(itens), esperados)

    def test_pls(self):
        itens = r.ler_lista("[playlist]\nNumberOfEntries=2\nFile2=https://a/2\nFile1=https://a/1\nTitle1=Um\n", "https://a/")
        self.assertEqual([(x["nome"], x["url"]) for x in itens], [("Um", "https://a/1"), ("2", "https://a/2")])

    def test_podcast(self):
        t = ("<?xml version='1.0'?><rss><channel><title>P</title><item><title>E 1</title>"
             "<enclosure url='https://a/1.mp3' type='audio/mpeg'/></item><item><title>sem</title></item></channel></rss>")
        self.assertEqual([(x["nome"], x["url"]) for x in r.ler_podcast(t, "https://a/")], [("E 1", "https://a/1.mp3")])
        self.assertEqual(r.ler_podcast("<!DOCTYPE x [<!ENTITY a 'b'>]><rss/>", ""), [])
        self.assertEqual(r.ler_podcast("<rss><quebrado", ""), [])

    def test_pagina(self):
        t = ('<video src="/v/a.mp4"></video><script>x={"u":"https:\\/\\/c.com\\/l.m3u8?t=1\\u0026b=2"}</script>'
             '<meta property="og:video" content="https://a/v/a.mp4"><a href="b.mp3">x</a><a href="c.html">y</a>')
        self.assertEqual([x["url"] for x in r.achar_na_pagina(t, "https://a/p/")],
                         ["https://a/v/a.mp4", "https://c.com/l.m3u8?t=1&b=2", "https://a/p/b.mp3"])


if __name__ == "__main__":
    unittest.main()
