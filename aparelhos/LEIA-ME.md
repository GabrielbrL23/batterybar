# Como adicionar um aparelho

Cada modelo é um arquivo desta pasta. O painel, os ícones, os avisos e o
histórico funcionam sozinhos para o que estiver listado em `__init__.py`.

## Teclado, mouse ou outro aparelho com receptor

1. Copie o arquivo mais parecido:
   - `attackshark_x11.py`: o receptor manda a bateria sozinho;
   - `basike_309b.py`: é preciso perguntar (protocolo Togran/Dareu).
2. Ajuste os dados do modelo:

   | Nome | O que é |
   |---|---|
   | `CHAVE` | Nome curto e único, usado no histórico. Não mude depois |
   | `TIPO` | "Teclado", "Mouse"... Cria a linha na aba Aparelhos |
   | `NOME`, `MARCA`, `MODELO` | Textos do painel e dos avisos |
   | `USB` | `(fabricante, produto)` do receptor |
   | `LOGO` | PNG em base64, ou `""` para mostrar só o nome da marca |

3. Escreva `vigiar(canal)`, que roda para sempre e avisa pelo `canal`:
   - `canal.conectado(True ou False)`: o receptor está ligado ao PC?
   - `canal.ler(porcentagem, carregando)`: leitura nova;
   - `canal.sem_leitura()`: desligado ou dormindo.
4. Inclua o módulo em `FIXOS`, no `__init__.py`.

O cartão só aparece para quem tem o receptor ligado ou já teve uma leitura
nos últimos dias.

## Controle

- **O Windows já mostra a bateria dele** (Xbox e parecidos, por Bluetooth):
  inclua parte do nome em `PALAVRAS`, no `bluetooth_windows.py`.
- **Controle no formato da Sony**: copie `dualshock4.py`, ajuste `NOME`,
  `USB`, `PEDIDO_COMPLETO`, `PEDIDO_MAC`, `interpretar` e `relatorios_cor`,
  e inclua o módulo em `CONTROLES`.

## Regras

- Não invente leitura: na dúvida, devolva `None`. Um 0% falso gera aviso.
- Só leia. Não envie comandos que mudem a configuração do aparelho.
- Rode `py testes\rodar.py` e confira com o aparelho de verdade.
