"""Copia um APK trocando so o numero da versao, para testar a atualizacao. Depois e preciso alinhar e assinar.

uso: python versao_anterior.py <original.apk> <saida.apk> <codigo>
"""
import struct
import sys
import zipfile

VERSION_CODE = 0x0101021B


def troca(d, codigo=None):
    """Sem codigo, so devolve o numero que esta la."""
    d, p, ids = bytearray(d), 8, []
    while p < len(d):
        tipo, cab, tam = struct.unpack_from("<HHI", d, p)
        if tipo == 0x0180:  # numeros dos atributos do Android
            ids = struct.unpack_from(f"<{(tam - cab) // 4}I", d, p + cab)
        if tipo == 0x0102:  # primeira etiqueta: <manifest>
            inicio, passo, quantos = struct.unpack_from("<HHH", d, p + 16 + 8)
            for i in range(quantos):
                a = p + 16 + inicio + i * passo
                nome = struct.unpack_from("<I", d, a + 4)[0]
                if nome < len(ids) and ids[nome] == VERSION_CODE:
                    if codigo is None:
                        return struct.unpack_from("<I", d, a + 16)[0]
                    struct.pack_into("<I", d, a + 16, codigo)
                    return bytes(d)
        p += tam
    raise SystemExit("numero da versao nao encontrado")


if __name__ == "__main__":
    origem, saida, codigo = sys.argv[1:]
    with zipfile.ZipFile(origem) as a, zipfile.ZipFile(saida, "w") as b:
        for i in a.infolist():
            if i.filename.startswith("META-INF/") and i.filename.endswith((".SF", ".RSA", ".MF", ".EC", ".DSA")):
                continue
            d = a.read(i)
            n = zipfile.ZipInfo(i.filename, i.date_time)
            n.compress_type, n.external_attr = i.compress_type, i.external_attr
            b.writestr(n, troca(d, int(codigo)) if i.filename == "AndroidManifest.xml" else d)
