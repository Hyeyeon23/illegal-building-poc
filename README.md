# 불법 건축물 탐지 웹 POC

항공영상에서 추출한 건물 윤곽을 공공 건물 데이터와 비교해 의심 지점을 지도에 표시한다.
알고리즘은 판정하지 않는다. 최종 판단은 담당자가 한다.

현재 단계의 데이터는 **목업(가짜)** 이라 지도 위의 실제 건물과 맞지 않는다.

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

## 폴더

| 경로 | 내용 |
|---|---|
| `batch/` | 데이터 처리 스크립트 |
| `config.yaml` | 데모 지역, 임계값, 좌표계 |
| `data/` | 중간 데이터 (git 제외) |
| `web/` | 정적 웹 |
| `docs/` | 진행 기록 |
