"""Aparelhos que o BatteryBar conhece. Um arquivo por modelo.

Para adicionar um: crie o arquivo dele nesta pasta (veja LEIA-ME.md) e
inclua o nome abaixo. A ordem dos FIXOS e a ordem dos cartoes no painel.
"""

from . import attackshark_x11, basike_309b, bluetooth_windows, dualsense, dualshock4

# Teclados, mouses e afins: um cartao proprio para cada modelo.
FIXOS = [basike_309b, attackshark_x11]

# Controles: dividem ate 4 cartoes, que aparecem ao conectar.
CONTROLES = [dualshock4, dualsense]
