# 실행과 재현

Python 3.11.9에서 실행했다. 아래 명령은 저장소 루트 기준이다. Windows PowerShell에서 가상환경을 활성화하지 않아도 된다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r baseline/requirements.txt
.\.venv\Scripts\python.exe -m unittest -v test_analysis test_service
.\.venv\Scripts\python.exe baseline/verify.py -v
```

두 테스트 묶음은 각각 17개와 7개다. 저장된 결과를 확인하므로 원천 데이터 없이도 실행된다. 아래 명령의 python은 위 가상환경의 Python을 사용한다.

## 주 실험 다시 실행

```powershell
.\.venv\Scripts\python.exe prepare_data.py
.\.venv\Scripts\python.exe analyze.py
.\.venv\Scripts\python.exe build_view.py
.\.venv\Scripts\python.exe -m unittest -v test_analysis test_service
```

첫 명령은 최초 제출 커밋에서 6개년 자료를 내려받아 해시를 확인한다. 네트워크가 제한되면 [원본 폴더](https://github.com/minkipper/apriori-solar-fire-mining/tree/fd54d2215133e922f3a9c29fac060acfb4765203/final/data)의 소방청_화재현황_2020_2025.csv.gz를 baseline/data에 그대로 저장한다. 압축은 풀지 않는다.

results.json과 patterns.html이 다시 생성된다. 재산은 후보 72개 중 학습 4개, 평가 4개, 두 해 방향 유지 4개다. 인명은 각각 1개, 0개, 0개다.

## 비교 실험 다시 실행

```powershell
$env:OPENBLAS_NUM_THREADS="1"
.\.venv\Scripts\python.exe -X utf8 baseline/scripts/validate_scores.py
.\.venv\Scripts\python.exe -X utf8 baseline/scripts/evaluate_improvements.py
.\.venv\Scripts\python.exe -X utf8 baseline/scripts/sensitivity.py
.\.venv\Scripts\python.exe -X utf8 baseline/scripts/benchmark.py
.\.venv\Scripts\python.exe -X utf8 baseline/scripts/check_lsh.py
.\.venv\Scripts\python.exe -X utf8 baseline/verify.py -v
```

기존 결과 파일을 다시 쓴다. 원본 비교값 reference.json은 유지된다. NFDS_CSV_PATH 환경 변수가 다른 파일을 가리키면 해제한 뒤 실행한다. 실행 시간은 기기마다 다르다. [각 결과 파일의 의미](experiments.md)를 참조한다.

## 지도와 Agent 실행

Python 없이 demo.html만 열어도 된다. 원천 자료와 키가 없어도 아래 명령은 저장된 결과만 사용한다.

```bash
python server.py --open
```

브라우저에서 http://127.0.0.1:8765 로 연결한다. 종료는 Ctrl+C다. 서버를 사용하지 않는 경우 다음 경로로 질문과 회귀 테스트를 실행할 수 있다.

```bash
python ask.py "순위 근거"
python ask.py "유사 사례" --target cas
python evaluate_agent.py
```

[선택적 Solar 연결](agent.md)은 환경 변수와 명시적인 활성화가 필요하다.

## 지도 결과 재생성

위의 의존성 설치와 prepare_data.py, analyze.py, build_view.py 실행 후 같은 환경에서 진행한다.

```bash
python train.py
python cases.py
python cost.py
python evaluate_agent.py
python offline.py
python -m unittest -v test_analysis test_service
python baseline/verify.py -v
```

train.py는 evaluation.json과 profiles.json, cases.py는 matches.json, cost.py는 cost.json, offline.py는 demo.html을 생성한다. [지도 실험 해석](service.md)을 참고한다. 서버는 결과를 시작 시 읽으므로 재생성한 후 다시 시작한다.

## 선택 사항 · 실제 건물 도형

전북 AL_D010_52_20261109의 .shp, .dbf, .prj를 같은 폴더에 둔다. 아래 경로를 보유한 파일에 맞게 바꾼다.

```bash
python import_map.py "AL_D010_52_20261109.shp"
python offline.py --local
```

local-view.html을 열면 로컬 지도를 확인할 수 있다. 격자를 직접 지정하려면 import_map.py 뒤의 파일 경로 다음에 --center 161750 372750처럼 EPSG:5186 좌표를 추가한다. 실제 도형 파일은 공개하지 않는다.
