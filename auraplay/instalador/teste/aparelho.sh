#!/usr/bin/env bash
# Testa o instalador num aparelho Android de verdade (emulado): toca nos botoes como uma pessoa.
# uso: aparelho.sh <instalador.apk> <completo|abre|espaco>
#      aparelho.sh <Aura Play completo.apk> dobrado
# espaco: TV Stick cheio; o instalador diz quanto falta e segue depois de liberar.
# dobrado: ha o instalador antigo, que era outro aplicativo; o Aura Play oferece remover e fica um icone so.
set -uo pipefail
apk=$1; modo=$2; app=app.auraplay.tv
. "$(dirname "$0")/toques.sh"
versao(){ adb shell dumpsys package $app | grep -oE "versionCode=[0-9]+" | head -1 | cut -d= -f2; }
# A tela do instalador fecha quando o completo entra no lugar dele. No Android 12 ou mais novo pode nem pedir confirmacao.
troca(){ local fim=$((SECONDS+$1)) v; while [ $SECONDS -lt $fim ]; do
    v=$(versao); [ "${v:-0}" -gt 2000000 ] && { echo "ok: Aura Play completo $v"; return 0; }
    arvore | grep -qE 'text="Do you want' && { foto 6-confirmacao; toca "Install|Update"; }; sleep 2; done
  echo "NAO INSTALOU: $(versao)"; foto erro; adb logcat -d | grep -iE "auraplay|PackageInst" | tail -40; exit 1; }
icones(){ adb shell cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.$1 | grep -c auraplay; }
# O defeito que nao pode voltar: dois aplicativos e dois icones iguais depois de instalar.
um_so(){ local p i t; p=$(adb shell pm list packages | grep -c auraplay); i=$(icones LAUNCHER); t=$(icones LEANBACK_LAUNCHER)
  echo "aplicativos: $p  icones: $i  icones na TV: $t"; [ "$p $i $t" = "1 1 1" ] || { echo "INSTALACAO DUPLICADA"; adb shell pm list packages | grep auraplay; exit 1; }; }
libera(){ for p in RECORD_AUDIO WRITE_EXTERNAL_STORAGE READ_EXTERNAL_STORAGE READ_MEDIA_VIDEO READ_MEDIA_AUDIO READ_MEDIA_IMAGES; do
  adb shell pm grant $app android.permission.$p 2>/dev/null; done; adb shell appops set $app MANAGE_EXTERNAL_STORAGE allow 2>/dev/null; }

for i in $(seq 30); do adb shell ping -c1 -W2 github.com >/dev/null 2>&1 && break; sleep 2; done
if [ "$modo" = dobrado ]; then
  curl -sSLf -o antigo.apk https://github.com/valdiroliveira20-rgb/aura-play/releases/download/v21.3.2/AuraPlay-Instalador.apk || exit 1
  adb install antigo.apk && adb install "$apk" || exit 1
  libera
  [ "$(adb shell pm list packages | grep -c auraplay)" = 2 ] || { echo "nao montou o caso de dois icones"; exit 1; }
  adb shell am start -W -n $app/.Splash
  espera 60 "Deixe um ícone só"; foto 1-dois-icones; toca "Remover o instalador"
  espera 30 "Do you want to uninstall.*"; foto 2-confirmar; toca "OK|Uninstall"
  fim=$((SECONDS+60)); while adb shell pm list packages | grep -q auraplay.instalador && [ $SECONDS -lt $fim ]; do sleep 2; done
  um_so; sleep 45; foto 3-aberto
  adb shell pidof $app >/dev/null || { echo "nao abriu depois de limpar"; exit 1; }
  exit 0
fi
adb install -r "$apk" || exit 1
adb logcat -c
adb shell am start -W -n $app/.Splash
if [ "$modo" = abre ]; then   # Android antigo: prova o https; o processador emulado nao e ARM.
  espera 60 "Instalar|Aparelho não compatível"; foto antigo; exit 0
fi
if [ "$modo" = espaco ]; then
  livre(){ adb shell df -k /data | tail -1 | awk '{print int($4/1024)}'; }
  enche(){ adb shell fallocate -l $(( ($(livre) - $1) * 1024 * 1024 )) /data/local/tmp/cheio; echo "livre: $(livre) MB"; }
  adb root; sleep 5; adb wait-for-device; enche 550
  adb shell appops set $app REQUEST_INSTALL_PACKAGES allow
  adb shell am start -W -n $app/.Splash
  espera 60 "Instalar"; toca "Instalar"
  espera 20 "Pouco espaço livre"; foto 1-pouco-espaco; arvore | grep -oE 'text="Libere mais [0-9]+ MB'
  pede=$(arvore | grep -oE 'Libere mais [0-9]+' | grep -oE '[0-9]+')
  # Libera exatamente o que a tela pediu: tem que bastar.
  adb shell rm /data/local/tmp/cheio; enche $((550 + pede)); toca "Verificar de novo"
  troca 500; um_so; foto 2-instalado; echo "livre: $(livre) MB"; exit 0
fi
espera 60 "Instalar"; sleep 1; foto 1-inicio
adb shell settings put system user_rotation 1; adb shell settings put system accelerometer_rotation 0; sleep 3; foto 1-deitado
adb shell settings put system user_rotation 0; sleep 3
toca "Instalar"
espera 20 "Falta uma permissão"; foto 2-permissao
toca "Abrir a permissão"; sleep 4; foto 3-ajuste-do-android
adb shell appops set $app REQUEST_INSTALL_PACKAGES allow
adb shell input keyevent BACK
# Com internet rapida e sem confirmacao (Android 12 ou mais novo) a troca pode terminar antes desta leitura.
[ "$(versao)" -gt 2000000 ] || espera 20 "Baixando.*|Do you want.*|Quase lá"; foto 4-baixando
# Internet cai no meio: tem que continuar sozinho. (Se o download ja acabou, nao ha o que cortar.)
if arvore | grep -q "Baixando"; then
  adb shell svc wifi disable; adb shell svc data disable; sleep 12; foto 5-sem-internet
  adb shell svc wifi enable; adb shell svc data enable
fi
troca 500; sleep 3; foto 7-instalado
um_so
adb shell dumpsys package $app | grep -E "versionCode|primaryCpuAbi"
# A permissao dada ao instalador vale para as atualizacoes: o Aura Play nao pede de novo.
adb shell appops get $app REQUEST_INSTALL_PACKAGES | grep -q allow || { echo "perdeu a permissao de atualizar"; exit 1; }
libera
adb logcat -c
adb shell am start -W -n $app/.Splash; sleep 45; foto 8-aura-play-a; sleep 60; foto 8-aura-play-b
adb shell pidof $app && echo "Aura Play aberto" || { echo "Aura Play nao ficou aberto"; adb logcat -d | grep -iE "auraplay|DEBUG|AndroidRuntime" | tail -60; }
# Abrir o instalador de novo por engano nao pode trocar o completo pelo pequeno.
antes=$(versao); adb install -r "$apk" 2>&1 | tail -1
[ "$(versao)" = "$antes" ] || { echo "o instalador pequeno voltou para o lugar do completo"; exit 1; }
um_so
