"""Abre o Atualizador.exe solto do Aura Play.

O System.Exec nao serve aqui: ele minimiza a tela e impede o Aura Play de fechar enquanto o programa roda.
"""
import os
import subprocess

import xbmcvfs

pasta = xbmcvfs.translatePath("special://xbmc/")
programa = os.path.join(pasta, "Atualizador.exe")
if os.path.exists(programa):
    subprocess.Popen([programa], cwd=pasta, close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
