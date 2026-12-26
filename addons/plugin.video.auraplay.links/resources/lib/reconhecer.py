# SPDX-License-Identifier: GPL-2.0-or-later
"""Reconhece o que existe em um endereco olhando o conteudo, nao so o final do nome.

Nao usa nada do Kodi, para poder ser testado sozinho.
"""
import html
import re
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urljoin, urlsplit

# So protocolos de midia: uma lista baixada da internet nunca pode abrir arquivos ou comandos do aparelho.
PROTOCOLOS = ("https", "http", "rtmp", "rtmps", "rtmpe", "rtsp", "rtsps", "rtp", "udp", "mms", "mmsh", "srt")
WEB = ("https", "http")

VIDEO = ("mp4", "m4v", "mkv", "webm", "avi", "mov", "ts", "m2ts", "mpg", "mpeg", "flv", "wmv", "3gp", "ogv", "vob")
AUDIO = ("mp3", "aac", "m4a", "ogg", "oga", "opus", "flac", "wav", "wma")
IMAGEM = ("jpg", "jpeg", "png", "gif", "webp", "bmp")

MIDIA = ("video", "audio", "hls", "dash", "imagem")


class Invalido(ValueError):
    pass


def arrumar(texto):
    """Aceita o endereco do jeito que a pessoa digitou ou colou e devolve um endereco valido."""
    u = re.sub(r"[\s\u200b\ufeff]+", "", texto or "").strip("<>\"'")
    # O campo ja vem com https://; quem cola o endereco inteiro acaba com os dois.
    u = re.sub(r"^https?:/*(?=[a-z][a-z0-9+.-]*://)", "", u, flags=re.I)
    if u and "://" not in u.split("|")[0].split("?")[0]:
        u = "https://" + u.lstrip("/")
    try:
        p = urlsplit(u.split("|")[0])
        p.port
    except ValueError:
        raise Invalido(u)
    if p.scheme.lower() not in PROTOCOLOS or not p.hostname:
        raise Invalido(u)
    if p.scheme.lower() in WEB and "." not in p.hostname and ":" not in p.hostname and p.hostname != "localhost":
        raise Invalido(u)
    return p.scheme.lower() + u[len(p.scheme):]


def permitido(u):
    return urlsplit(u.split("|")[0]).scheme.lower() in PROTOCOLOS


def extensao(u):
    nome = urlsplit(u.split("|")[0]).path.rsplit("/", 1)[-1]
    return nome.rsplit(".", 1)[-1].lower() if "." in nome else ""


def nome_sugerido(u, dados=b""):
    m = re.search(r"<title[^>]*>(.*?)</title>", texto_de(dados[:65536]), re.S | re.I)
    if m:
        t = " ".join(re.sub(r"<!\[CDATA\[|\]\]>|<[^>]+>", " ", html.unescape(m[1])).split())
        if t:
            return t[:60]
    p = urlsplit(u.split("|")[0])
    nome = unquote(p.path.rstrip("/").rsplit("/", 1)[-1])
    nome = re.sub(r"[_+]+", " ", re.sub(r"\.[a-z0-9]{2,5}$", "", nome, flags=re.I)).strip()
    if nome.lower() in ("", "index", "playlist", "master", "manifest", "live", "stream", "chunklist"):
        nome = re.sub(r"^www\.", "", p.hostname or u)
    return nome[:60]


def texto_de(dados):
    if dados[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return dados.decode("utf-16", "replace")
    try:
        return dados.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        # Corte no meio de uma letra no fim do trecho lido nao quer dizer outra codificacao.
        if e.reason == "unexpected end of data":
            return dados[:e.start].decode("utf-8-sig")
        return dados.decode("cp1252", "replace")


def pela_assinatura(d):
    """Tipo pelos primeiros bytes do arquivo."""
    if d[4:8] in (b"ftyp", b"moov", b"mdat", b"styp"):
        return "audio" if d[8:11] == b"M4A" else "video"
    if d[:4] == b"\x1aE\xdf\xa3" or d[:3] == b"FLV" or d[:4] in (b"\x00\x00\x01\xba", b"\x00\x00\x01\xb3"):
        return "video"
    if d[:4] == b"0&\xb2u":
        return "video"
    if len(d) > 376 and d[0] == d[188] == d[376] == 0x47:
        return "video"
    if d[:4] == b"RIFF":
        return {b"AVI ": "video", b"WAVE": "audio", b"WEBP": "imagem"}.get(d[8:12])
    if d[:4] == b"OggS":
        return "video" if b"theora" in d[:4096] else "audio"
    if d[:3] == b"ID3" or d[:4] == b"fLaC":
        return "audio"
    if d[:3] == b"\xff\xd8\xff" or d[:8] == b"\x89PNG\r\n\x1a\n" or d[:4] == b"GIF8":
        return "imagem"
    if len(d) > 1 and d[0] == 0xFF and d[1] & 0xE0 == 0xE0 and d[1] & 0x18 != 0x08 and b"<" not in d[:64]:
        return "audio"
    return None


def reconhecer(u, dados, informado=""):
    """video, audio, imagem, hls, dash, lista, podcast, pasta, pagina ou None.

    informado: o tipo que o site declarou. So vale quando o conteudo nao deixa claro, porque muitos sites erram.
    """
    return pelo_conteudo(u, dados) or {"video": "video", "audio": "audio", "image": "imagem"}.get(
        informado.split("/")[0] if "mpegurl" not in informado else "")


def pelo_conteudo(u, dados):
    tipo = pela_assinatura(dados)
    if tipo:
        return tipo
    # Transmissao de radio comeca no meio de um trecho: vale a extensao quando o conteudo nao e texto.
    if b"\0" in dados[:1024] and dados[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        return pela_extensao(u)
    t = texto_de(dados)
    inicio = t.lstrip()[:4096]
    minusculo = inicio.lower()
    if inicio.startswith(("#EXTM3U", "#EXTINF")) or re.search(r"^#EXTINF", t, re.M):
        if re.search(r"^#EXT-X-(STREAM-INF|TARGETDURATION|MEDIA-SEQUENCE|I-FRAME)", t, re.M):
            return "hls"
        return "lista"
    if minusculo.startswith("[playlist]"):
        return "lista"
    if re.search(r"<(\w+:)?mpd[\s>]", minusculo):
        return "dash"
    if re.search(r"<(rss|feed)[\s>]", minusculo):
        return "podcast"
    if re.search(r"<title>\s*(index of|directory listing)", minusculo):
        return "pasta"
    if re.search(r"<(!doctype html|html|head|body)", minusculo):
        return "pagina"
    if extensao(u) in ("m3u", "txt") and any(permitido(l.strip()) for l in t.splitlines()[:50] if "://" in l):
        return "lista"
    return pela_extensao(u) if dados and not inicio.startswith(("{", "<")) else None


def pela_extensao(u):
    e = extensao(u)
    if e == "m3u8":
        return "hls"
    if e == "mpd":
        return "dash"
    return "video" if e in VIDEO else "audio" if e in AUDIO else "imagem" if e in IMAGEM else None


def ler_lista(texto, base):
    """Canais de uma lista M3U ou PLS: nome, url, grupo, logo e ajustes de reproducao."""
    if texto.lstrip()[:10].lower() == "[playlist]":
        campos = dict(re.findall(r"^\s*(\w+\d+)\s*=\s*(.+?)\s*$", texto, re.M))
        campos = {k.lower(): v for k, v in campos.items()}
        itens = []
        for k in sorted((k for k in campos if re.fullmatch(r"file\d+", k)), key=lambda k: int(k[4:])):
            u = urljoin(base, campos[k])
            if permitido(u):
                itens.append({"nome": campos.get("title" + k[4:]) or nome_sugerido(u), "url": u, "grupo": "", "logo": "", "ajustes": {}})
        return itens

    itens = []
    atual, ajustes, grupo_solto = None, {}, ""
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha:
            continue
        if linha.startswith("#EXTINF"):
            atributos = dict(re.findall(r'([\w-]+)="([^"]*)"', linha))
            # O nome vem depois da primeira virgula que nao esta entre aspas.
            resto = re.sub(r'"[^"]*"', lambda m: "_" * len(m[0]), linha)
            corte = resto.find(",")
            nome = linha[corte + 1:].strip() if corte >= 0 else ""
            atual = {"nome": nome or atributos.get("tvg-name", ""), "grupo": atributos.get("group-title", "").split(";")[0].strip(),
                     "logo": atributos.get("tvg-logo", "")}
        elif linha.startswith("#EXTGRP:"):
            grupo_solto = linha[8:].strip()
        elif linha.startswith("#KODIPROP:"):
            chave, _, valor = linha[10:].partition("=")
            chave = chave.strip()
            if chave in ("inputstream", "inputstreamaddon"):
                if valor.strip() == "inputstream.adaptive":
                    ajustes["inputstream"] = "inputstream.adaptive"
            elif chave.startswith("inputstream.adaptive.") or chave == "mimetype":
                ajustes[chave] = valor.strip()
        elif linha.startswith("#EXTVLCOPT:"):
            chave, _, valor = linha[11:].partition("=")
            nome = {"http-user-agent": "User-Agent", "http-referrer": "Referer"}.get(chave.strip())
            if nome:
                ajustes["cabecalho:" + nome] = valor.strip()
        elif not linha.startswith("#"):
            u = linha if "://" in linha.split("?")[0] else urljoin(base, linha)
            if permitido(u):
                item = atual or {"nome": "", "grupo": "", "logo": ""}
                item["nome"] = item["nome"] or nome_sugerido(u)
                item["grupo"] = item["grupo"] or grupo_solto
                if not item["logo"].startswith(("https://", "http://")):
                    item["logo"] = ""
                item.update(url=u, ajustes=ajustes)
                itens.append(item)
            atual, ajustes = None, {}
    return itens


def ler_podcast(texto, base):
    """Episodios de um RSS ou Atom."""
    if "<!ENTITY" in texto:
        return []
    try:
        raiz = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", texto).strip())
    except ET.ParseError:
        return []
    itens = []
    for no in raiz.iter():
        if no.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        nome = url = logo = ""
        for f in no.iter():
            tag = f.tag.rsplit("}", 1)[-1]
            if tag == "title" and not nome:
                nome = " ".join((f.text or "").split())
            elif tag == "enclosure" or (tag == "link" and f.get("rel") == "enclosure"):
                url = url or f.get("url") or f.get("href") or ""
            elif tag == "content" and f.get("url"):
                url = url or f.get("url")
            elif tag in ("image", "thumbnail"):
                logo = logo or f.get("href") or f.get("url") or ""
        url = urljoin(base, url.strip()) if url else ""
        if url and permitido(url):
            itens.append({"nome": nome or nome_sugerido(url), "url": url, "grupo": "",
                          "logo": logo if logo.startswith("http") else "", "ajustes": {}})
    return itens


def achar_na_pagina(texto, base):
    """Videos e audios que a pagina entrega abertamente no proprio codigo."""
    t = html.unescape(texto).replace("\\/", "/").replace("\\u002F", "/").replace("\\u0026", "&")
    achados = re.findall(r"<(?:video|audio|source)\b[^>]*?\ssrc\s*=\s*[\"']([^\"']+)", t, re.I)
    for m in re.findall(r"<meta\b[^>]*>", t, re.I):
        if re.search(r"(og:video|og:audio|twitter:player:stream)(:url|:secure_url)?[\"']", m, re.I):
            achados += re.findall(r"content\s*=\s*[\"']([^\"']+)", m, re.I)
    achados += re.findall(r"https?://[^\s\"'<>\\]+?\.(?:m3u8|mpd|mp4|webm|mp3)(?:\?[^\s\"'<>\\]*)?(?=[\s\"'<>\\])", t, re.I)
    achados += re.findall(r"<a\b[^>]*?\shref\s*=\s*[\"']([^\"']+\.(?:%s))[\"']" % "|".join(VIDEO + AUDIO), t, re.I)
    itens, vistos = [], set()
    for u in achados:
        u = urljoin(base, u.strip())
        if u in vistos or not permitido(u) or extensao(u) not in VIDEO + AUDIO + ("m3u8", "mpd"):
            continue
        vistos.add(u)
        itens.append({"nome": nome_sugerido(u), "url": u, "grupo": "", "logo": "", "ajustes": {}})
    return itens
