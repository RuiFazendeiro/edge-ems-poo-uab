# Edge-EMS — Simulador de Despacho Fotovoltaico e Gestão de EVSE (IEC 61851)

Projeto desenvolvido na Unidade Curricular de **Programação por Objetos (21093)** — Licenciatura em Engenharia Informática (Universidade Aberta, 2026/2027).

## Estrutura Modular do Repositório

```text
edge_ems_repo/
├── edge_ems/
│   ├── __init__.py       # Exports públicos do pacote
│   ├── modelos.py        # VeiculoEletrico, AnalisadorEnergia, DespachoEquitativo, DespachoPrioridadeSoC
│   ├── postos.py         # AtuadorEVSE (ABC), TelemetriaEVSE (ABC), Postos, Mixins e CarregadorPlugAndPlay
│   ├── gateway.py        # GatewayEdgeEMS (composição estrita + orquestração polimórfica)
│   └── consola_rich.py   # ConsolaDiagnosticoRich (camada de apresentação isolada via DIP)
├── tests/
│   ├── __init__.py
│   └── test_edge_ems.py  # 8 testes unitários e de integração (unittest)
├── main.py               # Ponto de entrada demonstrativo
├── requirements.txt      # Dependência externa PyPI (rich)
├── edge_ems_contexto.md  # Base de conhecimento mestre para a Competência Gemini
└── .gitignore
```

## Execução Rápida

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 main.py
```
