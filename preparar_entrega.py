import os
import re
import subprocess
import sys
import tempfile
import zipfile

PASTAS_INCLUIR = ["edge_ems", "tests"]
FICHEIROS_INCLUIR = ["main.py", "requirements.txt", "README.md"]
ZIP_FINAL = "entrega_edge_ems.zip"


def correr(cmd: list[str], cwd: str | None = None) -> None:
    res = subprocess.run(cmd, cwd=cwd, text=True)
    if res.returncode != 0:
        sys.exit(f"\n[ERRO] Falhou: {' '.join(cmd)}")


def main() -> None:
    print("1. A verificar sintaxe, testes e execução principal...")
    correr([sys.executable, "-m", "compileall", "-q", "edge_ems", "tests", "main.py"])
    correr([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    correr([sys.executable, "main.py"])

    print("\n2. Etiquetas de avaliação encontradas no código:")
    encontradas = 0
    for alvo in [*PASTAS_INCLUIR, "main.py"]:
        caminhos = [alvo] if os.path.isfile(alvo) else [
            os.path.join(r, f)
            for r, _, files in os.walk(alvo)
            for f in sorted(files)
            if f.endswith(".py")
        ]
        for caminho in caminhos:
            with open(caminho, encoding="utf-8") as fp:
                for idx, linha in enumerate(fp, 1):
                    if re.search(r"#\s*(EfG-|Resposta)", linha):
                        print(f"   - {caminho}:{idx} -> {linha.strip()}")
                        encontradas += 1
    if not encontradas:
        print("   [AVISO] Nenhuma etiqueta '# EfG-' ou '# Resposta' encontrada!")

    print(f"\n3. A empacotar {ZIP_FINAL}...")
    with zipfile.ZipFile(ZIP_FINAL, "w", zipfile.ZIP_DEFLATED) as zf:
        for arq in FICHEIROS_INCLUIR:
            if os.path.exists(arq):
                zf.write(arq, arq)
        for pasta in PASTAS_INCLUIR:
            for root, dirs, files in os.walk(pasta):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for f in files:
                    if not f.endswith(".pyc"):
                        full = os.path.join(root, f)
                        zf.write(full, full)

    print("4. A validar execução isolada do ZIP numa pasta limpa...")
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(ZIP_FINAL, "r") as zf:
            zf.extractall(tmp)
        correr([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=tmp)

    print(f"\n[OK] {ZIP_FINAL} validado e pronto a descarregar para o WISEflow.")


if __name__ == "__main__":
    main()
