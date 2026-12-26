"""Roda todos os testes. Uso, na pasta do projeto:  py testes\\rodar.py

Cada arquivo test_*.py roda em um processo proprio, ate 4 ao mesmo tempo.
"""

import glob
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))


def rodar(nome):
    try:
        p = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", nome], cwd=AQUI,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    except subprocess.TimeoutExpired:
        return nome, 0, False, "passou de 2 minutos"
    texto = p.stdout.decode("utf-8", "replace")
    achado = re.search(r"^Ran (\d+) test", texto, re.M)
    quantos = int(achado.group(1)) if achado else 0
    # Arquivo sem nenhum teste tambem e falha.
    return nome, quantos, p.returncode == 0 and quantos > 0, texto


def main():
    nomes = sorted(os.path.basename(c)[:-3]
                   for c in glob.glob(os.path.join(AQUI, "test_*.py")))
    total, falhas = 0, 0
    with ThreadPoolExecutor(4) as grupo:
        for nome, quantos, passou, texto in grupo.map(rodar, nomes):
            total += quantos
            falhas += not passou
            pulados = re.search(r"skipped=\d+", texto)
            print(f"{'ok   ' if passou else 'FALHA'} {nome}: {quantos} testes"
                  + (f" ({pulados.group()})" if pulados else ""), flush=True)
            if not passou:
                print(texto.encode("ascii", "replace").decode())
    print(f"{total} testes, {falhas} arquivo(s) com falha")
    return 1 if falhas or not nomes else 0


if __name__ == "__main__":
    sys.exit(main())
