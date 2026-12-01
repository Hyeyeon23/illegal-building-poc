"""가짜 원천 데이터를 만들어 data/raw/에 저장한다. 외부에서 받는 데이터는 없다.

건물 배치는 make_mock.py의 build_scenario()를 그대로 쓰므로 웹 목업과 일치한다.

실행: python batch/collect.py

출력
- aerial.tif            가짜 항공영상 (RGB, 처리 좌표계)
- gis_buildings.geojson GIS 건물 폴리곤 (EPSG:4326)
- building_register.csv 건축물대장 속성
- parcels.gpkg          지적 필지 (처리 좌표계)
- truth_buildings.gpkg  영상에 그려진 실제 건물 윤곽 (평가용 정답)
- metadata.json         촬영일, 대장 기준일, 넣은 오차
"""

import csv
import json

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.features import rasterize
from rasterio.transform import from_origin
from shapely.affinity import translate
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from make_mock import GRID_COLS, GRID_ROWS, ROOT, SEED, build_scenario, load_config

# 실제로 쓰이지 않는 법정동코드(99...)로 가짜임을 구분한다.
FAKE_DONG_CODE = "9999999900"
ROOF_COLORS = [(188, 92, 72), (92, 122, 168), (176, 176, 170), (88, 140, 110), (200, 186, 160)]


def make_pnu(main_no, sub_no):
    # 법정동코드 10 + 대장구분 1 + 본번 4 + 부번 4 = 19자리
    return f"{FAKE_DONG_CODE}1{main_no:04d}{sub_no:04d}"


def image_frame(config):
    """bbox를 덮는 영상의 크기와 지리 변환을 구한다."""
    pixel = config["mock"]["pixel_size_m"]
    to_proj = Transformer.from_crs(
        config["crs"]["bbox"], config["crs"]["processing"], always_xy=True
    )
    w, s, e, n = config["demo_area"]["bbox"]
    xs, ys = to_proj.transform([w, e, w, e], [s, s, n, n])
    left, top = np.floor(min(xs)), np.ceil(max(ys))
    width = int(np.ceil((max(xs) - left) / pixel))
    height = int(np.ceil((top - min(ys)) / pixel))
    return (height, width), from_origin(left, top, pixel, pixel)


def render_image(config, scenario, image_buildings):
    """도로, 필지, 나무, 그림자, 지붕을 단순하게 그린다."""
    rng = np.random.default_rng(SEED)
    shape, transform = image_frame(config)
    image = np.empty((*shape, 3), dtype=np.float32)
    image[:] = (112, 132, 94)

    def paint(geoms, color):
        mask = rasterize([(g, 1) for g in geoms], out_shape=shape, transform=transform)
        image[mask == 1] = color

    x0, y0, cell_w, cell_h = scenario["grid"]
    x1, y1 = x0 + cell_w * GRID_COLS, y0 + cell_h * GRID_ROWS
    paint(
        [
            box(x0 + c * cell_w, y0 + r * cell_h, x0 + (c + 1) * cell_w, y0 + (r + 1) * cell_h)
            .buffer(-6)
            for _, _, (c, r) in scenario["actual"]
        ],
        (158, 148, 128),
    )
    roads = [LineString([(x0 + c * cell_w, y0 - 20), (x0 + c * cell_w, y1 + 20)]) for c in (2, 4)]
    roads += [LineString([(x0 - 20, y0 + r * cell_h), (x1 + 20, y0 + r * cell_h)]) for r in (2, 4, 6)]
    paint([road.buffer(2.5) for road in roads], (96, 96, 100))

    occupied = unary_union(image_buildings).buffer(4)
    trees = []
    for _ in range(700):
        center = Point(rng.uniform(x0, x1), rng.uniform(y0, y1))
        tree = center.buffer(rng.uniform(1.0, 3.0))
        if not tree.intersects(occupied):
            trees.append(tree)
    paint(trees, (62, 96, 58))

    paint([translate(g, 2.0, -2.5) for g in image_buildings], (58, 58, 60))
    for geom in image_buildings:
        color = ROOF_COLORS[rng.integers(len(ROOF_COLORS))]
        paint([geom], color)
        # 윤곽선은 지붕 안쪽에만 그려 실제 크기가 바뀌지 않게 한다.
        paint([geom.difference(geom.buffer(-0.5, join_style="mitre"))], tuple(v * 0.7 for v in color))

    image += rng.normal(0, 3, size=(*shape, 1))
    return np.clip(image, 0, 255).astype(np.uint8), transform


def main():
    config = load_config()
    crs, mock = config["crs"]["processing"], config["mock"]
    raw = ROOT / config["paths"]["raw"]
    raw.mkdir(parents=True, exist_ok=True)
    scenario = build_scenario(config)
    rng = np.random.default_rng(SEED + 1)

    # GIS 건물 폴리곤과 대장 속성. 두 파일은 PNU로 연결한다.
    pnu_by_cell, buildings, register = {}, [], []
    for footprint, props, cell in scenario["ledger"]:
        main_no, sub_no = (int(v) for v in props["address"].split()[-1].split("-"))
        pnu = make_pnu(main_no, sub_no)
        pnu_by_cell[cell] = pnu
        buildings.append({"pnu": pnu, "bld_id": props["id"], "geometry": footprint})
        register.append(
            {
                "pnu": pnu,
                "address": props["address"],
                "building_area": round(footprint.area, 1),
                "gross_floor_area": props["gross_floor_area"],
                "use": props["use"],
                "approval_date": props["approval_date"],
            }
        )

    # 필지: 건물이 있는 칸마다 하나. 대장에 없는 건물의 필지에도 PNU를 준다.
    x0, y0, cell_w, cell_h = scenario["grid"]
    parcels, new_count = [], 0
    for _, _, cell in scenario["actual"]:
        if cell not in pnu_by_cell:
            new_count += 1
            pnu_by_cell[cell] = make_pnu(900 + new_count, 0)
        c, r = cell
        parcel = box(x0 + c * cell_w, y0 + r * cell_h, x0 + (c + 1) * cell_w, y0 + (r + 1) * cell_h)
        parcels.append({"pnu": pnu_by_cell[cell], "jimok": "대", "geometry": parcel.buffer(-1, join_style="mitre")})
    assert len(set(pnu_by_cell.values())) == len(pnu_by_cell), "PNU 중복"

    # 영상 속 건물은 폴리곤에 비해 조금 어긋나게 그린다.
    dx, dy = mock["image_offset_m"]
    jitter = mock["image_jitter_m"]
    truth = [
        {
            "ledger_id": ledger_id,
            "geometry": translate(
                geom, dx + rng.uniform(-jitter, jitter), dy + rng.uniform(-jitter, jitter)
            ),
        }
        for geom, ledger_id, _ in scenario["actual"]
    ]
    image, transform = render_image(config, scenario, [t["geometry"] for t in truth])

    with rasterio.open(
        raw / "aerial.tif", "w", driver="GTiff", height=image.shape[0], width=image.shape[1],
        count=3, dtype="uint8", crs=crs, transform=transform, compress="deflate", tiled=True,
    ) as dst:
        dst.write(image.transpose(2, 0, 1))
        dst.update_tags(MOCK="true", IMAGE_DATE=mock["image_date"])

    gpd.GeoDataFrame(buildings, crs=crs).to_crs("EPSG:4326").to_file(
        raw / "gis_buildings.geojson", driver="GeoJSON"
    )
    gpd.GeoDataFrame(parcels, crs=crs).to_file(raw / "parcels.gpkg", driver="GPKG")
    gpd.GeoDataFrame(truth, crs=crs).to_file(raw / "truth_buildings.gpkg", driver="GPKG")

    with open(raw / "building_register.csv", "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(register[0]))
        writer.writeheader()
        writer.writerows(register)

    metadata = {
        "mock": True,
        "crs": crs,
        **{k: mock[k] for k in ("pixel_size_m", "image_offset_m", "image_jitter_m", "image_date", "ledger_date")},
    }
    (raw / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"영상 {image.shape[1]}x{image.shape[0]}px, 건물 {len(buildings)}동, 대장 {len(register)}건, "
        f"필지 {len(parcels)}개, 영상 속 건물 {len(truth)}동 -> {raw}"
    )


if __name__ == "__main__":
    main()
