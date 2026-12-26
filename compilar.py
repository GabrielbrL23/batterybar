#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Testa e compila o BatteryBar.exe portatil (um arquivo so, sem console).

Uso, na pasta do projeto, no Windows:
    py -m pip install -r requirements.txt   (so na primeira vez)
    py compilar.py                          (gera build/dist/BatteryBar.exe)
    py compilar.py OUTRA-PASTA              (gera o .exe em outra pasta)

Se algum teste falhar, nada e compilado. Quem baixar o .exe nao precisa
de Python nem de biblioteca nenhuma.
"""

import os
import subprocess
import sys

PASTA = os.path.dirname(os.path.abspath(__file__))


def main():
    destino = os.path.abspath(
        sys.argv[1] if len(sys.argv) > 1 else os.path.join(PASTA, "build", "dist"))
    exe = os.path.join(destino, "BatteryBar.exe")
    if os.path.exists(exe):
        try:
            with open(exe, "r+b"):
                pass
        except PermissionError:
            sys.exit("Feche o BatteryBar antes de compilar: o .exe esta em uso.")
    if subprocess.call([sys.executable, os.path.join(PASTA, "testes", "rodar.py")]):
        sys.exit("Os testes falharam; nada foi compilado.")
    trabalho = os.path.join(PASTA, "build", "trabalho")
    subprocess.check_call(
        [sys.executable, "-m", "PyInstaller",
         "--onefile", "--windowed", "--noconfirm", "--log-level", "WARN",
         "--name", "BatteryBar",
         "--icon", os.path.join(PASTA, "batterybar.ico"),
         "--collect-all", "hid",
         "--distpath", destino,
         "--workpath", trabalho,
         "--specpath", trabalho,
         os.path.join(PASTA, "app_bateria.py")],
        cwd=PASTA)
    print()
    print("Pronto:", exe)
    print("Tamanho: %.1f MB" % (os.path.getsize(exe) / 1_000_000))


if __name__ == "__main__":
    main()