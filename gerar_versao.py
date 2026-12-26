#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gera o versao.json que o app (versao .py) consulta para se atualizar.

Uso (na pasta do projeto, a cada nova versao publicada):
    py gerar_versao.py https://raw.githubusercontent.com/SEU-USUARIO/batterybar/main

A atualizacao baixa um arquivo so. Por isso este script junta o
app_bateria.py e a pasta "aparelhos" em app_bateria_unico.py, calcula o
SHA-256 dele e escreve o versao.json apontando para
<endereco-base>/app_bateria_unico.py. Depois e so subir os dois arquivos
gerados, junto com o resto do codigo, para o repositorio.
"""

import hashlib
import json
import os
import re
import sys

PASTA = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(PASTA, "app_bateria.py")
UNICO = "app_bateria_unico.py"

# Entra no lugar do "import aparelhos": carrega os modulos embutidos, na
# frente de uma pasta "aparelhos" antiga que tenha ficado ao lado.
_CARREGADOR = '''# Gerado por gerar_versao.py: a pasta "aparelhos" vai embutida aqui.
import importlib.abc
import importlib.util

_MODULOS = {modulos}


class _Embutidos(importlib.abc.MetaPathFinder, importlib.abc.InspectLoader):
    def find_spec(self, nome, _caminho=None, _alvo=None):
        if nome in _MODULOS:
            return importlib.util.spec_from_loader(
                nome, self, is_package=self.is_package(nome))
        return None

    def is_package(self, nome):
        return nome == "aparelhos"

    def get_source(self, nome):
        return _MODULOS[nome]


sys.meta_path.insert(0, _Embutidos())
import aparelhos
'''


def juntar():
    """Devolve o app inteiro, com os aparelhos, em um arquivo so (bytes)."""
    with open(APP, encoding="utf-8") as f:
        codigo = f.read()
    modulos = {}
    pasta = os.path.join(PASTA, "aparelhos")
    for arquivo in sorted(os.listdir(pasta)):
        if arquivo.endswith(".py"):
            nome = "aparelhos" if arquivo == "__init__.py" else "aparelhos." + arquivo[:-3]
            with open(os.path.join(pasta, arquivo), encoding="utf-8") as f:
                modulos[nome] = f.read()
    marca = "\nimport aparelhos\n"
    if codigo.count(marca) != 1:
        raise ValueError('esperava um unico "import aparelhos" no app_bateria.py')
    linhas = "".join(f"    {n!r}: {t!r},\n" for n, t in modulos.items())
    bloco = _CARREGADOR.replace("{modulos}", "{\n" + linhas + "}")
    codigo = codigo.replace(marca, "\n" + bloco)
    compile(codigo, UNICO, "exec")
    return codigo.encode("utf-8")


def main():
    if len(sys.argv) < 2:
        print("Uso: py gerar_versao.py <endereco-base-do-repositorio>")
        print("Ex.: py gerar_versao.py https://raw.githubusercontent.com/usuario/batterybar/main")
        sys.exit(1)
    base = sys.argv[1].rstrip("/")
    codigo = juntar()
    achado = re.search(rb'VERSAO\s*=\s*"([^"]+)"', codigo)
    if not achado:
        print("Nao encontrei VERSAO no app_bateria.py")
        sys.exit(1)
    manifesto = {
        "versao": achado.group(1).decode(),
        "url": f"{base}/{UNICO}",
        "sha256": hashlib.sha256(codigo).hexdigest(),
    }
    # Assina o manifesto com a chave privada (que nunca vai ao GitHub).
    # O app so aceita atualizacao com assinatura valida da chave publica
    # embutida nele: invadir o repositorio nao basta para forjar update.
    chave = os.path.join(PASTA, "chave_assinatura.key")
    if not os.path.exists(chave):
        print("chave_assinatura.key nao encontrada; nada foi gerado")
        sys.exit(1)
    from ed25519 import publickey, signature
    with open(chave, "rb") as f:
        sk = f.read()
    mensagem = "{}|{}|{}".format(
        manifesto["versao"], manifesto["url"], manifesto["sha256"]
    ).encode("utf-8")
    manifesto["assinatura"] = signature(mensagem, sk, publickey(sk)).hex()
    with open(os.path.join(PASTA, UNICO), "wb") as f:
        f.write(codigo)
    with open(os.path.join(PASTA, "versao.json"), "w", encoding="utf-8") as f:
        json.dump(manifesto, f, indent=2)
    print(f"{UNICO} e versao.json gerados:")
    print(json.dumps(manifesto, indent=2))
    print(f"\nURL para colar no painel do app: {base}/versao.json")


if __name__ == "__main__":
    main()
