"""추출 결과를 정답 윤곽과 비교해 IoU를 계산한다.

실행:
  python batch/eval_extract.py
  python batch/eval_extract.py --truth data/labels/truth.gpkg --area data/labels/eval_area.gpkg

--area를 주면 그 영역 안(중심점 기준)의 건물만 평가한다. 영역 안의 건물은 모두 라벨링해야 한다.
"""

import argparse
import json

import geopandas as gpd
import numpy as np
from shapely.ops import unary_union

from make_mock import ROOT, load_config

MATCH_IOU = 0.5
TARGET_IOU = 0.7


def iou(a, b):
    union = a.union(b).area
    return a.intersection(b).area / union if union else 0.0


def match(truth, detected):
    """IoU가 큰 쌍부터 하나씩 짝짓는다. 각 건물은 한 번만 쓴다."""
    index = detected.sindex
    pairs = sorted(
        (
            (iou(t, detected.geometry.iloc[j]), i, int(j))
            for i, t in enumerate(truth.geometry)
            for j in index.query(t, predicate="intersects")
        ),
        reverse=True,
    )
    matched, used_truth, used_detected = [], set(), set()
    for score, i, j in pairs:
        if score < MATCH_IOU:
            break
        if i not in used_truth and j not in used_detected:
            matched.append((i, j, score))
            used_truth.add(i)
            used_detected.add(j)
    return matched


def evaluate(truth, detected):
    if truth.empty:
        raise ValueError("평가할 정답 건물이 없습니다.")
    matched = match(truth, detected) if not detected.empty else []
    scores = [s for _, _, s in matched]
    matched_truth = {i for i, _, _ in matched}
    matched_detected = {j for _, j, _ in matched}
    precision = len(matched) / len(detected) if len(detected) else 0.0
    recall = len(matched) / len(truth)

    def describe(table, index):
        row = table.iloc[index]
        point = row.geometry.centroid
        name = row.get("id") or row.get("ledger_id")
        return {"id": name if isinstance(name, str) else None, "x": round(point.x, 1), "y": round(point.y, 1)}

    return {
        "truth_buildings": len(truth),
        "detected_buildings": len(detected),
        "matched": len(matched),
        "missed": [describe(truth, i) for i in range(len(truth)) if i not in matched_truth],
        "false_positives": [describe(detected, j) for j in range(len(detected)) if j not in matched_detected],
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "mean_iou_matched": round(float(np.mean(scores)), 3) if scores else 0.0,
        "min_iou_matched": round(min(scores), 3) if scores else 0.0,
        # 놓친 건물을 0점으로 넣은 평균
        "mean_iou_all_truth": round(sum(scores) / len(truth), 3),
        # 건물 구분 없이 전체 면적으로 계산한 IoU
        "area_iou": round(iou(unary_union(list(truth.geometry)), unary_union(list(detected.geometry))), 3),
    }


def main():
    config = load_config()
    crs = config["crs"]["processing"]
    raw = ROOT / config["paths"]["raw"]
    processed = ROOT / config["paths"]["processed"]

    parser = argparse.ArgumentParser(description="건물 추출 결과의 IoU 평가")
    parser.add_argument("--truth", default=raw / "truth_buildings.gpkg")
    parser.add_argument("--detected", default=processed / "detected_buildings.geojson")
    parser.add_argument("--area", help="평가 영역 폴리곤 파일")
    args = parser.parse_args()

    truth = gpd.read_file(args.truth).to_crs(crs)
    detected = gpd.read_file(args.detected).to_crs(crs)
    mock = "source" in detected and (detected["source"] == "mock").any()
    if args.area:
        area = unary_union(list(gpd.read_file(args.area).to_crs(crs).geometry))
        truth = truth[truth.centroid.within(area)]
        detected = detected[detected.centroid.within(area)]

    result = {"mock": bool(mock), "match_iou": MATCH_IOU, "target_iou": TARGET_IOU}
    result.update(evaluate(truth, detected))
    processed.mkdir(parents=True, exist_ok=True)
    (processed / "eval_extract.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if mock:
        print("\n주의: 모의 추출 결과입니다. 이 수치는 모델 성능이 아닙니다.")


if __name__ == "__main__":
    main()
