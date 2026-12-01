# 진행 기록

## 단계 체크리스트
- [x] Step 0 — 프로젝트 셋업
- [x] Step 1 — 목업 데이터로 웹 뼈대 만들기
- [ ] Step 2 — 실제 데이터 수집·전처리
- [ ] Step 3 — 건물 윤곽 추출 모델 선정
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
