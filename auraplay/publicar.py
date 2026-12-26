"""Publica uma versao: sobe os arquivos e atualiza a lista que todos os aparelhos consultam.

uso: python publicar.py <pasta com AuraPlay-64.apk, AuraPlay-32.apk, AuraPlay-todos.apk> <AuraPlay-PC.zip> <windows.json> <AuraPlay-Instalador.apk> <codigo> <etiqueta>
Precisa do gh com acesso de escrita (GH_TOKEN). Depois, envie auraplay/instalador.json para a main: e isso que
dispara a atualizacao nos aparelhos. O teste "Atualizacao automatica" roda sozinho em seguida.
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).with_name("instalador") / "teste"))
from versao_anterior import troca

REPO = "valdiroliveira20-rgb/aura-play"
pasta, pc, windows, instalador, codigo, etiqueta = sys.argv[1:]
pasta, pc, codigo = pathlib.Path(pasta), pathlib.Path(pc), int(codigo)
arquivo = pathlib.Path(__file__).with_name("instalador.json")
lista = json.loads(arquivo.read_text(encoding="utf-8"))
w = json.loads(pathlib.Path(windows).read_text(encoding="utf-8"))
endereco = f"https://github.com/{REPO}/releases/download/{etiqueta}/"


def sha(f):
    return hashlib.sha256(pathlib.Path(f).read_bytes()).hexdigest()


assert codigo > lista["codigo"], "a versao nova precisa ter numero maior"
assert pc.name == "AuraPlay-PC.zip" and w["endereco"] == endereco + pc.name and w["codigo"] == codigo
assert w["sha256"] == sha(pc) and w["tamanho"] == pc.stat().st_size

# Numero diferente do publicado faria os aparelhos reinstalarem sem parar.
for f in pasta.glob("AuraPlay-*.apk"):
    with zipfile.ZipFile(f) as z:
        assert troca(z.read("AndroidManifest.xml")) == codigo, f"{f.name} nao e a versao {codigo}: aumente o version.txt e monte de novo"
with zipfile.ZipFile(pc) as z:
    assert z.read("AuraPlay/versao-auraplay.txt") == str(codigo).encode()

apks = {"arm64-v8a": ("AuraPlay-64.apk", 420000000), "armeabi-v7a": ("AuraPlay-32.apk", 350000000)}
lista.update(codigo=codigo, windows=w, pacotes={
    abi: {"endereco": endereco + n, "tamanho": (pasta / n).stat().st_size, "sha256": sha(pasta / n), "espaco": e}
    for abi, (n, e) in apks.items()})
subidos = [str(pasta / n) for n in ("AuraPlay-64.apk", "AuraPlay-32.apk", "AuraPlay-todos.apk")] + [str(pc), instalador]
subprocess.run(["gh", "release", "create", etiqueta, *subidos, "-R", REPO, "--latest=false", "--target", "main", "--title",
                f"Aura Play {etiqueta.lstrip('v')}", "--notes", "Celular, TV Box, TV com Android, Fire TV Stick com Android e computador com Windows.\n\n"
                "Use o AuraPlay-Instalador.apk: ele reconhece o aparelho e baixa o arquivo certo. Depois, o Aura Play se atualiza sozinho."], check=True)
arquivo.write_text(json.dumps(lista, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print("publicado:", endereco)
