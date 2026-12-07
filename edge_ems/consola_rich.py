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
