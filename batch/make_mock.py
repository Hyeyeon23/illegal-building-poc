"""데모 지역 bbox 안에 가짜 대장 건물과 의심 지점을 만들어 web/data/에 저장한다.

실행: python batch/make_mock.py

주의: 실행하면 파이프라인(run_all.py) 결과를 목업으로 덮어쓴다. 화면 개발용이다.
"""

import json
import random
from datetime import date, timedelta
from pathlib import Path

import shapely
import yaml
from pyproj import Transformer
from shapely.affinity import rotate
from shapely.geometry import box, mapping
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
SEED = 42
N_LEDGER = 30
N_NEW = 5
N_EXPANSION = 5
GRID_COLS, GRID_ROWS = 6, 7
USES = ["단독주택", "다세대주택", "제1종근린생활시설", "제2종근린생활시설", "창고시설"]


def inner_rect(bbox, to_proj, margin=10.0):
    """경위도 bbox를 처리 좌표계로 옮긴 뒤, 그 안에 들어가는 직사각형을 구한다."""
    w, s, e, n = bbox
    sw, se = to_proj.transform(w, s), to_proj.transform(e, s)
    nw, ne = to_proj.transform(w, n), to_proj.transform(e, n)
    return (
        max(sw[0], nw[0]) + margin,
        max(sw[1], se[1]) + margin,
        min(se[0], ne[0]) - margin,
        min(nw[1], ne[1]) - margin,
    )


def round_coordinates(value):
    if isinstance(value[0], float):
        return [round(value[0], 7), round(value[1], 7)]
    return [round_coordinates(item) for item in value]


def feature(geom, props, to_web):
    """Polygon 또는 MultiPolygon을 경위도 GeoJSON Feature로 만든다."""
    moved = shapely.transform(geom, to_web.transform, interleaved=False)
    geometry = mapping(shapely.orient_polygons(moved, exterior_cw=False))
    geometry["coordinates"] = round_coordinates(geometry["coordinates"])
    return {"type": "Feature", "properties": props, "geometry": geometry}


def write_geojson(path, features, mock=True):
    # "mock": true 가 있으면 웹 화면에 '목업 데이터' 표시가 뜬다.
    collection = {"type": "FeatureCollection", "mock": mock, "features": features}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collection, ensure_ascii=False, indent=1), encoding="utf-8")


def load_config():
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def build_scenario(config):
    """가짜 데이터의 건물 배치를 만든다. 웹 목업(이 파일)과 collect.py가 함께 쓴다.

    좌표는 모두 처리 좌표계 기준이며, 시드가 고정되어 항상 같은 결과가 나온다.
    - ledger: (대장 윤곽, 속성, 격자 칸)
    - suspects: (추출 윤곽, 속성). 점수 포함
    - actual: (실제로 서 있는 건물 윤곽, 대장 ID 또는 None, 격자 칸)
    """
    threshold = config["matching"]["AREA_RATIO_THRESHOLD"]
    to_proj = Transformer.from_crs(
        config["crs"]["bbox"], config["crs"]["processing"], always_xy=True
    )
    rng = random.Random(SEED)

    x0, y0, x1, y1 = inner_rect(config["demo_area"]["bbox"], to_proj)
    cell_w, cell_h = (x1 - x0) / GRID_COLS, (y1 - y0) / GRID_ROWS

    # 격자 칸 하나에 건물 하나를 놓아 서로 겹치지 않게 한다.
    cells = rng.sample(
        [(c, r) for c in range(GRID_COLS) for r in range(GRID_ROWS)], N_LEDGER + N_NEW
    )

    def random_shape(cell):
        c, r = cell
        cx = x0 + (c + 0.5) * cell_w + rng.uniform(-2, 2)
        cy = y0 + (r + 0.5) * cell_h + rng.uniform(-2, 2)
        w, h = rng.uniform(14, 30), rng.uniform(12, 26)
        return (cx, cy), w, h, rng.uniform(-15, 15)

    expansion_idx = set(rng.sample(range(N_LEDGER), N_EXPANSION))
    ledger, suspects, actual = [], [], []

    for i, cell in enumerate(cells[:N_LEDGER]):
        (cx, cy), w, h, angle = random_shape(cell)
        base = box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        footprint = rotate(base, angle, origin=(cx, cy))
        ledger_id = f"L-{i + 1:03d}"
        floors = rng.randint(1, 4)
        approved = date(1985, 1, 1) + timedelta(days=rng.randint(0, 14000))
        props = {
            "id": ledger_id,
            "address": f"서울시 OO구 가상동 {rng.randint(1, 200)}-{rng.randint(1, 30)}",
            "gross_floor_area": round(footprint.area * floors, 1),
            "use": rng.choice(USES),
            "approval_date": approved.isoformat(),
        }
        ledger.append((footprint, props, cell))
        standing = footprint

        if i in expansion_idx:
            # 오른쪽에 붙인 증축부를 합쳐 ㄱ자 모양을 만든다.
            ratio = rng.uniform(threshold + 0.05, threshold + 0.4)
            annex_h = h * 0.7
            annex_w = (ratio - 1) * w * h / annex_h
            annex = box(cx + w / 2, cy - h / 2, cx + w / 2 + annex_w, cy - h / 2 + annex_h)
            detected = rotate(unary_union([base, annex]), angle, origin=(cx, cy))
            standing = detected
            ledger_area = round(footprint.area, 1)
            detected_area = round(detected.area, 1)
            suspects.append(
                (
                    detected.simplify(0.01),
                    {
                        "type": "expansion",
                        "detected_area": detected_area,
                        "ledger_area": ledger_area,
                        "area_ratio": round(detected_area / ledger_area, 3),
                        "ledger_id": ledger_id,
                    },
                )
            )
        actual.append((standing, ledger_id, cell))

    for cell in cells[N_LEDGER:]:
        (cx, cy), w, h, angle = random_shape(cell)
        detected = rotate(box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), angle, origin=(cx, cy))
        assert not any(detected.intersects(g) for g, _, _ in ledger)
        actual.append((detected, None, cell))
        suspects.append(
            (
                detected,
                {
                    "type": "new_building",
                    "detected_area": round(detected.area, 1),
                    "ledger_area": None,
                    "area_ratio": None,
                    "ledger_id": None,
                },
            )
        )

    # 점수는 목업용 임의 값이다. 실제 계산식은 Step 4에서 정한다.
    rng.shuffle(suspects)
    scored = [
        (geom, {"id": f"S-{i + 1:03d}", "score": round(rng.uniform(0.45, 0.98), 2), **props})
        for i, (geom, props) in enumerate(suspects)
    ]
    return {
        "ledger": ledger,
        "suspects": scored,
        "actual": actual,
        "grid": (x0, y0, cell_w, cell_h),
    }


def main():
    config = load_config()
    to_web = Transformer.from_crs(
        config["crs"]["processing"], config["crs"]["web"], always_xy=True
    )
    scenario = build_scenario(config)
    ledger_features = [feature(g, p, to_web) for g, p, _ in scenario["ledger"]]
    suspect_features = [feature(g, p, to_web) for g, p in scenario["suspects"]]

    out = ROOT / config["paths"]["web_data"]
    write_geojson(out / "ledger_buildings.geojson", ledger_features)
    write_geojson(out / "suspects.geojson", suspect_features)
    print(f"대장 건물 {len(ledger_features)}개, 의심 지점 {len(suspect_features)}개 -> {out}")


if __name__ == "__main__":
    main()
