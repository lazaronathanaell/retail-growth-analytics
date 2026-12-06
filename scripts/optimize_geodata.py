"""Otimiza o GeoJSON dos estados para a web.

O asset original tem 5,9 MB porque cada coordenada vem com precisão de
levantamento topográfico (~20 casas) e cada feature carrega propriedades que o
mapa nunca usa. Para um coroplético em escala nacional, 4 casas (~11 m) e
simplificação de 0,0005° (~55 m) são visualmente indistinguíveis e derrubam o
payload em cerca de 10x.

Uso:
    python scripts/optimize_geodata.py                    # aplica no asset do pacote
    python scripts/optimize_geodata.py --dry-run          # só mede
    python scripts/optimize_geodata.py --tolerance 0.001 --precision 4
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

DEFAULT_ASSET = Path("src/retail_growth/templates/assets/br_states.js")
KEEP_PROPERTIES = ("SIGLA", "Estado")


def _decode(text: str) -> dict[str, Any]:
    payload = text.split("=", 1)[1].strip().rstrip(";") if text.lstrip().startswith("window.") else text
    return json.loads(payload)


def _encode(geo: dict[str, Any]) -> str:
    body = json.dumps(geo, ensure_ascii=False, separators=(",", ":"))
    return f"window.BR_STATES_GEOJSON = {body};\n"


def _point_segment_distance(
    point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    """Distância do ponto ao segmento, em graus (suficiente em escala nacional)."""
    px, py = point
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _douglas_peucker(points: list[tuple[float, float]], tolerance: float) -> list[tuple[float, float]]:
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        best_distance = -1.0
        best_index = -1
        for index in range(start + 1, end):
            distance = _point_segment_distance(points[index], points[start], points[end])
            if distance > best_distance:
                best_distance = distance
                best_index = index
        if best_distance > tolerance and best_index > 0:
            keep[best_index] = True
            stack.append((start, best_index))
            stack.append((best_index, end))
    return [point for point, keep_it in zip(points, keep, strict=True) if keep_it]


def _signed_area(ring: list[list[float]]) -> float:
    """Área com sinal (shoelace): positiva = sentido anti-horário."""
    total = 0.0
    for index in range(len(ring) - 1):
        x1, y1 = ring[index]
        x2, y2 = ring[index + 1]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def _orient_ring(ring: list[list[float]], *, clockwise: bool) -> list[list[float]]:
    """Normaliza a orientação para o que o d3-geo espera: exterior horário, buraco anti-horário.

    O shapefile de origem tem anéis com orientação inconsistente. Em d3 isso
    vira "complemento do globo" — área esférica absurda e projeção distorcida.
    """
    if len(ring) < 4:
        return ring
    is_clockwise = _signed_area(ring) < 0
    if is_clockwise == clockwise:
        return ring
    return list(reversed(ring))


def _simplify_ring(ring: list[list[float]], tolerance: float, precision: int = 4) -> list[list[float]]:
    """Simplifica um anel fechado sem perder o fechamento."""
    points = [(float(x), float(y)) for x, y in ring]
    if len(points) <= 4:
        return [[round(x, precision), round(y, precision)] for x, y in points]
    closed = points[0] == points[-1]
    open_points = points[:-1] if closed else points
    if len(open_points) <= 3:
        return [[round(x, precision), round(y, precision)] for x, y in points]

    # Anel fechado: divide no vértice mais distante do inicial para o DP não degenerar.
    split = max(range(len(open_points)), key=lambda i: math.dist(open_points[i], open_points[0]))
    first = _douglas_peucker(open_points[: split + 1], tolerance)
    second = _douglas_peucker(open_points[split:] + [open_points[0]], tolerance)
    simplified = first[:-1] + second
    if closed and simplified[0] != simplified[-1]:
        simplified.append(simplified[0])
    return [[round(x, precision), round(y, precision)] for x, y in simplified]


def optimize(geo: dict[str, Any], *, tolerance: float, precision: int) -> dict[str, Any]:
    features = []
    for feature in geo["features"]:
        geometry = feature["geometry"]
        if geometry["type"] == "MultiPolygon":
            polygons = geometry["coordinates"]
        else:
            polygons = [geometry["coordinates"]]
        simplified_polygons = []
        for polygon in polygons:
            rings = []
            for index, ring in enumerate(polygon):
                simplified = _simplify_ring(ring, tolerance, precision)
                rings.append(_orient_ring(simplified, clockwise=index == 0))
            simplified_polygons.append(rings)
        features.append(
            {
                "type": "Feature",
                "properties": {
                    key: feature["properties"][key] for key in KEEP_PROPERTIES if key in feature["properties"]
                },
                "geometry": {
                    "type": "MultiPolygon" if len(simplified_polygons) > 1 else "Polygon",
                    "coordinates": simplified_polygons
                    if len(simplified_polygons) > 1
                    else simplified_polygons[0],
                },
            }
        )
    del precision  # a simplificação já arredonda para `precision` casas
    return {"type": "FeatureCollection", "features": features}


def _count_points(geo: dict[str, Any]) -> int:
    total = 0
    for feature in geo["features"]:
        geometry = feature["geometry"]
        polygons = (
            geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        )
        for polygon in polygons:
            for ring in polygon:
                total += len(ring)
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description="Otimiza o GeoJSON dos estados para web.")
    parser.add_argument("--asset", default=str(DEFAULT_ASSET), help="Arquivo .js/.json de entrada.")
    parser.add_argument(
        "--tolerance", type=float, default=0.0005, help="Tolerância do Douglas-Peucker (graus)."
    )
    parser.add_argument("--precision", type=int, default=4, help="Casas decimais (4 ≈ 11 m).")
    parser.add_argument("--dry-run", action="store_true", help="Não escreve; apenas relata tamanhos.")
    args = parser.parse_args()

    path = Path(args.asset)
    original_text = path.read_text(encoding="utf-8")
    geo = _decode(original_text)
    before_bytes = len(original_text.encode("utf-8"))
    before_points = _count_points(geo)

    optimized = optimize(geo, tolerance=args.tolerance, precision=args.precision)
    encoded = _encode(optimized)
    after_bytes = len(encoded.encode("utf-8"))
    after_points = _count_points(optimized)

    print(f"features : {len(geo['features'])}")
    print(f"pontos   : {before_points:,} -> {after_points:,} ({after_points / before_points:.1%})")
    print(
        f"tamanho  : {before_bytes / 1e6:.2f} MB -> {after_bytes / 1e6:.2f} MB "
        f"({after_bytes / before_bytes:.1%})"
    )

    if not args.dry_run:
        path.write_text(encoded, encoding="utf-8", newline="\n")
        print(f"escrito  : {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
