import json
import logging
import os
import threading

from base import CONFIG_PADRAO, Caso, app


class TestConfig(Caso):
    def carregar(self, conteudo):
        self.gravar(app.ARQUIVO_CONFIG, conteudo)
        app.carregar_config()
        return app.config

    def test_arquivo_estragado_usa_o_padrao(self):
        for conteudo in (b'{"limite_al', b"[1,2]", b"\xff\xfe\x00", b""):
            with self.subTest(conteudo):
                self.assertEqual(self.carregar(conteudo), CONFIG_PADRAO)

    def test_tipos_errados_sao_ignorados(self):
        self.assertEqual(self.carregar(json.dumps({
            "limite_alerta": "20", "cores_controles": None, "mostrar": 3,
            "som_alerta": "sim", "url_atualizacao": 5})), CONFIG_PADRAO)

    def test_valores_bons_marca_do_bloco_de_notas_e_opcao_futura(self):
        c = self.carregar(b'\xef\xbb\xbf{"limite_alerta": 30, "futura": 1}')
        self.assertEqual((c["limite_alerta"], c["futura"]), (30, 1))

    def test_grupos_por_aparelho(self):
        c = self.carregar(json.dumps({
            "mostrar": {"mouse": "x", "teclado": False},
            "limites": {"mouse": 900, "teclado": "a"}}))
        self.assertEqual(c["mostrar"], {"teclado": False})
        self.assertEqual(c["limites"], {"mouse": 50})

    def test_salvar_ao_mesmo_tempo_nao_estraga(self):
        app.config["limite_alerta"] = 35
        ts = [threading.Thread(target=app.salvar_config) for _ in range(20)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        with open(app.ARQUIVO_CONFIG, encoding="utf-8") as f:
            self.assertEqual(json.load(f), app.config)
        self.assertFalse(os.path.exists(app.ARQUIVO_CONFIG + ".tmp"))


class TestLog(Caso):
    def test_erro_repetido_entra_uma_vez(self):
        app.iniciar_log()
        destino = app._log.handlers[-1]
        self.addCleanup(app._log.setLevel, logging.NOTSET)
        self.addCleanup(app._log.removeHandler, destino)
        self.addCleanup(destino.close)
        for _ in range(5):
            app.registrar("leitura", ValueError("x"))
        destino.flush()
        with open(app.ARQUIVO_LOG, encoding="utf-8") as f:
            self.assertEqual(f.read().count("ERROR leitura"), 1)
