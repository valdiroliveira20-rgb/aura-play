"""Prova, num aparelho Android ligado ao adb, que as pastas https mostram os arquivos.

uso: python pasta_https.py <AuraPlay.apk>
"""
import http.server
import io
import json
import pathlib
import socket
import subprocess
import sys
import threading
import time
import zipfile

APP = "app.auraplay.tv"
PAGINAS = {
    # do jeito das paginas de repositorio feitas a mao
    "/ponto/": '<table><tr><td><a href="../index.html">Início</a></td><td>-</td></tr>'
               '<tr><td><a href="./One.repo-1.15.zip">One.repo-1.15.zip</a></td><td>18/12/2025</td></tr>'
               '<tr><td><a href="./com%20espaco.txt">com espaco.txt</a></td><td>-</td></tr>'
               '<tr><td><a href="./a:b.txt">a:b.txt</a></td><td>-</td></tr>'
               '<tr><td><a href="./sub/">sub/</a></td><td>-</td></tr></table>',
    # do jeito que os servidores escrevem
    "/comum/": '<pre><a href="../">../</a>\n<a href="normal.txt">normal.txt</a>  26-Dec-2026 10:00  123\n'
               '<a href="pasta/">pasta/</a>  26-Dec-2026 10:00  -\n</pre>',
}
PORTA = 8899
# o Aura Play abre o zip para listar; se ele nao existir de verdade, some da pasta
_zip = io.BytesIO()
with zipfile.ZipFile(_zip, "w") as z:
    z.writestr("exemplo/leia.txt", "teste")
    z.writestr("exemplo/outro.txt", "teste")
ZIP = _zip.getvalue()
RAIZ = f"http://127.0.0.1:{PORTA}"
ESPERADO = {
    f"{RAIZ}/ponto": {"com espaco.txt": f"{RAIZ}/ponto/com%20espaco.txt", "a:b.txt": f"{RAIZ}/ponto/a:b.txt", "sub": f"{RAIZ}/ponto/sub/", "One.repo-1.15.zip": None},
    f"{RAIZ}/ponto/": {"com espaco.txt": f"{RAIZ}/ponto/com%20espaco.txt", "a:b.txt": f"{RAIZ}/ponto/a:b.txt", "sub": f"{RAIZ}/ponto/sub/", "One.repo-1.15.zip": None},
    f"{RAIZ}/comum/": {"normal.txt": f"{RAIZ}/comum/normal.txt", "pasta": f"{RAIZ}/comum/pasta/"},
}


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.endswith("/One.repo-1.15.zip"):
            i, f = 0, len(ZIP) - 1
            faixa = self.headers.get("Range", "")
            if faixa.startswith("bytes="):
                a, b = faixa[6:].split("-")
                i, f = (int(a), min(int(b), f) if b else f) if a else (max(0, len(ZIP) - int(b)), f)
            self.send_response(206 if faixa else 200)
            if faixa:
                self.send_header("Content-Range", f"bytes {i}-{f}/{len(ZIP)}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(f - i + 1))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(ZIP[i:f + 1])
            return
        c = self.path if self.path.endswith("/") else self.path + "/"
        if c not in PAGINAS:
            return self.send_error(404)
        corpo = PAGINAS[c].encode()
        self.send_response(200 if c == self.path else 301)
        if c != self.path:
            self.send_header("Location", c)
            corpo = b""
            self.send_header("Content-Length", "0")
        self.send_header("Content-Type", "text/html; charset=UTF-8")
        self.end_headers()
        self.wfile.write(corpo)

    do_HEAD = do_GET

    def log_message(self, *a):
        pass


def adb(*a, certo=True):
    r = subprocess.run(["adb", *a], capture_output=True, text=True)
    if certo and r.returncode:
        raise SystemExit(f"adb {a}: {r.stdout}{r.stderr}")
    return r.stdout


def rpc(metodo, **p):
    with socket.create_connection(("127.0.0.1", 9090), 5) as c:
        c.settimeout(30)
        c.sendall(json.dumps(dict(jsonrpc="2.0", id=7, method=metodo, params=p)).encode())
        b = ""
        while True:
            parte = c.recv(65536).decode()
            if not parte:
                raise OSError("fechou")
            b += parte
            while b:
                try:
                    o, n = json.JSONDecoder().raw_decode(b)
                except ValueError:
                    break
                b = b[n:]
                if o.get("id") == 7:
                    return o.get("result", o.get("error"))


def abre():
    # No emulador API 34 a primeira abertura as vezes trava na tela inicial
    # (Pastas https #11 e #12: 1 e 2 de 3 execucoes sem responder em 300s,
    # com o mesmo APK abrindo nas outras e no API 30). Em vez de esperar
    # mais, fecha e abre de novo: a segunda abertura ja encontra os dados
    # criados e responde. So falha de verdade se nenhuma responder.
    for tentativa in (1, 2):
        adb("shell", "am", "start", "-W", "-n", f"{APP}/.Splash")
        fim = time.time() + 240
        while time.time() < fim:
            try:
                if rpc("JSONRPC.Ping") == "pong":
                    return
            except (OSError, ValueError):
                pass
            time.sleep(3)
        print(f"tentativa {tentativa}: Aura Play nao respondeu; fechando e abrindo de novo")
        adb("shell", "am", "force-stop", APP, certo=False)
        time.sleep(5)
    print("o Aura Play nao respondeu; processo:", adb("shell", "pidof", APP, certo=False).strip() or "nenhum")
    print("QUEDA", adb("logcat", "-b", "crash", "-d", "-t", "60", certo=False))
    print("TELA", *[x.strip()[:200] for x in adb("shell", "dumpsys", "activity", "activities", certo=False).splitlines() if "ResumedActivity" in x])
    print("SISTEMA", *[x[:220] for x in adb("logcat", "-d", certo=False).splitlines() if APP in x or "AuraPlay" in x or "lowmemory" in x][-60:], sep="\n")
    print("REGISTRO", adb("shell", f"tail -n 40 /data/media/0/Android/data/{APP}/files/.auraplay/temp/auraplay.log", certo=False))
    subprocess.run("mkdir -p telas; adb exec-out screencap -p > telas/erro.png", shell=True)
    raise SystemExit(1)


threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", PORTA), Site).serve_forever, daemon=True).start()
adb("root")
time.sleep(5)
adb("wait-for-device")
adb("reverse", f"tcp:{PORTA}", f"tcp:{PORTA}")
adb("forward", "tcp:9090", "tcp:9090")
adb("install", "-r", sys.argv[1])
for p in ("RECORD_AUDIO", "WRITE_EXTERNAL_STORAGE", "READ_EXTERNAL_STORAGE", "READ_MEDIA_VIDEO", "READ_MEDIA_AUDIO", "READ_MEDIA_IMAGES"):
    adb("shell", "pm", "grant", APP, f"android.permission.{p}", certo=False)
adb("shell", "appops", "set", APP, "MANAGE_EXTERNAL_STORAGE", "allow", certo=False)
abre()
achado = adb("shell", f"find /data/media/0/Android/data/{APP} -type d -name userdata 2>/dev/null", certo=False).split()
print("dados:", achado)
adb("shell", "am", "force-stop", APP)
fontes = "".join(f'<source><name>f{i}</name><path pathversion="1">{u}</path><allowsharing>true</allowsharing></source>' for i, u in enumerate(ESPERADO))
pathlib.Path("sources.xml").write_text(f'<sources><files><default pathversion="1"></default>{fontes}</files></sources>')
destino = achado[0] + "/sources.xml"
adb("push", "sources.xml", destino, certo=False)
adb("shell", f"chown $(stat -c %u:%g {achado[0]}) {destino}; chmod 660 {destino}", certo=False)
assert "f0" in adb("shell", "cat", destino), "as origens nao foram gravadas"
abre()
falhas = 0
for pasta, quero in ESPERADO.items():
    r = rpc("Files.GetDirectory", directory=pasta, media="files")
    veio = {f["label"]: f["file"] for f in r.get("files") or []}
    # o conteudo de um zip aparece como pasta zip://; basta ele estar na lista
    ok = set(veio) == set(quero) and all(v is None or veio[k] == v for k, v in quero.items())
    print("ok" if ok else "FALHOU", pasta, veio or r)
    falhas += not ok
sys.exit(1 if falhas else 0)
