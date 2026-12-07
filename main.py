from edge_ems import (
    CarregadorPlugAndPlay,
    ConsolaDiagnosticoRich,
    DespachoPrioridadeSoC,
    GatewayEdgeEMS,
    PostoEVSEIndustrialVIP,
    PostoEVSEModbus,
    PostoEVSEPadrao,
    VeiculoEletrico,
)


def main() -> None:
    gateway = GatewayEdgeEMS(limite_a=40.0, consumo_a=10.0, solar_a=12.0, estrategia=DespachoPrioridadeSoC())
    gateway.registar_posto(PostoEVSEPadrao("P01_LOCAL", veiculo=VeiculoEletrico("EV-01", 60.0, 65.0)))
    gateway.registar_posto(PostoEVSEIndustrialVIP("P02_VIP", soc=22.0, driver_ok=True))
    gateway.registar_posto(PostoEVSEModbus("P03_RS485", soc=50.0, driver_ok=False))
    gateway.registar_posto(CarregadorPlugAndPlay("P04_OCPP", soc=82.0))

    despacho = gateway.executar_despacho()
    consola = ConsolaDiagnosticoRich()
    consola.renderizar_relatorio(despacho)


if __name__ == "__main__":
    main()
