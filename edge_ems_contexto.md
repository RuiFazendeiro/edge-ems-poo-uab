# Edge-EMS — Contexto Mestre de POO (Sincronizado com Repositório GitHub)

## 1. Domínio Eletrotécnico e Invariantes
- **Problema:** Sobrecarga de ramais elétricos por carregamento simultâneo de VE e subaproveitamento de excedente fotovoltaico.
- **Solução:** Gateway *edge* que calcula o saldo de corrente disponível dentro do limite do ramal e modula dinamicamente o sinal PWM na linha Control Pilot (**IEC 61851**).
- **Invariante normativa (IEC 61851):** `corrente_a == 0.0` (`SOLAR_PAUSE`) ou `6.0 <= corrente_a <= 32.0` (`CHARGING`). Valores no intervalo `0 < I < 6.0 A` são proibidos e convertidos em pausa (`0.0 A`).

## 2. Mapa Modular de Ficheiros (Repositório GitHub)
- `edge_ems/modelos.py`: `VeiculoEletrico`, `AnalisadorEnergia`, `DespachoEquitativo`, `DespachoPrioridadeSoC`
- `edge_ems/postos.py`: `I_MIN`, `I_MAX`, `_limitar_consigna`, `AtuadorEVSE` (ABC), `TelemetriaEVSE` (ABC), `PostoEVSEPadrao`, `PostoEVSEModbus`, `AuditoriaEventosMixin`, `ReservaVIPMixin`, `ExportavelJSONMixin`, `PostoEVSEMonitorizado`, `PostoEVSEIndustrialVIP`, `CarregadorPlugAndPlay`
- `edge_ems/gateway.py`: `GatewayEdgeEMS`
- `edge_ems/consola_rich.py`: `ConsolaDiagnosticoRich`
- `tests/test_edge_ems.py`: `TestEdgeEMSCompleto` (8 testes `unittest`)
- `main.py`: Execução demonstrativa

## 3. Evolução Arquitetural (T3 → T7) e Feedback Docente
- **T3 (AS1):** Encapsulamento da invariante IEC 61851 e dissociação `CanalEVSE` / `VeiculoEletrico` (SRP).
- **T4 (AS2 — Nota 2,55/3):** Padrão Strategy (`EstrategiaDespacho`), `DriverModbus` (DIP), *fail-safe* RS485 (LSP). *Crítica docente:* todas as dependências eram injetadas (faltava composição estrita); após falha RS485, `0.0 A` é o estado lógico assumido pelo gateway, não confirmação física remota.
- **T5 (AF5):** Segregação de ABCs (`AtuadorEVSE` vs. `TelemetriaEVSE` — ISP) + *duck typing* defensivo (`CarregadorPlugAndPlay` -> `"READ_ONLY"`).
- **T6 (AF6):** Mixins cooperativos (`AuditoriaEventosMixin`, `ReservaVIPMixin`, `ExportavelJSONMixin`) + herança múltipla (`PostoEVSEIndustrialVIP`), MRO C3 no padrão diamante e prevenção de *shadowing*.
- **T7 (AF7):** Correção da composição em `GatewayEdgeEMS` (instancia `AnalisadorEnergia` no `__init__`) e isolamento da biblioteca PyPI `rich` em `ConsolaDiagnosticoRich` (DIP + SRP).

## 4. Fragilidades Conhecidas (Prontas para Perguntas de Melhoria no E-fólio Global)
1. **Encapsulamento (`edge_ems/modelos.py` -> `AnalisadorEnergia`):** `limite_a`, `consumo_a` e `solar_a` são atributos públicos mutáveis sem `@property` (permitem atribuição direta de valores negativos fora de `saldo_disponivel()`).
2. **SRP (`edge_ems/gateway.py` -> `GatewayEdgeEMS.executar_despacho`):** Mistura a execução do algoritmo de despacho elétrico com a montagem do dicionário de apresentação para a UI.
3. **Classe vs. Instância (`edge_ems/postos.py`):** `I_MIN` e `I_MAX` estão definidos como constantes globais de módulo em vez de constantes de classe em `AtuadorEVSE`.

## 5. Código Fonte Integral por Ficheiro

### Ficheiro: `edge_ems/modelos.py`
```python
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
```

### Ficheiro: `edge_ems/postos.py`
```python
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
```

### Ficheiro: `edge_ems/gateway.py`
```python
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
```

### Ficheiro: `edge_ems/consola_rich.py`
```python
from typing import Any, Dict, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .postos import I_MIN


class ConsolaDiagnosticoRich:
    """Adaptador de UI que isola a biblioteca PyPI 'rich' fora do núcleo (DIP + SRP)."""

    ESTILOS = {
        "CHARGING": "bold green",
        "SOLAR_PAUSE": "bold yellow",
        "READ_ONLY": "bold cyan",
    }

    def __init__(self, console: Optional[Console] = None):
        self.console = console or Console()

    def renderizar_relatorio(self, despacho: Dict[str, Any]) -> None:
        saldo = despacho["saldo_a"]
        cor_borda = "green" if saldo >= I_MIN else "red"
        aviso = "OPERAÇÃO NORMAL (IEC 61851)" if saldo >= I_MIN else "ALERTA SUBCORRENTE (< 6.0 A) — PAUSA SOLAR"

        self.console.print(Panel(
            f"Excedente Solar Disponível: [bold]{saldo:.1f} A[/bold]\n"
            f"Estado do Barramento: [{cor_borda}]{aviso}[/{cor_borda}]",
            title="Monitor Edge-EMS :: Telemetria em Tempo Real",
            border_style=cor_borda,
        ))

        tabela = Table(show_header=True, header_style="bold magenta")
        for col in ("Posto", "Classe", "Estado", "Corrente (A)", "SoC (%)", "Auditoria"):
            tabela.add_column(col, justify="right" if "(" in col else "left")

        for p in despacho["postos"]:
            tabela.add_row(
                p["id"],
                p["classe"],
                Text(p["estado"], style=self.ESTILOS.get(p["estado"], "white")),
                f"{p['corrente_a']:.1f}",
                f"{p['soc']:.0f}%",
                str(p["eventos"]),
            )
        self.console.print(tabela)
```

### Ficheiro: `tests/test_edge_ems.py`
```python
import io
import unittest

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
```
