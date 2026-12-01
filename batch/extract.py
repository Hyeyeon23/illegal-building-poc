"""항공영상에서 건물 폴리곤을 추출한다.

타일별 예측 -> 확률 지도 이어 붙이기 -> 폴리곤 변환 -> 노이즈 제거 -> 단순화

타일 확률을 한 장으로 이어 붙인 뒤 폴리곤으로 바꾸므로 타일 경계에 걸친 건물도 하나로 나온다.
현재 예측기는 모의(mock)이며 실제 모델이 아니다.

실행: python batch/extract.py
출력: data/processed/detected_buildings.geojson (처리 좌표계)
"""

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize, shapes
from rasterio.windows import Window
from shapely.geometry import shape

from make_mock import ROOT, load_config
from mock_predictor import MockPredictor


def tile_offsets(length, tile, overlap):
    """길이를 겹침이 있는 타일 시작 위치로 나눈다. 마지막 타일은 끝에 맞춘다."""
    if not 0 <= overlap < tile:
        raise ValueError("overlap_px는 0 이상이고 tile_px보다 작아야 합니다.")
    if length <= tile:
        return [0]
    offsets = list(range(0, length - tile, tile - overlap))
    return offsets + [length - tile]


def predict_mosaic(src, predictor, tile, overlap):
    """타일별로 예측하고, 겹치는 곳은 큰 값을 택해 한 장으로 만든다."""
    mosaic = np.zeros((src.height, src.width), dtype=np.float32)
    count = 0
    for row in tile_offsets(src.height, tile, overlap):
        for col in tile_offsets(src.width, tile, overlap):
            window = Window(col, row, min(tile, src.width), min(tile, src.height))
            probability = predictor.predict(src.read(window=window), src.window_transform(window))
            target = mosaic[row : row + probability.shape[0], col : col + probability.shape[1]]
            np.maximum(target, probability, out=target)
            count += 1
    return mosaic, count


def to_polygons(probability, transform, threshold, min_area, tolerance):
    """확률 지도를 폴리곤으로 바꾸고, 각 폴리곤의 평균 확률을 신뢰도로 붙인다."""
    mask = (probability >= threshold).astype(np.uint8)
    raw = [
        shape(geom)
        for geom, _ in shapes(mask, mask=mask.astype(bool), transform=transform, connectivity=4)
    ]
    kept = [g for g in raw if g.area >= min_area]
    if not kept:
        return [], [], len(raw)

    labels = rasterize(
        [(g, i + 1) for i, g in enumerate(kept)],
        out_shape=probability.shape,
        transform=transform,
        dtype="int32",
    ).ravel()
    sums = np.bincount(labels, weights=probability.ravel(), minlength=len(kept) + 1)[1:]
    pixels = np.bincount(labels, minlength=len(kept) + 1)[1:]

    polygons = [g.simplify(tolerance, preserve_topology=True) for g in kept]
    return polygons, (sums / pixels).tolist(), len(raw) - len(kept)


def main():
    config = load_config()
    settings = config["extract"]
    if settings["predictor"] != "mock":
        raise ValueError(f"지원하지 않는 예측기입니다: {settings['predictor']} (현재 mock만 가능)")
    raw = ROOT / config["paths"]["raw"]
    processed = ROOT / config["paths"]["processed"]
    processed.mkdir(parents=True, exist_ok=True)

    with rasterio.open(raw / "aerial.tif") as src:
        predictor = MockPredictor(raw / "truth_buildings.gpkg", config["mock_extract"], src.bounds)
        probability, tiles = predict_mosaic(
            src, predictor, settings["tile_px"], settings["overlap_px"]
        )
        transform, crs = src.transform, src.crs

    polygons, confidences, removed = to_polygons(
        probability, transform, settings["threshold"], settings["min_area_m2"], settings["simplify_m"]
    )
    if not polygons:
        raise RuntimeError("추출된 건물이 없습니다. 설정값을 확인하세요.")

    detected = gpd.GeoDataFrame(
        {
            "confidence": np.round(confidences, 3),
            "area_m2": [round(g.area, 1) for g in polygons],
            "source": predictor.name,
        },
        geometry=polygons,
        crs=crs,
    )
    # 북쪽에서 남쪽, 서쪽에서 동쪽 순으로 번호를 붙인다.
    order = np.lexsort((detected.centroid.x, -detected.centroid.y))
    detected = detected.iloc[order].reset_index(drop=True)
    detected.insert(0, "id", [f"D-{i + 1:03d}" for i in range(len(detected))])

    out = processed / "detected_buildings.geojson"
    detected.to_file(out, driver="GeoJSON")
    print(
        f"[{predictor.name}] 타일 {tiles}개, 건물 {len(detected)}개 추출, "
        f"작은 조각 {removed}개 제거 -> {out}"
    )


if __name__ == "__main__":
    main()
