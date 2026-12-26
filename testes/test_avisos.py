from base import MOUSE, TECLADO, Caso, IconeFalso, app


class TestAvisos(Caso):
    def setUp(self):
        super().setUp()
        self.mouse, self.teclado = MOUSE, TECLADO
        self.mouse.icone, self.teclado.icone = IconeFalso(), IconeFalso()

    def ler(self, estado, pct, carregando=False):
        app.atualizar(estado, pct, carregando)
        app.entregar_avisos()

    def test_dormir_e_acordar_avisa_uma_vez(self):
        for _ in range(3):
            self.ler(self.mouse, 15)
            self.ler(self.mouse, None)
        self.assertEqual(len(self.mouse.icone.avisos), 1)

    def test_nova_queda_avisa_de_novo(self):
        for pct in (15, 80, 15):
            self.ler(self.mouse, pct)
        self.assertEqual(len(self.mouse.icone.avisos), 2)

    def test_repetir_no_intervalo(self):
        app.config["repetir_alerta_min"] = 5
        self.ler(self.mouse, 15)
        self.ler(self.mouse, 15)
        self.assertEqual(len(self.mouse.icone.avisos), 1)
        self.mouse.ultimo_alerta -= 301
        self.ler(self.mouse, 15)
        self.assertEqual(len(self.mouse.icone.avisos), 2)

    def test_carga_completa_avisa_uma_vez(self):
        for _ in range(3):
            self.ler(self.mouse, 100, True)
            self.ler(self.mouse, None)
            self.ler(self.mouse, 100, True)
        self.assertEqual([t for t, _ in self.mouse.icone.avisos], ["Carga completa"])

    def test_limite_por_aparelho(self):
        app.config["limites"] = {"mouse": 40, "teclado": 10}
        self.ler(self.mouse, 35)
        self.ler(self.teclado, 35)
        self.assertEqual(len(self.mouse.icone.avisos), 1)
        self.assertEqual(self.teclado.icone.avisos, [])

    def test_nao_perturbe_segura_e_entrega_o_valor_atual(self):
        app.config["nao_perturbe"] = True
        jogando = [True]
        self.trocar("em_tela_cheia", lambda: jogando[0])
        self.ler(self.mouse, 18)
        self.ler(self.mouse, 12)
        self.assertEqual(self.mouse.icone.avisos, [])
        jogando[0] = False
        app.entregar_avisos()
        self.assertEqual(len(self.mouse.icone.avisos), 1)
        self.assertIn("12%", self.mouse.icone.avisos[0][1])

    def test_nao_perturbe_descarta_se_ja_esta_carregando(self):
        app.config["nao_perturbe"] = True
        jogando = [True]
        self.trocar("em_tela_cheia", lambda: jogando[0])
        self.ler(self.mouse, 15)
        self.ler(self.mouse, 15, True)
        jogando[0] = False
        app.entregar_avisos()
        self.assertEqual(self.mouse.icone.avisos, [])

    def test_escondido_nao_avisa(self):
        app.config["mostrar"] = {"mouse": False}
        self.ler(self.mouse, 5)
        self.assertEqual(self.mouse.icone.avisos, [])

    def test_espera_o_icone_ser_criado(self):
        self.mouse.icone = None
        self.ler(self.mouse, 5)
        self.mouse.icone = IconeFalso()
        app.entregar_avisos()
        self.assertEqual(len(self.mouse.icone.avisos), 1)


class TestIcones(Caso):
    def test_desenha_todas_as_situacoes(self):
        for pct in (None, 0, 5, 50, 100):
            for carregando in (False, True):
                for numero in (False, True):
                    with self.subTest(pct=pct, carregando=carregando, numero=numero):
                        app.config["mostrar_porcentagem"] = numero
                        MOUSE.porcentagem = pct
                        MOUSE.carregando = carregando
                        self.assertEqual(app.desenhar_icone(MOUSE).size, (64, 64))

    def test_titulo_mostra_a_ultima_leitura(self):
        app.atualizar(MOUSE, 80)
        app.atualizar(MOUSE, None)
        MOUSE.ultima_hora -= 300
        self.assertIn("80% (há 5 min)", app.titulo_icone(MOUSE))

    def test_icone_unico_mostra_a_menor_bateria(self):
        app.config["limites"] = {"mouse": 40}
        app.atualizar(TECLADO, 60)
        app.atualizar(MOUSE, 30)
        app.atualizar_geral()
        self.assertEqual((app.geral.porcentagem, app.geral.limite), (30, 40))
        self.assertEqual(app.titulo_icone(app.geral), "Teclado: 60%\nMouse: 30%")

    def test_cria_e_remove_icones(self):
        self.trocar("MENU_BANDEJA", object())

        class Icone(IconeFalso):
            def __init__(self, *_args):
                super().__init__()

            def run_detached(self):
                pass

        self.trocar("pystray", type("P", (), {"Icon": Icone}))
        com_icone = lambda: [e.rotulo for e in [app.geral] + app.DISPOSITIVOS if e.icone]
        app.sincronizar_icones()
        self.assertEqual(com_icone(), ["teclado", "mouse"])
        app.config["icone_unico"] = True
        app.sincronizar_icones()
        self.assertEqual(com_icone(), ["BB"])
        app.config.update(icone_unico=False, mostrar={"mouse": False})
        app.sincronizar_icones()
        self.assertEqual(com_icone(), ["teclado"])
        app.config["mostrar"] = {"mouse": False, "teclado": False}
        app.sincronizar_icones()
        self.assertEqual(com_icone(), ["BB"])  # nunca fica sem icone
        self.assertTrue(app.geral.vazio)
