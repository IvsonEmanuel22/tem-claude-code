"""Gera src/mod/hooks/art.ts com as figuras da Cobra Fumando embutidas (base64).

Rode da raiz do repositório depois de trocar ou acrescentar uma figura:
    python assets/mascote/gerar_art.py

Pose nova (lupa, digitando...): salve `detalhada-<pose>-54.png`, `-81.png` e `-162.png`
nesta pasta (quadrado, fundo transparente) e rode de novo. A pose passa a existir
no mod sozinha; sem o arquivo, a faixa usa a pose da cadeia de reserva (rules.ts).
"""
import base64
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "src" / "mod" / "hooks" / "art.ts"


def b64(name: str) -> str:
    return base64.b64encode((HERE / name).read_bytes()).decode("ascii")


def main() -> None:
    poses = sorted({m.group(1) for p in HERE.glob("detalhada-*-54.png")
                    if (m := re.match(r"detalhada-([a-z]+)-54\.png$", p.name))})
    lines = [
        "// Gerado por assets/mascote/gerar_art.py: não edite à mão.",
        "// Cobra Fumando: arte do projeto (gerada com IA a pedido do autor), licença MIT.",
        "/** Figura detalhada por pose, em 1x / 1,5x / 3x de 54 px (PNG base64). */",
        "export const ART: Record<string, readonly [string, string, string]> = {",
    ]
    for pose in poses:
        trio = ", ".join(f"'{b64(f'detalhada-{pose}-{px}.png')}'" for px in (54, 81, 162))
        lines.append(f"  {pose}: [{trio}],")
    lines += ["}", "/** Figura simples (faixa mínima e toast), 80 px. */",
              f"export const SMALL = '{b64('pequena-80.png')}'", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"{OUT.name}: {', '.join(poses)} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
