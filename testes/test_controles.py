import binascii
import ctypes
import sys
import threading
import time
import unittest
from unittest import mock

from base import MOUSE, Caso, app

from aparelhos import dualsense, dualshock4

MAC = "aabbccddeeff"
dormir = time.sleep


def usb_ds4(byte):
    return [1] + [0] * 29 + [byte] + [0] * 33


def usb_dualsense(byte):
    return [1] + [0] * 52 + [byte] + [0] * 10


class TestRelatorios(Caso):
    def test_dualshock4(self):
        ler = dualshock4.interpretar
        self.assertEqual(ler(usb_ds4(0x05)), (50, False))
        self.assertEqual(ler(usb_ds4(0x1A)), (100, True))
        self.assertEqual(ler(usb_ds4(0x1B)), (100, True))  # cheio no cabo
        self.assertIsNone(ler(usb_ds4(0x1F)))
        self.assertEqual(ler([0x11] + [0] * 31 + [0x0A] + [0] * 45), (100, False))
        self.assertIsNone(ler([1] + [0] * 77))  # relatorio curto

    def test_dualsense(self):
        ler = lambda dados: dualsense.interpretar(dados)
        self.assertEqual(ler(usb_dualsense(0x07)), (70, False))
        self.assertEqual(ler(usb_dualsense(0x2A)), (100, True))
        self.assertEqual(ler([0x31] + [0] * 53 + [0x15] + [0] * 23), (50, True))
        for tamanho in (10, 78):  # curto por Bluetooth: nada de 0% falso
            self.assertIsNone(ler([1] + [0] * (tamanho - 1)))

    def test_cor_do_dualsense_nao_vibra(self):
        for dados in dualsense.relatorios_cor((1, 2, 3), False):
            self.assertEqual((len(dados), dados[0]), (48, 0x02))
            self.assertEqual((dados[1], dados[3], dados[4]), (0, 0, 0))
        self.assertEqual(dados[45:48], [1, 2, 3])
        for dados in dualsense.relatorios_cor((1, 2, 3), True):
            self.assertEqual((len(dados), dados[0]), (78, 0x31))
            self.assertEqual((dados[3], dados[5], dados[6]), (0, 0, 0))
            crc = binascii.crc32(b"\xa2" + bytes(dados[:74]))
            self.assertEqual(bytes(dados[74:]), crc.to_bytes(4, "little"))
        self.assertEqual(dados[47:50], [1, 2, 3])


class TestGerente(Caso):
    """Roda o gerente de verdade com controles simulados."""

    def setUp(self):
        super().setUp()
        self.vivos = {}
        self.recusar = set()
        self.generico = None
        self.parar = False
        caso = self

        class Controle:
            def open_path(self, caminho):
                if caminho in caso.recusar:
                    raise OSError("em uso")
                self.caminho = caminho

            def get_feature_report(self, relatorio, _tamanho):
                return [relatorio] + list(reversed(bytes.fromhex(MAC))) + [0] * 9

            def write(self, _dados):
                pass

            def close(self):
                pass

            def read(self, _tamanho, _espera):
                dormir(.005)
                if self.caminho not in caso.vivos:
                    raise OSError("desconectou")
                return usb_ds4(0x16)

        def listar(*_args):
            if caso.parar:
                raise SystemExit  # encerra a thread do gerente
            return [{"path": c, "serial_number": s, "vendor_id": 0x054C,
                     "product_id": 0x09CC, "usage_page": 1, "usage": 5}
                    for c, s in list(caso.vivos.items())]

        self.trocar("hid", mock.Mock(enumerate=listar, device=Controle))
        self.trocar("_bateria_bluetooth_windows", lambda: caso.generico)
        # So o app espera menos; o relogio dos testes continua o real.
        self.trocar("time", mock.Mock(
            wraps=time, sleep=lambda s: dormir(min(s, .02)),
            monotonic=lambda: time.monotonic() * 1000))
        antes = set(threading.enumerate())
        threading.Thread(target=app.sustentar, args=(app.vigiar_controle,),
                         daemon=True).start()

        def encerrar():
            self.vivos.clear()
            self.parar = True
            for t in set(threading.enumerate()) - antes:
                t.join(5)

        self.addCleanup(encerrar)

    def esperar(self, condicao, mensagem):
        fim = time.monotonic() + 5
        while time.monotonic() < fim:
            if condicao():
                return
            dormir(.02)
        self.fail(mensagem)

    def visiveis(self):
        return [c.caminho for c in app.controles
                if c.presente and c.porcentagem is not None]

    def test_cabo_e_bluetooth_dividem_um_cartao(self):
        self.vivos.update({b"BT": MAC, b"USB": ""})
        self.esperar(self.visiveis, "nao apareceu")
        dormir(.2)
        primeiro = self.visiveis()
        self.assertEqual(len(primeiro), 1)
        del self.vivos[primeiro[0]]
        self.esperar(lambda: len(self.visiveis()) == 1
                     and self.visiveis() != primeiro, "o outro nao assumiu")
        self.vivos.clear()
        self.esperar(lambda: all(c.caminho is None and not c.presente
                                 for c in app.controles), "espaco nao liberado")

    def test_falha_ao_abrir_tenta_de_novo(self):
        self.recusar.add(b"BT")
        self.vivos[b"BT"] = MAC
        dormir(.2)
        self.assertEqual(self.visiveis(), [])
        self.recusar.clear()
        self.esperar(self.visiveis, "nao tentou de novo")

    def test_controle_generico_aparece_e_some(self):
        self.generico = ("Xbox Wireless Controller", 70)
        self.esperar(lambda: self.visiveis() == ["bluetooth-generico"], "nao apareceu")
        self.assertEqual(app.controles[0].porcentagem, 70)
        self.generico = None
        self.esperar(lambda: not app.controles[0].presente, "nao sumiu")


class TestVigia(Caso):
    def test_recomeca_e_limpa_o_valor_velho(self):
        self.trocar("time", mock.Mock(wraps=time, sleep=lambda _s: None))
        MOUSE.porcentagem = 77
        vistos = []

        def vigia():
            vistos.append(MOUSE.porcentagem)
            if len(vistos) == 3:
                raise SystemExit
            raise ValueError("inesperado")

        with self.assertRaises(SystemExit):
            app.sustentar(vigia, MOUSE)
        self.assertEqual(vistos, [77, None, None])


@unittest.skipUnless(sys.platform == "win32", "so no Windows")
class TestWindows(Caso):
    def test_busca_bluetooth_funciona_neste_windows(self):
        erros = []
        self.trocar("registrar", lambda onde, erro: erros.append((onde, erro)))
        encontrados = []
        carregar_dll = ctypes.WinDLL

        class Enumerar:
            """Repassa ao Windows e conta os dispositivos encontrados."""
            argtypes = None

            def __init__(self, real):
                self.real = real

            def __call__(self, *args):
                self.real.argtypes = self.argtypes
                achou = self.real(*args)
                if achou:
                    encontrados.append(1)
                return achou

        def dll_espiada(nome, *args, **kwargs):
            dll = carregar_dll(nome, *args, **kwargs)
            dll.SetupDiEnumDeviceInfo = Enumerar(dll.SetupDiEnumDeviceInfo)
            return dll

        with mock.patch.object(ctypes, "WinDLL", dll_espiada):
            achado = app._bateria_bluetooth_windows()
        self.assertEqual(erros, [])
        self.assertGreater(len(encontrados), 10)  # todo PC tem dezenas
        self.assertTrue(achado is None or 0 <= achado[1] <= 100)
