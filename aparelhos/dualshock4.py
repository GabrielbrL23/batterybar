"""Controle DualShock 4 (Sony), v1 e v2, por Bluetooth ou cabo.

A bateria vem nos relatorios HID: nivel de 0 a 10 no nibble baixo e bit
de carregando. Confirmado no DS4 do Gabriel em 2026-12-26 (Bluetooth
byte 32 = 0x0a; USB byte 30 = 0x1a carregando).
"""

import binascii

NOME = "DualShock 4"
USB = [(0x054C, 0x09CC), (0x054C, 0x05C4)]
# Leitura (relatorio, tamanho) que faz o v1 mandar o relatorio completo,
# com bateria, por Bluetooth; e a que informa o MAC do controle.
PEDIDO_COMPLETO = (0x02, 37)
PEDIDO_MAC = (0x12, 16)


def interpretar(dados):
    """(porcentagem, carregando) de um relatorio, ou None."""
    if not dados:
        return None
    if dados[0] == 0x11 and len(dados) > 32:  # Bluetooth
        byte = dados[32]
    elif dados[0] == 0x01 and 30 < len(dados) <= 64:  # USB
        byte = dados[30]
    else:
        # O v1 por Bluetooth manda um relatorio curto 0x01 sem bateria:
        # interpretar daria 0% falso.
        return None
    nivel = byte & 0x0F
    if nivel > 11:
        return None
    # 11 = no cabo, com a carga completa.
    return (min(100, nivel * 10), bool(byte & 0x10))


def relatorios_cor(rgb, bluetooth):
    """Relatorios que acendem a barra de luz, sem mexer na vibracao."""
    if bluetooth:
        dados = [0] * 78
        dados[0:4] = [0x11, 0xC0, 0x20, 0xFF]
        dados[6:9] = rgb
        crc = binascii.crc32(bytes([0xA2]) + bytes(dados[:74])) & 0xFFFFFFFF
        dados[74:78] = list(crc.to_bytes(4, "little"))
    else:
        # USB: [05][flags][0][0][vibracao][vibracao][R][G][B]
        # (bytes mapeados no DS4 do Gabriel em 2026-12-26)
        dados = [0] * 32
        dados[0:2] = [0x05, 0xFF]
        dados[6:9] = rgb
    return [dados]
