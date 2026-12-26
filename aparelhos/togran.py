"""Protocolo Togran/Dareu, usado por teclados sem fio com esse receptor.

Nao e um modelo: e a conversa em comum. Um teclado novo da mesma familia
so precisa de um arquivo com os dados dele, como o basike_309b.py.
"""

import time

import hid


def consultar(dev, slot, tamanho, classe, comando):
    req = [0x0A, (slot << 4) & 0xFF, tamanho, classe, comando] + [0] * 60
    dev.send_feature_report(req)
    for _ in range(15):
        time.sleep(0.03)
        resp = dev.get_feature_report(0x0A, 65)
        if len(resp) >= 11 and (resp[1] & 0x0F) == 2 and resp[3] == classe and resp[4] == comando:
            return resp
    return None


def ler_bateria(vid, pid):
    """Devolve (porcentagem, carregando) ou None se nao conseguiu ler."""
    candidatos = [
        d["path"]
        for d in hid.enumerate(vid, pid)
        if d.get("usage_page") == 0x000C and d.get("usage") == 0x0001
    ]
    for caminho in candidatos:
        dev = None
        try:
            dev = hid.device()
            dev.open_path(caminho)
            lista = consultar(dev, slot=0, tamanho=6, classe=0x00, comando=0xA0)
            if lista is None:
                continue
            quantidade = lista[7]
            for slot in range(1, min(quantidade, 5) + 1):
                entrada = lista[8 + (slot - 1) * 3: 8 + slot * 3]
                if not entrada or entrada[0] == 0:
                    continue
                bat = consultar(dev, slot=slot, tamanho=4, classe=0x07, comando=0x80)
                if bat is None:
                    continue
                status, nivel, maximo = bat[7], bat[8], bat[9] or 100
                if nivel <= maximo:
                    return (nivel * 100 // maximo, status == 1)
        except OSError:
            continue
        finally:
            if dev is not None:
                try:
                    dev.close()
                except Exception:
                    pass
    return None
