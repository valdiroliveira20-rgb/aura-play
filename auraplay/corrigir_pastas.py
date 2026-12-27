"""Faz o programa do Windows abrir pastas https como o Android: links com "./" e endereco sem a barra final.

uso: python corrigir_pastas.py <AuraPlay.exe>

O Kodi 21.3 so aceita "./nome" quando o nome tem dois-pontos; muitas paginas de arquivos usam "./" em todos os links
e a pasta abria vazia. E a mesma mudanca feita em xbmc/filesystem/HTTPDirectory.cpp, que vale para o Android; aqui
ela e aplicada no programa oficial, retirando os dois desvios que exigem os dois-pontos.

Ele tambem junta a pasta e o arquivo sem conferir a barra: "site.com/pasta" + "filme.mp4" virava "site.com/pastafilme.mp4".
A regra do Android entra no espaco livre do fim do codigo, e a juncao passa por ela em dois pontos.
"""
import pathlib
import re
import struct
import sys

# procura ':' no nome; sem ele, desvia (2x) para "nao e um arquivo"; depois monta "./" + nome e compara
TRECHO = re.compile(rb"(\xba\x3a\x00\x00\x00\x48\x8b\xcd\xe8.{4}\x48\x85\xc0)(\x0f\x84.{4})(\x48\x2b\xc5\x48\x83\xf8\xff)(\x0f\x84.{4})"
                    rb"(\x0f\x57\xc0.{19}\xb8\x2e\x2f\x00\x00)", re.S)


# juncao: r14/r15 = texto e tamanho da pasta, rsi/r12 = do link, rdi = tamanho total, rbx = resultado
JUNCAO = re.compile(rb"\x4b\x8d\x3c\x27\xb8\x0f\x00\x00\x00(\x48\x8d\x5d\x18\x48\x3b\xf8\x76\x47.{71}\x48\x89\x7d\x28\x48\x89\x45\x30"
                    rb"\x4d\x8b\xc7\x49\x8b\xd6\x48\x8b\xcb\xe8.{4})\x4a\x8d\x0c\x3b\x4d\x8b\xc4\x48\x8b\xd6\xe8.{4}\xc6\x04\x3b\x00", re.S)
TAMANHO = bytes.fromhex(
    "4983fc02 720f 66813e2e2f 7508"      # link comeca com "./"?
    "4883c602 4983ec02"                  # entao pula os dois sinais
    "4d8bc7 4d85c0 742e"                 # pasta vazia: junta direto
    "43807c06ff2f 7426"                  # pasta ja termina em "/": junta direto
    "33c9"
    "438a4406ff 3c2f 740b 3c2e 7502 b101 49ffc8 75ec"  # volta ate a ultima "/", anotando se ha ponto
    "85c9 7405"
    "4d8bf8 eb07"                        # "pasta/index.html": fica so "pasta/"
    "4b8d7c2701 eb04"                    # "pasta": um lugar a mais, para a barra
    "4b8d3c27"
    "b80f000000")
BARRA = bytes.fromhex(
    "4a8d0c3b 488bc7 492bc7 492bc4 7406"  # sobrou o lugar da barra?
    "c6012f 48ffc1"                       # entao escreve a barra
    "4d8bc4 488bd6")


def corrigir_barra(dados):
    achados = list(JUNCAO.finditer(dados))
    assert len(achados) == 1, f"juncao encontrada {len(achados)} vezes: este programa nao e o do Kodi 21.3"
    m, d = achados[0], bytearray(dados)
    pe = struct.unpack_from("<I", d, 60)[0]
    secao = pe + 24 + struct.unpack_from("<H", d, pe + 20)[0]  # a primeira parte e a do codigo
    assert d[secao:secao + 6] == b".text\0"
    usado, inicio, reservado, arquivo = struct.unpack_from("<IIII", d, secao + 8)
    livre = arquivo + (usado + 15 & ~15)
    volta1, volta2 = m.start() + 9, m.end(1) + 10
    # dentro da mesma parte, a distancia no arquivo e igual a distancia na memoria
    codigo = TAMANHO + b"\xe9" + struct.pack("<i", volta1 - (livre + len(TAMANHO) + 5))
    ponto2 = livre + len(codigo)
    codigo += BARRA + b"\xe9" + struct.pack("<i", volta2 - (ponto2 + len(BARRA) + 5))
    fim = livre + len(codigo)
    assert fim <= arquivo + reservado and not any(d[arquivo + usado:fim]), "sem espaco livre no programa"
    assert arquivo <= m.start() < m.end() <= arquivo + usado
    d[livre:fim] = codigo
    d[m.start():volta1] = b"\xe9" + struct.pack("<i", livre - m.start() - 5) + b"\x90" * 4
    d[m.end(1):volta2] = b"\xe9" + struct.pack("<i", ponto2 - m.end(1) - 5) + b"\x90" * 5
    struct.pack_into("<I", d, secao + 8, fim - arquivo)
    return bytes(d)


def corrigir(exe):
    dados = exe.read_bytes()
    achados = list(TRECHO.finditer(dados))
    assert len(achados) == 1, f"trecho encontrado {len(achados)} vezes: este programa nao e o do Kodi 21.3"
    novo = TRECHO.sub(lambda m: m[1] + b"\x90" * 6 + m[3] + b"\x90" * 6 + m[5], dados)
    assert len(novo) == len(dados) and not TRECHO.search(novo)
    novo = corrigir_barra(novo)
    assert len(novo) == len(dados)
    exe.write_bytes(novo)


if __name__ == "__main__":
    corrigir(pathlib.Path(sys.argv[1]))
