"""Monta o Aura Play para Windows sobre os programas oficiais do Kodi 21.3 (64 bits).

uso: python montar_windows.py <pasta do Kodi ja extraido> <pasta dos pacotes> <pasta de saida nova>
"""
import ctypes
import pathlib
import shutil
import struct
import subprocess
import sys
import zipfile
from ctypes import wintypes

from corrigir_pastas import corrigir
from corrigir_qualidade import ajustes

aqui = pathlib.Path(__file__).resolve().parent
projeto = aqui.parent
base, pacotes, saida = map(pathlib.Path, sys.argv[1:])
assert not saida.exists(), "a pasta de saida ja existe"

shutil.copytree(base, saida, ignore=lambda d, n: {"portable_data"} if pathlib.Path(d) == base else set())

# Tela, idioma, imagens e ajustes do projeto por cima da base.
for a in (projeto / "addons").iterdir():
    destino = saida / "addons" / a.name
    if (a / "addon.xml").exists() and destino.exists():
        soltos = {"media"} if a.name == "skin.estuary" else set()
        shutil.copytree(a, destino, dirs_exist_ok=True,
                        ignore=lambda d, n, a=a, soltos=soltos: soltos if pathlib.Path(d) == a else set())
shutil.copytree(projeto / "addons/skin.estuary/media/aura", saida / "addons/skin.estuary/media/aura", dirs_exist_ok=True)
for nome in ("addon-manifest.xml", "settings/settings.xml", "keymaps/keyboard.xml", "keymaps/remote.xml"):
    shutil.copy2(projeto / "system" / nome, saida / "system" / nome)
# So no computador: no Android quem atualiza e o proprio aplicativo.
shutil.copytree(aqui / "windows/service.auraplay.atualizador", saida / "addons/service.auraplay.atualizador")
# Add-ons automaticos em todos os aparelhos: no Android vai embutido, aqui copia igual.
shutil.copytree(projeto / "addons/service.auraplay.addons", saida / "addons/service.auraplay.addons")
manifesto = saida / "system/addon-manifest.xml"
manifesto.write_text(manifesto.read_text(encoding="utf-8").replace("</addons>", "  <addon>service.auraplay.atualizador</addon>\n</addons>"), encoding="utf-8")
shutil.copytree(projeto / "media", saida / "media", dirs_exist_ok=True)
shutil.copy2(projeto / "privacy-policy.txt", saida / "privacy-policy.txt")
shutil.copy2(projeto / "LICENSE.md", saida / "LICENSE.md")
shutil.copytree(projeto / "LICENSES", saida / "LICENSES", dirs_exist_ok=True)

# Leitor de canais e modulo de video: pacotes oficiais com os ajustes do projeto.
for zipado in pacotes.glob("*.zip"):
    nome = zipado.name.rsplit("-", 1)[0]
    shutil.rmtree(saida / "addons" / nome, ignore_errors=True) if nome != "resource.language.pt_br" else None
    if nome != "resource.language.pt_br":
        with zipfile.ZipFile(zipado) as z:
            z.extractall(saida / "addons")
subprocess.run([sys.executable, str(aqui / "preparar_leitor.py"), str(saida / "addons/pvr.iptvsimple")], check=True)
ajustes(saida / "addons/inputstream.adaptive/resources/settings.xml")

# Nome do programa: o espaco reservado para o texto comporta ate 11 letras.
exe = saida / "AuraPlay.exe"
(saida / "kodi.exe").rename(exe)
d = exe.read_bytes()
antes = b"\0" * 8 + b"Kodi" + b"\0" * 8 + b"20"
assert d.count(antes) == 1, d.count(antes)
exe.write_bytes(d.replace(antes, b"\0" * 8 + b"AuraPlay" + b"\0" * 4 + b"20"))
corrigir(exe)

# Icone e descricao do arquivo.
k = ctypes.WinDLL("kernel32", use_last_error=True)
H, P, D = wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD
k.LoadLibraryExW.restype = H; k.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, H, D]
k.FreeLibrary.argtypes = [H]
k.FindResourceExW.restype = H; k.FindResourceExW.argtypes = [H, P, P, wintypes.WORD]
k.SizeofResource.restype = D; k.SizeofResource.argtypes = [H, H]
k.LoadResource.restype = H; k.LoadResource.argtypes = [H, H]
k.LockResource.restype = P; k.LockResource.argtypes = [H]
k.BeginUpdateResourceW.restype = H; k.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
k.UpdateResourceW.argtypes = [H, P, P, wintypes.WORD, ctypes.c_char_p, D]
k.EndUpdateResourceW.argtypes = [H, wintypes.BOOL]
NOME = ctypes.WINFUNCTYPE(wintypes.BOOL, H, P, P, ctypes.c_ssize_t)
IDIOMA = ctypes.WINFUNCTYPE(wintypes.BOOL, H, P, P, wintypes.WORD, ctypes.c_ssize_t)
k.EnumResourceNamesW.argtypes = [H, P, NOME, ctypes.c_ssize_t]
k.EnumResourceLanguagesW.argtypes = [H, P, P, IDIOMA, ctypes.c_ssize_t]
ICONE, GRUPO, VERSAO = 3, 14, 16

m = k.LoadLibraryExW(str(exe), None, 2)
assert m, ctypes.get_last_error()
achados = []


def lista(tipo):
    def nome(h, t, n, _):
        texto = n if (n or 0) < 65536 else ctypes.wstring_at(n)
        def idioma(h, t, n2, l, _):
            achados.append((tipo, texto, l))
            return True
        k.EnumResourceLanguagesW(h, t, n, IDIOMA(idioma), 0)
        return True
    k.EnumResourceNamesW(m, tipo, NOME(nome), 0)


lista(GRUPO); lista(VERSAO)
versoes = []
for tipo, nome, l in achados:
    if tipo == VERSAO:
        r = k.FindResourceExW(m, VERSAO, nome, l)
        versoes.append((nome, l, ctypes.string_at(k.LockResource(k.LoadResource(m, r)), k.SizeofResource(m, r))))
k.FreeLibrary(m)
print("recursos:", achados)

ico = (projeto / "tools/windows/packaging/media/application.ico").read_bytes()
grupo = ico[:6]
u = k.BeginUpdateResourceW(str(exe), False)
assert u, ctypes.get_last_error()
idiomas = {l for t, _, l in achados if t == GRUPO}
for i in range(struct.unpack_from("<H", ico, 4)[0]):
    cab, tam, pos = struct.unpack_from("<8sII", ico, 6 + 16 * i)
    grupo += cab + struct.pack("<IH", tam, 900 + i)
    for l in idiomas:
        assert k.UpdateResourceW(u, ICONE, 900 + i, l, ico[pos:pos + tam], tam)
vivos = []
for tipo, nome, l in achados:
    if tipo == GRUPO:
        ref = nome if isinstance(nome, int) else ctypes.cast(ctypes.c_wchar_p(nome), P)
        assert k.UpdateResourceW(u, GRUPO, ref, l, grupo, len(grupo))
for nome, l, v in versoes:
    v = v.replace("Kodi".encode("utf-16le"), "Aura".encode("utf-16le")).replace("kodi".encode("utf-16le"), "aura".encode("utf-16le"))
    assert k.UpdateResourceW(u, VERSAO, nome, l, v, len(v))
assert k.EndUpdateResourceW(u, False), ctypes.get_last_error()

csc = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
subprocess.run([csc, "/nologo", "/target:winexe", "/codepage:65001", f"/out:{saida / 'Radio.exe'}",
                f"/win32icon:{projeto / 'tools/windows/packaging/media/application.ico'}", str(aqui / "windows/Radio.cs")], check=True)
print("pronto:", saida)
