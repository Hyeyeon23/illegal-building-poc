"""추출 건물과 대장 건물을 비교해 의심 지점을 만들고 웹 데이터로 내보낸다.

판정이 아니라 추천이다. 최종 판단은 담당자가 한다.

연결
  대장 폴리곤을 BUFFER_M만큼 넓힌 영역에 추출 면적의 MIN_OVERLAP 이상이 들어오면 후보.
  후보가 여러 동이면 가장 많이 겹치는 동 하나에 연결한다.

분류
  new_building  후보가 없는 추출 건물
  expansion     (한 대장 건물에 연결된 추출 면적 합) / (대장 바닥 면적) > AREA_RATIO_THRESHOLD
                면적은 넓히기 전의 값을 쓴다. 연면적은 쓰지 않는다.

점수 (0~1)
  점수 = 신뢰도 x (0.5 + 0.5 x 변화 정도)
  변화 정도: 신축 = 1, 증축 = min(면적 비율 - 1, 1)
  신뢰도: 추출 신뢰도. 여러 조각이면 면적 가중 평균

실행: python batch/match.py
출력
  web/data/suspects.geojson, web/data/ledger_buildings.geojson (EPSG:4326)
  data/processed/match_report.json
"""

import json

import geopandas as gpd
import pandas as pd
from pyproj import Transformer
from shapely.ops import unary_union

from make_mock import ROOT, feature, load_config, write_geojson

LEDGER_FIELDS = ["id", "address", "gross_floor_area", "use", "approval_date"]


def assign(ledger, detected, buffer_m, min_overlap):
    """추출 건물마다 연결할 대장 건물의 위치를 정한다. 없으면 None."""
    buffered = ledger.geometry.buffer(buffer_m)
    index = buffered.sindex
    assigned, multiple = [], []
    for row in detected.itertuples():
        overlaps = {
            int(i): row.geometry.intersection(buffered.iloc[i]).area
            for i in index.query(row.geometry, predicate="intersects")
        }
        candidates = {i: a for i, a in overlaps.items() if a / row.geometry.area >= min_overlap}
        assigned.append(max(candidates, key=candidates.get) if candidates else None)
        if len(candidates) > 1:
            multiple.append(row.id)
    return assigned, multiple


def score(confidence, severity):
    return confidence * (0.5 + 0.5 * min(max(severity, 0.0), 1.0))


def find_suspects(ledger, detected, settings):
    assigned, multiple = assign(ledger, detected, settings["buffer_m"], settings["min_overlap"])
    suspects, ratios = [], {}

    groups = {}
    for position, target in enumerate(assigned):
        if target is None:
            row = detected.iloc[position]
            suspects.append(
                {
                    "type": "new_building",
                    "score": score(row.confidence, 1.0),
                    "detected_area": round(row.geometry.area, 1),
                    "ledger_area": None,
                    "area_ratio": None,
                    "ledger_id": None,
                    "geometry": row.geometry,
                }
            )
        else:
            groups.setdefault(target, []).append(position)

    for target, positions in sorted(groups.items()):
        parts = detected.iloc[positions]
        geometry = unary_union(list(parts.geometry))
        building = ledger.iloc[target]
        ratio = geometry.area / building.geometry.area
        ratios[building.id] = round(ratio, 3)
        if ratio <= settings["AREA_RATIO_THRESHOLD"]:
            continue
        confidence = float((parts.confidence * parts.area).sum() / parts.area.sum())
        detected_area = round(geometry.area, 1)
        ledger_area = round(building.geometry.area, 1)
        suspects.append(
            {
                "type": "expansion",
                "score": score(confidence, ratio - 1),
                "detected_area": detected_area,
                "ledger_area": ledger_area,
                "area_ratio": round(detected_area / ledger_area, 3),
                "ledger_id": building.id,
                "geometry": geometry,
            }
        )

    # 점수가 높은 순. 같으면 북서쪽부터.
    suspects.sort(
        key=lambda s: (-s["score"], -s["geometry"].centroid.y, s["geometry"].centroid.x)
    )
    for i, suspect in enumerate(suspects):
        suspect["id"] = f"S-{i + 1:03d}"
        suspect["score"] = round(float(suspect["score"]), 2)

    unmatched_ledger = [ledger.iloc[i].id for i in range(len(ledger)) if i not in groups]
    return suspects, {"ratios": ratios, "multiple": multiple, "ledger_without_detection": unmatched_ledger}


def compare_with_truth(suspects, ledger, truth, threshold):
    """가짜 데이터 전용: 정답에서 의심 지점이어야 하는 곳과 비교한다."""
    area_of = {row.id: row.geometry.area for row in ledger.itertuples()}
    expected = []
    for row in truth.itertuples():
        if pd.isna(row.ledger_id):
            expected.append(("new_building", row.geometry))
        elif row.geometry.area / area_of[row.ledger_id] > threshold:
            expected.append(("expansion", row.geometry))

    found, correct, wrong = set(), [], []
    for suspect in suspects:
        hit = next(
            (
                i
                for i, (kind, geom) in enumerate(expected)
                if i not in found
                and kind == suspect["type"]
                and geom.intersection(suspect["geometry"]).area / geom.union(suspect["geometry"]).area >= 0.5
            ),
            None,
        )
        if hit is None:
            wrong.append(suspect["id"])
        else:
            found.add(hit)
            correct.append(suspect["id"])

    return {
        "expected": len(expected),
        "correct": len(correct),
        "false_positives": wrong,
        "missed": [
            {"type": kind, "x": round(geom.centroid.x, 1), "y": round(geom.centroid.y, 1)}
            for i, (kind, geom) in enumerate(expected)
            if i not in found
        ],
    }


def clean(value):
    """빈 값은 null로, numpy 값은 파이썬 값으로 바꾼다."""
    if value is None or pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def main():
    config = load_config()
    settings = config["matching"]
    crs, web_crs = config["crs"]["processing"], config["crs"]["web"]
    raw = ROOT / config["paths"]["raw"]
    processed = ROOT / config["paths"]["processed"]
    out = ROOT / config["paths"]["web_data"]

    ledger = gpd.read_file(processed / "ledger_buildings.gpkg").to_crs(crs)
    ledger = ledger.sort_values("id").reset_index(drop=True)
    detected = gpd.read_file(processed / "detected_buildings.geojson").to_crs(crs)
    if ledger.empty or detected.empty:
        raise ValueError("대장 건물 또는 추출 건물이 없습니다. 앞 단계를 먼저 실행하세요.")

    suspects, details = find_suspects(ledger, detected, settings)
    # 가짜 원천 데이터나 모의 추출이 하나라도 섞이면 화면에 '목업 데이터'를 표시한다.
    metadata_path = raw / "metadata.json"
    mock_raw = metadata_path.exists() and json.loads(metadata_path.read_text(encoding="utf-8")).get("mock")
    mock = bool(mock_raw or (detected["source"] == "mock").any())

    to_web = Transformer.from_crs(crs, web_crs, always_xy=True)
    order = ["id", "type", "score", "detected_area", "ledger_area", "area_ratio", "ledger_id"]
    write_geojson(
        out / "suspects.geojson",
        [feature(s["geometry"], {k: s[k] for k in order}, to_web) for s in suspects],
        mock=mock,
    )
    write_geojson(
        out / "ledger_buildings.geojson",
        [
            feature(row.geometry, {k: clean(getattr(row, k)) for k in LEDGER_FIELDS}, to_web)
            for row in ledger.itertuples()
        ],
        mock=mock,
    )

    by_type = {t: sum(s["type"] == t for s in suspects) for t in ("new_building", "expansion")}
    normal = {
        k: v for k, v in details["ratios"].items() if v <= settings["AREA_RATIO_THRESHOLD"]
    }
    truth_path = raw / "truth_buildings.gpkg"
    report = {
        "mock": mock,
        "settings": settings,
        "ledger_buildings": len(ledger),
        "detected_buildings": len(detected),
        "suspects": len(suspects),
        "by_type": by_type,
        "detections_touching_multiple_ledgers": details["multiple"],
        "ledger_without_detection": details["ledger_without_detection"],
        "max_ratio_not_suspected": max(normal.values(), default=None),
        "min_ratio_suspected": min(
            (s["area_ratio"] for s in suspects if s["area_ratio"]), default=None
        ),
        "truth_comparison": compare_with_truth(
            suspects, ledger, gpd.read_file(truth_path), settings["AREA_RATIO_THRESHOLD"]
        )
        if truth_path.exists()
        else None,
    }
    processed.mkdir(parents=True, exist_ok=True)
    (processed / "match_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
