"""Faz o programa do Windows mostrar arquivos de paginas https cujos links comecam com "./".

uso: python corrigir_pastas.py <AuraPlay.exe>

O Kodi 21.3 so aceita "./nome" quando o nome tem dois-pontos; muitas paginas de arquivos usam "./" em todos os links
e a pasta abria vazia. E a mesma mudanca feita em xbmc/filesystem/HTTPDirectory.cpp, que vale para o Android; aqui
ela e aplicada no programa oficial, retirando os dois desvios que exigem os dois-pontos.
"""
import pathlib
import re
import sys

# procura ':' no nome; sem ele, desvia (2x) para "nao e um arquivo"; depois monta "./" + nome e compara
TRECHO = re.compile(rb"(\xba\x3a\x00\x00\x00\x48\x8b\xcd\xe8.{4}\x48\x85\xc0)(\x0f\x84.{4})(\x48\x2b\xc5\x48\x83\xf8\xff)(\x0f\x84.{4})"
                    rb"(\x0f\x57\xc0.{19}\xb8\x2e\x2f\x00\x00)", re.S)


def corrigir(exe):
    dados = exe.read_bytes()
    achados = list(TRECHO.finditer(dados))
    assert len(achados) == 1, f"trecho encontrado {len(achados)} vezes: este programa nao e o do Kodi 21.3"
    novo = TRECHO.sub(lambda m: m[1] + b"\x90" * 6 + m[3] + b"\x90" * 6 + m[5], dados)
    assert len(novo) == len(dados) and not TRECHO.search(novo)
    exe.write_bytes(novo)


if __name__ == "__main__":
    corrigir(pathlib.Path(sys.argv[1]))
