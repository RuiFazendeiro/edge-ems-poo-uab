from typing import Any, Dict, List

from .modelos import AnalisadorEnergia, DespachoEquitativo


class GatewayEdgeEMS:
    """Orquestrador central:
    - Composição estrita: instancia e gere internamente AnalisadorEnergia.
    - Agregação + Polimorfismo defensivo: aceita postos ABC e duck typing.
    - Strategy (OCP): permite trocar estratégia de despacho em runtime.
    """

    def __init__(self, limite_a: float, consumo_a: float = 10.0, solar_a: float = 18.0, estrategia: Any = None):
        self._analisador = AnalisadorEnergia(limite_a, consumo_a, solar_a)  # COMPOSIÇÃO
        self._estrategia = estrategia or DespachoEquitativo()
        self._postos: List[Any] = []

    @property
    def analisador(self) -> AnalisadorEnergia:
        return self._analisador

    def definir_estrategia(self, estrategia: Any) -> None:
        self._estrategia = estrategia

    def registar_posto(self, posto: Any) -> None:
        self._postos.append(posto)

    def executar_despacho(self) -> Dict[str, Any]:
        saldo = self._analisador.saldo_disponivel()
        controlaveis = [p for p in self._postos if callable(getattr(p, "aplicar_consigna", None))]
        alocacoes = self._estrategia.distribuir_corrente(saldo, controlaveis)
        registos = []

        for posto in self._postos:
            id_p = getattr(posto, "id_posto", "N/A")
            if callable(getattr(posto, "aplicar_consigna", None)):
                try:
                    estado = posto.aplicar_consigna(alocacoes.get(id_p, 0.0))
                except Exception:
                    estado = "SOLAR_PAUSE"
            else:
                estado = "READ_ONLY"  # Degradação graciosa para duck typing parcial

            tel = posto.obter_telemetria() if callable(getattr(posto, "obter_telemetria", None)) else {}
            registos.append({
                "id": id_p,
                "classe": type(posto).__name__,
                "estado": estado,
                "corrente_a": tel.get("corrente_a", 0.0),
                "soc": tel.get("soc", 0.0),
                "eventos": len(getattr(posto, "historico", [])),
            })

        return {"saldo_a": saldo, "postos": registos}
