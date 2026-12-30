"""Atualizacao automatica de add-ons para todos os aparelhos e usuarios.

O padrao do sistema e "nunca atualizar" (general.addonupdates = 2) e quem ja
instalou guarda esse valor, por isso so mudar o padrao nao alcanca ninguem.
Este servico, embutido no aplicativo, liga a atualizacao automatica em toda
abertura e pede a conferencia dos repositorios. Os add-ons proprios do
Aura Play sao protegidos em CAddonUpdateRules::IsAutoUpdateable e so mudam
junto com o aplicativo.
"""
import json

import xbmc

# AUTO_UPDATES_ON em xbmc/addons/AddonSystemSettings.h
LIGADO = 0
ESPERA_INICIAL = 15          # nao disputar com a abertura da tela inicial
INTERVALO = 12 * 60 * 60     # aparelho ligado o dia todo tambem confere
MAX_TENTATIVAS = 3           # falha na conferencia tenta de novo logo
ESPERA_ENTRE_TENTATIVAS = 5 * 60


def definir(nome, valor):
    pedido = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "Settings.SetSettingValue",
        "params": {"setting": nome, "value": valor},
    }
    resposta = json.loads(xbmc.executeJSONRPC(json.dumps(pedido)))
    return resposta.get("result") is True


def conferir():
    ok = definir("general.addonupdates", LIGADO)
    ok = definir("general.addonnotifications", True) and ok
    if ok:
        xbmc.executebuiltin("UpdateAddonRepos")
        xbmc.log("Aura Play: atualizacao automatica de add-ons ligada", xbmc.LOGINFO)
    else:
        xbmc.log("Aura Play: nao consegui ligar a atualizacao de add-ons", xbmc.LOGWARNING)
    return ok


def main():
    monitor = xbmc.Monitor()
    if monitor.waitForAbort(ESPERA_INICIAL):
        return
    while True:
        ok = False
        for tentativa in range(1, MAX_TENTATIVAS + 1):
            try:
                ok = conferir()
            except Exception as erro:  # nunca derrubar o servico por uma conferencia
                xbmc.log(f"Aura Play: conferencia de add-ons falhou: {erro}", xbmc.LOGWARNING)
            if ok:
                break
            if tentativa < MAX_TENTATIVAS and monitor.waitForAbort(ESPERA_ENTRE_TENTATIVAS):
                return
        if monitor.waitForAbort(INTERVALO):
            return


if __name__ == "__main__":
    main()
