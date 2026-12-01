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
.venv\Scripts\python -m http.server 8000 --directory web
```

브라우저에서 <http://localhost:8000> 을 연다. 서버를 끄려면 `Ctrl+C`를 누른다.

- `web/index.html`을 더블클릭해서 열면 브라우저가 데이터 파일을 읽지 못한다. 반드시 위 서버로 연다.
- 지도 라이브러리, 배경 지도, 글꼴을 인터넷에서 받아오므로 인터넷 연결이 필요하다.

## 데이터 처리 (가짜 데이터)

위의 가상환경을 만든 뒤 실행한다. API 키는 필요 없다. 한 번에 실행하면 `web/data/`까지 갱신된다.

```powershell
.venv\Scripts\python batch\run_all.py
```

| 순서 | 스크립트 | 하는 일 |
|---|---|---|
| 1 | `collect.py` | `data/raw/`에 가짜 영상과 건물·대장·지적 데이터 생성 |
| 2 | `preprocess.py` | 좌표계를 EPSG:5186으로 통일, PNU 연결, `docs/overlay_check.png` 생성 |
| 3 | `extract.py` | 건물 윤곽 추출 (**모의**, 실제 모델 아님) |
| 4 | `eval_extract.py` | 추출 결과의 IoU 평가 |
| 5 | `match.py` | 대장과 비교해 의심 지점 생성, `web/data/`로 내보내기 |

- 중간 결과와 보고서는 `data/processed/`에 저장한다.
- `make_mock.py`는 화면 개발용 목업이다. 실행하면 위 결과를 덮어쓴다.
- 문서: [데이터 구성](docs/data_sources.md), [대조와 점수](docs/matching.md), [라벨링 방법](docs/labeling.md)

## 폴더

| 경로 | 내용 |
|---|---|
| `batch/` | 데이터 처리 스크립트 |
| `config.yaml` | 데모 지역, 임계값, 좌표계 |
| `data/` | 중간 데이터 (git 제외) |
| `web/` | 정적 웹 |
| `docs/` | 진행 기록 |
