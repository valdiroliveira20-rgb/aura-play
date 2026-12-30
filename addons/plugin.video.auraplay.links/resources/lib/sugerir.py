# SPDX-License-Identifier: GPL-2.0-or-later
"""Sem ideia do que assistir? Sorteia filmes e series do catalogo autorizado.

Versao leve da ideia de descobrir o que assistir: em vez de uma galaxia
pesada de capas com sinopse e nota (dados que a lista oficial nao traz),
sorteia poucos titulos por tela, com capa e categoria, e o toque ja
assiste. Nada de canal ao vivo entra no sorteio.
"""
import random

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
