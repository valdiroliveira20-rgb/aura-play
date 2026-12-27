"""Confere no Windows se as pastas https abrem com e sem a barra final, com "./" e com index.html.

uso: python pasta_windows.py <COPIA do Aura Play>   (nunca a instalada: as fontes dela sao trocadas)
"""
import sys,time,socket,json,threading,subprocess,http.server,pathlib,shutil

from urllib.parse import unquote


def rpc(m,p=None,t=40):
    s=socket.create_connection(('127.0.0.1',9090),5);s.settimeout(t)
    s.sendall(json.dumps({'jsonrpc':'2.0','id':7,'method':m,'params':p or {}}).encode());b='';d=json.JSONDecoder()
    while 1:
        b+=s.recv(65536).decode('utf-8','replace')
        while b.strip():
            try: o,n=d.raw_decode(b.lstrip())
            except ValueError: break
            b=b.lstrip()[n:]
            if o.get('id')==7: s.close();return o.get('result',o.get('error'))


LONGO='um-nome-de-filme-bem-comprido-para-passar-do-limite-interno-2026.mp4'
import io,zipfile
Z=io.BytesIO()
with zipfile.ZipFile(Z,'w') as z: z.writestr('add/a.txt','a');z.writestr('add/b.txt','b')
Z=Z.getvalue()
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        if s.path.endswith('.zip'):
            certo='/a.zip' in s.path;r=s.headers.get('Range');i,f=0,len(Z)-1
            if not certo: s.send_error(404);return
            if r: a,_,b=r[6:].partition('-');i=int(a or 0);f=min(int(b or f),f)
            s.send_response(206 if r else 200);s.send_header('Accept-Ranges','bytes');s.send_header('Content-Type','application/zip');s.send_header('Content-Length',str(f-i+1))
            if r: s.send_header('Content-Range',f'bytes {i}-{f}/{len(Z)}')
            s.end_headers()
            if s.command=='GET': s.wfile.write(Z[i:f+1])
            return
        p=unquote(s.path);n=[('filme.mp4','filme.mp4'),('./a.zip','a.zip'),('./sub/','sub/'),(LONGO,LONGO),('com%20espaco.mp4','com espaco.mp4')]
        b=('<html><body>'+''.join(f'<a href="{l}">{t}</a> x<br>\n' for l,t in n)+'</body></html>').encode()
        s.send_response(200);s.send_header('Content-Type','text/html; charset=utf-8');s.send_header('Content-Length',str(len(b)));s.end_headers()
        if s.command=='GET': s.wfile.write(b)
    do_HEAD=do_GET
    def log_message(s,*a): pass
from urllib.parse import quote
def limpo(x): return unquote(x[6:]).split('.zip')[0]+'.zip' if x.startswith('zip://') else x
sv=http.server.ThreadingHTTPServer(('127.0.0.1',18777),H);threading.Thread(target=sv.serve_forever,daemon=True).start()
B='http://127.0.0.1:18777/';N=['filme.mp4','a.zip','sub/',LONGO,'com%20espaco.mp4']
casos={B+'pasta':B+'pasta/',B+'pasta2/':B+'pasta2/',B+'x/lista/index.html':B+'x/lista/',B+'v1.2/arquivos':B+'v1.2/arquivos/',B+'uma-pasta-com-nome-bem-comprido-mesmo/outra':B+'uma-pasta-com-nome-bem-comprido-mesmo/outra/',B.rstrip('/'):B}
reais=['https://archive.org/download/Sintel','https://archive.org/download/Sintel/','https://mirrors.kodi.tv/addons/omega/']
u=pathlib.Path(sys.argv[1])/'portable_data/userdata';u.mkdir(parents=True,exist_ok=True)
(u/'sources.xml').write_text('<sources><files>'+''.join(f'<source><name>t{i}</name><path pathversion="1">{x}</path><allowsharing>true</allowsharing></source>' for i,x in enumerate([*casos,*reais]))+'</files></sources>')
p=subprocess.Popen([str((pathlib.Path(sys.argv[1])/'AuraPlay.exe').resolve()),'-p'])
for _ in range(40):
    try: rpc('JSONRPC.Ping');break
    except OSError: time.sleep(1)
time.sleep(5);bons=0
try:
    for x,b in casos.items():
        r=rpc('Files.GetDirectory',{'directory':x,'media':'files'});got=sorted(limpo(f['file']) for f in r.get('files',[]) if f.get('label')!='..');q=sorted(b+n for n in N)
        ok=got==q;bons+=ok;print('OK   ' if ok else 'ERRO ',x,'' if ok else (got or r))
    for x in reais:
        r=rpc('Files.GetDirectory',{'directory':x,'media':'files'});f=[i['file'] for i in r.get('files',[])];ok=len(f)>3 and all(i.startswith(x.rstrip('/')+'/') for i in f);bons+=ok
        print('OK   ' if ok else 'ERRO ',x,len(f),f[:1])
    c=rpc('PVR.GetChannels',{'channelgroupid':'alltv'});print('canais',c.get('limits'))
finally:
    rpc('Application.Quit')
    try: print('fechou',p.wait(25))
    except Exception: p.kill();print('forcado')
print('certos',bons,'de',len(casos)+len(reais))
sys.exit(bons!=len(casos)+len(reais))
