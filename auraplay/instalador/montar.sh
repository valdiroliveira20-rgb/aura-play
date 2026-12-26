#!/usr/bin/env bash
# Monta o instalador pequeno sem Gradle: so as ferramentas oficiais do Android.
# uso: montar.sh <saida.apk> [endereco da lista de versoes]
# Ambiente: SDK, CHAVE (arquivo .jks), SENHA, CODIGO (numero da versao do instalador).
set -euo pipefail
saida=$(realpath -m "$1")
lista=${2:-https://raw.githubusercontent.com/valdiroliveira20-rgb/aura-play/main/auraplay/instalador.json}
aqui=$(cd "$(dirname "$0")" && pwd); projeto=$(cd "$aqui/../.." && pwd)
bt=$(ls -d "$SDK"/build-tools/3[4-6]* | sort -V | tail -1)
android=$SDK/platforms/android-34/android.jar
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT

cp -r "$aqui/res" "$t/res"
# As telas e o download sao os mesmos da atualizacao automatica do Aura Play.
modelo=$projeto/tools/android/packaging/xbmc
cp -r "$modelo/res/raw" "$t/res/"
mkdir "$t/src"
for f in "$modelo"/src/atualizar/*.java.in; do
  sed 's/@APP_PACKAGE@/app.auraplay.instalador/g' "$f" > "$t/src/$(basename "$f" .in)"
done
# Icone e banner sao os mesmos do Aura Play.
for d in "$projeto"/tools/android/packaging/media/drawable-*; do
  mkdir -p "$t/res/$(basename "$d")"
  cp "$d"/ic_launcher.png "$t/res/$(basename "$d")/"
  [ ! -f "$d/banner.png" ] || cp "$d/banner.png" "$t/res/$(basename "$d")/"
done
printf '<?xml version="1.0" encoding="utf-8"?>\n<resources><string name="lista" translatable="false">%s</string></resources>\n' "$lista" > "$t/res/values/lista.xml"

"$bt/aapt2" compile --dir "$t/res" -o "$t/res.zip"
"$bt/aapt2" link -o "$t/base.apk" -I "$android" --manifest "$aqui/AndroidManifest.xml" --java "$t/gen" \
  --min-sdk-version 21 --target-sdk-version 34 --version-code "${CODIGO:-1}" --version-name "1.${CODIGO:-1}" "$t/res.zip"
mkdir "$t/classes" "$t/dex"
javac -Xlint:all,-options,-deprecation,-serial -Werror -encoding UTF-8 -source 8 -target 8 -cp "$android" -d "$t/classes" $(find "$t/src" "$t/gen" -name '*.java')
"$bt/d8" --release --min-api 21 --lib "$android" --output "$t/dex" $(find "$t/classes" -name '*.class')
(cd "$t/dex" && zip -q "$t/base.apk" classes.dex)
"$bt/zipalign" -p -f 4 "$t/base.apk" "$saida"
"$bt/apksigner" sign --ks "$CHAVE" --ks-key-alias auraplay --ks-pass env:SENHA --min-sdk-version 21 "$saida"
"$bt/apksigner" verify --min-sdk-version 21 "$saida"
rm -f "$saida.idsig"
ls -la "$saida"
