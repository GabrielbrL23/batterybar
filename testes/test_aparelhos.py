import base64
import io
import os
import subprocess
import sys
import time
from unittest import mock

from base import RAIZ, Caso, app

import aparelhos
import gerar_versao
from aparelhos import attackshark_x11, basike_309b, togran


class Parou(Exception):
    pass


class CanalFalso:
    def __init__(self):
        self.chamadas = []

    def conectado(self, sim):
        self.chamadas.append(("conectado", sim))

    def ler(self, porcentagem, carregando=False):
        self.chamadas.append((porcentagem, carregando))

    def sem_leitura(self):
        self.chamadas.append("sem leitura")


class TestContrato(Caso):
    """Todo modulo listado precisa trazer o que o app usa."""

    def test_fixos(self):
        chaves = [m.CHAVE for m in aparelhos.FIXOS]
        self.assertEqual(len(chaves), len(set(chaves)))
        # Mudar estes nomes perderia o historico de quem ja usa.
        self.assertEqual(chaves[:2], ["teclado", "mouse"])
        for m in aparelhos.FIXOS:
            with self.subTest(m.__name__):
                for texto in (m.CHAVE, m.TIPO, m.MARCA, m.MODELO, m.NOME):
                    self.assertTrue(texto and isinstance(texto, str))
                self.assertNotIn(";", m.CHAVE)  # separador do historico
                self.assertTrue(callable(m.vigiar))
                if m.LOGO:
                    app.Image.open(io.BytesIO(base64.b64decode(m.LOGO))).load()

    def test_controles(self):
        usb = [u for m in aparelhos.CONTROLES for u in m.USB]
        self.assertEqual(len(usb), len(set(usb)))
        for m in aparelhos.CONTROLES:
            with self.subTest(m.__name__):
                self.assertIsNone(m.interpretar([]))
                self.assertEqual((len(m.PEDIDO_COMPLETO), len(m.PEDIDO_MAC)), (2, 2))
                for bluetooth in (False, True):
                    for dados in m.relatorios_cor((1, 2, 3), bluetooth):
                        bytes(dados)  # so valores de 0 a 255


class TestAttackShark(Caso):
    def test_interpretar(self):
        ler = attackshark_x11.interpretar
        self.assertEqual(ler([3, 0, 0x40, 1, 55]), (55, False))
        self.assertEqual(ler([3, 0, 0x41, 3, 80]), (80, True))
        for ruim in ([], [3, 0, 0x40, 1], [3, 0, 0x42, 1, 55],
                     [4, 0, 0x40, 1, 55], [3, 0, 0x40, 1, 101]):
            self.assertIsNone(ler(ruim))

    def vigiar(self, abrir, relogio=time.time):
        canal = CanalFalso()
        with mock.patch.object(attackshark_x11, "abrir_colecao", abrir), \
                mock.patch.object(attackshark_x11, "time", mock.Mock(
                    time=relogio, sleep=mock.Mock(side_effect=Parou))):
            with self.assertRaises(Parou):
                attackshark_x11.vigiar(canal)
        return canal.chamadas

    def test_sem_receptor(self):
        self.assertEqual(self.vigiar(lambda *a, **k: None), [("conectado", False)])

    def test_le_dorme_e_desconecta(self):
        dev = mock.Mock()
        dev.read.side_effect = [[3, 0, 0x40, 1, 55], [], OSError()]
        horas = iter([0, 1, 40, 41])
        self.assertEqual(
            self.vigiar(lambda *a, **k: dev, lambda: next(horas)),
            [("conectado", True), (55, False), "sem leitura", "sem leitura"])


class TestTogran(Caso):
    def ligar(self, bateria):
        class Teclado:
            def open_path(self, _caminho):
                pass

            def close(self):
                pass

            def send_feature_report(self, req):
                self.req = req

            def get_feature_report(self, _relatorio, tamanho):
                resp = [0x0A, self.req[1] | 2, 0, self.req[3], self.req[4], 0, 0]
                # Lista: 2 espacos, so o segundo em uso.
                resp += [2, 0, 0, 0, 1, 0, 0] if self.req[4] == 0xA0 else bateria
                return resp + [0] * (tamanho - len(resp))

        item = {"path": b"T", "usage_page": 0x0C, "usage": 1}
        self.trocar_em(togran, "hid", mock.Mock(
            enumerate=lambda *_a: [item], device=Teclado))
        self.trocar_em(togran, "time", mock.Mock())

    def test_le_bateria(self):
        for bateria, esperado in (([0, 45, 50], (90, False)), ([1, 70, 100], (70, True)),
                                  ([0, 70, 0], (70, False)), ([0, 101, 100], None)):
            with self.subTest(bateria):
                self.ligar(bateria)
                self.assertEqual(togran.ler_bateria(1, 2), esperado)

    def test_vigia_do_basike(self):
        for leitura, ligado, esperado, espera in (
                ((70, True), True, [(70, True)], 60),
                (None, True, [("conectado", True), "sem leitura"], 15),
                (None, False, [("conectado", False), "sem leitura"], 15)):
            canal, dormir = CanalFalso(), mock.Mock(side_effect=Parou)
            with mock.patch.object(togran, "ler_bateria", return_value=leitura), \
                    mock.patch.object(basike_309b, "ligado", return_value=ligado), \
                    mock.patch.object(basike_309b, "time", mock.Mock(sleep=dormir)):
                with self.assertRaises(Parou):
                    basike_309b.vigiar(canal)
            self.assertEqual(canal.chamadas, esperado)
            dormir.assert_called_once_with(espera)


class TestCanal(Caso):
    def setUp(self):
        super().setUp()
        self.mouse = app.FIXOS[1]
        self.mouse.presente = False
        self.canal = app.Canal(self.mouse)

    def test_quem_nunca_foi_lido_so_aparece_ligado(self):
        self.canal.conectado(False)
        self.assertFalse(self.mouse.presente)
        self.canal.conectado(True)
        self.assertTrue(self.mouse.presente)
        self.canal.conectado(False)
        self.assertFalse(self.mouse.presente)

    def test_quem_ja_foi_lido_continua_no_painel(self):
        self.canal.ler(60)
        self.canal.conectado(False)
        self.assertTrue(self.mouse.presente)
        self.assertEqual((self.mouse.porcentagem, self.mouse.ultima_pct), (None, 60))

    def test_historico_guardado_traz_o_aparelho_de_volta(self):
        self.gravar(app.ARQUIVO_HISTORICO, f"{int(time.time())};mouse;42;0\n")
        app.carregar_historico()
        self.assertTrue(self.mouse.presente)

    def test_modulo_com_defeito_nao_derruba_o_app(self):
        modulo = mock.Mock(NOME="Teste")
        modulo.vigiar.side_effect = [ValueError("x"), SystemExit]
        self.trocar("time", mock.Mock(wraps=time, sleep=lambda _s: None))
        erros = []
        self.trocar("registrar", lambda onde, erro: erros.append(onde))
        with self.assertRaises(SystemExit):
            app.sustentar(app.vigia_do_modulo(modulo, self.mouse), self.mouse)
        self.assertEqual(erros, ["leitura de Teste"])


class TestArquivoUnico(Caso):
    def test_atualizacao_abre_sem_a_pasta_aparelhos(self):
        self.gravar(os.path.join(self.pasta, "app_bateria.py"), gerar_versao.juntar())
        # Uma pasta velha ao lado nao pode atrapalhar.
        os.mkdir(os.path.join(self.pasta, "aparelhos"))
        self.gravar(os.path.join(self.pasta, "aparelhos", "__init__.py"), "FIXOS = 1/0")
        p = subprocess.run(
            [sys.executable, "-B", "-c",
             "import app_bateria as a; print(a.VERSAO, [e.chave for e in a.FIXOS],"
             " len(a.MODELOS_CONTROLE), a.aparelhos.bluetooth_windows.PALAVRAS[0])"],
            cwd=self.pasta, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.strip(), f"{app.VERSAO} ['teclado', 'mouse'] 3 xbox")
        self.assertNotEqual(self.pasta, RAIZ)
