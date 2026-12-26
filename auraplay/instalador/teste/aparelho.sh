#!/usr/bin/env bash
# Testa o instalador num aparelho Android de verdade (emulado): toca nos botoes como uma pessoa.
# uso: aparelho.sh <instalador.apk> <completo|abre|antiga|espaco>
# espaco: TV Stick cheio; o instalador diz quanto falta e segue depois de liberar.
# antiga: o aparelho ja tem uma versao com outra assinatura, que precisa sair antes.
set -uo pipefail
apk=$1; modo=$2;
. "$(dirname "$0")/toques.sh"

for i in $(seq 30); do adb shell ping -c1 -W2 github.com >/dev/null 2>&1 && break; sleep 2; done
if [ "$modo" = antiga ]; then
  curl -sSLf -o antiga.apk https://github.com/valdiroliveira20-rgb/aura-play/releases/download/v21.3-teste1/AuraPlay.apk || exit 1
  adb install antiga.apk || exit 1
fi
adb install -r "$apk" || exit 1
adb logcat -c
adb shell am start -W -n app.auraplay.instalador/.atualizar.Principal
if [ "$modo" = abre ]; then   # Android antigo: prova o https; o processador emulado nao e ARM.
  espera 60 "Instalar|Aparelho não compatível"; foto antigo; exit 0
fi
if [ "$modo" = espaco ]; then
  livre(){ adb shell df -k /data | tail -1 | awk '{print int($4/1024)}'; }
  enche(){ adb shell fallocate -l $(( ($(livre) - $1) * 1024 * 1024 )) /data/local/tmp/cheio; echo "livre: $(livre) MB"; }
  adb root; sleep 5; adb wait-for-device; enche 550
  adb shell appops set app.auraplay.instalador REQUEST_INSTALL_PACKAGES allow
  adb shell am start -W -n app.auraplay.instalador/.atualizar.Principal
  espera 60 "Instalar"; toca "Instalar"
  espera 20 "Pouco espaço livre"; foto 1-pouco-espaco; arvore | grep -oE 'text="Libere mais [0-9]+ MB'
  pede=$(arvore | grep -oE 'Libere mais [0-9]+' | grep -oE '[0-9]+')
  # Libera exatamente o que a tela pediu: tem que bastar.
  adb shell rm /data/local/tmp/cheio; enche $((550 + pede)); toca "Verificar de novo"
  espera 400 "Do you want.*"; toca "Install|Update"
  espera 240 "Aura Play instalado"; foto 2-instalado; echo "livre: $(livre) MB"; exit 0
fi
if [ "$modo" = antiga ]; then
  adb shell appops set app.auraplay.instalador REQUEST_INSTALL_PACKAGES allow
  adb shell am start -W -n app.auraplay.instalador/.atualizar.Principal
  espera 60 "Atualizar"; foto 1-atualizar; toca "Atualizar"
  espera 400 "Do you want.*"; toca "Install|Update"
  espera 240 "Há uma versão antiga"; foto 2-versao-antiga; toca "Remover a antiga"
  espera 30 "Do you want to uninstall.*"; foto 3-remover; toca "OK|Uninstall"
  espera 400 "Do you want to install.*"; toca "Install|Update"
  espera 240 "Aura Play instalado"; foto 4-instalado
  adb shell dumpsys package app.auraplay.tv | grep -E "versionCode" | grep -q 2103000 && { echo "ficou a antiga"; exit 1; }
  adb shell dumpsys package app.auraplay.tv | grep -E "versionCode"; exit 0
fi
espera 60 "Instalar"; sleep 1; foto 1-inicio
adb shell settings put system user_rotation 1; adb shell settings put system accelerometer_rotation 0; sleep 3; foto 1-deitado
adb shell settings put system user_rotation 0; sleep 3
toca "Instalar"
espera 20 "Falta uma permissão"; foto 2-permissao
toca "Abrir a permissão"; sleep 4; foto 3-ajuste-do-android
adb shell appops set app.auraplay.instalador REQUEST_INSTALL_PACKAGES allow
adb shell input keyevent BACK
espera 20 "Baixando.*|Do you want.*"; foto 4-baixando
# Internet cai no meio: tem que continuar sozinho. (Se o download ja acabou, nao ha o que cortar.)
if arvore | grep -q "Baixando"; then
  adb shell svc wifi disable; adb shell svc data disable; sleep 12; foto 5-sem-internet
  adb shell svc wifi enable; adb shell svc data enable
fi
espera 400 "Install|Update|Do you want"; foto 6-confirmacao
toca "Install|Update"
espera 240 "Aura Play instalado"; sleep 1; foto 7-instalado
adb shell pm path app.auraplay.tv | grep -q package || exit 1
adb shell dumpsys package app.auraplay.tv | grep -E "versionCode|primaryCpuAbi"
for p in RECORD_AUDIO WRITE_EXTERNAL_STORAGE READ_EXTERNAL_STORAGE READ_MEDIA_VIDEO READ_MEDIA_AUDIO READ_MEDIA_IMAGES; do
  adb shell pm grant app.auraplay.tv android.permission.$p 2>/dev/null; done
toca "Abrir o Aura Play"; sleep 45; foto 8-aura-play-a; sleep 60; foto 8-aura-play-b
adb shell pidof app.auraplay.tv && echo "Aura Play aberto" || { echo "Aura Play nao ficou aberto"; adb logcat -d | grep -iE "auraplay|DEBUG|AndroidRuntime" | tail -60; }
adb shell am start -n app.auraplay.instalador/.atualizar.Principal
espera 60 "Tudo certo"; foto 9-ja-instalado
