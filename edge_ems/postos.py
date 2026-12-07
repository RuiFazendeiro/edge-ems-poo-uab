import json
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from .modelos import VeiculoEletrico

I_MIN = 6.0   # Corrente mínima normativa (A) na linha Control Pilot (IEC 61851)
I_MAX = 32.0  # Corrente máxima normativa (A)


def _limitar_consigna(amperes: Any) -> float:
    """Garante invariante IEC 61851: I == 0.0 A ou 6.0 <= I <= 32.0 A."""
    try:
        valor = float(amperes)
    except (TypeError, ValueError):
        return 0.0
    if valor != valor or valor < I_MIN:  # NaN ou subcorrente (< 6 A)
        return 0.0
    return min(valor, I_MAX)


class AtuadorEVSE(ABC):
    """ABC formal para atuação elétrica segura sob a norma IEC 61851 (LSP)."""

    @abstractmethod
    def aplicar_consigna(self, amperes: float) -> str:
        """Aplica corrente PWM (0.0 A ou 6.0-32.0 A) sem propagar falhas de I/O."""


class TelemetriaEVSE(ABC):
    """ABC formal segregada (ISP) para leitura de estado e SoC sem métodos mutáveis."""

    @abstractmethod
    def obter_telemetria(self) -> Dict[str, float]:
        """Retorna dicionário normalizado com 'corrente_a' e 'soc'."""


class PostoEVSEPadrao(AtuadorEVSE, TelemetriaEVSE):
    """Implementação formal local em memória com construtor cooperativo (**kwargs)."""

    def __init__(self, id_posto: str, soc: float = 50.0, veiculo: Optional[VeiculoEletrico] = None, **kwargs: Any):
        super().__init__(**kwargs)
        self.id_posto = id_posto
        self.veiculo = veiculo
        self._soc_base = soc
        self.corrente_a = 0.0
        self.estado = "STANDBY"

    @property
    def soc(self) -> float:
        return self.veiculo.soc if self.veiculo else self._soc_base

    def aplicar_consigna(self, amperes: float) -> str:
        self.corrente_a = _limitar_consigna(amperes)
        self.estado = "CHARGING" if self.corrente_a >= I_MIN else "SOLAR_PAUSE"
        return self.estado

    def obter_telemetria(self) -> Dict[str, float]:
        return {"corrente_a": self.corrente_a, "soc": self.soc}


class PostoEVSEModbus(PostoEVSEPadrao):
    """Implementação formal remota RS485 com degradação graciosa fail-safe (LSP)."""

    def __init__(self, id_posto: str, soc: float = 50.0, driver_ok: bool = True, **kwargs: Any):
        super().__init__(id_posto=id_posto, soc=soc, **kwargs)
        self.driver_ok = driver_ok

    def aplicar_consigna(self, amperes: float) -> str:
        try:
            if not self.driver_ok:
                raise TimeoutError(f"Sem resposta no barramento RS485 ({self.id_posto})")
            return super().aplicar_consigna(amperes)
        except OSError:
            # Fail-safe lógico assumido pelo gateway: corrente zero sem abortar ciclo
            self.corrente_a = 0.0
            self.estado = "SOLAR_PAUSE"
            return self.estado


class AuditoriaEventosMixin:
    """Mixin 1: regista histórico de consignas cooperando via super()."""

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self.historico: List[Dict[str, Any]] = []

    def aplicar_consigna(self, amperes: float) -> str:
        estado = super().aplicar_consigna(amperes)
        self.historico.append({
            "pedido_a": amperes,
            "corrente_a": getattr(self, "corrente_a", 0.0),
            "estado": estado,
        })
        return estado


class ReservaVIPMixin:
    """Mixin 2: eleva quota solar residual (0 < I < 6 A) para o mínimo normativo (6.0 A)."""

    def aplicar_consigna(self, amperes: float) -> str:
        consigna = I_MIN if 0.0 < amperes < I_MIN else amperes
        return super().aplicar_consigna(consigna)


class ExportavelJSONMixin:
    """Mixin 3 (stateless): serializa telemetria consumindo obter_telemetria()."""

    def para_json(self) -> str:
        payload = {"id_posto": getattr(self, "id_posto", "N/A"), **self.obter_telemetria()}
        return json.dumps(payload, sort_keys=True)


class PostoEVSEMonitorizado(AuditoriaEventosMixin, ExportavelJSONMixin, PostoEVSEPadrao):
    """Herança múltipla local: Auditoria -> ExportavelJSON -> PostoEVSEPadrao."""


class PostoEVSEIndustrialVIP(AuditoriaEventosMixin, ReservaVIPMixin, ExportavelJSONMixin, PostoEVSEModbus):
    """Herança múltipla industrial (padrão diamante):
    MRO C3: PostoEVSEIndustrialVIP -> AuditoriaEventosMixin -> ReservaVIPMixin ->
            ExportavelJSONMixin -> PostoEVSEModbus -> PostoEVSEPadrao ->
            AtuadorEVSE -> TelemetriaEVSE -> ABC -> object
    """


class CarregadorPlugAndPlay:
    """Wallbox externa integrada via duck typing (implementa apenas telemetria)."""

    def __init__(self, id_posto: str, soc: float = 75.0):
        self.id_posto = id_posto
        self.soc = soc

    def obter_telemetria(self) -> Dict[str, float]:
        return {"corrente_a": 0.0, "soc": self.soc}
