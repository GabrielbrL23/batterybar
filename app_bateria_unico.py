#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BatteryBar — v2.7.0

Mostra a bateria dos perifericos sem fio na area de notificacao do
Windows (ao lado do relogio), um icone por dispositivo com a
porcentagem desenhada, e um painel com os detalhes e configuracoes.

Cada modelo de aparelho fica em um arquivo da pasta "aparelhos".

Atualizacao automatica: se "url_atualizacao" estiver preenchida no
config.json (ao lado deste arquivo), o app verifica ao abrir se ha
versao nova no endereco configurado (um versao.json publicado, por
exemplo, num repositorio do GitHub), baixa o app novo,
confere a assinatura SHA-256, guarda backup da versao anterior e
reinicia sozinho. Sem URL configurada, nada e baixado.

Uso no Windows:
    py -m pip install -r requirements.txt
    py app_bateria.py

Somente leitura de bateria; nenhum comando de configuracao e enviado
aos dispositivos.
"""

import hashlib
import json
import logging
import logging.handlers
import os
import subprocess
import sys
import threading
import time
import urllib.request

import hid
import pystray
from PIL import Image, ImageDraw, ImageFont

# Gerado por gerar_versao.py: a pasta "aparelhos" vai embutida aqui.
import importlib.abc
import importlib.util

_MODULOS = {
    'aparelhos': '"""Aparelhos que o BatteryBar conhece. Um arquivo por modelo.\n\nPara adicionar um: crie o arquivo dele nesta pasta (veja LEIA-ME.md) e\ninclua o nome abaixo. A ordem dos FIXOS e a ordem dos cartoes no painel.\n"""\n\nfrom . import attackshark_x11, basike_309b, bluetooth_windows, dualsense, dualshock4\n\n# Teclados, mouses e afins: um cartao proprio para cada modelo.\nFIXOS = [basike_309b, attackshark_x11]\n\n# Controles: dividem ate 4 cartoes, que aparecem ao conectar.\nCONTROLES = [dualshock4, dualsense]\n',
    'aparelhos.attackshark_x11': '"""Mouse Attack Shark X11.\n\nO receptor transmite sozinho, a cada ~2 s, um quadro com a bateria:\n[03][modelo][40 ou 41][estado][porcentagem]. Estado 3 = carregando.\nSo escuta; nenhum comando e enviado.\n"""\n\nimport time\n\nfrom .base import abrir_colecao\n\nCHAVE = "mouse"  # nome no historico: nao mudar, para nao perder os dados\nTIPO = "Mouse"\nMARCA = "Attack Shark"\nMODELO = "X11"\nNOME = "Mouse Attack Shark X11"\nUSB = (0x1D57, 0xFA60)\n\n\ndef interpretar(dados):\n    """(porcentagem, carregando) de um quadro, ou None."""\n    if (dados and len(dados) >= 5 and dados[0] == 0x03\n            and dados[2] in (0x40, 0x41) and dados[4] <= 100):\n        return dados[4], dados[3] == 3\n    return None\n\n\ndef vigiar(canal):\n    while True:\n        try:\n            dev = abrir_colecao(*USB, usage_page=0x000A)\n            if dev is None:\n                canal.conectado(False)\n                time.sleep(10)\n                continue\n            canal.conectado(True)\n            ultimo_quadro = time.time()\n            while True:\n                leitura = interpretar(dev.read(64, 1000))\n                if leitura is not None:\n                    ultimo_quadro = time.time()\n                    canal.ler(*leitura)\n                elif time.time() - ultimo_quadro > 30:\n                    # Mouse desligado ou dormindo: nao fingir leitura atual.\n                    canal.sem_leitura()\n                    ultimo_quadro = time.time()\n        except OSError:\n            canal.sem_leitura()\n            time.sleep(5)\n\n\n# Logo da marca (PNG em base64), para o painel.\nLOGO = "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"\n',
    'aparelhos.base': '"""Partes comuns aos modulos de aparelhos."""\n\nimport hid\n\n\ndef abrir_colecao(vid, pid, usage_page, usage=None):\n    """Abre a colecao HID pedida, ou devolve None se nao esta ligada."""\n    for d in hid.enumerate(vid, pid):\n        if d.get("usage_page") != usage_page:\n            continue\n        if usage is not None and d.get("usage") != usage:\n            continue\n        dev = hid.device()\n        dev.open_path(d["path"])\n        return dev\n    return None\n\n\ndef ligado(vid, pid):\n    """True se o receptor (ou o cabo) esta conectado ao computador."""\n    return bool(hid.enumerate(vid, pid))\n',
    'aparelhos.basike_309b': '"""Teclado Basike BA-KEY309B: consulta Togran a cada 60 s."""\n\nimport time\n\nfrom . import togran\nfrom .base import ligado\n\nCHAVE = "teclado"  # nome no historico: nao mudar, para nao perder os dados\nTIPO = "Teclado"\nMARCA = "Basike"\nMODELO = "BA-KEY309B"\nNOME = "Teclado Basike-309B"\nUSB = (0x260D, 0x0042)\nINTERVALO = 60  # segundos entre consultas\n\n\ndef vigiar(canal):\n    while True:\n        leitura = togran.ler_bateria(*USB)\n        if leitura is not None:\n            canal.ler(*leitura)\n            time.sleep(INTERVALO)\n        else:\n            canal.conectado(ligado(*USB))\n            canal.sem_leitura()\n            time.sleep(15)\n\n\n# Logo da marca (PNG em base64), para o painel.\nLOGO = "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"\n',
    'aparelhos.bluetooth_windows': '"""Controles Bluetooth cuja bateria o proprio Windows informa (ex.: Xbox).\n\nSomente leitura, via SetupAPI. Para reconhecer outra marca, inclua uma\nparte do nome dela em PALAVRAS.\n"""\n\nimport sys\n\nPALAVRAS = ("xbox", "gamepad", "8bitdo", "gamesir", "pro controller")\n\n\ndef buscar():\n    """Devolve (nome, porcentagem) do primeiro controle, ou None."""\n    if sys.platform != "win32":\n        return None\n    import ctypes\n    from ctypes import wintypes\n\n    setupapi = ctypes.WinDLL("setupapi")\n    # HDEVINFO e um ponteiro: sem declarar os tipos, o ctypes o corta\n    # para 32 bits e a busca nao encontra nada.\n    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p\n    setupapi.SetupDiGetClassDevsW.argtypes = [\n        ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]\n    setupapi.SetupDiEnumDeviceInfo.argtypes = [\n        ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]\n    setupapi.SetupDiGetDevicePropertyW.argtypes = [\n        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,\n        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,\n        ctypes.c_void_p, wintypes.DWORD]\n    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]\n\n    class GUID(ctypes.Structure):\n        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),\n                    ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]\n\n    class SP_DEVINFO_DATA(ctypes.Structure):\n        _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", GUID),\n                    ("DevInst", wintypes.DWORD),\n                    ("Reserved", ctypes.POINTER(ctypes.c_ulong))]\n\n    class DEVPROPKEY(ctypes.Structure):\n        _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]\n\n    def guid(texto):\n        p = texto.strip("{}").split("-")\n        g = GUID()\n        g.Data1 = int(p[0], 16); g.Data2 = int(p[1], 16)\n        g.Data3 = int(p[2], 16)\n        for i, b in enumerate(bytes.fromhex(p[3] + p[4])):\n            g.Data4[i] = b\n        return g\n\n    chave_bateria = DEVPROPKEY(guid("{104EA319-6EE2-4701-BD47-8DDBF425BBE5}"), 2)\n    chave_nome = DEVPROPKEY(guid("{a45c254e-df1c-4efd-8020-67d146a850e0}"), 14)\n    chave_conectado = DEVPROPKEY(guid("{83da6326-97a6-4088-9453-a1923f573b29}"), 15)\n\n    def ler(info, dev, chave):\n        tipo, tamanho = wintypes.DWORD(), wintypes.DWORD()\n        setupapi.SetupDiGetDevicePropertyW(\n            info, ctypes.byref(dev), ctypes.byref(chave),\n            ctypes.byref(tipo), None, 0, ctypes.byref(tamanho), 0)\n        if not tamanho.value:\n            return None\n        buf = ctypes.create_string_buffer(tamanho.value)\n        if not setupapi.SetupDiGetDevicePropertyW(\n                info, ctypes.byref(dev), ctypes.byref(chave),\n                ctypes.byref(tipo), buf, tamanho.value,\n                ctypes.byref(tamanho), 0):\n            return None\n        if tipo.value == 18:\n            return buf.raw.decode("utf-16-le", "replace").rstrip("\\x00")\n        if tipo.value == 3:\n            return buf.raw[0]\n        if tipo.value == 17:  # booleano\n            return buf.raw[0] != 0\n        return None\n\n    info = setupapi.SetupDiGetClassDevsW(None, None, None, 0x2 | 0x4)\n    try:\n        indice = 0\n        while True:\n            dev = SP_DEVINFO_DATA()\n            dev.cbSize = ctypes.sizeof(dev)\n            if not setupapi.SetupDiEnumDeviceInfo(info, indice, ctypes.byref(dev)):\n                break\n            indice += 1\n            bateria = ler(info, dev, chave_bateria)\n            if not isinstance(bateria, int) or bateria > 100:\n                continue\n            if ler(info, dev, chave_conectado) is False:\n                continue  # so pareado: a bateria guardada e antiga\n            nome = ler(info, dev, chave_nome) or ""\n            baixo = nome.lower()\n            if any(p in baixo for p in PALAVRAS):\n                return (nome, bateria)\n        return None\n    finally:\n        setupapi.SetupDiDestroyDeviceInfoList(info)\n',
    'aparelhos.dualsense': '"""Controle DualSense (Sony), por Bluetooth ou cabo.\n\nSegue o formato conhecido do controle, mas ainda nao foi testado com um\naparelho de verdade.\n"""\n\nimport binascii\n\nNOME = "DualSense"\nUSB = [(0x054C, 0x0CE6)]\nPEDIDO_COMPLETO = (0x05, 41)  # libera o relatorio completo por Bluetooth\nPEDIDO_MAC = (0x09, 20)\n\n\ndef interpretar(dados):\n    """(porcentagem, carregando) de um relatorio, ou None."""\n    if not dados:\n        return None\n    if dados[0] == 0x31 and len(dados) > 54:  # Bluetooth\n        byte = dados[54]\n    elif dados[0] == 0x01 and 53 < len(dados) <= 64:  # USB\n        byte = dados[53]\n    else:\n        # Relatorio curto do Bluetooth (0x01) nao traz bateria:\n        # interpretar daria 0% falso.\n        return None\n    if byte >> 4 == 2:\n        return (100, True)  # no cabo, carga completa\n    nivel = byte & 0x0F\n    if nivel > 10:\n        return None\n    return (nivel * 10, bool(byte & 0x10))\n\n\ndef relatorios_cor(rgb, bluetooth):\n    """Relatorios que acendem a barra de luz, sem mexer na vibracao.\n\n    O bloco comum tem 47 bytes: [1] libera a cor, [38]/[41] encerram a\n    animacao azul de quando ele conecta e [44..46] sao R, G e B.\n    """\n    preparar = [0] * 47\n    preparar[38] = 0x02\n    preparar[41] = 0x02\n    cor = [0] * 47\n    cor[1] = 0x04\n    cor[44:47] = rgb\n    if not bluetooth:\n        return [[0x02] + preparar, [0x02] + cor]\n    relatorios = []\n    for sequencia, comum in enumerate((preparar, cor)):\n        dados = [0x31, sequencia << 4, 0x10] + comum + [0] * 24\n        crc = binascii.crc32(bytes([0xA2]) + bytes(dados)) & 0xFFFFFFFF\n        relatorios.append(dados + list(crc.to_bytes(4, "little")))\n    return relatorios\n',
    'aparelhos.dualshock4': '"""Controle DualShock 4 (Sony), v1 e v2, por Bluetooth ou cabo.\n\nA bateria vem nos relatorios HID: nivel de 0 a 10 no nibble baixo e bit\nde carregando. Confirmado no DS4 do Gabriel em 2026-12-26 (Bluetooth\nbyte 32 = 0x0a; USB byte 30 = 0x1a carregando).\n"""\n\nimport binascii\n\nNOME = "DualShock 4"\nUSB = [(0x054C, 0x09CC), (0x054C, 0x05C4)]\n# Leitura (relatorio, tamanho) que faz o v1 mandar o relatorio completo,\n# com bateria, por Bluetooth; e a que informa o MAC do controle.\nPEDIDO_COMPLETO = (0x02, 37)\nPEDIDO_MAC = (0x12, 16)\n\n\ndef interpretar(dados):\n    """(porcentagem, carregando) de um relatorio, ou None."""\n    if not dados:\n        return None\n    if dados[0] == 0x11 and len(dados) > 32:  # Bluetooth\n        byte = dados[32]\n    elif dados[0] == 0x01 and 30 < len(dados) <= 64:  # USB\n        byte = dados[30]\n    else:\n        # O v1 por Bluetooth manda um relatorio curto 0x01 sem bateria:\n        # interpretar daria 0% falso.\n        return None\n    nivel = byte & 0x0F\n    if nivel > 11:\n        return None\n    # 11 = no cabo, com a carga completa.\n    return (min(100, nivel * 10), bool(byte & 0x10))\n\n\ndef relatorios_cor(rgb, bluetooth):\n    """Relatorios que acendem a barra de luz, sem mexer na vibracao."""\n    if bluetooth:\n        dados = [0] * 78\n        dados[0:4] = [0x11, 0xC0, 0x20, 0xFF]\n        dados[6:9] = rgb\n        crc = binascii.crc32(bytes([0xA2]) + bytes(dados[:74])) & 0xFFFFFFFF\n        dados[74:78] = list(crc.to_bytes(4, "little"))\n    else:\n        # USB: [05][flags][0][0][vibracao][vibracao][R][G][B]\n        # (bytes mapeados no DS4 do Gabriel em 2026-12-26)\n        dados = [0] * 32\n        dados[0:2] = [0x05, 0xFF]\n        dados[6:9] = rgb\n    return [dados]\n',
    'aparelhos.togran': '"""Protocolo Togran/Dareu, usado por teclados sem fio com esse receptor.\n\nNao e um modelo: e a conversa em comum. Um teclado novo da mesma familia\nso precisa de um arquivo com os dados dele, como o basike_309b.py.\n"""\n\nimport time\n\nimport hid\n\n\ndef consultar(dev, slot, tamanho, classe, comando):\n    req = [0x0A, (slot << 4) & 0xFF, tamanho, classe, comando] + [0] * 60\n    dev.send_feature_report(req)\n    for _ in range(15):\n        time.sleep(0.03)\n        resp = dev.get_feature_report(0x0A, 65)\n        if len(resp) >= 11 and (resp[1] & 0x0F) == 2 and resp[3] == classe and resp[4] == comando:\n            return resp\n    return None\n\n\ndef ler_bateria(vid, pid):\n    """Devolve (porcentagem, carregando) ou None se nao conseguiu ler."""\n    candidatos = [\n        d["path"]\n        for d in hid.enumerate(vid, pid)\n        if d.get("usage_page") == 0x000C and d.get("usage") == 0x0001\n    ]\n    for caminho in candidatos:\n        dev = None\n        try:\n            dev = hid.device()\n            dev.open_path(caminho)\n            lista = consultar(dev, slot=0, tamanho=6, classe=0x00, comando=0xA0)\n            if lista is None:\n                continue\n            quantidade = lista[7]\n            for slot in range(1, min(quantidade, 5) + 1):\n                entrada = lista[8 + (slot - 1) * 3: 8 + slot * 3]\n                if not entrada or entrada[0] == 0:\n                    continue\n                bat = consultar(dev, slot=slot, tamanho=4, classe=0x07, comando=0x80)\n                if bat is None:\n                    continue\n                status, nivel, maximo = bat[7], bat[8], bat[9] or 100\n                if nivel <= maximo:\n                    return (nivel * 100 // maximo, status == 1)\n        except OSError:\n            continue\n        finally:\n            if dev is not None:\n                try:\n                    dev.close()\n                except Exception:\n                    pass\n    return None\n',
}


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

VERSAO = "2.7.0"
# Rodando como .exe compilado (PyInstaller) ou como script Python?
CONGELADO = getattr(sys, "frozen", False)
if CONGELADO:
    PASTA = os.path.dirname(os.path.abspath(sys.executable))
    _MANIFESTO = "versao-exe.json"
else:
    PASTA = os.path.dirname(os.path.abspath(__file__))
    _MANIFESTO = "versao.json"
ARQUIVO_CONFIG = os.path.join(PASTA, "config.json")

config = {
    "limite_alerta": 20,
    "iniciar_com_windows": False,
    "som_alerta": True,
    "aviso_carga_completa": True,
    "repetir_alerta_min": 0,  # 0 = avisa uma vez so
    "atualizacoes_automaticas": True,
    "piscar_icone": False,
    "mostrar_porcentagem": True,
    "nao_perturbe": False,  # segura os avisos em jogo ou tela cheia
    "icone_unico": False,  # um icone so, com a menor bateria
    "mostrar": {},  # grupo (teclado, mouse, controle) -> aparece ou nao
    "limites": {},  # grupo -> limite do alerta; sem valor, usa limite_alerta
    "cores_controles": {},  # serie do controle -> indice da cor fixa
    "url_atualizacao": (
        "https://raw.githubusercontent.com/GabrielbrL23/"
        "batterybar/main/" + _MANIFESTO),
}
status_atualizacao = ""  # so aparece quando o usuario clica em verificar
painel_solicitado = threading.Event()


# ---------- Registro de erros (batterybar.log, ao lado do app) ----------

ARQUIVO_LOG = os.path.join(PASTA, "batterybar.log")
_log = logging.getLogger("batterybar")
_log.addHandler(logging.NullHandler())
_log.propagate = False
_erros_recentes = {}


def iniciar_log():
    try:
        destino = logging.handlers.RotatingFileHandler(
            ARQUIVO_LOG, maxBytes=200_000, backupCount=1, encoding="utf-8")
    except OSError:
        return  # pasta sem permissao de escrita: segue sem log
    destino.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    _log.addHandler(destino)
    _log.setLevel(logging.INFO)
    _log.info("BatteryBar v%s iniciado", VERSAO)


def registrar(onde, erro):
    """Anota um erro; o mesmo erro no mesmo lugar, so a cada 10 minutos."""
    texto = repr(erro)
    anterior = _erros_recentes.get(onde)
    agora = time.monotonic()
    if anterior and anterior[0] == texto and agora - anterior[1] < 600:
        return
    _erros_recentes[onde] = (texto, agora)
    _log.error("%s: %s", onde, texto,
               exc_info=(type(erro), erro, erro.__traceback__))


# ---------- Configuracao ----------

_trava_config = threading.Lock()


def _valor_valido(chave, valor):
    """O valor pronto para uso, ou None se nao serve para esta opcao."""
    if chave in ("limite_alerta", "repetir_alerta_min"):
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            return None
        minimo, maximo = (5, 50) if chave == "limite_alerta" else (0, 1440)
        return int(max(minimo, min(maximo, valor)))
    if chave in ("mostrar", "limites", "cores_controles"):
        if not isinstance(valor, dict):
            return None
        if chave == "mostrar":
            return {k: v for k, v in valor.items() if isinstance(v, bool)}
        if chave == "limites":
            limites = {k: _valor_valido("limite_alerta", v)
                       for k, v in valor.items()}
            return {k: v for k, v in limites.items() if v is not None}
        return {k: v for k, v in valor.items()
                if isinstance(v, int) and not isinstance(v, bool)}
    if isinstance(valor, type(config[chave])):
        return valor
    return None


def carregar_config():
    try:
        # utf-8-sig: o Bloco de Notas pode gravar uma marca no inicio.
        with open(ARQUIVO_CONFIG, encoding="utf-8-sig") as f:
            lido = json.load(f)
    except FileNotFoundError:
        return
    except (OSError, ValueError) as e:
        registrar("config.json ilegivel, usando o padrao", e)
        return
    if not isinstance(lido, dict):
        _log.warning("config.json sem opcoes validas, usando o padrao")
        return
    for chave, valor in lido.items():
        if chave not in config:
            config[chave] = valor  # opcao de outra versao: preserva
            continue
        valido = _valor_valido(chave, valor)
        if valido is None:
            _log.warning("config.json: valor invalido em %s, usando o padrao", chave)
        else:
            config[chave] = valido


def salvar_config():
    # Grava em outro arquivo e troca no fim: uma queda de energia no meio
    # nao deixa o config.json pela metade.
    temporario = ARQUIVO_CONFIG + ".tmp"
    with _trava_config:
        try:
            texto = json.dumps(config, indent=2, ensure_ascii=False)
            with open(temporario, "w", encoding="utf-8") as f:
                f.write(texto)
            os.replace(temporario, ARQUIVO_CONFIG)
        except (OSError, RuntimeError) as e:
            registrar("salvar config.json", e)


# Logo do BatteryBar (PNG em base64): icone da janela e do atalho.
LOGO_APP = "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"

class Estado:
    def __init__(self, nome, rotulo, marca, tipo, modelo, logo):
        self.nome = nome
        self.rotulo = rotulo  # nome unico: cartao e icone
        self.marca = marca
        self.tipo = tipo
        self.modelo = modelo
        self.logo = logo
        self.porcentagem = None  # None = sem leitura
        self.carregando = False
        self.alertado = False
        self.ultimo_alerta = 0
        self.avisou_cheio = False
        self.piscando = False  # fase atual do pisca-pisca do icone
        self.icone = None
        self.desenhado = None  # ultimo estado ja desenhado no icone
        self.presente = True   # controle so aparece quando conectado
        self.dinamico = False
        self.grupo = tipo.lower()  # teclado, mouse ou controle
        self.identidade = None
        self.ultima_pct = None  # ultima leitura boa e a hora dela
        self.ultima_hora = 0
        self.vazio = False  # so o icone geral usa: nenhum aparelho a mostrar


def _estado_do_modulo(modulo):
    estado = Estado(modulo.NOME, modulo.CHAVE, modulo.MARCA, modulo.TIPO,
                    modulo.MODELO, modulo.LOGO)
    # So aparece quem tem o receptor ligado, ou ja foi lido antes.
    estado.presente = False
    estado.chave = modulo.CHAVE
    return estado


FIXOS = [_estado_do_modulo(m) for m in aparelhos.FIXOS]
# Ate 4 controles ao mesmo tempo, cada um com cartao e icone proprios.
controles = []
for _i in range(4):
    _c = Estado("Controle", f"C{_i + 1}", "Controle", "Controle",
                "Bluetooth / USB", "")
    _c.presente = False
    _c.dinamico = True
    _c.caminho = None  # caminho HID do controle ocupando este espaco
    _c.cor = None      # (nome, (r, g, b)) da barra de luz / cartao
    _c.identidade = None  # MAC do controle ocupando este espaco
    controles.append(_c)
DISPOSITIVOS = FIXOS + controles
# Icone unico: mostra a menor bateria. Tambem aparece quando nenhum aparelho
# esta visivel, para o app nunca ficar sem icone.
geral = Estado("BatteryBar", "BB", "BatteryBar", "Geral", "", "")
geral.limite = config["limite_alerta"]
geral.detalhes = []
MENU_BANDEJA = None  # preenchido no main(); reusado pelo controle dinamico


def visivel(estado):
    return estado.presente and config["mostrar"].get(estado.grupo, True)


def limite_de(estado):
    if estado is geral:
        return geral.limite
    return config["limites"].get(estado.grupo, config["limite_alerta"])


def exibida(estado):
    """(porcentagem, antiga): a leitura atual ou, sem ela, a ultima boa."""
    if estado.porcentagem is not None:
        return estado.porcentagem, False
    return estado.ultima_pct, estado.ultima_pct is not None


def texto_ha(segundos):
    if segundos < 60:
        return "há instantes"
    if segundos < 3600:
        return f"há {int(segundos // 60)} min"
    if segundos < 86400:
        return f"há {int(segundos // 3600)} h"
    dias = int(segundos // 86400)
    return f"há {dias} dia" + ("s" if dias > 1 else "")


# ---------- Historico e tempo restante ----------
# Uma linha por mudanca (hora;aparelho;porcentagem;carregando), mais uma a
# cada 30 min de uso. Fica so neste computador, ao lado do app.

ARQUIVO_HISTORICO = os.path.join(PASTA, "historico.csv")
DIAS_HISTORICO = 14
PULSO_HISTORICO = 30 * 60
# Intervalo maior que este entre dois pontos = aparelho ou PC desligado.
LACUNA_HISTORICO = PULSO_HISTORICO + 5 * 60
_trava_historico = threading.Lock()
historico = {}  # aparelho -> [(hora, porcentagem, carregando), ...]
_estimativas = {}


def chave_historico(estado):
    """Nome do aparelho no historico; None = controle sem identidade."""
    return estado.identidade if estado.dinamico else estado.chave


def carregar_historico():
    agora = time.time()
    descartadas = 0
    lido = {}
    try:
        with open(ARQUIVO_HISTORICO, encoding="utf-8") as f:
            for linha in f:
                try:
                    hora, chave, pct, carregando = linha.strip().split(";")
                    ponto = (int(hora), int(pct), carregando == "1")
                    if not (0 <= ponto[1] <= 100
                            and agora - DIAS_HISTORICO * 86400 <= ponto[0]
                            <= agora + 60):
                        raise ValueError
                except ValueError:
                    descartadas += 1
                    continue
                lido.setdefault(chave, []).append(ponto)
    except FileNotFoundError:
        return
    except (OSError, UnicodeDecodeError) as e:
        registrar("ler historico", e)
        return
    with _trava_historico:
        for chave, pontos in lido.items():
            historico[chave] = sorted(pontos)
        if descartadas:  # antigas demais ou estragadas: regrava sem elas
            temporario = ARQUIVO_HISTORICO + ".tmp"
            try:
                with open(temporario, "w", encoding="utf-8") as f:
                    for chave, pontos in historico.items():
                        for hora, pct, carregando in pontos:
                            f.write(f"{hora};{chave};{pct};{int(carregando)}\n")
                os.replace(temporario, ARQUIVO_HISTORICO)
            except OSError as e:
                registrar("limpar historico", e)
    for estado in FIXOS:
        pontos = historico.get(estado.chave)
        if pontos:
            estado.presente = True
            estado.ultima_hora, estado.ultima_pct = pontos[-1][:2]


def anotar_leitura(estado):
    chave = chave_historico(estado)
    if not chave:
        return
    ponto = (int(time.time()), estado.porcentagem, bool(estado.carregando))
    with _trava_historico:
        pontos = historico.setdefault(chave, [])
        if (pontos and pontos[-1][1:] == ponto[1:]
                and 0 <= ponto[0] - pontos[-1][0] < PULSO_HISTORICO):
            return
        pontos.append(ponto)
        try:
            with open(ARQUIVO_HISTORICO, "a", encoding="utf-8") as f:
                f.write(f"{ponto[0]};{chave};{ponto[1]};{int(ponto[2])}\n")
        except OSError as e:
            registrar("gravar historico", e)


def pontos_de(estado):
    with _trava_historico:
        return list(historico.get(chave_historico(estado), ()))


def estimar_horas(pontos, atual, agora):
    """Horas de uso que restam, pelo consumo dos ultimos 7 dias.

    So conta o tempo em uso, na bateria. None = ainda ha poucos dados.
    """
    horas = queda = degraus = 0
    for (t0, p0, c0), (t1, p1, c1) in zip(pontos, pontos[1:]):
        if t0 < agora - 7 * 86400 or c0 or c1:
            continue
        if not 0 < t1 - t0 <= LACUNA_HISTORICO or p1 > p0 + 5:
            continue  # desligado no meio, ou carregou sem o app ver
        horas += (t1 - t0) / 3600
        queda += p0 - p1
        degraus += p1 < p0
    if horas < 1 or queda < 3 or degraus < 2:
        return None
    return atual * horas / queda


def texto_restante(estado):
    """Ex.: 'cerca de 35 h de uso'; vazio se nao da para estimar."""
    if estado.porcentagem is None or estado.carregando:
        return ""
    chave = chave_historico(estado)
    marca = (int(time.time() // 60), estado.porcentagem)
    guardada = _estimativas.get(chave)
    if guardada and guardada[0] == marca:
        return guardada[1]
    horas = estimar_horas(pontos_de(estado), estado.porcentagem, time.time())
    if horas is None:
        texto = ""
    elif horas < 1:
        texto = "menos de 1 h de uso"
    elif horas > 100:
        texto = "mais de 100 h de uso"
    else:
        texto = f"cerca de {round(horas)} h de uso"
    _estimativas[chave] = (marca, texto)
    return texto


def cor_do_nivel(pct, limite=None):
    if limite is None:
        limite = config["limite_alerta"]
    if pct is None:
        return (110, 110, 110)  # cinza: sem leitura
    if pct <= limite:
        return (220, 53, 53)  # vermelho
    if pct <= 40:
        return (240, 165, 0)  # ambar
    return (46, 160, 67)  # verde


_FONTES = {}


def _fonte(tamanho):
    if tamanho not in _FONTES:
        try:
            _FONTES[tamanho] = ImageFont.truetype("arialbd.ttf", tamanho)
        except OSError:
            _FONTES[tamanho] = ImageFont.load_default()
    return _FONTES[tamanho]


def _logo_64():
    if "logo" not in _FONTES:
        import base64
        import io

        logo = Image.open(io.BytesIO(base64.b64decode(LOGO_APP))).convert("RGBA")
        _FONTES["logo"] = logo.resize((64, 64))
    return _FONTES["logo"]


def desenhar_icone(estado):
    """Icone 64x64: fundo escuro, numero gigante na cor do nivel.

    Cinza = ultima leitura, nao a atual. Raio amarelo = carregando.
    """
    if estado.vazio:
        return _logo_64()
    pct, antiga = exibida(estado)
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    desenho = ImageDraw.Draw(img)
    # Versoes mais vivas das cores do nivel, para ler bem no fundo escuro.
    cor = {(110, 110, 110): (160, 165, 175), (220, 53, 53): (255, 90, 90),
           (240, 165, 0): (255, 190, 60),
           (46, 160, 67): (90, 220, 120)}[
               cor_do_nivel(None if antiga else pct, limite_de(estado))]
    desenho.rounded_rectangle([1, 1, 62, 62], radius=12,
                              fill=(20, 22, 26), outline=cor, width=4)
    if estado.piscando:
        return img  # fase apagada do pisca-pisca em alerta
    if not config["mostrar_porcentagem"] and pct is not None:
        # So a barra de nivel, sem numero.
        desenho.rounded_rectangle([12, 24, 52, 40], radius=4,
                                  outline=cor, width=3)
        largura = int(34 * pct / 100)
        if largura:
            desenho.rectangle([15, 27, 15 + largura, 37], fill=cor)
        desenho.rectangle([54, 28, 58, 36], fill=cor)
    else:
        texto = "?" if pct is None else str(pct)
        tamanho = 44 if len(texto) <= 2 else 34
        desenho.text((32, 33), texto, font=_fonte(tamanho), fill=cor, anchor="mm")
    if estado.carregando:
        raio = [(52, 0), (36, 17), (47, 17), (42, 32), (63, 11), (51, 11), (58, 0)]
        desenho.polygon(raio, fill=(255, 214, 64), outline=(20, 22, 26), width=2)
    return img


def titulo_icone(estado):
    if estado is geral:
        texto = "\n".join(geral.detalhes) or "BatteryBar"
    else:
        texto = f"{estado.nome}: {_resumo(estado)}"
    return texto[:127]  # limite do Windows


def _resumo(estado):
    pct, antiga = exibida(estado)
    if pct is None:
        return "sem leitura"
    if antiga:
        return f"{pct}% ({texto_ha(time.time() - estado.ultima_hora)})"
    return f"{pct}%" + (" (carregando)" if estado.carregando else "")


def redesenhar(estado, forcar=False):
    icone = estado.icone
    if icone is None:
        return
    titulo = titulo_icone(estado)
    assinatura = (exibida(estado), estado.carregando, limite_de(estado),
                  config["mostrar_porcentagem"], estado.piscando,
                  estado.vazio, titulo)
    if not forcar and assinatura == estado.desenhado:
        return  # nada visivel mudou: nao gasta CPU redesenhando
    estado.desenhado = assinatura
    icone.icon = desenhar_icone(estado)
    icone.title = titulo


def atualizar_geral():
    """O icone unico copia o aparelho visivel com a menor bateria."""
    aparelhos = [e for e in DISPOSITIVOS if visivel(e)]
    candidatos = ([e for e in aparelhos if e.porcentagem is not None]
                  or [e for e in aparelhos if e.ultima_pct is not None])
    menor = min(candidatos, key=lambda e: exibida(e)[0], default=None)
    geral.vazio = not aparelhos
    geral.porcentagem = menor.porcentagem if menor else None
    geral.ultima_pct = menor.ultima_pct if menor else None
    geral.carregando = menor.carregando if menor else False
    geral.limite = limite_de(menor) if menor else config["limite_alerta"]
    geral.detalhes = [
        f"{e.tipo}{' ' + e.cor[0] if getattr(e, 'cor', None) else ''}: {_resumo(e)}"
        for e in aparelhos]


def sincronizar_icones():
    """Cria e remove icones para combinar com o que deve aparecer.

    Roda so na thread do painel; as leituras apenas mudam o estado.
    """
    if MENU_BANDEJA is None:
        return
    atualizar_geral()
    desejados = [e for e in DISPOSITIVOS if visivel(e)]
    if config["icone_unico"] or not desejados:
        desejados = [geral]
    for estado in desejados:
        if estado.icone is None:
            estado.desenhado = None
            icone = pystray.Icon(estado.rotulo, desenhar_icone(estado),
                                 titulo_icone(estado), MENU_BANDEJA)
            icone.run_detached()
            estado.icone = icone
    for estado in [geral] + DISPOSITIVOS:
        if estado.icone is not None and estado not in desejados:
            icone, estado.icone = estado.icone, None
            try:
                icone.stop()
            except Exception as e:
                registrar("remover icone", e)


def tocar_som():
    if not config["som_alerta"] or sys.platform != "win32":
        return

    def _beep():
        try:
            import winsound

            winsound.Beep(880, 180)
            winsound.Beep(880, 180)
        except Exception:
            pass

    threading.Thread(target=_beep, daemon=True).start()


def em_tela_cheia():
    """True com jogo, video ou apresentacao ocupando a tela inteira."""
    if sys.platform != "win32":
        return False
    import ctypes

    situacao = ctypes.c_int()
    erro = ctypes.windll.shell32.SHQueryUserNotificationState(
        ctypes.byref(situacao))
    return erro == 0 and situacao.value in (2, 3, 4)


avisos_pendentes = {}  # (rotulo, "baixa" ou "cheia") -> estado


def entregar_avisos():
    """Mostra os avisos na fila; em tela cheia, espera se assim configurado."""
    if not avisos_pendentes or (config["nao_perturbe"] and em_tela_cheia()):
        return
    for chave, estado in list(avisos_pendentes.items()):
        icone = geral.icone or estado.icone
        if icone is None and visivel(estado):
            continue  # o icone dele ainda vai ser criado
        avisos_pendentes.pop(chave, None)
        pct, _antiga = exibida(estado)
        if not visivel(estado) or pct is None:
            continue
        # A situacao pode ter mudado enquanto o aviso esperava.
        if chave[1] == "baixa":
            if estado.carregando or pct > limite_de(estado):
                continue
            texto, titulo = f"{estado.nome} está com {pct}% de bateria.", "Bateria baixa"
        else:
            if estado.porcentagem is not None and not estado.carregando:
                continue
            texto, titulo = f"{estado.nome} carregou por completo (100%).", "Carga completa"
        try:
            icone.notify(texto, titulo)
        except Exception as e:
            registrar("notificacao", e)
        tocar_som()


def atualizar(estado, porcentagem, carregando=False):
    estado.porcentagem = porcentagem
    estado.carregando = carregando
    if porcentagem is not None:
        estado.ultima_pct = porcentagem
        estado.ultima_hora = time.time()
        anotar_leitura(estado)
    redesenhar(estado)
    if not visivel(estado):
        return
    limite = limite_de(estado)
    if porcentagem is not None and porcentagem <= limite and not carregando:
        repetir = config["repetir_alerta_min"] * 60
        if not estado.alertado or (repetir and
                                   time.time() - estado.ultimo_alerta >= repetir):
            estado.alertado = True
            estado.ultimo_alerta = time.time()
            avisos_pendentes[(estado.rotulo, "baixa")] = estado
    elif porcentagem is not None and (porcentagem > limite + 5 or carregando):
        # Sem leitura (aparelho dormindo) nao rearma: senao o aviso se
        # repetiria a cada vez que ele acordasse.
        estado.alertado = False
    # Aviso de carga completa: uma vez, ao chegar a 100% carregando.
    if carregando and porcentagem is not None and porcentagem >= 100:
        if config["aviso_carga_completa"] and not estado.avisou_cheio:
            estado.avisou_cheio = True
            avisos_pendentes[(estado.rotulo, "cheia")] = estado
    elif porcentagem is not None and (not carregando or porcentagem < 95):
        estado.avisou_cheio = False


class Canal:
    """Por onde o modulo de um aparelho fixo entrega o que leu."""

    def __init__(self, estado):
        self.estado = estado

    def conectado(self, sim):
        """O receptor esta (ou nao) ligado ao computador."""
        if sim:
            self.estado.presente = True
        else:
            atualizar(self.estado, None)
            # Quem ja foi lido continua no painel, com a ultima leitura.
            self.estado.presente = self.estado.ultima_pct is not None

    def ler(self, porcentagem, carregando=False):
        self.estado.presente = True
        atualizar(self.estado, porcentagem, carregando)

    def sem_leitura(self):
        atualizar(self.estado, None)


def vigia_do_modulo(modulo, estado):
    def vigia():
        modulo.vigiar(Canal(estado))

    vigia.__name__ = f"leitura de {modulo.NOME}"
    return vigia


def sustentar(vigia, estado=None):
    """Roda um vigia para sempre: se ele falhar, registra e recomeca."""
    while True:
        try:
            vigia()
        except Exception as e:
            registrar(vigia.__name__, e)
            if estado is not None:
                try:
                    atualizar(estado, None)  # nao deixa numero velho na tela
                except Exception as e2:
                    registrar("atualizar", e2)
        time.sleep(5)


# ---------- Controle: aparece ao conectar, some ao desconectar ----------
# Cada modelo diz como ler a bateria e acender a luz; aqui fica o que e
# comum: dividir os cartoes, dar as cores e nao repetir o mesmo controle.

# Cor de cada espaco de controle: a barra de luz do controle acende
# nesta cor e o cartao mostra o mesmo ponto colorido.
CORES_CONTROLE = [("azul", (0, 120, 255)), ("vermelho", (255, 60, 60)),
                  ("verde", (60, 220, 120)), ("rosa", (255, 80, 200))]

MODELOS_CONTROLE = {usb: m for m in aparelhos.CONTROLES for usb in m.USB}
_trava_identidade = threading.Lock()


def listar_controles():
    """{caminho HID: (modulo, serie)} dos controles ligados agora."""
    achados = {}
    for fabricante in sorted({vid for vid, _pid in MODELOS_CONTROLE}):
        for d in hid.enumerate(fabricante, 0):
            modulo = MODELOS_CONTROLE.get((d["vendor_id"], d["product_id"]))
            if modulo and d.get("usage_page") == 1 and d.get("usage") in (4, 5):
                serie = (d.get("serial_number") or "").strip()
                if not serie:
                    serie = d["path"]
                    if isinstance(serie, bytes):
                        serie = serie.decode("utf-8", "ignore")
                achados[d["path"]] = (modulo, serie)
    return achados


def definir_presenca_controle(estado, presente, nome=None, modelo=None):
    if nome:
        estado.nome = nome
        estado.marca = nome.replace("Controle ", "")
    if modelo:
        estado.modelo = modelo
    if presente and not estado.presente:
        estado.porcentagem = None
        estado.ultima_pct = None  # o espaco pode ter sido de outro controle
        estado.alertado = False
        estado.avisou_cheio = False
        estado.presente = True
    elif not presente:
        # Tambem libera o espaco se falhou antes de aparecer no painel,
        # para o gerente tentar de novo.
        estado.presente = False
        estado.porcentagem = None
        estado.carregando = False
        estado.alertado = False
        estado.identidade = None
        estado.caminho = None


def _bateria_bluetooth_windows():
    try:
        return aparelhos.bluetooth_windows.buscar()
    except Exception as e:
        registrar("bateria Bluetooth do Windows", e)
        return None


def _enviar_cor_controle(dev, rgb, bluetooth, modulo):
    """Acende a barra de luz do controle na cor do espaco dele."""
    try:
        for dados in modulo.relatorios_cor(rgb, bluetooth):
            dev.write(dados)
    except OSError as e:
        registrar("cor do controle", e)


def _ler_controle(estado, caminho, modulo, serie=""):
    """Le um controle ate ele desconectar; libera o espaco no fim."""
    dev = None
    try:
        dev = hid.device()
        dev.open_path(caminho)
        try:
            # Por Bluetooth, alguns so mandam o relatorio completo
            # (com bateria) depois deste pedido.
            dev.get_feature_report(*modulo.PEDIDO_COMPLETO)
        except OSError:
            pass
        if estado.cor is None:
            estado.cor = CORES_CONTROLE[0]
        # Identidade do controle, igual no Bluetooth e no USB: no
        # Bluetooth o numero de serie e o MAC invertido; no USB o MAC
        # vem de um pedido proprio (invertido para casar com o serie).
        identidade = ""
        serie_limpa = "".join(c for c in serie.lower() if c in "0123456789abcdef")
        if len(serie_limpa) == 12:
            identidade = serie_limpa
        else:
            try:
                mac = dev.get_feature_report(*modulo.PEDIDO_MAC)
                if len(mac) >= 7:
                    identidade = "".join(f"{b:02x}" for b in reversed(mac[1:7]))
            except OSError:
                identidade = ""
        def em_outro_cartao():
            return any(c is not estado and c.identidade == identidade
                       for c in controles)

        with _trava_identidade:
            duplicado = bool(identidade) and em_outro_cartao()
            if not duplicado:
                estado.identidade = identidade or None
        if duplicado:
            # Mesmo controle fisico por Bluetooth e USB ao mesmo tempo:
            # nao mostra cartao duplicado. Espera este caminho sumir ou o
            # outro cair; ai o gerente abre este de novo.
            dev.close()
            while em_outro_cartao() and caminho in listar_controles():
                time.sleep(3)
            return
        if identidade:
            cores = config.setdefault("cores_controles", {})
            em_uso = {c.cor[0] for c in controles
                      if c is not estado and c.caminho is not None and c.cor}
            indice = cores.get(identidade)
            if indice is None or CORES_CONTROLE[indice % len(CORES_CONTROLE)][0] in em_uso:
                indice = next((i for i, cor in enumerate(CORES_CONTROLE)
                               if cor[0] not in em_uso), 0)
                cores[identidade] = indice
                salvar_config()
            estado.cor = CORES_CONTROLE[indice % len(CORES_CONTROLE)]
        definir_presenca_controle(
            estado, True, f"Controle {modulo.NOME} ({estado.cor[0]})",
            "Bluetooth / USB")
        ultimo = None
        cor_enviada = False
        ultimo_pedido = time.time()
        while True:
            dados = dev.read(128, 1000)
            if not dados:
                if caminho not in listar_controles():
                    break
                continue
            if ultimo is None and time.time() - ultimo_pedido > 3:
                # Sem leitura ainda (DS4 v1 preso no relatorio curto):
                # pede o relatorio completo de novo.
                ultimo_pedido = time.time()
                try:
                    dev.get_feature_report(*modulo.PEDIDO_COMPLETO)
                except OSError:
                    pass
            if not cor_enviada and dados[0] in (0x01, 0x11, 0x31):
                cor_enviada = True
                _enviar_cor_controle(dev, estado.cor[1],
                                     bluetooth=dados[0] in (0x11, 0x31)
                                     or len(dados) > 64,
                                     modulo=modulo)
            leitura = modulo.interpretar(dados)
            if leitura is not None and leitura != ultimo:
                ultimo = leitura
                atualizar(estado, leitura[0], carregando=leitura[1])
    except OSError:
        pass  # desconectou, ou esta em uso por outro programa
    except Exception as e:
        registrar("controle", e)
    finally:
        if dev is not None:
            try:
                dev.close()
            except Exception:
                pass
        definir_presenca_controle(estado, False)


def vigiar_controle():
    """Gerente: cada controle conectado ganha um espaco (cartao+icone)."""
    proxima_busca = 0
    while True:
        try:
            for caminho, (modulo, serie) in listar_controles().items():
                if any(c.caminho == caminho for c in controles):
                    continue
                livre = next((c for c in controles if c.caminho is None), None)
                if livre is None:
                    break
                # Cor fixa por controle: a salva para esta serie, ou a
                # primeira cor livre (que fica salva para ele).
                cores = config.setdefault("cores_controles", {})
                em_uso = {c.cor[0] for c in controles
                          if c.caminho is not None and c.cor}
                indice = cores.get(serie)
                if indice is None or CORES_CONTROLE[indice % len(CORES_CONTROLE)][0] in em_uso:
                    indice = next(
                        (i for i, cor in enumerate(CORES_CONTROLE)
                         if cor[0] not in em_uso), 0)
                    if serie:
                        cores[serie] = indice
                        salvar_config()
                livre.cor = CORES_CONTROLE[indice % len(CORES_CONTROLE)]
                livre.caminho = caminho
                threading.Thread(target=_ler_controle,
                                 args=(livre, caminho, modulo, serie),
                                 daemon=True).start()
            if time.monotonic() < proxima_busca:
                time.sleep(3)
                continue
            # Percorre todos os dispositivos do Windows: basta a cada 15 s.
            proxima_busca = time.monotonic() + 15
            generico = _bateria_bluetooth_windows()
            estado = next((c for c in controles
                           if c.caminho == "bluetooth-generico"), None)
            if generico is None:
                if estado is not None:
                    definir_presenca_controle(estado, False)
            else:
                if estado is None:
                    estado = next((c for c in controles if c.caminho is None), None)
                if estado is not None:
                    estado.caminho = "bluetooth-generico"
                    estado.cor = None  # nao tem barra de luz
                    estado.identidade = "bt-" + generico[0].replace(";", " ")
                    definir_presenca_controle(
                        estado, True, f"Controle {generico[0]}", "Bluetooth")
                    atualizar(estado, generico[1], carregando=False)
            time.sleep(3)
        except OSError:
            time.sleep(5)

# ---------- Atualizacao automatica ----------

def comparar_versoes(a, b):
    """Compara '2.0.0' com '2.1.0': devolve -1, 0 ou 1."""
    pa = [int(x) for x in str(a).split(".")]
    pb = [int(x) for x in str(b).split(".")]
    pa += [0] * (len(pb) - len(pa))
    pb += [0] * (len(pa) - len(pb))
    return (pa > pb) - (pa < pb)


# ---------- Assinatura das atualizacoes (Ed25519, so verificacao) ----------
# Mesmo que alguem invada o repositorio no GitHub, sem a chave privada
# (que nunca fica no repositorio) nao consegue assinar uma atualizacao
# que este app aceite.
_CHAVE_PUBLICA = bytes.fromhex(
    "7cba8d046329eb0e2c6b75e5251bdeac4d838e6ae49a5fbaded9958f2f62e85c")
_Q = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493


def _inv(x):
    return pow(x, _Q - 2, _Q)


_D = -121665 * _inv(121666) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _xrecover(y):
    xx = (y * y - 1) * _inv(_D * y * y + 1) % _Q
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = x * _I % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = 4 * _inv(5) % _Q
_B = [_xrecover(_BY) % _Q, _BY % _Q]


def _edwards(P, Q):
    x1, y1 = P
    x2, y2 = Q
    c = _D * x1 * x2 * y1 * y2
    return [(x1 * y2 + x2 * y1) * _inv(1 + c) % _Q,
            (y1 * y2 + x1 * x2) * _inv(1 - c) % _Q]


def _scalarmult(P, e):
    Q = [0, 1]
    while e > 0:
        if e & 1:
            Q = _edwards(Q, P)
        P = _edwards(P, P)
        e >>= 1
    return Q


def _decodepoint(s):
    y = int.from_bytes(s, "little") & (2 ** 255 - 1)
    x = _xrecover(y)
    if (x & 1) != (s[31] >> 7):
        x = _Q - x
    if (-x * x + y * y - 1 - _D * x * x * y * y) % _Q != 0:
        raise ValueError("ponto invalido")
    return [x, y]


def assinatura_valida(assinatura_hex, mensagem):
    """True se a assinatura Ed25519 confere com a chave publica embutida."""
    try:
        sig = bytes.fromhex(assinatura_hex)
        if len(sig) != 64:
            return False
        R = _decodepoint(sig[:32])
        A = _decodepoint(_CHAVE_PUBLICA)
        S = int.from_bytes(sig[32:], "little")
        if S >= _L:
            return False
        h = int.from_bytes(
            hashlib.sha512(sig[:32] + _CHAVE_PUBLICA + mensagem).digest(),
            "little")
        return _scalarmult(_B, S) == _edwards(R, _scalarmult(A, h))
    except Exception:
        return False


_PREFIXOS_ATUALIZACAO = (
    "https://raw.githubusercontent.com/GabrielbrL23/batterybar/",
    "https://github.com/GabrielbrL23/batterybar/releases/download/",
    # Nome antigo do repositorio (redireciona para o novo):
    "https://raw.githubusercontent.com/GabrielbrL23/bateria-na-barra/",
    "https://github.com/GabrielbrL23/bateria-na-barra/releases/download/",
)


def baixar(url):
    # So baixa do repositorio oficial, via HTTPS, com limite de tamanho.
    if not url.startswith(_PREFIXOS_ATUALIZACAO):
        raise ValueError("URL de atualização fora do repositório oficial")
    pedido = urllib.request.Request(url, headers={"User-Agent": "BatteryBar"})
    with urllib.request.urlopen(pedido, timeout=60) as resposta:
        dados = resposta.read(60_000_001)
    if len(dados) > 60_000_000:
        raise ValueError("arquivo de atualização grande demais")
    return dados


def verificar_atualizacao(manual=False):
    """Verifica, baixa, confere e instala a versao nova, se houver.

    O endereco em config["url_atualizacao"] deve apontar para um
    versao.json no formato:
        {"versao": "2.1.0", "url": "https://.../app_bateria_unico.py",
         "sha256": "<assinatura do arquivo>"}
    """
    global status_atualizacao
    url_manifesto = (config.get("url_atualizacao") or "").strip()
    if not url_manifesto:
        if manual:
            status_atualizacao = "Atualizações automáticas desligadas (sem URL no config.json)."
        return
    try:
        if manual:
            status_atualizacao = "Verificando atualizações..."
        manifesto = json.loads(baixar(url_manifesto).decode("utf-8"))
        mensagem = "{}|{}|{}".format(
            manifesto["versao"], manifesto["url"], manifesto["sha256"]
        ).encode("utf-8")
        if not assinatura_valida(str(manifesto.get("assinatura", "")), mensagem):
            if manual:
                status_atualizacao = "Atualização recusada: assinatura inválida."
            return
        nova = str(manifesto["versao"])
        if comparar_versoes(nova, VERSAO) <= 0:
            if manual:
                status_atualizacao = f"Você já está na versão mais nova ({VERSAO})."
            return
        status_atualizacao = f"Baixando a versão {nova}..."
        codigo = baixar(str(manifesto["url"]))
        assinatura = hashlib.sha256(codigo).hexdigest()
        if assinatura.lower() != str(manifesto["sha256"]).lower():
            if manual:
                status_atualizacao = "Atualização recusada: assinatura não confere."
            return
        if CONGELADO:
            if not codigo.startswith(b"MZ"):
                raise ValueError("arquivo baixado não é um executável")
            caminho = os.path.abspath(sys.executable)
            novo = caminho + ".novo"
            with open(novo, "wb") as f:
                f.write(codigo)
            reserva = caminho + ".bak"
            if os.path.exists(reserva):
                os.remove(reserva)
            os.rename(caminho, reserva)  # Windows permite renomear o .exe em uso
            os.rename(novo, caminho)
        else:
            compile(codigo.decode("utf-8"), "app_bateria.py", "exec")  # nao instala codigo quebrado
            caminho = os.path.abspath(__file__)
            with open(caminho + ".bak", "wb") as f:
                with open(caminho, "rb") as atual:
                    f.write(atual.read())
            with open(caminho, "wb") as f:
                f.write(codigo)
        status_atualizacao = f"Versão {nova} instalada. Reiniciando..."
        for estado in [geral] + DISPOSITIVOS:
            if estado.icone is not None:
                try:
                    estado.icone.notify(
                        f"BatteryBar atualizado para a versão {nova}.",
                        "Atualização instalada",
                    )
                except Exception:
                    pass
                break
        time.sleep(2)
        if CONGELADO:
            # Sem isto o PyInstaller trata o novo processo como filho deste
            # e reusa a pasta temporaria, que e apagada quando este fecha.
            ambiente = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
            subprocess.Popen([caminho], env=ambiente)
        else:
            subprocess.Popen([sys.executable, caminho])
        os._exit(0)
    except Exception as e:
        registrar("atualizacao", e)
        if manual:
            status_atualizacao = f"Não consegui verificar atualizações: {e}"


# ---------- Iniciar com o Windows ----------

def aplicar_iniciar_com_windows(ativar):
    try:
        import winreg
    except ImportError:
        return False
    chave = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, chave, 0, winreg.KEY_SET_VALUE) as k:
            if ativar:
                if CONGELADO:
                    comando = f'"{os.path.abspath(sys.executable)}"'
                else:
                    pythonw = sys.executable.replace("python.exe", "pythonw.exe")
                    comando = f'"{pythonw}" "{os.path.abspath(__file__)}"'
                winreg.SetValueEx(k, "BatteryBar", 0, winreg.REG_SZ, comando)
                try:
                    winreg.DeleteValue(k, "BateriaNaBarra")  # nome antigo
                except FileNotFoundError:
                    pass
            else:
                for nome in ("BatteryBar", "BateriaNaBarra"):
                    try:
                        winreg.DeleteValue(k, nome)
                    except FileNotFoundError:
                        pass
        return True
    except OSError:
        return False


# ---------- Painel (interface) ----------

def criar_painel():
    import base64
    import io
    import tkinter as tk

    from PIL import ImageTk

    FUNDO = "#14161a"
    CARTAO = "#1f232b"
    TEXTO = "#f2f4f8"
    SUAVE = "#9aa3b2"
    DESTAQUE = "#2f81f7"

    raiz = tk.Tk()
    raiz.title(f"BatteryBar — v{VERSAO}")
    try:
        icone = Image.open(io.BytesIO(base64.b64decode(LOGO_APP))).convert("RGBA")
        icone.thumbnail((64, 64))
        raiz._icone = ImageTk.PhotoImage(icone)
        raiz.iconphoto(True, raiz._icone)
    except Exception:
        pass
    raiz.configure(bg=FUNDO)
    raiz.geometry("520x920")  # altura ajustada ao conteudo no fim
    raiz.resizable(False, False)
    raiz.protocol("WM_DELETE_WINDOW", raiz.withdraw)  # fechar esconde; sai pelo icone

    cabecalho = tk.Frame(raiz, bg=FUNDO)
    cabecalho.pack(pady=(14, 0))
    try:
        img_logo = Image.open(io.BytesIO(base64.b64decode(LOGO_APP))).convert("RGBA")
        img_logo.thumbnail((44, 44))
        raiz._logo_cabecalho = ImageTk.PhotoImage(img_logo)
        tk.Label(cabecalho, image=raiz._logo_cabecalho, bg=FUNDO).pack(side="left", padx=(0, 10))
    except Exception:
        pass
    tk.Label(cabecalho, text="BatteryBar", font=("Segoe UI", 20, "bold"),
             bg=FUNDO, fg=TEXTO).pack(side="left")
    tk.Label(raiz, text=f"versão {VERSAO} · seus periféricos num olhar",
             font=("Segoe UI", 9), bg=FUNDO, fg=SUAVE).pack(pady=(2, 10))

    # Logo de cada marca, embutida no modulo do aparelho; sem ela, o
    # cartao mostra o nome da marca.
    imagens_logo = {}
    for estado in FIXOS:
        try:
            img = Image.open(io.BytesIO(base64.b64decode(estado.logo))).convert("RGBA")
            img.thumbnail((150, 42))
            imagens_logo[estado.logo] = ImageTk.PhotoImage(img)
        except Exception:
            pass
    raiz._logos = imagens_logo  # segura a referencia para o Tk nao descartar

    rotulos = {}
    barras = {}
    cartoes = {}
    area_cartoes = tk.Frame(raiz, bg=FUNDO)
    area_cartoes.pack(fill="x")
    for estado in DISPOSITIVOS:
        cartao = tk.Frame(area_cartoes, bg=CARTAO)
        if visivel(estado):
            cartao.pack(fill="x", padx=18, pady=6)
        cartoes[estado.rotulo] = cartao
        linha = tk.Frame(cartao, bg=CARTAO)
        linha.pack(fill="x", padx=14, pady=(12, 2))
        logo = imagens_logo.get(estado.logo)
        if logo is not None:
            tk.Label(linha, image=logo, bg=CARTAO).pack(side="left")
        else:
            if estado.dinamico:
                ponto = tk.Label(linha, text="●", font=("Segoe UI", 14),
                                 bg=CARTAO, fg=SUAVE)
                ponto.pack(side="left", padx=(0, 8))
                estado._ponto = ponto
            marca = tk.Label(linha, text=estado.marca,
                             font=("Segoe UI", 14, "bold"),
                             bg=CARTAO, fg=TEXTO)
            marca.pack(side="left")
            estado._marca = marca  # controle: nome chega ao conectar
        rotulo = tk.Label(linha, text="—", font=("Segoe UI", 22, "bold"),
                          bg=CARTAO, fg=SUAVE)
        rotulo.pack(side="right")
        rotulos[estado.rotulo] = rotulo
        subtitulo = tk.Label(cartao, text=f"{estado.tipo} · {estado.modelo}",
                             font=("Segoe UI", 9), bg=CARTAO, fg=SUAVE)
        subtitulo.pack(anchor="w", padx=14)
        estado._subtitulo = subtitulo
        barra = tk.Canvas(cartao, height=8, bg="#2c313a", highlightthickness=0)
        barra.pack(fill="x", padx=14, pady=(8, 14))
        barras[estado.rotulo] = barra

    sem_aparelhos = tk.Label(area_cartoes, font=("Segoe UI", 10), bg=FUNDO,
                             fg=SUAVE)

    def explicar_vazio():
        sem_aparelhos.config(text=(
            "Nenhum aparelho visível.\nEscolha o que mostrar em "
            "Configurações, aba Aparelhos."
            if any(e.presente for e in DISPOSITIVOS) else
            "Nenhum aparelho compatível encontrado.\nLigue o receptor ou "
            "conecte um controle."))

    explicar_vazio()
    if not any(visivel(e) for e in DISPOSITIVOS):
        sem_aparelhos.pack(pady=24)

    # ---------- Configuracoes ----------
    def dica(widget, texto):
        """Balao de ajuda: aparece ao passar o mouse sobre o '?'."""
        balao = [None]

        def mostrar(_evento):
            if balao[0] is not None:
                return
            janela = tk.Toplevel(widget)
            janela.overrideredirect(True)
            janela.attributes("-topmost", True)
            tk.Label(janela, text=texto, font=("Segoe UI", 9), bg="#2c313a",
                     fg=TEXTO, justify="left", wraplength=260,
                     padx=10, pady=7).pack()
            janela.update_idletasks()
            x = widget.winfo_rootx() - janela.winfo_width() + 18
            y = widget.winfo_rooty() + 24
            janela.geometry(f"+{max(4, x)}+{y}")
            balao[0] = janela

        def esconder(_evento):
            if balao[0] is not None:
                balao[0].destroy()
                balao[0] = None

        widget.bind("<Enter>", mostrar)
        widget.bind("<Leave>", esconder)

    def interrogacao(pai, texto):
        # Caixa de tamanho fixo: todos os '?' identicos.
        caixa = tk.Frame(pai, bg="#2c313a", width=20, height=20)
        caixa.pack_propagate(False)
        rotulo = tk.Label(caixa, text="?", font=("Segoe UI", 9, "bold"),
                          bg="#2c313a", fg=SUAVE, cursor="question_arrow")
        rotulo.pack(expand=True)
        dica(caixa, texto)
        dica(rotulo, texto)
        return caixa

    tela_config = tk.Frame(raiz, bg=FUNDO)  # escondida ate clicar no botao
    cartao_config = tk.Frame(tela_config, bg=CARTAO)
    cartao_config.pack(fill="x", padx=18, pady=(10, 0))
    topo_config = tk.Frame(cartao_config, bg=CARTAO)
    topo_config.pack(fill="x", padx=16, pady=(14, 8))
    tk.Label(topo_config, text="Configurações",
             font=("Segoe UI", 14, "bold"), bg=CARTAO,
             fg=TEXTO).pack(side="left")
    aba_geral = tk.Frame(cartao_config, bg=CARTAO)
    aba_aparelhos = tk.Frame(cartao_config, bg=CARTAO)

    def seletor(pai, textos, ao_escolher):
        """Botoes lado a lado em que um fica marcado; devolve marcar(i)."""
        botoes = []

        def marcar(escolhido):
            for i, botao in enumerate(botoes):
                botao.config(bg="#3a404c" if i == escolhido else CARTAO,
                             fg=TEXTO if i == escolhido else SUAVE)

        for i, texto in enumerate(textos):
            botao = tk.Button(pai, text=texto,
                              command=lambda i=i: ao_escolher(i),
                              font=("Segoe UI", 10, "bold"), relief="flat",
                              bd=0, activebackground="#3a404c",
                              activeforeground=TEXTO, padx=12, pady=5,
                              cursor="hand2")
            botao.pack(side="left", padx=(4, 0))
            botoes.append(botao)
        return marcar

    def linha_controle(pai, rotulo_texto, ajuda):
        linha = tk.Frame(pai, bg=CARTAO)
        linha.pack(fill="x", padx=16, pady=5)
        tk.Label(linha, text=rotulo_texto, font=("Segoe UI", 11),
                 bg=CARTAO, fg=TEXTO, width=18, anchor="w",
                 padx=0).pack(side="left")
        interrogacao(linha, ajuda).pack(side="left", padx=(8, 0))
        return linha

    def controle_menos_mais(linha, rotulo_valor, ajustar):
        for texto, delta in (("+", 1), ("−", -1)):
            tk.Button(linha, text=texto, command=lambda d=delta: ajustar(d),
                      font=("Segoe UI", 13, "bold"), bg="#2c313a", fg=TEXTO,
                      relief="flat", activebackground="#3a404c",
                      activeforeground=TEXTO, width=3, pady=3,
                      cursor="hand2").pack(side="right", padx=2)
            if texto == "+":
                rotulo_valor.pack(side="right", padx=2)

    # Aba Aparelhos: o que aparece e o limite do alerta de cada um
    titulos = tk.Frame(aba_aparelhos, bg=CARTAO)
    titulos.pack(fill="x", padx=16, pady=(4, 4))
    tk.Label(titulos, text="Mostrar", font=("Segoe UI", 9), bg=CARTAO,
             fg=SUAVE, padx=0).pack(side="left")
    interrogacao(
        titulos,
        "Desmarcado, o aparelho some do painel e da barra de tarefas e "
        "não gera avisos.").pack(side="left", padx=(8, 0))
    interrogacao(
        titulos,
        "Quando a bateria cair para este valor (ou menos), o BatteryBar "
        "mostra uma notificação de bateria baixa.").pack(side="right")
    tk.Label(titulos, text="Alertar abaixo de", font=("Segoe UI", 9),
             bg=CARTAO, fg=SUAVE).pack(side="right", padx=(0, 8))

    var_mostrar = {}
    var_limites = {}
    ajustes_limite = {}

    def linha_aparelho(grupo, nome):
        linha = tk.Frame(aba_aparelhos, bg=CARTAO)
        linha.pack(fill="x", padx=16, pady=5)
        var_mostrar[grupo] = tk.BooleanVar(value=True)
        tk.Checkbutton(linha, text=nome, variable=var_mostrar[grupo],
                       font=("Segoe UI", 11), bg=CARTAO, fg=TEXTO,
                       selectcolor="#2c313a", activebackground=CARTAO,
                       activeforeground=TEXTO, padx=0, bd=0,
                       highlightthickness=0, cursor="hand2").pack(side="left")
        var = var_limites[grupo] = tk.IntVar(value=config["limite_alerta"])
        valor = tk.Label(linha, font=("Segoe UI", 13, "bold"), bg="#2c313a",
                         fg=TEXTO, width=8, pady=5)

        def ajustar(delta):
            var.set(max(5, min(50, var.get() + delta * 5)))
            valor.config(text=f"{var.get()}%")

        ajustes_limite[grupo] = ajustar
        controle_menos_mais(linha, valor, ajustar)

    # Uma linha por tipo de aparelho que os modulos trazem.
    for tipo in dict.fromkeys(e.tipo for e in FIXOS):
        linha_aparelho(tipo.lower(), tipo)
    linha_aparelho("controle", "Controles")
    tk.Frame(aba_aparelhos, bg=CARTAO, height=12).pack()

    # Repetir o alerta
    linha_repetir = linha_controle(
        aba_geral,
        "Repetir alerta a cada:",
        "Se a bateria continuar abaixo do limite, o aviso se repete "
        "neste intervalo. 'Nunca' avisa uma vez só por queda.")
    passos = [0, 5, 10, 15, 30]
    var_repetir = tk.IntVar(value=config["repetir_alerta_min"]
                            if config["repetir_alerta_min"] in passos else 0)
    rotulo_repetir = tk.Label(
        linha_repetir,
        text="nunca" if var_repetir.get() == 0 else f"{var_repetir.get()} min",
        font=("Segoe UI", 13, "bold"), bg="#2c313a", fg=TEXTO, width=8, pady=5)

    def ajustar_repetir(delta):
        i = max(0, min(len(passos) - 1, passos.index(var_repetir.get()) + delta))
        var_repetir.set(passos[i])
        rotulo_repetir.config(
            text="nunca" if passos[i] == 0 else f"{passos[i]} min")

    controle_menos_mais(linha_repetir, rotulo_repetir, ajustar_repetir)

    tk.Frame(aba_geral, bg="#2c313a", height=1).pack(
        fill="x", padx=16, pady=(10, 6))

    # Opcoes liga/desliga, uma por linha, cada uma com seu '?'.
    variaveis = {}
    opcoes = [
        ("iniciar_com_windows", "Iniciar com o Windows",
         "O BatteryBar abre sozinho quando você liga o PC, já mostrando "
         "a bateria na barra de tarefas."),
        ("som_alerta", "Som no alerta",
         "Toca dois bipes curtos junto da notificação de bateria baixa "
         "e da de carga completa."),
        ("aviso_carga_completa", "Avisar carga completa",
         "Mostra uma notificação quando o teclado ou o mouse chega a "
         "100% carregando, para você poder tirar do cabo."),
        ("nao_perturbe", "Não perturbar em jogos",
         "Com um jogo, vídeo ou apresentação em tela cheia, os avisos "
         "esperam e aparecem quando você sair."),
        ("piscar_icone", "Piscar ícone em alerta",
         "Enquanto a bateria estiver abaixo do limite, o ícone na barra "
         "de tarefas pisca para chamar sua atenção."),
        ("mostrar_porcentagem", "Porcentagem no ícone",
         "Mostra o número da bateria no ícone da barra de tarefas. "
         "Desligado, o ícone vira só uma barrinha de nível."),
        ("icone_unico", "Juntar em um só ícone",
         "Um único ícone na barra de tarefas, com a menor bateria. Passe "
         "o mouse nele para ver todos os aparelhos."),
        ("atualizacoes_automaticas", "Atualizar automaticamente",
         "Ao abrir, o BatteryBar verifica se há versão nova e se "
         "atualiza sozinho. Só aceita atualizações assinadas."),
    ]
    grade_opcoes = tk.Frame(aba_geral, bg=CARTAO)
    grade_opcoes.pack(fill="x", padx=16, pady=2)
    # Colunas: opcao, '?', opcao, '?'. A sobra fica entre os dois pares,
    # assim os '?' alinham e nunca sao espremidos.
    grade_opcoes.columnconfigure(1, weight=1)
    for i, (chave, texto, ajuda) in enumerate(opcoes):
        var = tk.BooleanVar(value=config[chave])
        variaveis[chave] = var
        coluna = (i // 4) * 2
        tk.Checkbutton(grade_opcoes, text=texto, variable=var,
                       font=("Segoe UI", 11), bg=CARTAO, fg=TEXTO,
                       selectcolor="#2c313a", activebackground=CARTAO,
                       activeforeground=TEXTO, padx=0, bd=0,
                       highlightthickness=0,
                       cursor="hand2").grid(row=i % 4, column=coluna,
                                            sticky="w", pady=5)
        interrogacao(grade_opcoes, ajuda).grid(
            row=i % 4, column=coluna + 1, sticky="w", padx=(6, 0))
    var_iniciar = variaveis["iniciar_com_windows"]

    linha_url = tk.Frame(aba_geral, bg=CARTAO)
    linha_url.pack(fill="x", padx=16, pady=(12, 0))
    tk.Label(linha_url, text="URL de atualização:",
             font=("Segoe UI", 11), bg=CARTAO, fg=TEXTO, width=18,
             anchor="w", padx=0).pack(side="left")
    interrogacao(
        linha_url,
        "Endereço do arquivo que informa a versão mais nova. "
        "O padrão é o repositório oficial do BatteryBar no GitHub; "
        "só mude se souber o que está fazendo.").pack(side="left", padx=(8, 0))
    var_url = tk.StringVar(value=config["url_atualizacao"])
    tk.Entry(aba_geral, textvariable=var_url, font=("Segoe UI", 9),
             bg="#2c313a", fg=TEXTO, insertbackground=TEXTO,
             relief="flat").pack(fill="x", padx=16, pady=(6, 16), ipady=6)

    def escolher_aba(i):
        aba_geral.pack_forget()
        aba_aparelhos.pack_forget()
        (aba_geral, aba_aparelhos)[i].pack(fill="x")
        marcar_aba(i)
        ajustar_altura()

    abas = tk.Frame(topo_config, bg=CARTAO)
    abas.pack(side="right")
    marcar_aba = seletor(abas, ("Geral", "Aparelhos"), escolher_aba)

    rotulo_status = tk.Label(raiz, text=status_atualizacao, font=("Segoe UI", 9),
                             bg=FUNDO, fg=SUAVE, wraplength=484, justify="left")
    rotulo_status.pack(anchor="w", padx=18, pady=(8, 2))

    def salvar():
        config["mostrar"] = {g: bool(v.get()) for g, v in var_mostrar.items()}
        config["limites"] = {g: int(v.get()) for g, v in var_limites.items()}
        for chave, var in variaveis.items():
            config[chave] = bool(var.get())
        config["repetir_alerta_min"] = int(var_repetir.get())
        config["url_atualizacao"] = var_url.get().strip()
        salvar_config()
        aplicar_iniciar_com_windows(config["iniciar_com_windows"])
        sincronizar_icones()
        for estado in [geral] + DISPOSITIVOS:
            redesenhar(estado)

    def recarregar_opcoes():
        """Poe na tela o que esta salvo, descartando edicoes nao salvas."""
        for grupo, var in var_mostrar.items():
            var.set(config["mostrar"].get(grupo, True))
            var_limites[grupo].set(
                config["limites"].get(grupo, config["limite_alerta"]))
            ajustes_limite[grupo](0)
        repetir = config["repetir_alerta_min"]
        var_repetir.set(repetir if repetir in passos else 0)
        ajustar_repetir(0)
        for chave, var in variaveis.items():
            var.set(config[chave])
        var_url.set(config["url_atualizacao"])

    def atualizar_agora():
        threading.Thread(target=verificar_atualizacao, args=(True,), daemon=True).start()

    def ajustar_altura():
        raiz.update_idletasks()
        raiz.geometry(f"520x{raiz.winfo_reqheight()}")
        # Segunda passada: cartao que acabou de entrar pode so refletir
        # na altura requerida depois do primeiro redesenho.
        raiz.after_idle(lambda: (raiz.update_idletasks(),
                                 raiz.geometry(
                                     f"520x{raiz.winfo_reqheight()}")))

    def mostrar_tela(tela):
        """Troca o que aparece abaixo do cabecalho; None = tela principal."""
        for parte in (area_cartoes, rotulo_status, linha_botoes,
                      tela_config, tela_historico):
            parte.pack_forget()
        if tela is None:
            area_cartoes.pack(fill="x")
            rotulo_status.pack(anchor="w", padx=18, pady=(8, 2))
            linha_botoes.pack(fill="x", padx=18, pady=(14, 18), side="bottom")
        else:
            tela.pack(fill="x")
        ajustar_altura()

    def abrir_configuracoes():
        recarregar_opcoes()
        escolher_aba(0)
        mostrar_tela(tela_config)

    def voltar_principal():
        mostrar_tela(None)

    # ---------- Historico ----------
    LARGURA_GRAFICO, ALTURA_GRAFICO = 452, 200
    ESQ, DIR, TOPO, BASE = 40, LARGURA_GRAFICO - 10, 12, ALTURA_GRAFICO - 26
    DIAS_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
    tela_historico = tk.Frame(raiz, bg=FUNDO)
    cartao_hist = tk.Frame(tela_historico, bg=CARTAO)
    cartao_hist.pack(fill="x", padx=18, pady=(10, 0))
    topo_hist = tk.Frame(cartao_hist, bg=CARTAO)
    topo_hist.pack(fill="x", padx=16, pady=(14, 8))
    tk.Label(topo_hist, text="Histórico", font=("Segoe UI", 14, "bold"),
             bg=CARTAO, fg=TEXTO).pack(side="left")
    periodos_hist = tk.Frame(topo_hist, bg=CARTAO)
    periodos_hist.pack(side="right")
    linha_aparelho_hist = tk.Frame(cartao_hist, bg=CARTAO)
    linha_aparelho_hist.pack(fill="x", padx=16)
    nome_hist = tk.Label(linha_aparelho_hist, font=("Segoe UI", 11, "bold"),
                         bg=CARTAO, fg=TEXTO)
    grafico = tk.Canvas(cartao_hist, width=LARGURA_GRAFICO,
                        height=ALTURA_GRAFICO, bg=CARTAO, highlightthickness=0)
    grafico.pack(padx=16, pady=(8, 0))
    info_hist = tk.Label(cartao_hist, font=("Segoe UI", 9), bg=CARTAO,
                         fg=SUAVE, anchor="w", justify="left", wraplength=452)
    info_hist.pack(fill="x", padx=16, pady=(6, 0))
    legenda = tk.Frame(cartao_hist, bg=CARTAO)
    legenda.pack(fill="x", padx=16, pady=(4, 14))
    tk.Frame(legenda, bg="#3a404c", width=14, height=10).pack(side="left")
    tk.Label(legenda, text="carregando", font=("Segoe UI", 9), bg=CARTAO,
             fg=SUAVE).pack(side="left", padx=(6, 16))
    tk.Label(legenda, text="- - -", font=("Segoe UI", 9), bg=CARTAO,
             fg=SUAVE).pack(side="left")
    tk.Label(legenda, text="sem uso", font=("Segoe UI", 9), bg=CARTAO,
             fg=SUAVE).pack(side="left", padx=(6, 0))
    vista = {"aparelho": 0, "horas": 24, "pontos": [], "resumo": ""}

    def desenhar_grafico():
        aparelhos = [e for e in DISPOSITIVOS if visivel(e)]
        grafico.delete("all")
        vista["pontos"] = []
        if not aparelhos:
            nome_hist.config(text="Nenhum aparelho visível")
            info_hist.config(text="")
            return
        vista["aparelho"] %= len(aparelhos)
        estado = aparelhos[vista["aparelho"]]
        nome_hist.config(text=estado.nome)
        fim = time.time()
        inicio = fim - vista["horas"] * 3600

        def x_de(hora):
            return ESQ + (DIR - ESQ) * (hora - inicio) / (fim - inicio)

        def y_de(pct):
            return BASE - (BASE - TOPO) * pct / 100

        pontos = [p for p in pontos_de(estado) if p[0] <= fim]
        if (estado.porcentagem is not None and pontos
                and fim - pontos[-1][0] <= LACUNA_HISTORICO):
            # Continua a linha ate agora.
            pontos.append((fim, estado.porcentagem, estado.carregando))
        dentro = [p for p in pontos if p[0] >= inicio]
        trechos = [(a, b) for a, b in zip(pontos, pontos[1:]) if b[0] >= inicio]
        for a, b in trechos:
            if a[2] and b[0] - a[0] <= LACUNA_HISTORICO:
                grafico.create_rectangle(max(ESQ, x_de(a[0])), TOPO, x_de(b[0]),
                                         BASE, fill="#3a404c", outline="")
        for pct in (0, 50, 100):
            grafico.create_line(ESQ, y_de(pct), DIR, y_de(pct), fill="#333945")
            grafico.create_text(ESQ - 6, y_de(pct), text=f"{pct}%", anchor="e",
                                fill=SUAVE, font=("Segoe UI", 8))
        # Marcas do tempo: a cada 6 h, ou a meia-noite de cada dia.
        hoje = time.localtime(fim)
        passo_h = 6 if vista["horas"] == 24 else 24
        for i in range(0, 9):
            hora_local = (hoje.tm_hour // 6 * 6 if passo_h == 6 else 0) - i * passo_h
            marca = time.mktime((hoje.tm_year, hoje.tm_mon, hoje.tm_mday,
                                 hora_local, 0, 0, 0, 0, -1))
            if not inicio <= marca <= fim or not ESQ + 8 < x_de(marca) < DIR - 8:
                continue
            quando = time.localtime(marca)
            grafico.create_line(x_de(marca), BASE, x_de(marca), BASE + 4, fill=SUAVE)
            grafico.create_text(
                x_de(marca), BASE + 13, fill=SUAVE, font=("Segoe UI", 8),
                text=f"{quando.tm_hour:02d}h" if passo_h == 6
                else DIAS_SEMANA[quando.tm_wday])
        for a, b in trechos:
            xa, ya, xb, yb = x_de(a[0]), y_de(a[1]), x_de(b[0]), y_de(b[1])
            if xa < ESQ:  # comeca antes do periodo: corta na borda
                ya += (yb - ya) * (ESQ - xa) / (xb - xa)
                xa = ESQ
            if b[0] - a[0] <= LACUNA_HISTORICO:
                grafico.create_line(xa, ya, xb, yb, fill=DESTAQUE, width=2,
                                    capstyle="round")
            else:
                grafico.create_line(xa, ya, xb, yb, fill="#6b7382", dash=(3, 4))
        if dentro:
            x, y = x_de(dentro[-1][0]), y_de(dentro[-1][1])
            grafico.create_oval(x - 4, y - 4, x + 4, y + 4, fill=DESTAQUE,
                                outline=CARTAO, width=2)
        vista["pontos"] = [(x_de(p[0]), y_de(p[1]), p) for p in dentro]
        if not dentro:
            grafico.create_text((ESQ + DIR) / 2, (TOPO + BASE) / 2, fill=SUAVE,
                                font=("Segoe UI", 10), justify="center",
                                text="Ainda sem dados neste período.\n"
                                     "O gráfico se forma conforme você usa.")
        pct, antiga = exibida(estado)
        if pct is None:
            resumo = "Sem leitura até agora."
        elif antiga:
            resumo = (f"Última leitura: {pct}%, "
                      f"{texto_ha(time.time() - estado.ultima_hora)}.")
        elif estado.carregando:
            resumo = f"Agora: {pct}%, carregando."
        else:
            restante = texto_restante(estado)
            resumo = f"Agora: {pct}%" + (
                f", {restante}." if restante
                else ". O tempo restante aparece após algumas horas de uso.")
        vista["resumo"] = resumo
        info_hist.config(text=resumo)

    def apontar(evento):
        grafico.delete("mira")
        if not vista["pontos"]:
            return
        x, y, (hora, pct, carregando) = min(
            vista["pontos"], key=lambda p: abs(p[0] - evento.x))
        grafico.create_line(x, TOPO, x, BASE, fill=SUAVE, tags="mira")
        grafico.create_oval(x - 4, y - 4, x + 4, y + 4, fill=TEXTO,
                            outline=CARTAO, width=2, tags="mira")
        quando = time.localtime(hora)
        info_hist.config(text=(
            f"{DIAS_SEMANA[quando.tm_wday]}, {quando.tm_mday:02d}/{quando.tm_mon:02d} "
            f"às {quando.tm_hour:02d}:{quando.tm_min:02d}: {pct}%"
            + (", carregando" if carregando else "")))

    def soltar(_evento):
        grafico.delete("mira")
        info_hist.config(text=vista["resumo"])

    grafico.bind("<Motion>", apontar)
    grafico.bind("<Leave>", soltar)

    def trocar_aparelho(delta):
        vista["aparelho"] += delta
        desenhar_grafico()

    def escolher_periodo(i):
        vista["horas"] = (24, 7 * 24)[i]
        marcar_periodo(i)
        desenhar_grafico()

    marcar_periodo = seletor(periodos_hist, ("24 horas", "7 dias"), escolher_periodo)
    for texto, delta in (("‹", -1), ("›", 1)):
        tk.Button(linha_aparelho_hist, text=texto,
                  command=lambda d=delta: trocar_aparelho(d),
                  font=("Segoe UI", 11, "bold"), bg="#2c313a", fg=TEXTO,
                  relief="flat", activebackground="#3a404c",
                  activeforeground=TEXTO, width=3,
                  cursor="hand2").pack(side="left", padx=(0, 6))
    nome_hist.pack(side="left", padx=(6, 0))

    def abrir_historico():
        escolher_periodo(0 if vista["horas"] == 24 else 1)
        mostrar_tela(tela_historico)

    def botao_rodape(pai, texto, comando, coluna, colunas, principal=False):
        # Todos os botoes do rodape: mesma fonte, mesma altura, mesma largura.
        pai.columnconfigure(coluna, weight=1, uniform="botoes")
        tk.Button(pai, text=texto, command=comando,
                  font=("Segoe UI", 11, "bold"), relief="flat",
                  bg=DESTAQUE if principal else CARTAO,
                  fg="white" if principal else TEXTO,
                  activebackground="#1f6feb" if principal else "#2c313a",
                  activeforeground="white" if principal else TEXTO,
                  cursor="hand2").grid(
                      row=0, column=coluna, sticky="nsew", ipady=9,
                      # 12 px entre botoes, tirados por igual de cada um.
                      padx=(12 * coluna // colunas,
                            12 * (colunas - 1 - coluna) // colunas))

    linha_botoes = tk.Frame(raiz, bg=FUNDO)
    linha_botoes.pack(fill="x", padx=18, pady=(14, 18), side="bottom")
    botao_rodape(linha_botoes, "Configurações", abrir_configuracoes, 0, 3)
    botao_rodape(linha_botoes, "Histórico", abrir_historico, 1, 3)
    botao_rodape(linha_botoes, "Atualizações", atualizar_agora, 2, 3, True)

    linha_hist_botoes = tk.Frame(tela_historico, bg=FUNDO)
    linha_hist_botoes.pack(fill="x", padx=18, pady=(14, 18))
    botao_rodape(linha_hist_botoes, "← Voltar", voltar_principal, 0, 1)

    linha_config_botoes = tk.Frame(tela_config, bg=FUNDO)
    linha_config_botoes.pack(fill="x", padx=18, pady=(14, 18))

    def salvar_e_voltar():
        salvar()
        voltar_principal()

    botao_rodape(linha_config_botoes, "← Voltar", voltar_principal, 0, 2)
    botao_rodape(linha_config_botoes, "Salvar configurações",
                 salvar_e_voltar, 1, 2, True)

    # Altura exata do conteudo: nada cortado, nada sobrando.
    ajustar_altura()

    contador = [0]

    def refrescar():
        if painel_solicitado.is_set():
            painel_solicitado.clear()
            raiz.deiconify()
            raiz.lift()
            raiz.focus_force()
        contador[0] += 1
        entregar_avisos()
        sincronizar_icones()
        # Roda mesmo com o pisca desligado, para o icone nunca ficar preso
        # na fase apagada.
        em_alerta = [e for e in DISPOSITIVOS
                     if config["piscar_icone"] and visivel(e)
                     and e.porcentagem is not None
                     and e.porcentagem <= limite_de(e) and not e.carregando]
        for estado in [geral] + DISPOSITIVOS:
            alerta = bool(em_alerta) if estado is geral else estado in em_alerta
            estado.piscando = alerta and contador[0] % 2 == 0
            redesenhar(estado)  # so gasta CPU se algo visivel mudou
        if contador[0] % 30 == 0:
            # Rede de seguranca: a primeira leitura pode chegar antes de o
            # Windows registrar o icone, e a atualizacao se perderia.
            for estado in [geral] + DISPOSITIVOS:
                redesenhar(estado, forcar=True)
        # Cartao do controle acompanha a conexao dele.
        mudou = False
        for estado in DISPOSITIVOS:
            cartao = cartoes[estado.rotulo]
            na_tela = bool(cartao.winfo_manager())
            if visivel(estado) and not na_tela:
                # Mantem a ordem fixa dos cartoes ao voltar um escondido.
                seguinte = next(
                    (cartoes[e.rotulo] for e in
                     DISPOSITIVOS[DISPOSITIVOS.index(estado) + 1:]
                     if cartoes[e.rotulo].winfo_manager()), None)
                extra = {"before": seguinte} if seguinte is not None else {}
                cartao.pack(fill="x", padx=18, pady=6, **extra)
                mudou = True
            elif not visivel(estado) and na_tela:
                cartao.pack_forget()
                mudou = True
            subtitulo = getattr(estado, "_subtitulo", None)
            if subtitulo is not None:
                texto = f"{estado.tipo} · {estado.modelo}"
                if estado.carregando:
                    texto += " · carregando"
                elif exibida(estado)[1]:
                    texto += " · " + texto_ha(time.time() - estado.ultima_hora)
                elif texto_restante(estado):
                    texto += " · " + texto_restante(estado)
                if subtitulo.cget("text") != texto:
                    subtitulo.config(text=texto)
            marca = getattr(estado, "_marca", None)
            if marca is not None and marca.cget("text") != estado.marca:
                marca.config(text=estado.marca)
            ponto = getattr(estado, "_ponto", None)
            if ponto is not None and estado.cor is not None:
                r, g, b = estado.cor[1]
                cor = f"#{r:02x}{g:02x}{b:02x}"
                if ponto.cget("fg") != cor:
                    ponto.config(fg=cor)
        explicar_vazio()
        if mudou:
            if any(visivel(e) for e in DISPOSITIVOS):
                sem_aparelhos.pack_forget()
            else:
                sem_aparelhos.pack(pady=24)
        if mudou and area_cartoes.winfo_manager():
            ajustar_altura()
        if raiz.state() != "normal":
            return  # painel escondido: nada para atualizar na tela
        if tela_historico.winfo_manager() and contador[0] % 60 == 0:
            desenhar_grafico()
        for estado in DISPOSITIVOS:
            rotulo = rotulos[estado.rotulo]
            barra = barras[estado.rotulo]
            largura = barra.winfo_width() or 366
            barra.delete("all")
            pct, antiga = exibida(estado)
            if pct is None:
                rotulo.config(text="sem leitura", font=("Segoe UI", 13, "bold"), fg=SUAVE)
            else:
                if antiga:
                    cor = SUAVE  # ultima leitura, nao a atual
                else:
                    r, g, b = cor_do_nivel(pct, limite_de(estado))
                    cor = f"#{r:02x}{g:02x}{b:02x}"
                rotulo.config(text=f"{pct}%",
                              font=("Segoe UI", 22, "bold"), fg=cor)
                barra.create_rectangle(
                    0, 0, largura * pct / 100, 8, fill=cor, outline="")
        rotulo_status.config(text=status_atualizacao)

    def ciclo():
        # Um erro numa volta nao pode parar as proximas.
        try:
            refrescar()
        except Exception as e:
            registrar("painel", e)
        raiz.after(1000, ciclo)

    raiz.report_callback_exception = (
        lambda _tipo, erro, _pilha: registrar("interface", erro))
    raiz.after(1000, ciclo)
    raiz.withdraw()  # comeca escondido; abre pelo icone da bandeja
    return raiz



def garantir_atalho():
    """Grava o icone ao lado do app e cria o atalho BatteryBar na area
    de trabalho (removendo o atalho antigo), para abrir como programa
    normal, sem terminal e sem simbolo generico do Python."""
    if sys.platform != "win32":
        return
    try:
        import base64
        import io

        pasta = PASTA
        caminho_icone = os.path.join(pasta, "batterybar.ico")
        img = Image.open(io.BytesIO(base64.b64decode(LOGO_APP))).convert("RGBA")
        img.save(caminho_icone, sizes=[(16, 16), (24, 24), (32, 32),
                                       (48, 48), (64, 64), (128, 128), (256, 256)])
        if CONGELADO:
            alvo = os.path.abspath(sys.executable)
            argumentos = ""
        else:
            alvo = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            if not os.path.exists(alvo):
                alvo = sys.executable
            argumentos = '\"' + os.path.abspath(__file__) + '\"' 
        area = os.path.join(os.path.expanduser("~"), "Desktop")
        antigo = os.path.join(area, "Bateria na Barra.lnk")
        if os.path.exists(antigo):
            os.remove(antigo)
        comando = (
            "$s=(New-Object -ComObject WScript.Shell).CreateShortcut("
            f"'{os.path.join(area, 'BatteryBar.lnk')}');"
            f"$s.TargetPath='{alvo}';"
            f"$s.Arguments='{argumentos}';"
            f"$s.WorkingDirectory='{pasta}';"
            f"$s.IconLocation='{caminho_icone}';$s.Save()"
        )
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", comando],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        # Atalho e conveniencia; nunca impede o app de abrir. Deixa o
        # motivo registrado ao lado do app para diagnostico.
        try:
            with open(os.path.join(PASTA, "atalho-erro.txt"), "w", encoding="utf-8") as f:
                f.write(repr(e))
        except Exception:
            pass


# ---------- Bandeja e entrada ----------

def abrir_painel(_icone=None, _item=None):
    painel_solicitado.set()


def sair(_icone=None, _item=None):
    for estado in [geral] + DISPOSITIVOS:
        if estado.icone is not None:
            estado.icone.stop()
    os._exit(0)


def ja_esta_rodando():
    """True se outra copia do app ja esta aberta (evita icones duplicados
    ao clicar no atalho da area de trabalho com o app ja rodando)."""
    if sys.platform != "win32":
        return False
    import ctypes

    kernel32 = _kernel32()
    kernel32.CreateMutexW(None, False, "BateriaNaBarraMutex")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def _kernel32():
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateMutexW.argtypes = [
        ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateEventW.restype = wintypes.HANDLE
    kernel32.CreateEventW.argtypes = [
        ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    return kernel32


_EVENTO_PAINEL = "BatteryBarAbrirPainel"


def pedir_painel_da_outra_copia():
    """Avisa a copia que ja esta aberta para mostrar o painel."""
    import ctypes

    kernel32 = _kernel32()
    evento = kernel32.CreateEventW(None, False, False, _EVENTO_PAINEL)
    if evento:
        # Deixa a outra copia trazer a janela dela para a frente.
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        kernel32.SetEvent(evento)


def escutar_pedidos_de_painel():
    """Abre o painel quando o usuario clica no atalho com o app aberto."""
    if sys.platform != "win32":
        threading.Event().wait()
    kernel32 = _kernel32()
    evento = kernel32.CreateEventW(None, False, False, _EVENTO_PAINEL)
    if not evento:
        raise OSError("nao criou o evento do painel")
    while kernel32.WaitForSingleObject(evento, 0xFFFFFFFF) == 0:
        painel_solicitado.set()
    raise OSError("espera do evento do painel falhou")


def main():
    if ja_esta_rodando():
        print("BatteryBar ja esta rodando: abrindo o painel dele.")
        pedir_painel_da_outra_copia()
        return
    iniciar_log()
    carregar_config()
    carregar_historico()
    garantir_atalho()
    global MENU_BANDEJA
    menu = pystray.Menu(
        pystray.MenuItem("Abrir painel", abrir_painel, default=True),
        pystray.MenuItem(
            "Verificar atualizações",
            lambda _i, _it: threading.Thread(
                target=verificar_atualizacao, args=(True,), daemon=True).start(),
        ),
        pystray.MenuItem("Sair", sair),
    )
    MENU_BANDEJA = menu
    sincronizar_icones()
    vigias = [(vigia_do_modulo(m, e), e) for m, e in zip(aparelhos.FIXOS, FIXOS)]
    vigias += [(vigiar_controle, None), (escutar_pedidos_de_painel, None)]
    for vigia, estado in vigias:
        threading.Thread(target=sustentar, args=(vigia, estado),
                         daemon=True).start()
    if config["atualizacoes_automaticas"]:
        threading.Thread(target=verificar_atualizacao, daemon=True).start()
    print(f"BatteryBar v{VERSAO} rodando. Clique num icone para abrir o painel.")
    painel = criar_painel()
    painel.mainloop()


if __name__ == "__main__":
    main()
