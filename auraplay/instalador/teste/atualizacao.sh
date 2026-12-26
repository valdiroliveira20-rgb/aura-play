#!/usr/bin/env bash
# Prova que um Aura Play instalado se atualiza pela lista publicada.
# uso: atualizacao.sh <versao anterior.apk> <codigo novo> <sozinho|confirma|permissao>
set -uo pipefail
antes=$1; novo=$2; modo=$3; app=app.auraplay.tv
. "$(dirname "$0")/toques.sh"
versao(){ adb shell dumpsys package $app | grep -oE "versionCode=[0-9]+" | head -1 | cut -d= -f2; }
diz(){ adb logcat -d -s AuraPlayAtualizador; }
aguarda(){ local fim=$((SECONDS+$1)); while [ $SECONDS -lt $fim ]; do diz | grep -q "$2" && { echo "ok: $2"; return 0; }; sleep 3; done
  echo "NAO ACONTECEU: $2"; diz; foto erro; adb shell dumpsys jobscheduler $app | grep -E "JOB #|Required constraints|Unsatisfied|Satisfied|Ready:|Network type|Standby|bucket" | head -40; adb logcat -d | grep -iE "AndroidRuntime|PackageInst" | tail -30; exit 1; }
trocou(){ local fim=$((SECONDS+$1)); while [ $SECONDS -lt $fim ]; do [ "$(versao)" = "$novo" ] && { echo "atualizado para $novo"; return 0; }; sleep 3; done
  echo "FICOU NA $(versao)"; diz; foto erro; exit 1; }

for i in $(seq 30); do adb shell ping -c1 -W2 github.com >/dev/null 2>&1 && break; sleep 2; done
adb shell svc wifi enable
adb shell svc data disable   # o download em segundo plano nao usa internet movel
rede=nao; for i in $(seq 30); do adb shell dumpsys connectivity | grep -E "NetworkAgentInfo.*WIFI" | grep -q "VALIDATED" && { rede=wifi; break; }; sleep 2; done
echo "internet: $rede"
[ $rede = wifi ] || { adb shell dumpsys connectivity | grep -E "NetworkAgentInfo|Active default" | cut -c1-400 | head; adb shell cmd wifi status | head -8; adb shell cmd wifi list-scan-results | head -5; }
adb install "$antes" || exit 1
for p in RECORD_AUDIO WRITE_EXTERNAL_STORAGE READ_EXTERNAL_STORAGE READ_MEDIA_VIDEO READ_MEDIA_AUDIO READ_MEDIA_IMAGES; do
  adb shell pm grant $app android.permission.$p 2>/dev/null; done
adb shell appops set $app MANAGE_EXTERNAL_STORAGE allow 2>/dev/null
[ "$modo" = permissao ] || adb shell appops set $app REQUEST_INSTALL_PACKAGES allow
echo "instalada: $(versao)"
adb logcat -c
adb shell am start -W -n $app/.Splash
# Ao abrir, ele mesmo marca a busca; ela roda em ate meio minuto depois de a tela inicial subir.
aguarda 420 "versao nova: $novo"; foto 1-aberto

if [ "$modo" = permissao ]; then
  adb shell am force-stop $app; adb shell am start -W -n $app/.Splash
  espera 60 "Atualizar"; foto 2-nova-versao; toca "Atualizar"
  espera 20 "Falta uma permissão"; foto 3-permissao
  toca "Depois"; sleep 25; foto 4-aberto-sem-atualizar
  adb shell pidof $app >/dev/null || { echo "nao abriu"; exit 1; }
  exit 0
fi

aguarda 400 "pronta para instalar"
if [ "$modo" = sozinho ]; then   # Android 12 ou mais novo: ninguem toca em nada
  # Com o Aura Play na tela ele adia a troca; no emulado, abrir e sair da tela leva mais de um minuto.
  sleep 60; adb shell input keyevent HOME; sleep 20
  for i in $(seq 12); do
    adb shell cmd jobscheduler run -f $app 731003; sleep 20
    diz | grep -q "instalando a versao" && break
    adb shell dumpsys activity activities | grep -E "app.auraplay.tv/.Main.*|mState=|ResumedActivity" | head -4
    adb shell dumpsys audio | grep -iE "auraplay|state:started" | head -3
  done
  trocou 200; aguarda 60 "atualizado para $novo"
else
  adb shell am force-stop $app; adb shell am start -W -n $app/.Splash
  espera 60 "Do you want.*"; foto 2-confirmacao; toca "Install|Update"
  trocou 240
fi
adb logcat -c
adb shell am start -W -n $app/.Splash; sleep 60; foto 5-depois
adb shell pidof $app >/dev/null || { echo "nao abriu depois de atualizar"; adb logcat -d | grep -E "AndroidRuntime|DEBUG" | tail -40; exit 1; }
aguarda 120 "ja esta na versao mais nova"
