"""Download de add-ons: todos baixam, sem faltar e sem ciclo perpetuo.

Simula a politica do codigo (constantes lidas do C++/servico): falha de
rede tenta de novo apagando o parcial, pacote corrompido baixa de novo,
rede lenta tem limite, progresso anda de verdade e a fila sempre termina
(com sucesso ou erro claro), nunca carregando para sempre.

Rode: python3 auraplay/testes/test_addons_download.py
"""
import pathlib
import re
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
CPP = (RAIZ / "xbmc/addons/AddonInstaller.cpp").read_text(encoding="utf-8")
SERVICO = (RAIZ / "addons/service.auraplay.addons/atualizar_addons.py").read_text(
    encoding="utf-8")


def constante(nome, texto=CPP):
    return int(re.search(rf"{nome} = (\d+)", texto).group(1))


MAX_DOWNLOAD = constante("MAX_TENTATIVAS_DOWNLOAD")
MAX_PACOTE = constante("MAX_TENTATIVAS_PACOTE")
ESPERA_DEP = constante("ESPERA_MAX_DEPENDENCIA_SEG")


def percentual(progresso, total):
    """Mesma formula corrigida do OnJobProgress."""
    return min(100, progresso * 100 // total) if total > 0 else 0


def baixar(tentativas_que_falham, pacote_corrompido_vezes=0):
    """Modelo da politica: retorna (ok, downloads, parciais_apagados)."""
    downloads = apagados = 0
    for _ in range(MAX_PACOTE):
        for _ in range(MAX_DOWNLOAD):
            downloads += 1
            if tentativas_que_falham > 0:
                tentativas_que_falham -= 1
                apagados += 1  # parcial apagado entre tentativas
                continue
            break
        else:
            return False, downloads, apagados
        if pacote_corrompido_vezes > 0:
            pacote_corrompido_vezes -= 1
            apagados += 1  # corrompido apagado e baixa de novo
            continue
        return True, downloads, apagados
    return False, downloads, apagados


class TestCodigo(unittest.TestCase):
    def test_progresso_nao_fica_zero_nem_divide_por_zero(self):
        self.assertIn("progress * 100 / total", CPP)
        self.assertNotIn("100 / total * progress", CPP)
        self.assertIn("total > 0", CPP)

    def test_download_tenta_de_novo_e_apaga_parcial(self):
        self.assertGreaterEqual(MAX_DOWNLOAD, 3)
        self.assertIn("CFile::Delete(package); // parcial", CPP)
        self.assertIn("tentando de novo", CPP)

    def test_pacote_corrompido_baixa_de_novo(self):
        self.assertGreaterEqual(MAX_PACOTE, 3)
        self.assertIn("baixando de novo", CPP)
        self.assertIn("pacote invalido apos", CPP)

    def test_espera_dependencia_tem_limite(self):
        self.assertGreater(ESPERA_DEP, 0)
        self.assertIn("nao terminou em", CPP)

    def test_servico_confere_de_novo_se_falhar(self):
        self.assertIn("MAX_TENTATIVAS = 3", SERVICO)
        self.assertIn("ESPERA_ENTRE_TENTATIVAS", SERVICO)


class TestSimulacao(unittest.TestCase):
    def test_falha_duas_vezes_depois_baixa(self):
        ok, downloads, apagados = baixar(tentativas_que_falham=2)
        self.assertTrue(ok)
        self.assertEqual(downloads, 3)
        self.assertEqual(apagados, 2)

    def test_rede_morta_termina_com_erro_sem_ciclo(self):
        ok, downloads, _ = baixar(tentativas_que_falham=999)
        self.assertFalse(ok)
        self.assertEqual(downloads, MAX_DOWNLOAD)  # limitado, nao perpetuo

    def test_pacote_corrompido_uma_vez_depois_ok(self):
        ok, downloads, apagados = baixar(0, pacote_corrompido_vezes=1)
        self.assertTrue(ok)
        self.assertEqual(downloads, 2)
        self.assertEqual(apagados, 1)

    def test_corrompido_sempre_termina_com_erro(self):
        ok, downloads, _ = baixar(0, pacote_corrompido_vezes=999)
        self.assertFalse(ok)
        self.assertEqual(downloads, MAX_PACOTE)

    def test_todos_da_fila_baixam_um_falho_nao_segura_os_outros(self):
        fila = [0, 2, 999, 1, 0]  # falhas de rede de cada add-on
        resultados = [baixar(f)[0] for f in fila]
        self.assertEqual(resultados, [True, True, False, True, True])

    def test_progresso_anda_em_arquivo_grande_e_total_zero(self):
        self.assertEqual(percentual(0, 0), 0)
        self.assertEqual(percentual(50, 10000), 0)
        self.assertEqual(percentual(5000, 10000), 50)
        self.assertEqual(percentual(10000, 10000), 100)
        valores = [percentual(i, 10000) for i in range(0, 10001, 1000)]
        self.assertEqual(valores, sorted(valores))
        self.assertGreater(valores[-2], 0)  # nao fica preso no zero

    def test_rede_lenta_tempo_total_limitado(self):
        # Pior caso: cada tentativa estoura o stall do curl (20s sem dados)
        # + esperas entre tentativas; dependencia no maximo ESPERA_DEP.
        pior_download = MAX_DOWNLOAD * 20 + sum(i * 2 for i in range(1, MAX_DOWNLOAD))
        self.assertLess(pior_download, 120)
        self.assertLessEqual(ESPERA_DEP, 600)


if __name__ == "__main__":
    unittest.main(verbosity=2)
