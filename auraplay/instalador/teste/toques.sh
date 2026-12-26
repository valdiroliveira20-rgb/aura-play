# Toques e leituras de tela usados pelos testes em aparelho.
mkdir -p telas
foto(){ adb exec-out screencap -p > "telas/$1.png"; }
arvore(){ adb shell uiautomator dump /data/local/tmp/t.xml >/dev/null 2>&1; adb shell cat /data/local/tmp/t.xml 2>/dev/null; }
# espera <segundos> <texto>: ate o texto aparecer na tela
espera(){ local fim=$((SECONDS+$1)); while [ $SECONDS -lt $fim ]; do arvore | grep -qiE "text=\"($2)" && { echo "ok: $2"; return 0; }; sleep 2; done
  echo "NAO APARECEU: $2"; arvore | grep -oE 'text="[^"]+"' ; foto erro; adb logcat -d | grep -iE "auraplay|AndroidRuntime|PackageInst" | grep -v "AndroidRuntime:" | tail -40; exit 1; }
toca(){ local p; p=$(arvore | python3 -c "
import re,sys
s=sys.stdin.read()
m=[x for x in re.findall(r'<node[^>]*>',s) if re.search(r'text=\"(?:$1)\"',x,re.I)]
a,b,c,d=map(int,re.search(r'bounds=\"\[(\d+),(\d+)\]\[(\d+),(\d+)\]',m[-1]).groups()); print((a+c)//2,(b+d)//2)") || { echo "sem botao $1"; exit 1; }
  adb shell input tap $p; echo "toquei: $1"; }

