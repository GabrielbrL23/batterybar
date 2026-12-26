"""Controle DualSense (Sony), por Bluetooth ou cabo.

Segue o formato conhecido do controle, mas ainda nao foi testado com um
aparelho de verdade.
"""

import binascii

NOME = "DualSense"
USB = [(0x054C, 0x0CE6)]
PEDIDO_COMPLETO = (0x05, 41)  # libera o relatorio completo por Bluetooth
PEDIDO_MAC = (0x09, 20)


def interpretar(dados):
    """(porcentagem, carregando) de um relatorio, ou None."""
    if not dados:
        return None
    if dados[0] == 0x31 and len(dados) > 54:  # Bluetooth
        byte = dados[54]
    elif dados[0] == 0x01 and 53 < len(dados) <= 64:  # USB
        byte = dados[53]
    else:
        # Relatorio curto do Bluetooth (0x01) nao traz bateria:
        # interpretar daria 0% falso.
        return None
    if byte >> 4 == 2:
        return (100, True)  # no cabo, carga completa
    nivel = byte & 0x0F
    if nivel > 10:
        return None
    return (nivel * 10, bool(byte & 0x10))


def relatorios_cor(rgb, bluetooth):
    """Relatorios que acendem a barra de luz, sem mexer na vibracao.

    O bloco comum tem 47 bytes: [1] libera a cor, [38]/[41] encerram a
    animacao azul de quando ele conecta e [44..46] sao R, G e B.
    """
    preparar = [0] * 47
    preparar[38] = 0x02
    preparar[41] = 0x02
    cor = [0] * 47
    cor[1] = 0x04
    cor[44:47] = rgb
    if not bluetooth:
        return [[0x02] + preparar, [0x02] + cor]
    relatorios = []
    for sequencia, comum in enumerate((preparar, cor)):
        dados = [0x31, sequencia << 4, 0x10] + comum + [0] * 24
        crc = binascii.crc32(bytes([0xA2]) + bytes(dados)) & 0xFFFFFFFF
        relatorios.append(dados + list(crc.to_bytes(4, "little")))
    return relatorios
