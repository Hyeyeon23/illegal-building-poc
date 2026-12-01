# 불법 건축물 탐지 웹 POC

항공영상에서 추출한 건물 윤곽을 공공 건물 데이터와 비교해 의심 지점을 지도에 표시한다.
알고리즘은 판정하지 않는다. 최종 판단은 담당자가 한다.

데이터는 모두 **가짜**라 지도 위의 실제 건물과 맞지 않는다.

배포 주소: <https://illegal-building-poc.vercel.app> (`main`에 푸시하면 자동 배포)

모바일 화면: <https://illegal-building-poc.vercel.app/mobile.html> (로컬은 <http://localhost:8000/mobile.html>)

## 로컬에서 확인하기 (Windows)

프로젝트 폴더에서 실행한다. Python 3.11 이상이 필요하다.

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python batch\make_mock.py
.venv\Scripts\python -m http.server 8000 --directory web
```

브라우저에서 <http://localhost:8000> 을 연다. 서버를 끄려면 `Ctrl+C`를 누른다.

- `web/index.html`을 더블클릭해서 열면 브라우저가 데이터 파일을 읽지 못한다. 반드시 위 서버로 연다.
- 지도 라이브러리, 배경 지도, 글꼴을 인터넷에서 받아오므로 인터넷 연결이 필요하다.

## 데이터 처리 (가짜 데이터)

위의 가상환경을 만든 뒤 실행한다. API 키는 필요 없다.

```powershell
.venv\Scripts\python batch\collect.py
.venv\Scripts\python batch\preprocess.py
```

- `collect.py`는 `data/raw/`에 가짜 영상과 건물·대장·지적 데이터를 만든다.
- `preprocess.py`는 좌표계를 EPSG:5186으로 맞추고 PNU로 연결해 `data/processed/`에 저장하며, `docs/overlay_check.png`를 만든다.
- 데이터 구성은 [docs/data_sources.md](docs/data_sources.md)를 본다.

## 건물 추출 (모의)

데이터 처리 다음에 실행한다.

```powershell
.venv\Scripts\python batch\extract.py
.venv\Scripts\python batch\eval_extract.py
```

- 현재 예측기는 **모의**다. 정답 윤곽에 오류를 섞어 결과를 만들며, 실제 모델이 아니다.
- 결과는 `data/processed/detected_buildings.geojson`, 평가는 `data/processed/eval_extract.json`에 저장한다.
- 실제 영상의 라벨링 방법은 [docs/labeling.md](docs/labeling.md)를 본다.

## 폴더

| 경로 | 내용 |
|---|---|
| `batch/` | 데이터 처리 스크립트 |
| `config.yaml` | 데모 지역, 임계값, 좌표계 |
| `data/` | 중간 데이터 (git 제외) |
| `web/` | 정적 웹 |
| `docs/` | 진행 기록 |
