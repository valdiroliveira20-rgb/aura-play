# SPDX-License-Identifier: GPL-2.0-or-later
"""Sem ideia do que assistir? Sorteia filmes e series do catalogo autorizado.

Versao leve da ideia de descobrir o que assistir: em vez de uma galaxia
pesada de capas com sinopse e nota (dados que a lista oficial nao traz),
sorteia poucos titulos por tela, com capa e categoria, e o toque ja
assiste. Nada de canal ao vivo entra no sorteio.
"""
import random
from urllib.parse import parse_qs, unquote

PREFIXOS = ("Filmes", "Séries")
QUANTIDADE = 12
# Pastas de filtro da tela de sugestoes: (rotulo, grupo). "Séries" vale
# como prefixo e junta todas as categorias de series.
FILTROS = (
    ("Séries Comédia", "Séries Comédia"),
    ("Filmes Livres", "Filmes Livres"),
    ("Filmes Brasileiros", "Filmes Brasileiros"),
    ("Filmes Ficção e Fantasia", "Filmes Ficção e Fantasia"),
    ("Séries de Guerra", "Séries de Guerra"),
    ("Séries", "Séries"),
)


def _sugerivel(item):
    return bool(item.get("nome") and item.get("url")) and item.get("grupo", "").startswith(PREFIXOS)


def pool(itens, grupo=None):
    """Titulos sorteaveis, sem repetir nome; grupo filtra a categoria.

    grupo exato ("Filmes Gospel") ou prefixo ("Séries"). Grupo fora de
    Filmes/Séries nao sorteia nada: canal ao vivo nunca entra.
    """
    vistos, fora = set(), []
    for item in itens:
        if not _sugerivel(item):
            continue
        if grupo and item["grupo"] != grupo and not (
                grupo in PREFIXOS and item["grupo"].startswith(grupo)):
            continue
        chave = item["nome"].strip().casefold()
        if chave in vistos:
            continue
        vistos.add(chave)
        fora.append(item)
    return fora


def sortear(itens, grupo=None, quantidade=QUANTIDADE, semente=None):
    """Ate `quantidade` titulos sorteados, sem repetir na mesma tela."""
    candidatos = pool(itens, grupo)
    if len(candidatos) <= quantidade:
        sorteados = list(candidatos)
        random.Random(semente).shuffle(sorteados)
        return sorteados
    return random.Random(semente).sample(candidatos, quantidade)


# ------------------------------------------------------------------ favoritos

def guardar_favorito(favoritos, item):
    """Devolve (lista, guardou). Repetido nao duplica nem muda a lista."""
    if any(x.get("url") == item["url"] for x in favoritos):
        return favoritos, False
    novo = {k: item.get(k, "") for k in ("nome", "url", "grupo", "logo")}
    novo["ajustes"] = dict(item.get("ajustes") or {})
    return favoritos + [novo], True


def remover_favorito(favoritos, url):
    """Devolve (lista, removeu)."""
    fora = [x for x in favoritos if x.get("url") != url]
    return fora, len(fora) != len(favoritos)


# ---------------------------------------------------------- pastas dos favoritos

SECOES = ("Canais", "Filmes", "Séries")


def secao(grupo):
    """Pasta do favorito pela categoria da lista; sem categoria, nenhuma."""
    grupo = (grupo or "").strip()
    if not grupo:
        return ""
    return next((p for p in PREFIXOS if grupo.startswith(p)), "Canais")


def grupo_da_acao(nome, acao, itens):
    """Categoria de um favorito antigo, descoberta pelo alvo dele ou pelo nome do canal; "" se nao der."""
    solto = unquote(unquote(acao))
    for x in itens:
        if x["url"].partition("|")[0] in solto:
            return x["grupo"]
    grupos = {x["grupo"] for x in itens}
    if "pvr://channels/" in solto:
        if "pvr://channels/radio" in solto:
            return "Rádio"
        do_caminho = solto.split("pvr://channels/tv/", 1)[-1].split("/")[0].rsplit("@", 1)[0].strip()
        if do_caminho in grupos:
            return do_caminho
        igual = nome.strip().casefold()
        return next((x["grupo"] for x in itens if x["nome"].strip().casefold() == igual), "TV")
    if "plugin.video.auraplay.links/?" in acao:
        consulta = acao.split("plugin.video.auraplay.links/?", 1)[1].split('"')[0]
        pedido = parse_qs(consulta).get("grupo", [""])[0].rstrip(")")
        if pedido in grupos:
            return pedido
    return ""
