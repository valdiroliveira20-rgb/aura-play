"""Prepara o pvr.iptvsimple oficial para o Aura Play: lista embutida, sem configuracao.

uso: python preparar_leitor.py <pasta do pvr.iptvsimple ja extraido>
"""
import pathlib
import re
import shutil
import sys

aqui = pathlib.Path(__file__).resolve().parent
addon = pathlib.Path(sys.argv[1])
lista = "special://xbmc/addons/pvr.iptvsimple/resources/canais.m3u"

shutil.copy2(aqui / "canais.m3u", addon / "resources" / "canais.m3u")

p = addon / "resources" / "instance-settings.xml"
s = p.read_text("utf-8")
for sid, valor in {"m3uPathType": "0", "m3uPath": lista}.items():
    s, n = re.subn(r'(<setting id="%s"(?:(?!</setting>).)*?)<default ?(?:/>|>[^<]*</default>)' % sid,
                   lambda m: f"{m[1]}<default>{valor}</default>", s, count=1, flags=re.S)
    assert n == 1, sid
p.write_text(s, "utf-8")

# O leitor tenta converter ajustes de versoes antigas e, na primeira abertura, reinicia sem
# recarregar a lista (addon.cpp, CreateInstance). Aqui nao ha versao antiga: sai a conversao.
p = addon / "resources" / "settings.xml"
s = p.read_text("utf-8")
s, n = re.subn(r'\s*<category id="hidden_obsolete">.*?</category>', "", s, flags=re.S)
print("conversao antiga removida:", n)
p.write_text(s, "utf-8")

# As transmissoes usadas sao HLS comum: o tocador interno abre sem os modulos extras.
p = addon / "addon.xml"
s = p.read_text("utf-8")
s, n = re.subn(r'[ \t]*<import addon="inputstream\.[^>]*/>\r?\n', "", s)
print("leitor pronto; modulos extras dispensados:", n)
p.write_text(s, "utf-8")
