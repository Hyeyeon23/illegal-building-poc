# 진행 기록

## 단계 체크리스트
- [x] Step 0 — 프로젝트 셋업
- [x] Step 1 — 목업 데이터로 웹 뼈대 만들기
- [x] Step 2 — 실제 데이터 수집·전처리
- [x] Step 3 — 건물 윤곽 추출 모델 선정
- [ ] Step 4 — 대조·점수화
- [ ] Step 5 — 웹 완성 (항공영상, 리뷰, 내보내기)
- [ ] Step 6 — 평가·정리

## Step 0 — 프로젝트 셋업 (2026-12-01)

### 한 일
- `CLAUDE.md` 작성 (프롬프트 문서의 [A] 항목)
- 폴더 생성: `batch/`, `data/raw/`, `data/processed/`, `web/data/`, `docs/` (빈 폴더는 `.gitkeep`)
- `requirements.txt`, `.gitignore`, `.env.example`, `config.yaml` 작성
- 가상환경 `.venv` 생성 후 패키지 설치

### 확인 방법
Git Bash 기준:
```
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pip check
```
- 설치 종료 코드 0, `pip check` 이상 없음
- `config.yaml` 파싱 확인. 임시 bbox의 EPSG:5186 크기는 약 503m x 499m
- 주요 버전: Python 3.12.10, geopandas 1.2.0, rasterio 1.5.2 (GDAL 3.12.2)

### 남은 이슈
- 데모 지역 미정. `config.yaml`의 지역명과 bbox는 임시값 (`bbox_is_placeholder: true`). Step 2 전에 확정 필요
- 보유한 항공영상·건물 데이터 여부 미확인
- NVIDIA GPU 없음 (Intel Iris Xe). Step 3 모델 후보는 CPU 추론 기준으로 비교
- 판정 규칙의 "대장 면적" 정의 필요 (Step 4 전). 연면적은 윤곽 면적과 비교할 수 없으므로 건축면적 또는 GIS 폴리곤 면적을 권장
- `.venv`의 기반 Python이 `Documents/ChatGPT/.python-runtime`에 있음. 이 폴더가 삭제·변경되면 가상환경을 다시 만들어야 함
- git 저장소는 초기화하지 않음

## Step 1 — 목업 데이터 웹 뼈대 (2026-12-01)

### 한 일
- `batch/make_mock.py`: 대장 건물 30개, 의심 지점 10개(신축 5, 증축 5) 생성. 시드 42 고정
- `web/index.html`, `web/app.js`, `web/style.css`: 목록(점수 내림차순, 유형 필터), Leaflet 지도(OSM), 상세 카드, 하단 고지 문구
- `doodlepad-DESIGN.md` 적용. 한글 글꼴(Gaegu, Gowun Dodum)과 본문 글자색을 보완하고, 작은 파랑 글자는 `#1D4ED8` 사용
- `README.md`에 로컬 확인 방법 작성
- `requirements.txt`의 shapely 하한을 2.1로 변경

### 데이터 스키마
- 대장: `id`, `address`, `gross_floor_area`, `use`, `approval_date`
- 의심 지점: `id`, `type`, `score`, `detected_area`, `ledger_area`, `area_ratio`, `ledger_id`
  - `detected_geometry`는 GeoJSON `geometry` 필드에 저장
  - `ledger_area`는 대장 폴리곤의 바닥 면적(연면적 아님). 신축 의심은 대장 항목이 `null`
- 파일 최상위에 `"mock": true`가 있으면 화면에 "목업 데이터" 표시

### 확인 방법
```
.venv/Scripts/python batch/make_mock.py
.venv/Scripts/python -m http.server 8000 --directory web
```
확인한 결과 (Edge 헤드리스, 1440px와 400px 폭)
- 목록 10건이 점수 내림차순. 필터는 전체 10, 신축 5, 증축 5
- 모든 행에서 상세 카드가 열리고, 선택한 윤곽이 지도 안에 보이며 카드에 가려지지 않음
- 필터 해제, 닫기 버튼, 지도 윤곽 클릭 동작
- 콘솔 오류·경고 없음, 실패한 요청 없음, 가로 넘침 없음

### 남은 이슈
- 임시 bbox가 창경궁·서울대병원 일대라 가짜 건물이 녹지와 도로 위에 놓임. Step 2 전에 데모 지역 확정 필요
- 점수는 임의 값. 계산식은 Step 4에서 정함
- 지도 라이브러리, 배경 타일, 글꼴은 인터넷 연결 필요

## Step 2 — 데이터 수집·전처리, 가짜 데이터 (2026-12-01)

### 계획과 달라진 점
- 실제 데이터 대신 가짜 데이터를 사용. 출처 조사와 API 키 대기는 생략하고 `docs/data_sources.md`에 구성을 기록

### 한 일
- `batch/make_mock.py`: 건물 배치 생성을 `build_scenario()`로 분리 (웹 데이터는 변하지 않음)
- `batch/collect.py`: 가짜 영상, GIS 건물, 대장, 필지, 정답 윤곽 생성
- `batch/preprocess.py`: EPSG:5186 통일, PNU 연결, `docs/overlay_check.png` 생성
- `config.yaml`에 `mock` 설정 추가
- 작업 규칙 추가: Step이 끝날 때마다 `main` 커밋·푸시와 Vercel 배포 확인

### 확인 방법
```
.venv/Scripts/python batch/collect.py
.venv/Scripts/python batch/preprocess.py
```
확인한 결과
- 건물 30동 모두 대장과 연결 (누락 0), 모두 자기 필지 안
- 정합 오차: 평균 0.50m (동 +0.39m, 북 -0.31m), 최대 0.70m. 바뀌지 않은 25동 기준
- `overlay_check.png`에서 폴리곤이 영상 속 건물과 맞음. 윤곽이 없는 5동은 대장에 없는 신축
- 웹 의심 지점 10곳이 영상 속 건물과 대응 (IoU 0.91~0.95)
- 다시 실행해도 영상, 대장 CSV, 확인 이미지가 동일

### 정합 오차 원인과 보정
- 원인: 가짜 데이터에 일부러 넣은 값(동 0.4m, 남 0.3m, 건물별 ±0.15m)
- 보정: 별도 이동 보정 없이 Step 4의 1m 버퍼로 흡수

### 남은 이슈
- 가짜 데이터라 실제 데이터의 정합 품질은 검증되지 않음
- Step 3: 사전학습 모델은 실제 항공영상용이라 그린 영상에서는 성능과 IoU가 의미 없음. 모의 추출과 실제 영상 샘플 중 선택 필요
- 임시 bbox 유지

## Step 3 — 건물 윤곽 추출, 모의 (2026-12-01)

### 계획과 달라진 점
- 모델 후보 비교와 선정은 하지 않음. 실제 모델 대신 모의 예측을 사용하기로 결정

### 한 일
- `batch/mock_predictor.py`: 정답 윤곽에 오류를 섞어 확률 지도 생성
- `batch/extract.py`: 타일(512px, 겹침 64px) 예측, 이어 붙이기, 폴리곤 변환, 20㎡ 미만 제거, 단순화
- `batch/eval_extract.py`: IoU, 정밀도, 재현율 계산. 평가 영역 지정 가능
- `docs/labeling.md`: 실제 영상용 라벨링 방법 제안

### 확인 방법
```
.venv/Scripts/python batch/extract.py
.venv/Scripts/python batch/eval_extract.py
```

### IoU 결과 (모의 — 모델 성능 아님)
| 항목 | 값 |
|---|---|
| 전체 면적 IoU | 0.914 |
| 정답 건물별 평균 IoU (놓침 0점) | 0.925 |
| 짝지어진 건물 평균 / 최소 IoU | 0.952 / 0.900 |
| 정밀도 / 재현율 | 0.944 / 0.971 |
| 정답 / 추출 / 놓침 / 가짜 검출 | 35 / 36 / 1 / 2 |

목표 0.7을 넘지만, 정답에 넣은 오류의 크기를 보여줄 뿐 모델 성능을 뜻하지 않는다.

확인한 결과
- 타일 크기를 바꿔도(256, 777, 4096px) 확률 지도가 동일
- 다시 실행해도 같은 파일
- 추출 폴리곤 36개 모두 유효하고 서로 겹치지 않음

### 남은 이슈
- 실제 모델 미선정. 실제 영상으로 전환할 때 후보 비교 필요 (GPU 없음)
- 놓친 건물 1동은 신축(목업의 S-010)이라 Step 4에서 이 지점은 나오지 않음
- 가짜 검출 2건(D-007, D-030)은 Step 4에서 신축 의심으로 나올 것으로 예상
- 윤곽 흔들림 때문에 작은 건물은 증축이 아닌데 면적 비율이 기준(1.2)에 가까워질 수 있음. Step 4에서 확인

## 추가 작업 — 모바일 화면 (2026-12-01)

### 한 일
- `web/mobile.html`, `web/mobile.css`, `web/mobile.js` 추가. 데이터와 기본 동작은 `app.js`, `style.css`를 함께 사용
- 위에 지도, 아래에 목록. 항목을 누르면 목록 자리에 상세가 열리고 이전/다음 버튼으로 이동
- 가로 방향은 왼쪽 지도, 오른쪽 목록. 누르는 요소는 높이 44px 이상
- 기존 `index.html`은 변경하지 않음

### 확인 방법
`/mobile.html`을 연다. Edge 모바일 모드로 390×780, 320×568, 780×390에서 확인
- 필터, 상세 열기·닫기, 이전/다음 동작
- 선택한 윤곽이 지도 안에 보임. 페이지 가로·세로 넘침 없음. 콘솔 오류 없음

### 남은 이슈
- 실제 휴대폰에서는 확인하지 않음
- 휴대폰으로 `index.html`에 접속해도 자동으로 모바일 화면으로 넘어가지 않음

## 추가 작업 — 디자인 다듬기 (2026-12-01)

- 색상과 글꼴은 유지. PC와 모바일 공통
- 종이 점 배경, 제목 아래 노란 밑줄, 필터 건수, 목록의 점수 막대, 선택 행 강조, 상세 구역 구분선, 고지 문구 테두리
- 가벼운 움직임 효과 추가 (움직임 줄이기 설정에서는 끔)
- Edge에서 PC, 좁은 화면, 모바일 3개 크기의 동작과 콘솔 오류 없음 확인

## 추가 작업 — 검색 바 (2026-12-01)

- PC는 목록 위, 모바일은 제목 아래에 검색 입력 추가
- 검색 대상: ID(하이픈 생략 가능), 유형, 대장 ID, 주소, 용도. 띄어 쓴 단어는 모두 포함해야 함
- 목록, 지도 윤곽, 필터 건수에 함께 적용. Enter는 첫 번째 결과를 열기
- 신축 의심은 대장이 없어 주소·용도로는 검색되지 않음
- Edge에서 PC와 모바일 크기의 검색, 필터 조합, 콘솔 오류 없음 확인
