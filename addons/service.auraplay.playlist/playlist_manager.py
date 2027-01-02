# -*- coding: utf-8 -*-
"""Gerenciador de playlist local do Aura Play (skill m3u-playlist-manager).

- Mantém ``playlist.m3u`` na pasta userdata (perfil) do aplicativo.
- Adiciona itens no padrão M3U8, sem duplicatas (URL ou nome+categoria).
- Quando a lista muda, recarrega o ``pvr.iptvsimple`` em segundo plano
  pela API JSON-RPC local (Addons.SetAddonEnabled desligar/ligar),
  sem abrir nenhum add-on na tela.
- Ao iniciar, esconde os itens de pasta pai ("..") das listas
  (``filelists.showparentdiritems`` = false), sem apagar favoritos/canais.
- Sem credenciais no código nem nos logs. Só fontes autorizadas.
"""
import json
import os
import xml.etree.ElementTree as ET

try:
    import xbmc
    import xbmcvfs
except ImportError:  # fora do aplicativo (testes)
    xbmc = None
    xbmcvfs = None

CABECALHO = "#EXTM3U"
ADDON_PVR = "pvr.iptvsimple"
CONFIG_PASTA_PAI = "filelists.showparentdiritems"


def caminho_playlist():
    """playlist.m3u dentro da pasta userdata (perfil) do Aura Play."""
    if xbmcvfs is not None:
        return xbmcvfs.translatePath("special://profile/playlist.m3u")
    return os.path.join(os.getcwd(), "playlist.m3u")


def ler_linhas(caminho):
    if not os.path.exists(caminho):
        return [CABECALHO]
    with open(caminho, "r", encoding="utf-8", errors="replace") as f:
        linhas = [l.rstrip("\n").rstrip("\r") for l in f]
    linhas = [l for l in linhas if l.strip()]
    if not linhas or not linhas[0].startswith(CABECALHO):
        linhas.insert(0, CABECALHO)
    return linhas


def salvar(caminho, linhas):
    pasta = os.path.dirname(caminho)
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    tmp = caminho + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(linhas) + "\n")
    os.replace(tmp, caminho)


def _urls(linhas):
    return {l.strip() for l in linhas if l.strip() and not l.startswith("#")}


def _nomes_categorias(linhas):
    pares = set()
    for l in linhas:
        if l.startswith("#EXTINF"):
            nome = l.rsplit(",", 1)[-1].strip().lower()
            categoria = ""
            if 'group-title="' in l:
                categoria = l.split('group-title="', 1)[1].split('"', 1)[0].strip().lower()
            pares.add((nome, categoria))
    return pares


def formatar_entrada(nome, url, logo="", categoria=""):
    nome = nome.strip()
    return [
        '#EXTINF:-1 tvg-name="%s" tvg-logo="%s" group-title="%s",%s'
        % (nome, logo.strip(), categoria.strip(), nome),
        url.strip(),
    ]


def adicionar_item(nome, url, logo="", categoria="", caminho=None):
    """Adiciona sem duplicar. Retorna True se entrou, False se já existia."""
    caminho = caminho or caminho_playlist()
    linhas = ler_linhas(caminho)
    if url.strip() in _urls(linhas):
        return False
    if (nome.strip().lower(), categoria.strip().lower()) in _nomes_categorias(linhas):
        return False
    linhas.extend(formatar_entrada(nome, url, logo, categoria))
    salvar(caminho, linhas)
    return True


def remover_item(url, caminho=None):
    caminho = caminho or caminho_playlist()
    linhas = ler_linhas(caminho)
    novas, removido, i = [], False, 0
    while i < len(linhas):
        if (linhas[i].startswith("#EXTINF") and i + 1 < len(linhas)
                and linhas[i + 1].strip() == url.strip()):
            removido = True
            i += 2
            continue
        novas.append(linhas[i])
        i += 1
    if removido:
        salvar(caminho, novas)
    return removido


def total_itens(caminho=None):
    caminho = caminho or caminho_playlist()
    return sum(1 for l in ler_linhas(caminho) if l.startswith("#EXTINF"))


def _jsonrpc(metodo, params):
    pedido = {"jsonrpc": "2.0", "method": metodo, "params": params, "id": 1}
    if xbmc is not None:
        resposta = xbmc.executeJSONRPC(json.dumps(pedido))
        return json.loads(resposta) if resposta else {}
    return {}


def ocultar_itens_pasta_pai():
    """Esconde o bloco ".." (pasta pai) das listas, ex.: Favoritos.

    Ajusta ``filelists.showparentdiritems`` para false via JSON-RPC
    interno. Nao apaga favorito/canal algum. Se ja estiver false, nao
    regrava. Falha de RPC retorna False sem derrubar o servico.
    """
    try:
        atual = _jsonrpc("Settings.GetSettingValue",
                         {"setting": CONFIG_PASTA_PAI})
        resultado = atual.get("result") if isinstance(atual, dict) else None
        if isinstance(resultado, dict) and resultado.get("value") is False:
            return True
        resposta = _jsonrpc("Settings.SetSettingValue",
                            {"setting": CONFIG_PASTA_PAI, "value": False})
        return isinstance(resposta, dict) and resposta.get("result") is True
    except Exception:
        return False


def recarregar_pvr():
    """Desliga e religa o pvr.iptvsimple em segundo plano, sem abrir tela."""
    desligar = _jsonrpc("Addons.SetAddonEnabled",
                        {"addonid": ADDON_PVR, "enabled": False})
    ligar = _jsonrpc("Addons.SetAddonEnabled",
                     {"addonid": ADDON_PVR, "enabled": True})
    return desligar.get("result") == "OK" and ligar.get("result") == "OK"


def garantir_playlist(caminho=None):
    caminho = caminho or caminho_playlist()
    if not os.path.exists(caminho):
        salvar(caminho, [CABECALHO])
    return caminho


FAVORITOS_ACAO = 'ActivateWindow(Videos,"plugin://plugin.video.auraplay.links/?acao=favoritos",return)'


def caminho_favourites():
    if xbmcvfs is not None:
        return xbmcvfs.translatePath("special://profile/favourites.xml")
    return os.path.join(os.getcwd(), "favourites.xml")


def garantir_favoritos(caminho=None):
    """Garante no favourites.xml a pasta de favoritos do Meus links.

    Preserva favoritos reais, remove o item fantasma sem nome e nao duplica.
    """
    caminho = caminho or caminho_favourites()
    if os.path.exists(caminho):
        try:
            arvore = ET.parse(caminho)
            raiz = arvore.getroot()
        except ET.ParseError:
            return caminho
    else:
        raiz = ET.Element("favourites")
        arvore = ET.ElementTree(raiz)
    # Remove apenas o item fantasma sem nome (".." / alvo vazio) que
    # aparece como pasta vazia nos Favoritos; favoritos reais ficam.
    mudou = False
    vistos = set()
    for fav in list(raiz.findall("favourite")):
        nome = (fav.get("name") or "").strip()
        acao = (fav.text or "").strip()
        fantasma = (
            acao in ("", "..")
            or (nome in ("", "..") and acao in ("", ".."))
        )
        if fantasma or acao in vistos:
            raiz.remove(fav)
            mudou = True
            continue
        vistos.add(acao)
    if FAVORITOS_ACAO not in vistos:
        fav = ET.SubElement(raiz, "favourite", {"name": "Minha lista de favoritos"})
        fav.text = FAVORITOS_ACAO
        mudou = True
    if not mudou:
        return caminho
    pasta = os.path.dirname(caminho)
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    arvore.write(caminho + ".tmp", encoding="utf-8", xml_declaration=True)
    os.replace(caminho + ".tmp", caminho)
    return caminho


def servico():
    """Serviço: cria a playlist se faltar e recarrega o PVR quando ela muda."""
    if xbmc is None:
        return
    ocultar_itens_pasta_pai()
    garantir_favoritos()
    caminho = garantir_playlist()
    monitor = xbmc.Monitor()
    ultimo = os.path.getmtime(caminho) if os.path.exists(caminho) else 0
    while not monitor.abortRequested():
        if monitor.waitForAbort(10):
            break
        try:
            atual = os.path.getmtime(caminho)
        except OSError:
            continue
        if atual != ultimo:
            ultimo = atual
            recarregar_pvr()


if __name__ == "__main__":
    servico()
