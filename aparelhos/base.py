"""Partes comuns aos modulos de aparelhos."""

import hid


def abrir_colecao(vid, pid, usage_page, usage=None):
    """Abre a colecao HID pedida, ou devolve None se nao esta ligada."""
    for d in hid.enumerate(vid, pid):
        if d.get("usage_page") != usage_page:
            continue
        if usage is not None and d.get("usage") != usage:
            continue
        dev = hid.device()
        dev.open_path(d["path"])
        return dev
    return None


def ligado(vid, pid):
    """True se o receptor (ou o cabo) esta conectado ao computador."""
    return bool(hid.enumerate(vid, pid))
