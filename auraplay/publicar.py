"""Publica uma versao e atualiza a lista que todos os aparelhos consultam (auraplay/instalador.json).

uso: python publicar.py android <pasta dos APKs> <AuraPlay-Instalador.apk> <codigo> <etiqueta>
     python publicar.py windows <AuraPlay-PC.zip> <windows.json> <codigo> <etiqueta>

O android roda dentro do GitHub (fluxo "Publicar"). Precisa do gh com escrita. Enviar a lista para a main e o que
dispara a atualizacao nos aparelhos; o teste "Atualizacao automatica" roda sozinho em seguida.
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
modo, origem, extra, codigo, etiqueta = sys.argv[1:]
origem, extra, codigo = pathlib.Path(origem), pathlib.Path(extra), int(codigo)
arquivo = pathlib.Path(__file__).with_name("instalador.json")
lista = json.loads(arquivo.read_text(encoding="utf-8"))
endereco = f"https://github.com/{REPO}/releases/download/{etiqueta}/"


def gh(*a):
    subprocess.run(["gh", *a, "-R", REPO], check=True)


def pacote(f, **mais):
    return {"endereco": endereco + f.name, "tamanho": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), **mais}


if modo == "android":
    assert codigo > lista["codigo"], "a versao nova precisa ter numero maior"
    apks = [origem / f"AuraPlay-{n}.apk" for n in ("64", "32", "todos")]
    for f in apks:  # numero diferente do publicado faria os aparelhos reinstalarem sem parar
        with zipfile.ZipFile(f) as z:
            assert troca(z.read("AndroidManifest.xml")) == codigo, f"{f.name} nao e a versao {codigo}"
    lista.update(codigo=codigo, pacotes={"arm64-v8a": pacote(apks[0], espaco=420000000), "armeabi-v7a": pacote(apks[1], espaco=350000000)})
    gh("release", "create", etiqueta, *map(str, apks), str(extra), "--latest=false", "--target", "main", "--title", f"Aura Play {etiqueta[1:]}",
       "--notes", "Celular, TV Box, TV com Android, Fire TV Stick com Android e computador com Windows.\n\nNo Android, use o "
       "AuraPlay-Instalador.apk: ele reconhece o aparelho e baixa o arquivo certo. Depois, o Aura Play se atualiza sozinho.")
else:
    w = json.loads(extra.read_text(encoding="utf-8"))
    assert w["codigo"] == codigo and w == {**w, **pacote(origem)}, "o pacote nao e o que foi assinado"
    gh("release", "upload", etiqueta, str(origem))
    lista["windows"] = w
arquivo.write_text(json.dumps(lista, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
print(arquivo.read_text(encoding="utf-8"))
