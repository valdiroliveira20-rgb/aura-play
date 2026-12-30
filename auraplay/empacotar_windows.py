"""Gera o AuraPlay-PC.zip e a parte "windows" da lista de versoes, assinada.

uso: python empacotar_windows.py <pasta pronta do Aura Play> <pasta com Instalar.bat e LEIA-ME> <saida.zip> <codigo> <endereco> <pasta da assinatura>
"""
import base64
import hashlib
import json
import pathlib
import sys
import zipfile

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import pkcs12

pasta, extras, saida, codigo, endereco, assinatura = sys.argv[1:]
pasta, extras, saida, assinatura = map(pathlib.Path, (pasta, extras, saida, assinatura))
FORA = {"portable_data", "atualizacao"}

arquivos = {}
for f in sorted(pasta.rglob("*")):
    r = f.relative_to(pasta)
    if f.is_file() and r.parts[0] not in FORA and "__pycache__" not in r.parts and f.suffix != ".pyc":
        arquivos[r.as_posix()] = f
for nome in ("versao-auraplay.txt", "arquivos-auraplay.txt"):
    arquivos.pop(nome, None)
# Add-ons automaticos em todos os aparelhos: garante o servico no pacote do PC
# mesmo quando a montagem partiu do pacote anterior, sem ele.
servico = pathlib.Path(__file__).resolve().parent.parent / "addons/service.auraplay.addons"
for f in sorted(servico.rglob("*")):
    if f.is_file():
        arquivos["addons/service.auraplay.addons/" + f.relative_to(servico).as_posix()] = f
assert "AuraPlay.exe" in arquivos and "addons/service.auraplay.atualizador/addon.xml" in arquivos
assert "addons/service.auraplay.addons/addon.xml" in arquivos

with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in sorted(extras.iterdir()):
        z.write(f, f.name)
    for nome, f in arquivos.items():
        z.write(f, "AuraPlay/" + nome)
    z.writestr("AuraPlay/arquivos-auraplay.txt", "\n".join([*arquivos, "arquivos-auraplay.txt", "versao-auraplay.txt"]))
    z.writestr("AuraPlay/versao-auraplay.txt", codigo)

dados = saida.read_bytes()
sha = hashlib.sha256(dados).hexdigest()
chave = pkcs12.load_key_and_certificates((assinatura / "aura-play.jks").read_bytes(), (assinatura / "senha.txt").read_bytes().strip())[0]
texto = f"AuraPlay-Windows {codigo} {len(dados)} {sha}"
print(json.dumps({"codigo": int(codigo), "endereco": endereco, "tamanho": len(dados), "sha256": sha,
                  "assinatura": base64.b64encode(chave.sign(texto.encode(), padding.PKCS1v15(), hashes.SHA256())).decode()}, indent=2))
