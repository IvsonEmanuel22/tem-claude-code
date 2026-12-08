"""Gera src/mod/hooks/art.ts com a Cobra Fumando em vetor (só <path>), uma figura por pose.

O app recusa SVG de mod com <image>, data: ou href externo: a figura tem de ser vetor puro.
Este script vetoriza cada `detalhada-<pose>.png` (quadrado, fundo transparente) e a
`pequena-80.png` com o vtracer (licença MIT) e grava os caminhos no art.ts.

Rode da raiz do repositório depois de trocar ou acrescentar uma figura:
    python -m pip install vtracer pillow numpy
    python assets/mascote/gerar_art.py
    node preview/gerar_cobra.mjs

Pose nova: salve `detalhada-<pose>.png` nesta pasta e rode de novo. A pose passa a
existir no mod sozinha; sem o arquivo, a faixa usa a pose da cadeia de reserva (rules.ts).
"""
import re
from pathlib import Path

import numpy as np
import vtracer
from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "src" / "mod" / "hooks" / "art.ts"
SIDE = 200          # lado do quadrado vetorizado (viewBox da figura)
SMALL_SIDE = 160    # a figura simples é pequena: vetoriza ampliada para a borda sair lisa
PATH = re.compile(r'<path d="([^"]+)" fill="(#[0-9A-Fa-f]{6})"(?: transform="translate\((-?[\d.]+),(-?[\d.]+)\)")?/>')


def trace(png: Path, side: int) -> str:
    im = Image.open(png).convert("RGBA").convert("RGBa").resize((side, side), Image.LANCZOS).convert("RGBA")
    px = np.asarray(im).copy()
    px[..., 3] = np.where(px[..., 3] >= 110, 255, 0)  # borda dura: sem franja semitransparente
    cfg = vtracer.Config(color_precision=6, layer_difference=16, filter_speckle=4, mode="spline",
                         path_precision=0, corner_threshold=60, length_threshold=4.0, splice_threshold=45)
    svg = cfg.convert_pixels(px.tobytes(), side, side)
    paths = PATH.findall(svg)
    if len(paths) != svg.count("<path"):
        raise SystemExit(f"{png.name}: saída do vtracer inesperada")
    out = []
    for d, fill, x, y in paths:
        move = f' transform="translate({x},{y})"' if x and (x, y) != ("0", "0") else ""
        out.append(f'<path d="{d.strip()}" fill="{fill.lower()}"{move}/>')
    return "".join(out)


def main() -> None:
    poses = sorted(m.group(1) for p in HERE.glob("detalhada-*.png")
                   if (m := re.match(r"detalhada-([a-z]+)\.png$", p.name)))
    lines = [
        "// Gerado por assets/mascote/gerar_art.py: não edite à mão.",
        "// Cobra Fumando: arte do projeto (gerada com IA a pedido do autor), licença MIT.",
        "// Vetor puro: o app recusa SVG de mod com <image>, data: ou href externo.",
        f"/** Lado do quadrado de cada figura detalhada (viewBox 0 0 {SIDE} {SIDE}). */",
        f"export const ART_SIDE = {SIDE}",
        "/** Figura detalhada por pose: os <path> da figura. */",
        "export const ART: Record<string, string> = {",
    ]
    sizes = []
    for pose in poses:
        body = trace(HERE / f"detalhada-{pose}.png", SIDE)
        sizes.append(f"{pose} {len(body) // 1000}K")
        lines.append(f"  {pose}: '{body}',")
    small = trace(HERE / "pequena-80.png", SMALL_SIDE)
    lines += ["}", f"/** Lado do quadrado da figura simples (viewBox 0 0 {SMALL_SIDE} {SMALL_SIDE}). */",
              f"export const SMALL_SIDE = {SMALL_SIDE}",
              "/** Figura simples (faixa mínima e toast). */", f"export const SMALL = '{small}'", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"{OUT.name}: {', '.join(sizes)}, pequena {len(small) // 1000}K ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
