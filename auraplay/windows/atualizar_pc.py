"""Mantem o Aura Play do computador atualizado sozinho.

Roda dentro do proprio Aura Play: procura versao nova, baixa em segundo plano, confere a assinatura e separa so os
arquivos que mudaram. A troca acontece quando a pessoa fecha o Aura Play; se algo falhar, volta tudo como estava.
Se faltar energia no meio, termina na proxima abertura. Os dados da pessoa (portable_data) nunca sao tocados.

O Windows deixa trocar o nome de um programa aberto: por isso ate o AuraPlay.exe pode ser trocado daqui.
"""
import base64
import hashlib
import json
import os
import pathlib
import shutil
import time
import urllib.error
import urllib.request
import zipfile
import zlib

LISTA = "https://raw.githubusercontent.com/valdiroliveira20-rgb/aura-play/main/auraplay/instalador.json"
# Parte publica da assinatura definitiva do Aura Play: so pacote assinado por ela e aceito.
CHAVE = int.from_bytes(base64.b64decode("nwdsCvqugq/hUZCDl7sVgFoDUR25CpJIV/Mz42Ca5zHaTRbN57dYcIfXfe/d60sNbL+StZMCDRuOH8bVw+SYcydnanPc8mTImOsUGBNWKdoBSK8Cpouh3k2/KkaprS/sJwOf8bzyBTawc+7RjUb9KN87Vnb9iLUQEbBK2SlrJjnJpWAIrZB3A+786LXlX0wIZr3cEPF0dUsHpOiWZx2akTJbIDXj1/YMNLIWy+siA14kyhPyLUgEX1vPGXRJuhl+9eg++7RlBEx/5N/XW6V+h702BQn0urFWuXV4OMu1+cVWrfFfqtughTzVvI9dM4v8icVdDR1/5wW7tGAUHaqPmQ=="), "big")
VERSAO, CONTEUDO = "versao-auraplay.txt", "arquivos-auraplay.txt"
PROTEGIDOS = {"portable_data", "atualizacao"}
SHA256_ASN1 = bytes.fromhex("3031300d060960864801650304020105000420")


class Parou(Exception):
    """O Aura Play esta fechando."""


def assinado(texto, assinatura):
    """RSA PKCS#1 v1.5 com SHA-256."""
    tam = (CHAVE.bit_length() + 7) // 8
    s = base64.b64decode(assinatura)
    if len(s) != tam:
        return False
    fim = b"\0" + SHA256_ASN1 + hashlib.sha256(texto.encode()).digest()
    certo = b"\0\1" + b"\xff" * (tam - len(fim) - 2) + fim
    return pow(int.from_bytes(s, "big"), 65537, CHAVE).to_bytes(tam, "big") == certo


class Atualizador:
    def __init__(self, raiz, lista=LISTA, ssl=None, espera=time.sleep, parar=lambda: False):
        self.raiz = pathlib.Path(raiz)
        self.lista, self.ssl, self.espera, self.parar = lista, ssl, espera, parar
        self.area = self.raiz / "atualizacao"
        self.novo, self.antigo = self.area / "novo", self.area / "antigo"
        self.pacote, self.dono = self.area / "pacote.zip", self.area / "pacote.sha256"
        self.marca_pronta, self.marca_trocando = self.area / "pronta.txt", self.area / "trocando.txt"

    # ------------------------------------------------------------ estado

    @staticmethod
    def _numero(arquivo):
        try:
            return int(arquivo.read_text())
        except (OSError, ValueError):  # nao existe ou foi estragado por queda de energia
            return 0

    def instalada(self):
        return self._numero(self.raiz / VERSAO)

    def pronta(self):
        return self._numero(self.marca_pronta)

    def anotar(self, texto):
        try:
            self.area.mkdir(exist_ok=True)
            f = self.area / "registro.txt"
            if f.exists() and f.stat().st_size > 200000:
                f.unlink()
            with f.open("a", encoding="utf-8") as r:
                r.write(time.strftime("%d/%m/%Y %H:%M:%S ") + texto + "\n")
        except OSError:
            pass

    @staticmethod
    def _gravar(arquivo, origem):
        """Grava de verdade no disco antes de seguir."""
        with open(arquivo, "wb") as s:
            shutil.copyfileobj(origem, s, 1 << 20)
            s.flush()
            os.fsync(s.fileno())

    def _marcar(self, arquivo, texto):
        import io
        self._gravar(arquivo, io.BytesIO(str(texto).encode()))

    def limpar(self):
        for f in (self.marca_pronta, self.marca_trocando, self.pacote, self.dono):
            f.unlink(missing_ok=True)
        shutil.rmtree(self.novo, ignore_errors=True)

    def iniciar(self):
        """Na abertura: termina uma troca interrompida e joga fora o que sobrou da anterior."""
        if self.marca_trocando.exists() and self.pronta() > self.instalada():
            self.anotar("terminando a troca interrompida")
            self.trocar()
        if not self.marca_trocando.exists():
            shutil.rmtree(self.antigo, ignore_errors=True)
        if self.marca_pronta.exists() and self.pronta() <= self.instalada():
            self.limpar()

    # ------------------------------------------------------------ procurar e baixar

    def _abrir(self, endereco, desde=0):
        cab = {"User-Agent": "AuraPlay-Atualizador"}
        if desde:
            cab["Range"] = f"bytes={desde}-"
        return urllib.request.urlopen(urllib.request.Request(endereco, headers=cab), timeout=30, context=self.ssl)

    def procurar(self):
        with self._abrir(self.lista) as r:
            w = json.loads(r.read(1 << 20)).get("windows")
        if not w:
            return
        codigo, tamanho, sha = int(w["codigo"]), int(w["tamanho"]), w["sha256"].lower()
        if codigo <= self.instalada() or codigo == self.pronta():
            return
        if not assinado(f"AuraPlay-Windows {codigo} {tamanho} {sha}", w["assinatura"]):
            raise ValueError("assinatura da lista nao confere")
        if shutil.disk_usage(self.raiz).free < tamanho * 5:
            raise OSError("pouco espaco livre no disco")
        self.area.mkdir(exist_ok=True)
        if not self.dono.exists() or self.dono.read_text() != sha:  # pedaco de outra versao nao serve
            self.limpar()
            self.dono.write_text(sha)
        self.anotar(f"baixando a versao {codigo}")
        self._baixar(w["endereco"], tamanho)
        h = hashlib.sha256()
        with self.pacote.open("rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        if h.hexdigest() != sha:
            self.limpar()
            raise ValueError("o arquivo veio com defeito")
        self._preparar()
        self._marcar(self.marca_pronta, codigo)
        self.pacote.unlink()
        self.dono.unlink()
        self.anotar(f"versao {codigo} pronta; entra quando o Aura Play fechar")

    def _baixar(self, endereco, tamanho):
        falhas = 0
        while True:
            feito = self.pacote.stat().st_size if self.pacote.exists() else 0
            if feito == tamanho:
                return
            if feito > tamanho:
                self.pacote.unlink()
                feito = 0
            try:
                with self._abrir(endereco, feito) as r, self.pacote.open("ab" if r.status == 206 else "wb") as s:
                    for b in iter(lambda: r.read(1 << 16), b""):
                        if self.parar():
                            raise Parou
                        s.write(b)
                        falhas = 0
                        if s.tell() > tamanho:
                            raise ValueError("arquivo maior que o esperado")
                if self.pacote.stat().st_size < tamanho:
                    raise ConnectionError("a internet caiu")
            except OSError as e:
                falhas += 1
                if falhas > 5 or isinstance(e, urllib.error.HTTPError) and e.code < 500:
                    raise
                self.espera(3 * falhas)
                if self.parar():
                    raise Parou

    # ------------------------------------------------------------ preparar e trocar

    def _igual(self, item, atual):
        try:
            if atual.stat().st_size != item.file_size:
                return False
            crc = 0
            with atual.open("rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    crc = zlib.crc32(b, crc)
            return crc == item.CRC
        except OSError:
            return False

    def _preparar(self):
        """Separa so o que mudou, para a troca ser instantanea."""
        shutil.rmtree(self.novo, ignore_errors=True)
        with zipfile.ZipFile(self.pacote) as z:
            for item in z.infolist():
                if self.parar():
                    raise Parou
                if item.is_dir() or not item.filename.startswith("AuraPlay/"):
                    continue
                nome = item.filename[len("AuraPlay/"):]
                partes = pathlib.PureWindowsPath(nome).parts
                if not partes or partes[0].lower() in PROTEGIDOS or ".." in partes or ":" in nome or nome[0] in "/\\":
                    continue
                if nome != VERSAO and self._igual(item, self.raiz / nome):
                    continue
                destino = self.novo / nome
                destino.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as f:
                    self._gravar(destino, f)
        if not (self.novo / VERSAO).exists():
            raise ValueError("pacote incompleto")

    def _mover(self, de, para, ate):
        para.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                return os.rename(de, para)
            except OSError:  # antivirus costuma segurar um arquivo por um instante
                if time.monotonic() > ate:
                    raise
                time.sleep(0.1)

    def trocar(self):
        """Devolve True quando a versao nova entrou inteira."""
        if self.pronta() <= self.instalada():
            return False
        self._marcar(self.marca_trocando, self.pronta())
        nomes = [f.relative_to(self.novo) for f in self.novo.rglob("*") if f.is_file()]
        # O numero da versao entra por ultimo: so conta como atualizado quando tudo entrou.
        nomes.sort(key=lambda n: n.name == VERSAO)
        sobras = self._sobras()
        ate = time.monotonic() + 2  # o Aura Play espera poucos segundos ao fechar
        feitos = []
        try:
            for n in nomes:
                feitos.append(n)
                if (self.raiz / n).exists():
                    (self.antigo / n).unlink(missing_ok=True)
                    self._mover(self.raiz / n, self.antigo / n, ate)
                self._mover(self.novo / n, self.raiz / n, ate)
        except OSError as e:
            ate = time.monotonic() + 2
            for n in reversed(feitos):
                if (self.raiz / n).exists() and not (self.novo / n).exists():
                    self._mover(self.raiz / n, self.novo / n, ate)
                if (self.antigo / n).exists() and not (self.raiz / n).exists():
                    self._mover(self.antigo / n, self.raiz / n, ate)
            self.marca_trocando.unlink()
            self.anotar(f"a troca falhou e foi desfeita: {e}")
            return False
        for n in sobras:
            try:
                (self.raiz / n).unlink()
            except OSError as e:
                self.anotar(f"sobrou {n}: {e}")
        self.anotar(f"atualizado para {self.instalada()}")
        self.limpar()
        shutil.rmtree(self.antigo, ignore_errors=True)
        return True

    def _sobras(self):
        """Arquivos que a versao anterior trazia e a nova nao traz mais."""
        try:
            velha = (self.raiz / CONTEUDO).read_text(encoding="utf-8").splitlines()
            nova = {n.lower() for n in (self.novo / CONTEUDO).read_text(encoding="utf-8").splitlines()}
        except OSError:
            return []
        sobras = []
        for n in velha:
            partes = pathlib.PureWindowsPath(n).parts
            if partes and n.lower() not in nova and partes[0].lower() not in PROTEGIDOS and ".." not in partes \
                    and ":" not in n and n[0] not in "/\\" and (self.raiz / n).is_file():
                sobras.append(n)
        return sobras


def principal():
    import ssl

    import xbmc
    import xbmcgui
    import xbmcvfs

    # A tela inicial chama a cada visita: um so por vez.
    janela = xbmcgui.Window(10000)
    if janela.getProperty("auraplay.atualizador"):
        return
    janela.setProperty("auraplay.atualizador", "1")
    monitor = xbmc.Monitor()
    certificados = ssl.create_default_context(cafile=xbmcvfs.translatePath("special://xbmc/system/certs/cacert.pem"))
    # O endereco alternativo e so para teste: a assinatura continua sendo exigida.
    a = Atualizador(xbmcvfs.translatePath("special://xbmc/"), os.environ.get("AURA_LISTA", LISTA), certificados,
                    monitor.waitForAbort, monitor.abortRequested)
    try:
        a.iniciar()
        espera = 20
        while not monitor.waitForAbort(espera):
            try:
                a.procurar()
                espera = 6 * 3600
            except Parou:
                break
            except Exception as e:  # sem internet ou lista ruim nunca atrapalha o uso
                a.anotar(f"sem atualizar agora: {e}")
                espera = 600
        a.trocar()
    except Exception as e:
        a.anotar(f"parou: {e!r}")


if __name__ == "__main__":
    principal()
