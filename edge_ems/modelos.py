from typing import Any, Dict, Sequence


class VeiculoEletrico:
    """Entidade dissociada do posto (SRP): gere capacidade e estado de carga (SoC)."""

    def __init__(self, id_veiculo: str, capacidade_kwh: float, soc: float):
        self.id_veiculo = id_veiculo
        self.capacidade_kwh = float(capacidade_kwh)
        self.soc = max(0.0, min(100.0, float(soc)))

    def recarregar(self, energia_kwh: float) -> None:
        if self.capacidade_kwh <= 0:
            return
        energia_util = min(max(0.0, energia_kwh), self.capacidade_kwh * (100.0 - self.soc) / 100.0)
        self.soc += (energia_util / self.capacidade_kwh) * 100.0


class AnalisadorEnergia:
    """Calcula a margem líquida de corrente respeitando o limite do ramal."""

    def __init__(self, limite_a: float, consumo_a: float = 10.0, solar_a: float = 18.0):
        self.limite_a = float(limite_a)
        self.consumo_a = float(consumo_a)
        self.solar_a = float(solar_a)

    def saldo_disponivel(self) -> float:
        margem_ramal = max(0.0, self.limite_a - self.consumo_a)
        excedente_solar = max(0.0, self.solar_a)
        return min(margem_ramal, excedente_solar)


class DespachoEquitativo:
    """Estratégia via Duck Typing (OCP): reparte o saldo igualmente pelos postos."""

    def distribuir_corrente(self, saldo_a: float, postos: Sequence[Any]) -> Dict[str, float]:
        quota = saldo_a / len(postos) if postos else 0.0
        return {p.id_posto: quota for p in postos}


class DespachoPrioridadeSoC:
    """Estratégia via Duck Typing (OCP): 70% ao menor SoC, 30% pelos restantes."""

    def distribuir_corrente(self, saldo_a: float, postos: Sequence[Any]) -> Dict[str, float]:
        if not postos:
            return {}
        ordenados = sorted(postos, key=lambda p: getattr(p, "soc", 100.0))
        if len(ordenados) == 1:
            return {ordenados[0].id_posto: saldo_a}
        alocacao = {ordenados[0].id_posto: saldo_a * 0.70}
        quota_restante = (saldo_a * 0.30) / (len(ordenados) - 1)
        for posto in ordenados[1:]:
            alocacao[posto.id_posto] = quota_restante
        return alocacao
