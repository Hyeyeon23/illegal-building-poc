"""data/raw/의 데이터를 처리 좌표계로 맞추고, 건물 폴리곤과 대장 속성을 PNU로 연결한다.

실행: python batch/preprocess.py

출력
- data/processed/ledger_buildings.gpkg
- data/processed/parcels.gpkg
- data/processed/preprocess_report.json
- docs/overlay_check.png   위: 전체 영상, 아래: 확대 3곳. 노란 선이 건물 폴리곤
"""

import json
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from pyproj import CRS
from rasterio.errors import NotGeoreferencedWarning
from rasterio.features import rasterize

from make_mock import ROOT, load_config

OUTLINE_COLOR = (255, 230, 0)
CROP_PX, ZOOM = 168, 2


def join_register(buildings, register):
    for name, table in (("건물 폴리곤", buildings), ("대장", register)):
        bad = ~table["pnu"].str.fullmatch(r"\d{19}", na=False)
        if bad.any():
            raise ValueError(f"{name}에 19자리가 아닌 PNU가 {bad.sum()}건 있습니다.")
        # 실제 데이터는 한 필지에 여러 동이 있을 수 있다. 그때는 동 단위 키가 필요하다.
        if table["pnu"].duplicated().any():
            raise ValueError(f"{name}에 중복 PNU가 있어 1:1로 연결할 수 없습니다.")

    merged = buildings.merge(register, on="pnu", how="left", indicator=True, validate="1:1")
    merged["has_register"] = merged.pop("_merge") == "both"
    unused = set(register["pnu"]) - set(buildings["pnu"])
    return merged, sorted(unused)


def draw_overlay(image_path, buildings, out_path):
    with rasterio.open(image_path) as src:
        image = src.read().transpose(1, 2, 0).copy()
        transform = src.transform

    outline = rasterize(
        [(g.boundary.buffer(0.25), 1) for g in buildings.geometry],
        out_shape=image.shape[:2],
        transform=transform,
    )
    image[outline == 1] = OUTLINE_COLOR

    # 아래쪽 확대 칸: ID 순서대로 앞의 건물 3동
    crops = []
    for geom in buildings.sort_values("id").geometry.iloc[:3]:
        col, row = (int(v) for v in ~transform * (geom.centroid.x, geom.centroid.y))
        top = min(max(row - CROP_PX // 2, 0), image.shape[0] - CROP_PX)
        left = min(max(col - CROP_PX // 2, 0), image.shape[1] - CROP_PX)
        crop = image[top : top + CROP_PX, left : left + CROP_PX]
        crops.append(crop.repeat(ZOOM, axis=0).repeat(ZOOM, axis=1))
    detail = np.concatenate(crops, axis=1)

    # 전체 영상은 절반 크기로 줄인다. 2x2 칸 중 하나라도 선이면 칠해 선이 끊기지 않게 한다.
    overview = image[::2, ::2].copy()
    height, width = overview.shape[:2]
    padded = np.pad(outline, ((0, height * 2 - outline.shape[0]), (0, width * 2 - outline.shape[1])))
    overview[padded.reshape(height, 2, width, 2).max(axis=(1, 3)) == 1] = OUTLINE_COLOR

    width = max(overview.shape[1], detail.shape[1])
    gap = 8
    canvas = np.full((overview.shape[0] + gap + detail.shape[0], width, 3), 255, dtype=np.uint8)
    canvas[: overview.shape[0], : overview.shape[1]] = overview
    canvas[overview.shape[0] + gap :, : detail.shape[1]] = detail

    out_path.parent.mkdir(parents=True, exist_ok=True)
    # PNG는 확인용 그림이라 좌표 정보를 넣지 않는다.
    with rasterio.Env(GDAL_PAM_ENABLED=False), warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with rasterio.open(
            out_path, "w", driver="PNG", height=canvas.shape[0], width=canvas.shape[1],
            count=3, dtype="uint8",
        ) as dst:
            dst.write(canvas.transpose(2, 0, 1))


def measure_offset(truth_path, buildings):
    """가짜 데이터 전용: 정답 윤곽과 비교해 폴리곤의 위치 오차를 잰다.

    면적이 같은(바뀌지 않은) 건물만 비교한다. 실제 데이터에는 정답 파일이 없다.
    """
    truth = gpd.read_file(truth_path).dropna(subset=["ledger_id"]).set_index("ledger_id")
    shifts = []
    for row in buildings.itertuples():
        actual = truth.geometry.get(row.id)
        if actual is None or abs(actual.area / row.geometry.area - 1) > 0.01:
            continue
        shifts.append(
            (actual.centroid.x - row.geometry.centroid.x, actual.centroid.y - row.geometry.centroid.y)
        )
    if not shifts:
        return None
    shifts = np.array(shifts)
    distance = np.hypot(shifts[:, 0], shifts[:, 1])
    return {
        "compared_buildings": len(shifts),
        "mean_dx_m": round(float(shifts[:, 0].mean()), 3),
        "mean_dy_m": round(float(shifts[:, 1].mean()), 3),
        "mean_distance_m": round(float(distance.mean()), 3),
        "max_distance_m": round(float(distance.max()), 3),
    }


def main():
    config = load_config()
    crs = config["crs"]["processing"]
    raw = ROOT / config["paths"]["raw"]
    processed = ROOT / config["paths"]["processed"]
    processed.mkdir(parents=True, exist_ok=True)

    with rasterio.open(raw / "aerial.tif") as src:
        if CRS.from_user_input(src.crs) != CRS.from_user_input(crs):
            raise ValueError(f"영상 좌표계가 {crs}가 아닙니다: {src.crs}. 재투영이 필요합니다.")

    buildings = gpd.read_file(raw / "gis_buildings.geojson")
    source_crs = buildings.crs.to_string()
    buildings = buildings.to_crs(crs)
    buildings["geometry"] = buildings.geometry.make_valid()
    register = pd.read_csv(raw / "building_register.csv", dtype={"pnu": str}, encoding="utf-8-sig")

    merged, unused = join_register(buildings, register)
    merged = merged.rename(columns={"bld_id": "id"})
    merged["polygon_area"] = merged.geometry.area.round(1)
    merged.to_file(processed / "ledger_buildings.gpkg", driver="GPKG")

    parcels = gpd.read_file(raw / "parcels.gpkg").to_crs(crs)
    parcels.to_file(processed / "parcels.gpkg", driver="GPKG")
    parcel_of = parcels.set_index("pnu").geometry
    outside = [
        row.id
        for row in merged.itertuples()
        if row.pnu not in parcel_of.index or not row.geometry.within(parcel_of[row.pnu])
    ]

    draw_overlay(raw / "aerial.tif", merged, ROOT / "docs" / "overlay_check.png")

    truth_path = raw / "truth_buildings.gpkg"
    area_gap = (merged["polygon_area"] - merged["building_area"]).abs()
    report = {
        "buildings_source_crs": source_crs,
        "processing_crs": crs,
        "buildings": len(merged),
        "joined_with_register": int(merged["has_register"].sum()),
        "buildings_without_register": merged.loc[~merged["has_register"], "id"].tolist(),
        "register_without_building": unused,
        "buildings_outside_own_parcel": outside,
        "max_area_gap_m2": round(float(area_gap.max()), 2),
        "alignment_offset": measure_offset(truth_path, merged) if truth_path.exists() else None,
    }
    (processed / "preprocess_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
