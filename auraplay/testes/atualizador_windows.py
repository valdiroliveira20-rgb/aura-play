"""Testes do atualizador do computador, com um Aura Play de mentira e um servidor local.

uso: python atualizador_windows.py <pasta de trabalho nova> <pasta da assinatura>
"""
import http.server
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

aqui = pathlib.Path(__file__).resolve().parent.parent
base, assinatura = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2]
base.mkdir(parents=True)
CSC = r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
REFS = [f"/r:System.{n}.dll" for n in ("Web.Extensions", "IO.Compression", "IO.Compression.FileSystem")]
upd = base / "Atualizador.exe"
subprocess.run([CSC, "/nologo", "/target:winexe", "/codepage:65001", f"/out:{upd}", *REFS, str(aqui / "windows/Atualizador.cs")], check=True)
(base / "p.cs").write_text("class P{static void Main(){System.Threading.Thread.Sleep(9000);}}")
falso = base / "AuraPlay.exe"
subprocess.run([CSC, "/nologo", "/target:winexe", f"/out:{falso}", str(base / "p.cs")], check=True)

cortes = {}


class Servidor(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        f = base / "srv" / self.path[1:]
        if not f.exists():
            return self.send_error(404)
        d = f.read_bytes()
        de = int(self.headers["Range"][6:].split("-")[0]) if self.headers.get("Range") else 0
        self.send_response(206 if de else 200)
        self.send_header("Content-Length", str(len(d) - de))
        if de:
            self.send_header("Content-Range", f"bytes {de}-{len(d) - 1}/{len(d)}")
        self.end_headers()
        caso = self.path[1:].split(".")[0]
        if caso == "corte" and self.path.endswith("zip"):
            cortes[caso] = cortes.get(caso, []) + [de]
            if len(cortes[caso]) < 3:
                self.wfile.write(d[de:de + len(d) // 3])
                self.wfile.flush()
                self.connection.close()
                return
        self.wfile.write(d[de:])


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Servidor)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://localhost:{srv.server_port}/"
(base / "srv").mkdir()
(base / "extras").mkdir()
(base / "extras/LEIA-ME.txt").write_text("x")


def le(p):
    return p.read_text() if p.exists() else None


def monta(caso):
    d, n = base / caso, base / (caso + "-nova")
    for p in (d, n):
        (p / "addons/um").mkdir(parents=True)
        (p / "AuraPlay.exe").write_bytes(falso.read_bytes())
        (p / "Atualizador.exe").write_bytes(upd.read_bytes() + (b"" if p == d else b"novo"))
        (p / "addons/um/igual.txt").write_text("igual")
        (p / "grande.bin").write_bytes(os.urandom(600000))
    (d / "addons/um/muda.txt").write_text("velho"); (n / "addons/um/muda.txt").write_text("novo")
    (d / "sai.txt").write_text("velho"); (n / "entra.txt").write_text("novo")
    (d / "portable_data").mkdir(); (d / "portable_data/meu.txt").write_text("meu")
    (d / "versao-auraplay.txt").write_text("1")
    (d / "arquivos-auraplay.txt").write_text("AuraPlay.exe\nsai.txt\naddons/um/muda.txt\nportable_data/meu.txt\n../fora.txt")
    r = subprocess.run([sys.executable, str(aqui / "empacotar_windows.py"), str(n), str(base / "extras"),
                        str(base / "srv" / (caso + ".zip")), "2", URL + caso + ".zip", assinatura], check=True, capture_output=True, text=True)
    return d, json.loads(r.stdout)


def lista(caso, j):
    (base / "srv" / (caso + ".json")).write_text(json.dumps({"windows": j}))


def inicia(caso):
    return subprocess.Popen([str(base / caso / "Atualizador.exe")], env=dict(os.environ, AURA_LISTA=URL + caso + ".json"))


def roda(caso):
    return inicia(caso).wait(50)


def nova(d):
    assert le(d / "versao-auraplay.txt") == "2" and le(d / "addons/um/muda.txt") == "novo" and le(d / "entra.txt") == "novo"
    assert not (d / "sai.txt").exists() and le(d / "portable_data/meu.txt") == "meu" and le(d / "addons/um/igual.txt") == "igual"
    assert (d / "Atualizador.exe").read_bytes().endswith(b"novo") and not (d / "atualizacao/novo").exists()


def velha(d):
    assert le(d / "versao-auraplay.txt") == "1" and le(d / "addons/um/muda.txt") == "velho" and le(d / "sai.txt") == "velho"
    assert not (d / "entra.txt").exists() and not (d / "Atualizador.exe").read_bytes().endswith(b"novo")


def normal():
    d, j = monta("normal"); lista("normal", j); roda("normal"); nova(d)
    roda("normal"); nova(d); assert not (d / "atualizacao/antigo").exists()


def corte():
    d, j = monta("corte"); lista("corte", j); roda("corte"); nova(d)
    assert len(cortes["corte"]) == 3 and cortes["corte"][1] > 0 and cortes["corte"][2] > cortes["corte"][1], cortes


def assinatura_falsa():
    d, j = monta("falsa"); j["codigo"] = 3; lista("falsa", j); roda("falsa"); velha(d); assert not (d / "atualizacao/pacote.zip").exists()


def defeito():
    d, j = monta("defeito"); lista("defeito", j)
    z = base / "srv/defeito.zip"; b = bytearray(z.read_bytes()); b[5000] ^= 1; z.write_bytes(b)
    roda("defeito"); velha(d); assert not (d / "atualizacao/pacote.zip").exists()


def travado():
    d, j = monta("travado"); lista("travado", j)
    with open(d / "grande.bin", "rb"):  # aberto sem permitir troca, como faz um antivirus
        roda("travado"); velha(d)
    roda("travado"); nova(d)


def energia():
    d, j = monta("energia"); lista("energia", j)
    with open(d / "grande.bin", "rb"):
        roda("energia")
    # como se a energia caisse no meio: metade dos arquivos ja trocada
    os.replace(d / "atualizacao/novo/addons/um/muda.txt", d / "addons/um/muda.txt")
    roda("energia"); nova(d)


def anotacao_estragada():
    d, j = monta("estragada"); lista("estragada", j)
    (d / "atualizacao").mkdir(); (d / "atualizacao/pronta.txt").write_bytes(bytes(7))
    roda("estragada"); nova(d)


def aberto_na_troca():
    d, j = monta("natroca"); lista("natroca", j)
    with open(d / "grande.bin", "rb"):  # segura a troca o bastante para a pessoa abrir de novo
        p = inicia("natroca"); time.sleep(3)
        app = subprocess.Popen([str(d / "AuraPlay.exe")])
        time.sleep(3); velha(d)
    app.wait(); p.wait(50); nova(d)


def aberto():
    d, j = monta("aberto"); lista("aberto", j)
    app = subprocess.Popen([str(d / "AuraPlay.exe")])
    p = inicia("aberto"); time.sleep(2)
    assert inicia("aberto").wait(5) == 0  # segundo atualizador desiste
    app.wait(); p.wait(50); 
    # fechou antes da primeira busca: nada muda e a proxima abertura busca
    velha(d); roda("aberto"); nova(d)


def servidor_fora():
    d, j = monta("fora"); lista("fora", dict(j, endereco=URL + "nao-existe.zip")); assert roda("fora") == 0; velha(d)


casos = [anotacao_estragada, aberto_na_troca, normal, corte, assinatura_falsa, defeito, travado, energia, aberto, servidor_fora]
ruim = 0
with ThreadPoolExecutor(5) as t:
    for f, r in [(f, t.submit(f)) for f in casos]:
        try:
            r.result(); print("ok    ", f.__name__)
        except Exception as e:
            ruim += 1; print("FALHOU", f.__name__, type(e).__name__, e)
sys.exit(ruim)
