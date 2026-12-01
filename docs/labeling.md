# 정답 라벨링 방법 (제안)

실제 항공영상으로 전환할 때 추출 모델을 평가하기 위한 절차다.
지금의 가짜 데이터는 `data/raw/truth_buildings.gpkg`가 정답이라 라벨링이 필요 없다.

## 준비
- 도구: QGIS
- 배경: 평가할 항공영상
- 레이어 2개, 좌표계는 EPSG:5186
  - `data/labels/eval_area.gpkg`: 평가 영역 폴리곤
  - `data/labels/truth.gpkg`: 건물 정답 폴리곤

`data/raw/`에 두면 git에서 제외되고 다시 생성할 때 섞일 수 있으므로 `data/labels/`에 둔다.

## 절차
1. 건물이 30~50개 들어가는 평가 영역을 2~3곳 그린다. 밀집 주거지, 큰 건물, 나무에 가린 곳처럼 조건이 다른 곳을 고른다.
2. 영역 안에 중심이 있는 **모든 건물**을 그린다. 하나라도 빠지면 정상 검출이 가짜 검출로 계산된다.
3. 지붕 외곽선을 그린다. 그림자는 제외한다.
4. 맞붙은 건물은 지붕이 구분되면 나눠 그린다.
5. 컨테이너, 비닐하우스, 옥상 구조물을 건물로 볼지 먼저 정하고 같은 기준을 적용한다.
6. 가능하면 다른 사람이 일부를 다시 그려 두 라벨의 IoU를 확인한다. 사람끼리의 차이가 모델 평가의 상한이 된다.

## 평가
```powershell
.venv\Scripts\python batch\eval_extract.py --truth data\labels\truth.gpkg --area data\labels\eval_area.gpkg
```

## 지표
| 항목 | 뜻 |
|---|---|
| `area_iou` | 건물 구분 없이 전체 면적의 겹침 비율 |
| `mean_iou_all_truth` | 정답 건물별 IoU 평균. 놓친 건물은 0 |
| `mean_iou_matched` | 짝지어진 건물만의 IoU 평균 |
| `precision`, `recall` | IoU 0.5 이상을 맞춘 것으로 본 정밀도와 재현율 |

목표(초안) 0.7은 `area_iou`와 `mean_iou_all_truth`에 적용하기를 권장한다.
`mean_iou_matched`는 놓친 건물이 빠져 실제보다 좋게 보인다.
