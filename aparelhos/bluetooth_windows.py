"""Controles Bluetooth cuja bateria o proprio Windows informa (ex.: Xbox).

Somente leitura, via SetupAPI. Para reconhecer outra marca, inclua uma
parte do nome dela em PALAVRAS.
"""

import sys

PALAVRAS = ("xbox", "gamepad", "8bitdo", "gamesir", "pro controller")


def buscar():
    """Devolve (nome, porcentagem) do primeiro controle, ou None."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    setupapi = ctypes.WinDLL("setupapi")
    # HDEVINFO e um ponteiro: sem declarar os tipos, o ctypes o corta
    # para 32 bits e a busca nao encontra nada.
    setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    setupapi.SetupDiEnumDeviceInfo.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    setupapi.SetupDiGetDevicePropertyW.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

    class SP_DEVINFO_DATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", GUID),
                    ("DevInst", wintypes.DWORD),
                    ("Reserved", ctypes.POINTER(ctypes.c_ulong))]

    class DEVPROPKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

    def guid(texto):
        p = texto.strip("{}").split("-")
        g = GUID()
        g.Data1 = int(p[0], 16); g.Data2 = int(p[1], 16)
        g.Data3 = int(p[2], 16)
        for i, b in enumerate(bytes.fromhex(p[3] + p[4])):
            g.Data4[i] = b
        return g

    chave_bateria = DEVPROPKEY(guid("{104EA319-6EE2-4701-BD47-8DDBF425BBE5}"), 2)
    chave_nome = DEVPROPKEY(guid("{a45c254e-df1c-4efd-8020-67d146a850e0}"), 14)
    chave_conectado = DEVPROPKEY(guid("{83da6326-97a6-4088-9453-a1923f573b29}"), 15)

    def ler(info, dev, chave):
        tipo, tamanho = wintypes.DWORD(), wintypes.DWORD()
        setupapi.SetupDiGetDevicePropertyW(
            info, ctypes.byref(dev), ctypes.byref(chave),
            ctypes.byref(tipo), None, 0, ctypes.byref(tamanho), 0)
        if not tamanho.value:
            return None
        buf = ctypes.create_string_buffer(tamanho.value)
        if not setupapi.SetupDiGetDevicePropertyW(
                info, ctypes.byref(dev), ctypes.byref(chave),
                ctypes.byref(tipo), buf, tamanho.value,
                ctypes.byref(tamanho), 0):
            return None
        if tipo.value == 18:
            return buf.raw.decode("utf-16-le", "replace").rstrip("\x00")
        if tipo.value == 3:
            return buf.raw[0]
        if tipo.value == 17:  # booleano
            return buf.raw[0] != 0
        return None

    info = setupapi.SetupDiGetClassDevsW(None, None, None, 0x2 | 0x4)
    try:
        indice = 0
        while True:
            dev = SP_DEVINFO_DATA()
            dev.cbSize = ctypes.sizeof(dev)
            if not setupapi.SetupDiEnumDeviceInfo(info, indice, ctypes.byref(dev)):
                break
            indice += 1
            bateria = ler(info, dev, chave_bateria)
            if not isinstance(bateria, int) or bateria > 100:
                continue
            if ler(info, dev, chave_conectado) is False:
                continue  # so pareado: a bateria guardada e antiga
            nome = ler(info, dev, chave_nome) or ""
            baixo = nome.lower()
            if any(p in baixo for p in PALAVRAS):
                return (nome, bateria)
        return None
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(info)
