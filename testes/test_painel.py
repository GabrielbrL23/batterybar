import time
import tkinter as tk
import unittest

from base import MOUSE, TECLADO, Caso, app


class TestPainel(Caso):
    """Usa as telas de verdade, com a janela transparente."""

    def setUp(self):
        super().setUp()
        self.erros = []
        self.trocar("registrar", lambda onde, erro: self.erros.append((onde, repr(erro))))
        self.trocar("verificar_atualizacao", lambda *_args: None)
        app.atualizar(TECLADO, 94, True)
        app.atualizar(MOUSE, 60)
        try:
            self.raiz = app.criar_painel()
        except tk.TclError as e:
            self.skipTest(f"sem tela: {e}")
        self.addCleanup(self.fechar)
        self.raiz.attributes("-alpha", 0)
        self.raiz.deiconify()
        self.girar(1.2)

    def fechar(self):
        for tarefa in self.raiz.tk.call("after", "info"):
            self.raiz.after_cancel(tarefa)
        self.raiz.destroy()

    def girar(self, segundos):
        fim = time.time() + segundos
        while time.time() < fim:
            self.raiz.update()
            time.sleep(.01)

    def widgets(self, classe, texto=None):
        def todos(pai):
            for filho in pai.winfo_children():
                yield filho
                yield from todos(filho)

        return [w for w in todos(self.raiz)
                if w.winfo_class() == classe and w.winfo_ismapped()
                and (texto is None or w.cget("text") == texto)]

    def clicar(self, texto, indice=0, classe="Button"):
        self.widgets(classe, texto)[indice].invoke()
        self.raiz.update()

    def conferir_tela(self):
        for classe in ("Label", "Button", "Checkbutton"):
            for w in self.widgets(classe):
                self.assertGreaterEqual(
                    w.winfo_width(), w.winfo_reqwidth(), f"cortado: {w.cget('text')}")
        for w in self.widgets("Label", "?"):
            caixa = w.master
            self.assertEqual((caixa.winfo_width(), caixa.winfo_height()), (20, 20))
        rodape = [w.winfo_width() for w in self.widgets("Button")
                  if w.cget("text") in ("Configurações", "Histórico", "Atualizações",
                                        "← Voltar", "Salvar configurações")]
        self.assertLessEqual(max(rodape) - min(rodape), 1)
        self.assertEqual(self.erros, [])

    def test_telas_sem_corte_e_padronizadas(self):
        self.conferir_tela()
        self.assertTrue(self.widgets("Label", "94%"))
        self.clicar("Configurações")
        self.conferir_tela()
        self.clicar("Aparelhos")
        self.conferir_tela()
        self.clicar("← Voltar")
        self.clicar("Histórico")
        self.conferir_tela()
        for botao in ("7 dias", "›", "‹", "24 horas"):
            self.clicar(botao)
        self.conferir_tela()

    def test_voltar_descarta_e_salvar_grava(self):
        self.clicar("Configurações")
        self.clicar("Aparelhos")
        self.clicar("+", 1)
        self.clicar("← Voltar")
        self.clicar("Atualizações")
        self.assertEqual(app.config["limites"], {})
        self.clicar("Configurações")
        self.clicar("Aparelhos")
        self.clicar("+", 1)
        self.clicar("Teclado", classe="Checkbutton")
        self.clicar("Salvar configurações")
        self.assertEqual(app.config["limites"],
                         {"teclado": 20, "mouse": 25, "controle": 20})
        self.assertFalse(app.config["mostrar"]["teclado"])

    def test_sem_aparelhos_explica_o_que_fazer(self):
        app.config["mostrar"] = {"teclado": False, "mouse": False}
        self.girar(1.2)
        self.assertTrue([w for w in self.widgets("Label")
                         if "Nenhum aparelho visível" in w.cget("text")])
        for estado in app.FIXOS:
            estado.presente = False
        self.girar(1.2)
        self.assertTrue([w for w in self.widgets("Label")
                         if "Nenhum aparelho compatível" in w.cget("text")])
        self.conferir_tela()

    def test_piscar_desligado_nao_deixa_icone_apagado(self):
        MOUSE.piscando = True
        app.config["piscar_icone"] = False
        self.girar(1.2)
        self.assertFalse(MOUSE.piscando)


if __name__ == "__main__":
    unittest.main()
