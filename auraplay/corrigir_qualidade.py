"""Ajusta o inputstream.adaptive oficial para nao travar com internet fraca.

uso: python corrigir_qualidade.py <pasta do codigo-fonte>
Medido em 25/12/2026 com o canal da TV Brasil e velocidade limitada.
"""
import pathlib
import re
import sys


def ajustes(p):
    """Comeca na imagem leve, sobe conforme a internet e guarda trechos sem encostar no ao vivo."""
    s = p.read_bytes().decode()
    for sid, valor in {
        "adaptivestream.bandwidth.init.auto": "false",
        "adaptivestream.bandwidth.init": "1500",
        "ASSUREDBUFFERDURATION": "10",
        "MAXBUFFERDURATION": "20",
    }.items():
        s, n = re.subn(r'(<setting [^>]*\bid="%s"(?:(?!</setting>).)*?<default>)[^<]*(</default>)' % re.escape(sid),
                       lambda m: m[1] + valor + m[2], s, count=1, flags=re.S)
        assert n == 1, sid
    p.write_bytes(s.encode())


def troca(p, antes, depois):
    s = p.read_bytes().decode()
    assert s.count(antes) == 1, (p.name, s.count(antes), antes)
    p.write_bytes(s.replace(antes, depois).encode())


if __name__ == "__main__":
    fonte = pathlib.Path(sys.argv[1])
    # Trechos de imagem leve tem menos de 512 KB: sem isto a velocidade nunca era medida e a imagem nao subia.
    troca(fonte / "src/common/AdaptiveStream.cpp", "static const size_t minSize{512 * 1024}; // 512 Kbyte",
          "static const size_t minSize{128 * 1024}; // 128 Kbyte")
    # A estimativa pelo arquivo de abertura sai muito acima do real e fazia comecar pesado demais.
    troca(fonte / "src/Session.cpp", "  m_reprChooser->SetDownloadSpeed(manifestResp.downloadSpeed);\n", "")
    ajustes(fonte / "inputstream.adaptive/resources/settings.xml.in")
    print("qualidade automatica ajustada")
