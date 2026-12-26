import time

from base import MOUSE, Caso, app


class TestHistorico(Caso):
    def linhas(self):
        with open(app.ARQUIVO_HISTORICO, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_limpa_linhas_ruins_e_antigas(self):
        agora = int(time.time())
        self.gravar(app.ARQUIVO_HISTORICO, "\n".join([
            f"{agora - 20 * 86400};mouse;50;0", "lixo", f"{agora};mouse;500;0",
            f"{agora - 600};mouse;42;0", f"{agora - 9000};mouse;44;0", ""]))
        app.carregar_historico()
        self.assertEqual([p[1] for p in app.historico["mouse"]], [44, 42])
        self.assertEqual(MOUSE.ultima_pct, 42)
        self.assertEqual(len(self.linhas()), 2)

    def test_grava_so_mudancas_e_o_pulso(self):
        for _ in range(100):
            app.atualizar(MOUSE, 42)
        self.assertEqual(len(self.linhas()), 1)
        app.atualizar(MOUSE, 41)
        self.assertEqual(len(self.linhas()), 2)
        hora, pct, carregando = app.historico["mouse"][-1]
        app.historico["mouse"][-1] = (hora - app.PULSO_HISTORICO, pct, carregando)
        app.atualizar(MOUSE, 41)
        self.assertEqual(len(self.linhas()), 3)

    def test_controle_sem_identidade_nao_grava(self):
        app.atualizar(app.controles[0], 50)
        self.assertEqual(app.historico, {})

    def test_estimativa(self):
        agora = time.time()
        # 1% por hora de uso, durante 10 h, medido a cada 30 min.
        pontos = [(agora - 36000 + i * 1800, 90 - i // 2, False) for i in range(21)]
        self.assertAlmostEqual(app.estimar_horas(pontos, 80, agora), 80)
        # Uma recarga depois nao muda o consumo medido.
        recarga = [(agora - 60, 100, True), (agora, 100, False)]
        self.assertAlmostEqual(app.estimar_horas(pontos + recarga, 80, agora), 80)

    def test_tempo_desligado_nao_conta_como_uso(self):
        agora = time.time()
        pontos = [(agora - 86400 * 2 + i * 1800, 90 - i // 2, False) for i in range(21)]
        depois = [(agora - 1800, 80, False), (agora, 80, False)]
        self.assertAlmostEqual(
            app.estimar_horas(pontos + depois, 80, agora), 80 * 10.5 / 10)

    def test_poucos_dados_nao_estima(self):
        agora = time.time()
        self.assertIsNone(app.estimar_horas([], 80, agora))
        self.assertIsNone(app.estimar_horas(
            [(agora - 60, 81, False), (agora, 80, False)], 80, agora))

    def test_texto_ha(self):
        self.assertEqual(
            [app.texto_ha(s) for s in (5, 300, 7200, 86400, 200000)],
            ["há instantes", "há 5 min", "há 2 h", "há 1 dia", "há 2 dias"])
