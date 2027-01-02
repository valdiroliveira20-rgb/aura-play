# SPDX-License-Identifier: GPL-2.0-or-later
"""Meus links: a pessoa escolhe um endereco, o Aura Play reconhece e toca."""
import hashlib
import http.client
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET
import zlib
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

from resources.lib import reconhecer as r
from resources.lib import sugerir as s

ADDON = xbmcaddon.Addon()
NOME = "Meus links"
BASE = sys.argv[0]
ALCA = int(sys.argv[1]) if len(sys.argv) > 1 else -1
PASTA = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
ARQUIVO = os.path.join(PASTA, "links.json")
FAVORITOS = os.path.join(PASTA, "favoritos.json")
MEDIA = os.path.join(xbmcvfs.translatePath(ADDON.getAddonInfo("path")), "resources", "media")
ICONES = {"adicionar": "adicionar.png", "video": "video.png", "hls": "DefaultPVRChannels.png",
          "dash": "DefaultPVRChannels.png", "audio": "DefaultMusicSongs.png", "imagem": "DefaultPicture.png",
          "lista": "DefaultPVRChannels.png", "podcast": "DefaultMusicSongs.png", "pasta": "DefaultFolder.png",
          "pagina": "pagina.png"}
TIPOS = {"video": "Vídeo", "hls": "Transmissão", "dash": "Transmissão", "audio": "Áudio", "imagem": "Imagem",
         "lista": "Lista de canais", "podcast": "Podcast", "pasta": "Pasta", "pagina": "Página"}
AMOSTRA = 256 * 1024
MAXIMO = 32 * 1024 * 1024
VALIDADE = 3600


# ------------------------------------------------------------------ guardados

def carregar():
    try:
        with open(ARQUIVO, encoding="utf-8") as f:
            return [x for x in json.load(f) if x.get("id") and x.get("url")]
    except FileNotFoundError:
        return []
    except (ValueError, OSError, AttributeError) as e:
        # Nao apaga um arquivo que nao deu para ler: guarda ao lado e recomeca.
        xbmc.log("[%s] links.json: %r" % (NOME, e), xbmc.LOGERROR)
        try:
            os.replace(ARQUIVO, ARQUIVO + ".defeito")
        except OSError:
            pass
        return []


def guardar(links):
    os.makedirs(PASTA, exist_ok=True)
    with open(ARQUIVO + ".novo", "w", encoding="utf-8") as f:
        json.dump(links, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(ARQUIVO + ".novo", ARQUIVO)
    # A tela inicial mostra os mesmos links e se atualiza por este sinal.
    xbmcgui.Window(10000).setProperty("aura_links", str(time.time()))


def achar(links, ident):
    return next((x for x in links if x["id"] == ident), None)


def carregar_favoritos():
    try:
        with open(FAVORITOS, encoding="utf-8") as f:
            return [x for x in json.load(f) if x.get("nome") and x.get("url")]
    except FileNotFoundError:
        return []
    except (ValueError, OSError, AttributeError) as e:
        # Mesmo cuidado de carregar(): arquivo com defeito nao e apagado.
        xbmc.log("[%s] favoritos.json: %r" % (NOME, e), xbmc.LOGERROR)
        try:
            os.replace(FAVORITOS, FAVORITOS + ".defeito")
        except OSError:
            pass
        return []


def guardar_favoritos(favoritos):
    os.makedirs(PASTA, exist_ok=True)
    with open(FAVORITOS + ".novo", "w", encoding="utf-8") as f:
        json.dump(favoritos, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(FAVORITOS + ".novo", FAVORITOS)
    xbmcgui.Window(10000).setProperty("aura_favoritos", str(time.time()))


def favoritos_antigos():
    """Favoritos do proprio Aura Play (favourites.xml): so leitura, nunca grava."""
    try:
        raiz = ET.parse(xbmcvfs.translatePath("special://profile/favourites.xml")).getroot()
    except (OSError, ET.ParseError):
        return []
    achados = []
    for f in raiz.findall("favourite"):
        acao = (f.text or "").strip()
        # fantasma sem alvo e o atalho para esta mesma tela nao aparecem
        if acao in ("", "..") or "plugin.video.auraplay.links/?acao=favoritos\"" in acao:
            continue
        achados.append({"id": hashlib.sha256(acao.encode()).hexdigest()[:16], "acao": acao,
                        "nome": (f.get("name") or "").strip() or "Sem nome", "logo": f.get("thumb") or ""})
    return achados


# ------------------------------------------------------------------ internet

class SemResposta(Exception):
    """O texto e o que a pessoa le na tela."""


def baixar(url, maximo, prazo=60):
    """Devolve (dados, endereco final, tipo informado pelo site). Certificado sempre conferido."""
    limpo, _, junto = url.partition("|")
    cabecalhos = {"User-Agent": xbmc.getUserAgent(), "Accept": "*/*", "Icy-MetaData": "0"}
    cabecalhos.update(parse_qsl(junto))
    raizes = xbmcvfs.translatePath("special://xbmc/system/certs/cacert.pem")
    seguro = ssl.create_default_context(cafile=raizes if os.path.exists(raizes) else None)
    fim = time.time() + prazo
    try:
        with urllib.request.urlopen(urllib.request.Request(quote(limpo, safe="%/:=&?~#+!$,;'@()*[]"), headers=cabecalhos),
                                    timeout=15, context=seguro) as f:
            partes, total = [], 0
            while total < maximo and time.time() < fim:
                b = f.read1(min(65536, maximo - total))
                if not b:
                    break
                partes.append(b)
                total += len(b)
            dados = b"".join(partes)
            if dados[:2] == b"\x1f\x8b":
                dados = zlib.decompressobj(31).decompress(dados, maximo)
            return dados, f.geturl(), f.headers.get_content_type()
    except urllib.error.HTTPError as e:
        raise SemResposta({401: "O site pede usuário e senha.", 403: "O site não permite abrir este endereço em aplicativos.",
                           404: "Este endereço não existe mais no site."}.get(e.code, "O site respondeu com o erro %d." % e.code))
    except http.client.BadStatusLine as e:
        if str(e).startswith(("ICY 200", "'ICY 200")):
            return b"", limpo, "audio/mpeg"  # radio no formato antigo (Shoutcast)
        raise SemResposta("O site respondeu de um jeito que não reconheço.")
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError):
            raise SemResposta("O site não tem um certificado de segurança válido. Confira também a data do aparelho.")
        raise SemResposta("O site não respondeu. Confira se o endereço está certo e se a internet está funcionando.")
    except (OSError, ValueError, zlib.error, http.client.HTTPException):
        raise SemResposta("A conexão caiu enquanto o endereço era lido. Tente de novo.")


def conteudo(link, renovar=False):
    """Lista ou podcast completo, guardado por uma hora; sem internet, vale a ultima copia."""
    os.makedirs(PASTA, exist_ok=True)
    copia = os.path.join(PASTA, hashlib.sha256(link["url"].encode()).hexdigest()[:24] + ".copia")
    existe = os.path.exists(copia)
    if existe and not renovar and 0 <= time.time() - os.path.getmtime(copia) < VALIDADE:
        with open(copia, "rb") as f:
            return f.read()
    try:
        dados, final, _ = baixar(link["url"], MAXIMO)
    except SemResposta as e:
        xbmc.log("[%s] %s" % (NOME, e), xbmc.LOGWARNING)
        dados = b""
    if dados:
        # Enderecos curtos dentro da lista contam a partir de onde ela realmente esta.
        dados = final.encode() + b"\n" + dados
        with open(copia + ".novo", "wb") as f:
            f.write(dados)
        os.replace(copia + ".novo", copia)
        return dados
    if existe:
        with open(copia, "rb") as f:
            return f.read()
    return b""


def itens_de(link, renovar=False):
    base, _, dados = conteudo(link, renovar).partition(b"\n")
    texto = r.texto_de(dados)
    ler = {"lista": r.ler_lista, "podcast": r.ler_podcast, "pagina": r.achar_na_pagina}[link["tipo"]]
    return ler(texto, base.decode() or link["url"])


# ------------------------------------------------------------------ telas

def endereco(**p):
    return BASE + "?" + urlencode(p)


def icone(tipo):
    nome = ICONES.get(tipo, "video.png")
    return nome if nome.startswith("Default") else os.path.join(MEDIA, nome)


def item_adicionar():
    li = xbmcgui.ListItem("Adicionar link")
    li.setArt({"icon": icone("adicionar"), "thumb": icone("adicionar")})
    li.setProperty("IsPlayable", "false")
    return endereco(acao="adicionar"), li, False


def item_pasta(rotulo, destino, rotulo2=""):
    li = xbmcgui.ListItem(rotulo)
    li.setLabel2(rotulo2)
    li.setArt({"icon": "DefaultFolder.png", "thumb": "DefaultFolder.png"})
    li.setProperty("IsPlayable", "false")
    return destino, li, True


def item_sugerir():
    return item_pasta("Sem ideia do que assistir?", endereco(acao="sugerir"))


def tocavel(nome, url, tipo, logo="", ajustes=None):
    """Item que o Kodi toca direto, com o modulo certo para cada transmissao."""
    ajustes = dict(ajustes or {})
    cabecalho = {k[10:]: ajustes.pop(k) for k in list(ajustes) if k.startswith("cabecalho:")}
    limpo, _, junto = url.partition("|")
    cabecalho.update(parse_qsl(junto))
    tipo = tipo or r.pela_extensao(limpo)
    if tipo == "dash" and "inputstream" not in ajustes:
        ajustes["inputstream"] = "inputstream.adaptive"
    li = xbmcgui.ListItem(nome)
    if ajustes.get("inputstream"):
        for k in ("manifest_headers", "stream_headers"):
            if cabecalho:
                ajustes.setdefault("inputstream.adaptive." + k, urlencode(cabecalho))
        url = limpo
    else:
        url = limpo + ("|" + urlencode(cabecalho) if cabecalho else "")
    mime = ajustes.pop("mimetype", {"hls": "application/vnd.apple.mpegurl", "dash": "application/dash+xml"}.get(tipo, ""))
    if mime:
        li.setMimeType(mime)
        li.setContentLookup(False)
    for k, v in ajustes.items():
        li.setProperty(k, v)
    if tipo == "audio":
        li.getMusicInfoTag().setTitle(nome)
    elif tipo != "imagem":
        li.getVideoInfoTag().setTitle(nome)
    li.setArt({"icon": logo or icone(tipo), "thumb": logo or icone(tipo)})
    li.setProperty("IsPlayable", "true")
    return url, li, False


def item_guardado(link):
    tipo = link.get("tipo")
    if tipo in r.MIDIA:
        u, li, pasta = tocavel(link["nome"], link["url"], tipo)
    elif tipo == "pasta":
        u, li, pasta = link["url"], xbmcgui.ListItem(link["nome"]), True
    else:
        u, li, pasta = endereco(acao="abrir", id=link["id"]), xbmcgui.ListItem(link["nome"]), True
    if pasta:
        li.setArt({"icon": icone(tipo), "thumb": icone(tipo)})
        li.getVideoInfoTag().setTitle(link["nome"])
    li.setLabel2(TIPOS.get(tipo, ""))
    menu = [("Mudar o nome", "RunPlugin(%s)" % endereco(acao="nome", id=link["id"])),
            ("Corrigir o endereço", "RunPlugin(%s)" % endereco(acao="corrigir", id=link["id"])),
            ("Remover link", "RunPlugin(%s)" % endereco(acao="remover", id=link["id"]))]
    if tipo in ("lista", "podcast", "pagina"):
        menu.insert(0, ("Atualizar agora", "RunPlugin(%s)" % endereco(acao="renovar", id=link["id"])))
    li.addContextMenuItems(menu)
    return u, li, pasta


def mostrar(itens, titulo=NOME, guardar_em_disco=False):
    xbmcplugin.setPluginCategory(ALCA, titulo)
    xbmcplugin.addDirectoryItems(ALCA, itens, len(itens))
    xbmcplugin.addSortMethod(ALCA, xbmcplugin.SORT_METHOD_UNSORTED)
    if len(itens) > 20:
        xbmcplugin.addSortMethod(ALCA, xbmcplugin.SORT_METHOD_LABEL_IGNORE_THE)
    xbmcplugin.endOfDirectory(ALCA, cacheToDisc=guardar_em_disco)


def inicio(so_guardados):
    guardados = [item_guardado(x) for x in carregar()]
    mostrar(guardados if so_guardados else [item_sugerir(), item_adicionar()] + guardados)


def abrir(ident, grupo):
    link = achar(carregar(), ident)
    if not link:
        xbmcplugin.endOfDirectory(ALCA, succeeded=False)
        return
    itens = itens_de(link)
    if not itens:
        xbmcplugin.endOfDirectory(ALCA, succeeded=False)
        if link["tipo"] == "pagina":
            so_pagina(link["url"])
        else:
            xbmcgui.Dialog().ok(link["nome"], "Este link não respondeu ou está vazio agora. Confira a internet e tente de novo.")
        return
    grupos = {}
    for x in itens:
        grupos[x["grupo"]] = grupos.get(x["grupo"], 0) + 1
    if grupo is None and len(grupos) > 1:
        linhas = []
        for g, n in grupos.items():
            li = xbmcgui.ListItem(g or "Sem grupo")
            li.setLabel2(str(n))
            li.setArt({"icon": "DefaultFolder.png", "thumb": "DefaultFolder.png"})
            linhas.append((endereco(acao="abrir", id=ident, grupo=g), li, True))
        mostrar(linhas, link["nome"], True)
        return
    padrao = "audio" if link["tipo"] == "podcast" else None
    mostrar([tocavel(x["nome"], x["url"], r.pela_extensao(x["url"]) or padrao, x["logo"], x["ajustes"])
             for x in itens if grupo is None or x["grupo"] == grupo], grupo or link["nome"], True)


# ------------------------------------------------------------------ acoes

def so_pagina(url):
    """Pagina sem video aberto: o caminho honesto e abrir no navegador."""
    if xbmcgui.Dialog().yesno("Página sem vídeo direto", "Este endereço é uma página da internet e não entrega o vídeo "
                              "para outros aplicativos. Quer abrir no navegador?", nolabel="Agora não", yeslabel="Abrir"):
        if xbmc.getCondVisibility("System.Platform.Android"):
            xbmc.executebuiltin('StartAndroidActivity("","android.intent.action.VIEW","","%s")' % url.replace('"', "%22"))
        else:
            import webbrowser
            webbrowser.open(url)


def pedir_endereco(atual):
    texto = xbmcgui.Dialog().input("Endereço do vídeo, canal ou lista", atual or "https://")
    if not texto or texto.strip().lower() in ("https://", "http://"):
        return None
    try:
        return r.arrumar(texto)
    except r.Invalido:
        xbmcgui.Dialog().ok("Endereço incompleto", "Confira se está inteiro. Exemplo: https://site.com.br/video.mp4")
        return None


def examinar(url):
    """Devolve (tipo, amostra, itens); tipo None quando nao abriu ou nao foi reconhecido."""
    if urlsplit(url).scheme not in r.WEB:
        return "video", b"", None
    espera = xbmcgui.DialogProgress()
    espera.create(NOME, "Reconhecendo o endereço…")
    try:
        espera.update(20)
        dados, _, informado = baixar(url, AMOSTRA, 20)
        if espera.iscanceled():
            return "cancelado", b"", None
        tipo = r.reconhecer(url, dados, informado)
        itens = None
        if tipo in ("lista", "podcast", "pagina"):
            espera.update(60, "Lendo o conteúdo…")
            itens = itens_de({"url": url, "tipo": tipo}, True)
            if espera.iscanceled():
                return "cancelado", b"", None
        return tipo, dados, itens
    finally:
        espera.close()


def adicionar(antigo=None):
    url = pedir_endereco(antigo and antigo["url"])
    if not url:
        return
    links = carregar()
    repetido = next((x for x in links if x["url"] == url and (not antigo or x["id"] != antigo["id"])), None)
    if repetido:
        xbmcgui.Dialog().notification(NOME, "Já está guardado como " + repetido["nome"], xbmcgui.NOTIFICATION_INFO)
        return
    try:
        tipo, dados, itens = examinar(url)
    except SemResposta as e:
        xbmcgui.Dialog().ok("O endereço não abriu", str(e))
        return
    if tipo == "cancelado":
        return
    if tipo is None:
        xbmcgui.Dialog().ok("Formato não reconhecido", "O endereço abriu, mas não encontrei vídeo, áudio, canal ou lista nele.")
        return
    if tipo == "pagina" and not itens:
        so_pagina(url)
        return
    if tipo in ("lista", "podcast") and not itens:
        xbmcgui.Dialog().ok("Lista vazia", "O endereço abriu, mas não há nada para tocar nele.")
        return
    nome = antigo["nome"] if antigo else xbmcgui.Dialog().input("Nome para este link", r.nome_sugerido(url, dados)).strip()
    nome = nome or r.nome_sugerido(url, dados)
    links = carregar()
    if antigo and achar(links, antigo["id"]):
        achar(links, antigo["id"]).update(url=url, tipo=tipo)
    else:
        links.append({"id": uuid.uuid4().hex, "nome": nome, "url": url, "tipo": tipo})
    guardar(links)
    achou = TIPOS[tipo] + (" com %d %s" % (len(itens), "itens" if len(itens) != 1 else "item") if itens else "")
    xbmcgui.Dialog().notification(nome, achou + ". Link guardado.", xbmcgui.NOTIFICATION_INFO)
    xbmc.executebuiltin("Container.Refresh")


def mudar(acao, ident):
    links = carregar()
    link = achar(links, ident)
    if not link:
        return
    if acao == "corrigir":
        adicionar(link)
        return
    if acao == "renovar":
        n = len(itens_de(link, True))
        xbmcgui.Dialog().notification(link["nome"], "Atualizado: %d itens" % n if n else "Não respondeu agora", xbmcgui.NOTIFICATION_INFO)
    elif acao == "nome":
        nome = xbmcgui.Dialog().input("Nome para este link", link["nome"]).strip()
        if not nome or nome == link["nome"]:
            return
        link["nome"] = nome
        guardar(links)
    elif acao == "remover":
        if not xbmcgui.Dialog().yesno("Remover link", "Remover “%s” dos seus links?" % link["nome"], nolabel="Manter", yeslabel="Remover"):
            return
        guardar([x for x in links if x["id"] != ident])
    xbmc.executebuiltin("Container.Refresh")


LISTA_OFICIAL = "https://raw.githubusercontent.com/valdiroliveira20-rgb/aura-play/main/auraplay/canais.m3u"

def itens_oficiais():
    """Lista oficial analisada uma vez e guardada em disco: as 24 fileiras da
    tela inicial nao relêem nem reanalisam os 663 itens a cada abertura,
    que era o que travava o TV Stick fraco."""
    copia = os.path.join(PASTA, hashlib.sha256(LISTA_OFICIAL.encode()).hexdigest()[:24] + ".copia")
    cache = os.path.join(PASTA, "oficial-analisada.json")
    try:
        marca = "%d:%d" % (os.path.getmtime(copia), os.path.getsize(copia))
    except OSError:
        marca = ""
    if marca:
        try:
            with open(cache, encoding="utf-8") as f:
                guardado = json.load(f)
            if guardado.get("marca") == marca:
                return guardado["itens"]
        except (ValueError, OSError, AttributeError, KeyError):
            pass
    itens = itens_de({"url": LISTA_OFICIAL, "tipo": "lista"})
    try:
        marca = "%d:%d" % (os.path.getmtime(copia), os.path.getsize(copia))
        os.makedirs(PASTA, exist_ok=True)
        with open(cache + ".novo", "w", encoding="utf-8") as f:
            json.dump({"marca": marca, "itens": itens}, f, ensure_ascii=False)
        os.replace(cache + ".novo", cache)
    except (OSError, TypeError, ValueError):
        pass
    return itens


def menu_guardar(item):
    return "Guardar nos favoritos", "RunPlugin(%s)" % endereco(acao="guardar_favorito", url=item["url"])


def categoria(grupo, limite=0):
    """Fileira de uma categoria da lista oficial, com capa de cada item.
    Na tela inicial vem so o comeco (limite) e um cartao Ver todos que abre
    a categoria inteira: nada some, mas o aparelho nao carrega 663 capas
    e itens de uma vez."""
    itens = [x for x in itens_oficiais() if x["grupo"] == grupo]
    linhas = []
    for x in (itens[:limite] if limite else itens):
        linha = tocavel(x["nome"], x["url"], r.pela_extensao(x["url"]), x["logo"], x["ajustes"])
        linha[1].addContextMenuItems([menu_guardar(x)])
        linhas.append(linha)
    if limite and len(itens) > limite:
        li = xbmcgui.ListItem("Ver todos os %d" % len(itens))
        li.setArt({"icon": "DefaultFolder.png", "thumb": "DefaultFolder.png"})
        li.setProperty("IsPlayable", "false")
        linhas.append((endereco(acao="categoria", grupo=grupo), li, True))
    mostrar(linhas, grupo, True)


# ------------------------------------------------- sem ideia do que assistir

def item_sugestao(item, nos_favoritos=False):
    """Sugestao tocavel: capa e categoria; o toque ja assiste.

    A lista oficial nao traz sinopse nem nota, entao nada disso e
    inventado: o texto diz a categoria e que toca direto.
    """
    u, li, pasta = tocavel(item["nome"], item["url"], r.pela_extensao(item["url"]),
                           item.get("logo", ""), item.get("ajustes"))
    li.setLabel2(item.get("grupo", ""))
    tag = li.getVideoInfoTag()
    tag.setGenres([item.get("grupo", "")])
    tag.setPlot("Categoria: %s. Toque para assistir agora no Aura Play." % item.get("grupo", ""))
    if nos_favoritos:
        li.addContextMenuItems([("Remover dos favoritos",
                                 "RunPlugin(%s)" % endereco(acao="remover_favorito", url=item["url"]))])
    else:
        li.addContextMenuItems([menu_guardar(item)])
    return u, li, pasta


def sugerir_tela(grupo=None, vez=None):
    """12 filmes/series sorteados do catalogo em cache, sem canal ao vivo.

    Sem cache de tela: cada abertura e cada "Sortear outros 12" sorteia
    de novo (a vez muda o endereco, entao o Kodi nao reaproveita a tela).
    """
    favoritos = carregar_favoritos()
    linhas = [item_pasta("Sortear outros %d" % s.QUANTIDADE,
                         endereco(acao="sugerir", grupo=grupo or "", vez=uuid.uuid4().hex[:8])),
              item_pasta("Minha lista de favoritos (%d)" % (len(favoritos) + len(favoritos_antigos())),
                         endereco(acao="favoritos"))]
    if grupo:
        linhas.append(item_pasta("Todas as categorias", endereco(acao="sugerir")))
    linhas += [item_pasta("Só " + rotulo, endereco(acao="sugerir", grupo=filtro))
               for rotulo, filtro in s.FILTROS if filtro != grupo]
    sorteados = s.sortear(itens_oficiais(), grupo or None, semente=vez or None)
    if sorteados:
        linhas += [item_sugestao(x) for x in sorteados]
    else:
        li = xbmcgui.ListItem("Nenhum filme para sugerir agora. Confira a internet e tente de novo.")
        li.setProperty("IsPlayable", "false")
        linhas.append((endereco(acao="sugerir", grupo=grupo or ""), li, True))
    mostrar(linhas, "Sem ideia do que assistir?" + (" — " + grupo if grupo else ""))


def item_antigo(f):
    li = xbmcgui.ListItem(f["nome"])
    li.setArt({"icon": f["logo"] or "DefaultFavourites.png", "thumb": f["logo"] or "DefaultFavourites.png"})
    li.setProperty("IsPlayable", "false")
    li.addContextMenuItems([("Remover dos favoritos", "RunPlugin(%s)" % endereco(acao="remover_antigo", id=f["id"], nome=f["nome"])),
                            ("Organizar estes favoritos", "ActivateWindow(favouritesbrowser)")])
    return endereco(acao="favorito_antigo", id=f["id"]), li, False


def abrir_antigo(ident):
    f = next((x for x in favoritos_antigos() if x["id"] == ident), None)
    if f:
        xbmc.executebuiltin(f["acao"])


def rpc(metodo, **parametros):
    pedido = {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": parametros}
    return json.loads(xbmc.executeJSONRPC(json.dumps(pedido)) or "{}").get("result")


def remover_antigo(ident, nome):
    """Remove pelo proprio programa, que guarda a lista na memoria e regravaria o arquivo.

    Favourites.AddFavourite liga e desliga: so e chamado para um favorito que
    esta la agora e tem alvo proprio. No resto, abre a tela de organizar.
    """
    f = next((x for x in favoritos_antigos() if x["id"] == ident and x["nome"] == nome), None)
    if not f:
        return
    def atuais():
        return (rpc("Favourites.GetFavourites", properties=["path", "window", "windowparameter", "thumbnail"]) or {}).get("favourites") or []
    antes = atuais()
    for x in antes:
        alvo = x.get("path") or x.get("windowparameter")
        if x.get("title") != f["nome"] or not alvo or alvo not in f["acao"].replace('\\"', '"').replace("\\\\", "\\"):
            continue
        dados = {k: x[k] for k in ("title", "type", "path", "window", "windowparameter") if x.get(k)}
        rpc("Favourites.AddFavourite", **dados)
        if len(atuais()) < len(antes):
            xbmcgui.Window(10000).setProperty("aura_favoritos", str(time.time()))
            xbmcgui.Dialog().notification(f["nome"], "Removido dos favoritos.", xbmcgui.NOTIFICATION_INFO)
            xbmc.executebuiltin("Container.Refresh")
            return
        break
    xbmc.executebuiltin("ActivateWindow(favouritesbrowser)")


def aviso_vazio(texto):
    li = xbmcgui.ListItem(texto)
    li.setProperty("IsPlayable", "false")
    return endereco(acao="sugerir"), li, True


def favoritos_tela(secao=None, grupo=None):
    """Favoritos em pastas: Canais, Filmes e Séries; dentro, as categorias; dentro, os itens.

    A pasta sai da categoria de cada favorito na hora de mostrar: guardar ja
    poe no lugar certo, remover tira de la, e pasta nenhuma guarda sobra.
    """
    antigos = favoritos_antigos()
    oficiais = itens_oficiais() if antigos else []
    tudo = [(x.get("grupo", ""), item_sugestao(x, nos_favoritos=True)) for x in carregar_favoritos()]
    tudo += [(s.grupo_da_acao(x["nome"], x["acao"], oficiais), item_antigo(x)) for x in antigos]
    if secao and grupo:
        linhas = [linha for g, linha in tudo if g == grupo and s.secao(g) == secao]
        mostrar(linhas or [aviso_vazio("Nenhum favorito aqui agora.")], grupo)
        return
    if secao:
        contagem = {}
        for g, _ in tudo:
            if s.secao(g) == secao:
                contagem[g] = contagem.get(g, 0) + 1
        linhas = [item_pasta("%s (%d)" % (g, n), endereco(acao="favoritos", secao=secao, grupo=g))
                  for g, n in sorted(contagem.items())]
        mostrar(linhas or [aviso_vazio("Nenhum favorito em %s ainda. Segure o botão no item e escolha “Guardar nos favoritos”." % secao)],
                "Favoritos: " + secao)
        return
    linhas = [item_sugerir()]
    for nome in s.SECOES:
        linhas.append(item_pasta("%s (%d)" % (nome, sum(s.secao(g) == nome for g, _ in tudo)),
                                 endereco(acao="favoritos", secao=nome)))
    # o que nao e canal, filme nem serie da lista continua a vista, fora das pastas
    linhas += [linha for g, linha in tudo if not s.secao(g)]
    mostrar(linhas, "Minha lista de favoritos")


def guardar_favorito_acao(url):
    item = next((x for x in itens_oficiais() if x["url"] == url), None)
    if not item:
        xbmcgui.Dialog().notification(NOME, "Não achei esse filme na lista agora.", xbmcgui.NOTIFICATION_INFO)
        return
    favoritos, guardou = s.guardar_favorito(carregar_favoritos(), item)
    if guardou:
        guardar_favoritos(favoritos)
    # Sem Container.Refresh: recarregar a tela sortearia tudo de novo.
    xbmcgui.Dialog().notification(item["nome"],
                                  "Guardado em Favoritos › %s › %s." % (s.secao(item["grupo"]) or "Outros", item["grupo"] or "Sem categoria")
                                  if guardou else "Já está na sua lista de favoritos.",
                                  xbmcgui.NOTIFICATION_INFO)


def remover_favorito_acao(url):
    favoritos, removeu = s.remover_favorito(carregar_favoritos(), url)
    if removeu:
        guardar_favoritos(favoritos)
        xbmcgui.Dialog().notification(NOME, "Removido dos favoritos.", xbmcgui.NOTIFICATION_INFO)
    xbmc.executebuiltin("Container.Refresh")


def principal():
    p = dict(parse_qsl(sys.argv[2][1:] if len(sys.argv) > 2 else "", keep_blank_values=True))
    acao = p.get("acao")
    if acao == "adicionar":
        adicionar()
    elif acao == "categoria":
        categoria(p.get("grupo") or "", int(p.get("limite") or 0))
    elif acao == "sugerir":
        sugerir_tela(p.get("grupo") or None, p.get("vez") or None)
    elif acao == "favoritos":
        favoritos_tela(p.get("secao") or None, p.get("grupo") or None)
    elif acao == "favorito_antigo":
        abrir_antigo(p.get("id") or "")
    elif acao == "remover_antigo":
        remover_antigo(p.get("id") or "", p.get("nome") or "")
    elif acao == "guardar_favorito":
        guardar_favorito_acao(p.get("url") or "")
    elif acao == "remover_favorito":
        remover_favorito_acao(p.get("url") or "")
    elif acao == "abrir":
        abrir(p.get("id"), p.get("grupo"))
    elif acao in ("nome", "corrigir", "remover", "renovar"):
        mudar(acao, p.get("id"))
    else:
        inicio(acao == "guardados")


principal()
