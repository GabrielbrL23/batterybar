import hashlib
import json
import os
import sys
import time
from unittest import mock

from base import BAIXAR_REAL, Caso, app

import ed25519

CHAVE_DE_TESTE = b"chave usada so nos testes".ljust(32, b".")


class Encerrou(BaseException):
    pass


class TestAtualizacao(Caso):
    """Atualizacao completa, com uma chave de teste e sem internet."""

    def setUp(self):
        super().setUp()
        publica = ed25519.publickey(CHAVE_DE_TESTE)
        self.trocar("_CHAVE_PUBLICA", publica)
        self.trocar("time", mock.Mock(wraps=time, sleep=lambda _s: None))
        self.trocar("CONGELADO", True)
        self.exe = os.path.join(self.pasta, "BatteryBar.exe")
        self.gravar(self.exe, b"MZ antigo")
        self.novo = b"MZ novo"
        for alvo, nome, valor in ((sys, "executable", self.exe),
                                  (app.subprocess, "Popen", mock.Mock()),
                                  (app.os, "_exit", mock.Mock(side_effect=Encerrou))):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def publicar(self, versao="99.0.0", sha=None, assinar=True, adulterar=None):
        manifesto = {"versao": versao, "url": "novo.exe",
                     "sha256": sha or hashlib.sha256(self.novo).hexdigest()}
        mensagem = "{versao}|{url}|{sha256}".format(**manifesto).encode()
        if assinar:
            manifesto["assinatura"] = ed25519.signature(
                mensagem, CHAVE_DE_TESTE, ed25519.publickey(CHAVE_DE_TESTE)).hex()
        manifesto.update(adulterar or {})
        texto = json.dumps(manifesto).encode()
        self.trocar("baixar", lambda url: self.novo if url == "novo.exe" else texto)

    def conteudo(self):
        with open(self.exe, "rb") as f:
            return f.read()

    def recusada(self):
        app.verificar_atualizacao(True)
        self.assertEqual(self.conteudo(), b"MZ antigo")
        app.subprocess.Popen.assert_not_called()

    def test_instala_e_reinicia_com_ambiente_limpo(self):
        self.publicar()
        with self.assertRaises(Encerrou):
            app.verificar_atualizacao(True)
        self.assertEqual(self.conteudo(), b"MZ novo")
        ambiente = app.subprocess.Popen.call_args.kwargs["env"]
        # Sem isto a versao nova usa a pasta temporaria da antiga e quebra.
        self.assertEqual(ambiente["PYINSTALLER_RESET_ENVIRONMENT"], "1")

    def test_recusa_sem_assinatura(self):
        self.publicar(assinar=False)
        self.recusada()

    def test_recusa_manifesto_adulterado(self):
        self.publicar(adulterar={"versao": "100.0.0"})
        self.recusada()

    def test_recusa_arquivo_trocado(self):
        self.publicar(sha="0" * 64)
        self.recusada()

    def test_nao_volta_para_versao_igual_ou_antiga(self):
        for versao in (app.VERSAO, "1.0.0"):
            with self.subTest(versao):
                self.publicar(versao=versao)
                self.recusada()

    def test_recusa_arquivo_que_nao_e_programa(self):
        self.novo = b"<html>"
        self.publicar()
        self.recusada()


class TestBaixar(Caso):
    def test_so_aceita_o_repositorio_oficial(self):
        with mock.patch.object(app.urllib.request, "urlopen") as abrir:
            for url in ("https://exemplo.com/versao.json",
                        "http://raw.githubusercontent.com/GabrielbrL23/batterybar/x",
                        "https://raw.githubusercontent.com/outro/batterybar/x"):
                with self.subTest(url), self.assertRaises(ValueError):
                    BAIXAR_REAL(url)
            abrir.assert_not_called()


class TestVersoes(Caso):
    def test_comparar(self):
        for a, b, esperado in (("2.6.0", "2.5.9", 1), ("2.6", "2.6.0", 0),
                               ("2.9.0", "2.10.0", -1)):
            self.assertEqual(app.comparar_versoes(a, b), esperado)
