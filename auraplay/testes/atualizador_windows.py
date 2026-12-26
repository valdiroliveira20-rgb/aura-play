"""Testes do atualizador do computador, com um Aura Play de mentira e um servidor local.

uso: python atualizador_windows.py <pasta de trabalho nova> <pasta da assinatura>
"""
import http.server
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

aqui = pathlib.Path(__file__).resolve().parent.parent
base, assinatura = pathlib.Path(sys.argv[1]).resolve(), sys.argv[2]
base.mkdir(parents=True)
sys.path.insert(0, str(aqui / "windows/service.auraplay.atualizador"))
from atualizar_pc import Atualizador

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
        (p / "AuraPlay.exe").write_bytes(b"programa" * 20000)
        (p / "addons/service.auraplay.atualizador").mkdir(); (p / "addons/service.auraplay.atualizador/addon.xml").write_text("x")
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


def roda(caso):
    """Uma sessao inteira: abre, procura, fecha."""
    a = Atualizador(base / caso, URL + caso + ".json", espera=lambda s: time.sleep(0.05))
    a.iniciar()
    try:
        a.procurar()
    except Exception as e:
        a.anotar(f"sem atualizar agora: {e}")
    a.trocar()


def nova(d):
    assert le(d / "versao-auraplay.txt") == "2" and le(d / "addons/um/muda.txt") == "novo" and le(d / "entra.txt") == "novo"
    assert not (d / "sai.txt").exists() and le(d / "portable_data/meu.txt") == "meu" and le(d / "addons/um/igual.txt") == "igual"
    assert not (d / "atualizacao/novo").exists()


def velha(d):
    assert le(d / "versao-auraplay.txt") == "1" and le(d / "addons/um/muda.txt") == "velho" and le(d / "sai.txt") == "velho"
    assert not (d / "entra.txt").exists()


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
    a = Atualizador(d, URL + "energia.json"); a.procurar()
    # como se a energia caisse no meio: um arquivo ja trocado e outro fora do lugar
    a.marca_trocando.write_text("2")
    os.replace(d / "atualizacao/novo/addons/um/muda.txt", d / "addons/um/muda.txt")
    (d / "atualizacao/antigo").mkdir(); os.replace(d / "grande.bin", d / "atualizacao/antigo/grande.bin")
    a.iniciar(); nova(d); assert (d / "grande.bin").stat().st_size == 600000


def anotacao_estragada():
    d, j = monta("estragada"); lista("estragada", j)
    (d / "atualizacao").mkdir(); (d / "atualizacao/pronta.txt").write_bytes(bytes(7))
    roda("estragada"); nova(d)


def programa_aberto():
    """O AuraPlay.exe e trocado enquanto ainda esta rodando."""
    d, j = monta("rodando"); lista("rodando", j)
    os.remove(d / "AuraPlay.exe"); shutil.copy(r"C:\Windows\System32\cmd.exe", d / "AuraPlay.exe")
    p = subprocess.Popen([str(d / "AuraPlay.exe"), "/k"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    time.sleep(1); roda("rodando"); assert p.poll() is None; nova(d); assert (d / "AuraPlay.exe").read_bytes()[:8] == b"programa"
    p.stdin.close(); p.wait(10); roda("rodando"); assert not (d / "atualizacao/antigo").exists()


def escapa():
    """Nada pode ser gravado fora da pasta nem nos dados da pessoa."""
    d, j = monta("escapa"); z = base / "srv/escapa.zip"
    a = Atualizador(d); a.area.mkdir(); shutil.copy(z, a.pacote)
    with zipfile.ZipFile(a.pacote, "a") as f:
        for n in ("../fora.txt", "portable_data/meu.txt", "C:/fora.txt", "a/../../fora.txt"):
            f.writestr("AuraPlay/" + n, "mau")
    a._preparar(); assert not [x for x in base.rglob("fora.txt")] and not (a.novo / "portable_data").exists()


def servidor_fora():
    d, j = monta("fora"); lista("fora", dict(j, endereco=URL + "nao-existe.zip")); roda("fora"); velha(d)


casos = [anotacao_estragada, programa_aberto, escapa, normal, corte, assinatura_falsa, defeito, travado, energia, servidor_fora]
ruim = 0
with ThreadPoolExecutor(5) as t:
    for f, r in [(f, t.submit(f)) for f in casos]:
        try:
            r.result(); print("ok    ", f.__name__)
        except Exception as e:
            ruim += 1; print("FALHOU", f.__name__, type(e).__name__, e)
sys.exit(ruim)
