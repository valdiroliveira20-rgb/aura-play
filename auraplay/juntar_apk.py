"""Junta os APKs de 32 e 64 bits em um so. Depois e preciso alinhar e assinar.

uso: python juntar_apk.py <32 bits.apk> <64 bits.apk> <saida.apk>
"""
import re
import sys
import zipfile

a32, a64, saida = sys.argv[1:]


def copia(origem, item, destino):
    novo = zipfile.ZipInfo(item.filename, item.date_time)
    novo.compress_type = item.compress_type
    novo.external_attr = item.external_attr
    destino.writestr(novo, origem.read(item))


def comum(nome):
    """libdvdnav-arm.so e libdvdnav-aarch64.so sao a mesma peca."""
    return re.sub(r"-(arm|aarch64)\.so$", ".so", nome)


def assinatura(nome):
    return nome.startswith("META-INF/") and nome.endswith((".SF", ".RSA", ".DSA", ".EC", "MANIFEST.MF"))


with zipfile.ZipFile(a32) as z32, zipfile.ZipFile(a64) as z64, zipfile.ZipFile(saida, "w") as z:
    libs = [i for i in z64.infolist() if i.filename.startswith("lib/arm64-v8a/")]
    nomes32 = {comum(i.filename.split("/")[-1]) for i in z32.infolist() if i.filename.startswith("lib/armeabi-v7a/")}
    nomes64 = {comum(i.filename.split("/")[-1]) for i in libs}
    assert libs and nomes32, "faltam as bibliotecas de um dos lados"
    assert nomes32 == nomes64, ("bibliotecas diferentes", nomes32 ^ nomes64)
    for nome in ("libauraplay.so", "libpvr.iptvsimple.so", "libinputstream.adaptive.so"):
        assert nome in nomes32, "faltou " + nome
    for nome in ("assets/addons/pvr.iptvsimple/resources/canais.m3u", "assets/addons/resource.language.pt_br/addon.xml", "assets/addons/inputstream.adaptive/addon.xml"):
        z32.getinfo(nome)
    for i in z32.infolist():
        if not assinatura(i.filename):
            copia(z32, i, z)
    for i in libs:
        copia(z64, i, z)
print("junto:", len(nomes32), "bibliotecas de cada tipo")
