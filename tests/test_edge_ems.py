import io
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from rich.console import Console

from edge_ems import (
    AnalisadorEnergia,
    AtuadorEVSE,
    AuditoriaEventosMixin,
    CarregadorPlugAndPlay,
    ConsolaDiagnosticoRich,
    DespachoEquitativo,
    ExportavelJSONMixin,
    GatewayEdgeEMS,
    PostoEVSEIndustrialVIP,
    PostoEVSEModbus,
    PostoEVSEPadrao,
    ReservaVIPMixin,
    TelemetriaEVSE,
)


class TestEdgeEMSCompleto(unittest.TestCase):
    def test_abc_atuador_impede_instanciacao_incompleta(self):
        with self.assertRaises(TypeError):
            class PostoIncompleto(AtuadorEVSE):
                pass
            PostoIncompleto()

    def test_invariante_iec_61851_bloqueia_subcorrente_e_satura_maximo(self):
        posto = PostoEVSEPadrao("P1", soc=50.0)
        self.assertEqual(posto.aplicar_consigna(4.2), "SOLAR_PAUSE")
        self.assertEqual(posto.corrente_a, 0.0)
        self.assertEqual(posto.aplicar_consigna(45.0), "CHARGING")
        self.assertEqual(posto.corrente_a, 32.0)

    def test_posto_modbus_degrada_para_solar_pause_em_falha_rs485(self):
        posto = PostoEVSEModbus("P_RS485", soc=40.0, driver_ok=False)
        self.assertEqual(posto.aplicar_consigna(16.0), "SOLAR_PAUSE")
        self.assertEqual(posto.corrente_a, 0.0)

    def test_duck_typing_externo_opera_em_read_only_sem_crashar(self):
        gw = GatewayEdgeEMS(limite_a=40.0, consumo_a=10.0, solar_a=20.0)
        gw.registar_posto(CarregadorPlugAndPlay("EXT_OCPP", soc=70.0))
        res = gw.executar_despacho()
        self.assertEqual(res["postos"][0]["estado"], "READ_ONLY")
        self.assertEqual(res["postos"][0]["soc"], 70.0)

    def test_mro_c3_posto_industrial_vip_sem_duplicacao_no_diamante(self):
        mro_nomes = [cls.__name__ for cls in PostoEVSEIndustrialVIP.__mro__]
        esperado = [
            "PostoEVSEIndustrialVIP", "AuditoriaEventosMixin", "ReservaVIPMixin",
            "ExportavelJSONMixin", "PostoEVSEModbus", "PostoEVSEPadrao",
            "AtuadorEVSE", "TelemetriaEVSE", "ABC", "object",
        ]
        self.assertEqual(mro_nomes, esperado)
        self.assertEqual(mro_nomes.count("ABC"), 1)

    def test_ordem_mro_incorreta_provoca_shadowing_dos_mixins(self):
        class PostoOrdemErrada(PostoEVSEModbus, AuditoriaEventosMixin, ReservaVIPMixin):
            pass

        posto_errado = PostoOrdemErrada("P_BUG", soc=40.0, driver_ok=True)
        estado = posto_errado.aplicar_consigna(3.5)
        self.assertEqual(estado, "SOLAR_PAUSE")
        self.assertEqual(posto_errado.historico, [])

    def test_exportavel_json_mixin_evidencia_acoplamento_implicito_sem_telemetria(self):
        class SemTelemetria(ExportavelJSONMixin):
            pass

        with self.assertRaises(AttributeError):
            SemTelemetria().para_json()

    def test_integracao_gateway_composicao_mixins_e_consola_rich(self):
        gw = GatewayEdgeEMS(limite_a=40.0, consumo_a=10.0, solar_a=12.0, estrategia=DespachoEquitativo())
        self.assertIsInstance(gw.analisador, AnalisadorEnergia)

        p1 = PostoEVSEPadrao("P01", soc=60.0)
        p2_vip = PostoEVSEIndustrialVIP("P02_VIP", soc=25.0, driver_ok=True)
        p3_modbus = PostoEVSEModbus("P03_RS485", soc=50.0, driver_ok=False)
        p4_ext = CarregadorPlugAndPlay("P04_EXT", soc=80.0)

        for p in (p1, p2_vip, p3_modbus, p4_ext):
            gw.registar_posto(p)

        resultado = gw.executar_despacho()
        self.assertEqual(p1.estado, "SOLAR_PAUSE")
        self.assertEqual((p2_vip.estado, p2_vip.corrente_a), ("CHARGING", 6.0))
        self.assertEqual(p2_vip.historico[0]["pedido_a"], 4.0)
        self.assertEqual(p3_modbus.estado, "SOLAR_PAUSE")

        buffer = io.StringIO()
        consola = ConsolaDiagnosticoRich(Console(file=buffer, force_terminal=False, width=100))
        consola.renderizar_relatorio(resultado)
        saida = buffer.getvalue()

        for termo in ("Monitor Edge-EMS", "P01", "SOLAR_PAUSE", "P02_VIP", "CHARGING", "6.0", "READ_ONLY"):
            self.assertIn(termo, saida)


if __name__ == "__main__":
    unittest.main(verbosity=2)
