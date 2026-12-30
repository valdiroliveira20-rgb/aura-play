"""Gera o AuraPlay-PC.zip e a parte "windows" da lista de versoes, assinada.

uso: python empacotar_windows.py <pasta pronta do Aura Play> <pasta com Instalar.bat e LEIA-ME> <saida.zip> <codigo> <endereco> <pasta da assinatura>

O fluxo do PC monta o pacote sobre o pacote anterior, copiando por cima so os
add-ons que ja existiam nele. Add-on novo do repositorio (ex.: o servico de
add-ons automaticos) nao entraria assim; por isso aqui, na hora de empacotar,
todo add-on completo do repositorio que falta na base entra no zip e no
manifesto. Add-on so de definicao (xbmc.*, kodi.binary.*), sem codigo, nunca
entra por cima: a base ja traz o binario certo dele.
"""
import base64
import hashlib
import json
import pathlib
import sys
import zipfile

FORA = {"portable_data", "atualizacao"}


def _completo(pasta_addon):
    """Add-on executavel de verdade: tem addon.xml e codigo Python proprio."""
    return (pasta_addon / "addon.xml").exists() and any(pasta_addon.rglob("*.py"))


def coletar_arquivos(pasta, projeto):
    """Arquivos do zip: base pronta + add-ons novos completos do repositorio."""
    pasta, projeto = pathlib.Path(pasta), pathlib.Path(projeto)
    arquivos = {}
    for f in sorted(pasta.rglob("*")):
        r = f.relative_to(pasta)
        if f.is_file() and r.parts[0] not in FORA and "__pycache__" not in r.parts and f.suffix != ".pyc":
            arquivos[r.as_posix()] = f
    for nome in ("versao-auraplay.txt", "arquivos-auraplay.txt"):
        arquivos.pop(nome, None)

    novos = []
    for addon in sorted((projeto / "addons").iterdir()):
        if not addon.is_dir() or not _completo(addon):
            continue
        # Novo na base entra; o servico de add-ons entra sempre atualizado.
        if f"addons/{addon.name}/addon.xml" in arquivos and addon.name != "service.auraplay.addons":
            continue
        for f in sorted(addon.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                arquivos[f"addons/{addon.name}/" + f.relative_to(addon).as_posix()] = f
        novos.append(addon.name)

    # Manifesto: todo add-on que entrou precisa estar listado para o Kodi ligar.
    manifesto = "system/addon-manifest.xml"
    if novos and manifesto in arquivos:
        texto = arquivos[manifesto].read_text(encoding="utf-8")
        faltam = [n for n in novos if f"<addon>{n}</addon>" not in texto]
        if faltam:
            entrada = "".join(f"  <addon>{n}</addon>\n" for n in faltam)
            arquivos[manifesto] = texto.replace("</addons>", entrada + "</addons>").encode("utf-8")
    return arquivos, novos


def main(argv):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.serialization import pkcs12

    pasta, extras, saida, codigo, endereco, assinatura = argv[1:]
    pasta, extras, saida, assinatura = map(pathlib.Path, (pasta, extras, saida, assinatura))
    projeto = pathlib.Path(__file__).resolve().parent.parent
    arquivos, novos = coletar_arquivos(pasta, projeto)
    print("add-ons novos no pacote:", ", ".join(novos) or "nenhum", file=sys.stderr)
    assert "AuraPlay.exe" in arquivos and "addons/service.auraplay.atualizador/addon.xml" in arquivos
    assert "addons/service.auraplay.addons/addon.xml" in arquivos

    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(extras.iterdir()):
            z.write(f, f.name)
        for nome, f in arquivos.items():
            if isinstance(f, bytes):
                z.writestr("AuraPlay/" + nome, f)
            else:
                z.write(f, "AuraPlay/" + nome)
        z.writestr("AuraPlay/arquivos-auraplay.txt", "\n".join([*arquivos, "arquivos-auraplay.txt", "versao-auraplay.txt"]))
        z.writestr("AuraPlay/versao-auraplay.txt", codigo)

    dados = saida.read_bytes()
    sha = hashlib.sha256(dados).hexdigest()
    chave = pkcs12.load_key_and_certificates((assinatura / "aura-play.jks").read_bytes(), (assinatura / "senha.txt").read_bytes().strip())[0]
    texto = f"AuraPlay-Windows {codigo} {len(dados)} {sha}"
    print(json.dumps({"codigo": int(codigo), "endereco": endereco, "tamanho": len(dados), "sha256": sha,
                      "assinatura": base64.b64encode(chave.sign(texto.encode(), padding.PKCS1v15(), hashes.SHA256())).decode()}, indent=2))


if __name__ == "__main__":
    main(sys.argv)
