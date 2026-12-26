# Aura Play

Central de TV, filmes, rádio e vídeos para celular, TV Box, TV com Android e Fire TV Stick com Android. Em português, com canais abertos já configurados: é abrir, entrar em **TV** e escolher.

## Gerar o instalador

1. Na página do projeto, abra **Actions** e escolha **Aura Play para Android**.
2. Clique em **Run workflow**.
3. No final, baixe **AuraPlay**: um instalador só, para aparelhos de 32 e 64 bits.

Para publicar o instalador, marque **Publicar**. Isso exige a chave definitiva do aplicativo nos segredos `AURA_CHAVE` e `AURA_SENHA`.

## Instalar

- **Celular, TV Box, TV com Android e Fire TV Stick com Android:** `AuraPlay-Instalador.apk`. Ele reconhece o aparelho e baixa o arquivo certo.
- **Computador com Windows:** `AuraPlay-PC.zip`.

## Atualização automática

Todo Aura Play instalado consulta `auraplay/instalador.json` na `main`, baixa a versão nova em segundo plano e confere o arquivo. No Android 12 ou mais novo ela entra sozinha com o aparelho parado; nos anteriores o Android pede uma confirmação ao abrir. No Windows ela entra quando o Aura Play é fechado.

Para lançar uma versão: aumente `version.txt`, rode **Aura Play para Android**, depois **Pastas https** com o número da montagem e **Publicar**, que só segue se o teste passou, cria a versão e avisa os aparelhos. No PC, gere o pacote com `auraplay/empacotar_windows.py`, envie com `auraplay/publicar.py windows` e mande a lista para a `main`. O teste **Atualizacao automatica** confere a troca em aparelhos emulados.

## Onde mudar

| O quê | Arquivo |
|---|---|
| Canais | `auraplay/canais.m3u` |
| Leitor de canais | `auraplay/preparar_leitor.py` |
| Arquivos das pastas https | `xbmc/filesystem/HTTPDirectory.cpp` e `auraplay/corrigir_pastas.py` (Windows) |
| Qualidade automática | `auraplay/corrigir_qualidade.py` |
| Capas dos filmes | `auraplay/capas` (o endereço vai em `tvg-logo`) |
| Rádio AD Pombal (abre adpombal.com.br/radio) | `tools/android/packaging/xbmc/src/Radio.java.in` |
| Tela inicial | `addons/skin.estuary/xml/Home.xml` |
| Cores | `addons/skin.estuary/colors/defaults.xml` |
| Nome e versão | `version.txt` |
| Instalador e atualização no Android | `tools/android/packaging/xbmc/src/atualizar` e `auraplay/instalador` |
| Atualização no Windows | `auraplay/windows/service.auraplay.atualizador` |
| Links | `addons/plugin.video.auraplay.links` |
| Receita do instalador | `.github/workflows/android.yml` |

A lista `auraplay/canais.m3u` é lida pela internet: o que mudar nela aparece nos aparelhos ao abrir o app, ou em até uma hora, sem reinstalar.

Inclua só canais e conteúdos oficiais, livres ou autorizados.

## Origem e licença

O Aura Play é uma versão modificada do [Kodi](https://github.com/xbmc/xbmc) 21.3 (commit `a3a448d`), alterada a partir de 25/12/2026. O primeiro registro deste projeto é o código original e o segundo traz as mudanças do Aura Play.

Licença GPL-2.0-or-later. Veja [LICENSE.md](LICENSE.md) e a pasta [LICENSES](LICENSES). Os avisos de autoria originais foram mantidos.

Kodi é marca da XBMC Foundation. O Aura Play não é afiliado, patrocinado nem endossado por ela.
