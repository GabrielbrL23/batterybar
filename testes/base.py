"""Base dos testes: cada um roda com pasta temporaria e estado limpo.

Nenhum teste le ou grava os arquivos reais do app, fala com aparelhos
de verdade, cria icones na barra de tarefas ou acessa a internet.
"""

import copy
import os
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

import app_bateria as app  # noqa: E402
import aparelhos.base  # noqa: E402
import aparelhos.togran  # noqa: E402

BAIXAR_REAL = app.baixar
CONFIG_PADRAO = copy.deepcopy(app.config)
CAMPOS_ESTADO = ("nome", "marca", "modelo", "porcentagem", "carregando",
                 "alertado", "ultimo_alerta", "avisou_cheio", "piscando",
                 "icone", "desenhado", "presente", "identidade",
                 "ultima_pct", "ultima_hora", "vazio")
ESTADOS = [app.geral] + app.DISPOSITIVOS
TECLADO, MOUSE = app.FIXOS[:2]
ESTADO_INICIAL = [{c: getattr(e, c) for c in CAMPOS_ESTADO} for e in ESTADOS]


def _proibido(*_args, **_kwargs):
    raise AssertionError("teste tentou usar hardware ou internet de verdade")


class IconeFalso:
    def __init__(self):
        self.avisos = []
        self.icon = None
        self.title = ""

    def notify(self, texto, titulo):
        self.avisos.append((titulo, texto))

    def stop(self):
        pass


class Caso(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.pasta = pasta.name
        app.config.clear()
        app.config.update(copy.deepcopy(CONFIG_PADRAO))
        for estado, inicial in zip(ESTADOS, ESTADO_INICIAL):
            for campo, valor in inicial.items():
                setattr(estado, campo, valor)
        for estado in app.FIXOS:
            estado.presente = True  # como se o receptor estivesse ligado
        for controle in app.controles:
            controle.caminho = None
            controle.cor = None
        for memoria in (app.historico, app.avisos_pendentes,
                        app._estimativas, app._erros_recentes):
            memoria.clear()
        app.painel_solicitado.clear()
        app.status_atualizacao = ""
        self.trocar("ARQUIVO_CONFIG", os.path.join(self.pasta, "config.json"))
        self.trocar("ARQUIVO_HISTORICO", os.path.join(self.pasta, "historico.csv"))
        self.trocar("ARQUIVO_LOG", os.path.join(self.pasta, "batterybar.log"))
        self.trocar("tocar_som", lambda: None)
        self.trocar("aplicar_iniciar_com_windows", lambda _ativar: True)
        self.trocar("em_tela_cheia", lambda: False)
        self.trocar("baixar", _proibido)
        for modulo in (app, aparelhos.base, aparelhos.togran):
            self.trocar_em(modulo, "hid", mock.Mock(
                enumerate=_proibido, device=_proibido))

    def trocar(self, nome, valor):
        """Substitui algo do app so durante este teste."""
        return self.trocar_em(app, nome, valor)

    def trocar_em(self, alvo, nome, valor):
        troca = mock.patch.object(alvo, nome, valor)
        troca.start()
        self.addCleanup(troca.stop)
        return valor

    def gravar(self, caminho, conteudo):
        modo = "wb" if isinstance(conteudo, bytes) else "w"
        extra = {} if modo == "wb" else {"encoding": "utf-8"}
        with open(caminho, modo, **extra) as f:
            f.write(conteudo)
