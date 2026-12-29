# 실행과 재현

Windows Python 3.11.9와 Linux Python 3.12.16에서 실행했다. 아래 명령은 저장소 루트 기준이다. Windows PowerShell에서 가상환경을 활성화하지 않아도 된다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify_all.py
```

134개 자동 테스트(분석·선택·민감도·알고리즘·서비스·Agent 등 127개와 기존 기준선 7개) 및 실제 로컬 HTTP 요청을 검증한다. Node.js가 없으면 오프라인 비교 테스트 2개를 생략하여 전체 검증 상태는 PARTIAL로 표시한다. 검증 실행기는 자식 Python에 UTF-8 모드를 지정하고 Node 결과는 UTF-8로 디코딩한다. 12월 29일 직전 수정본은 한국어 Windows 실기기에서 자동·로컬 HTTP·Node·Chrome 회귀 검사 및 CP949 CLI 출력 검사를 수행했다. 최신 질문·입력 보완은 Linux 및 CP949 출력 모의 환경에서 검사했으며 최신 Windows 실기기와 외부 API 재실측은 미실행이다. 보유 키가 있어도 오프라인 점검 중 실제 외부 API는 호출하지 않는다. 저장된 결과를 확인하므로 원천 데이터 없이도 실행된다. 아래 명령의 python은 위 가상환경의 Python을 사용한다.

Windows 로그를 파일로 저장할 때도 검증기와 선택·안정성·민감도·Solar 비교 CLI는 UTF-8로 출력하도록 고정했다. Windows에서 다른 분석 명령까지 일관되게 실행하려면 PowerShell에서 `$env:PYTHONUTF8 = "1"`을 지정할 수 있다.

Linux/macOS에서는 다음처럼 가상환경을 활성화한 뒤 같은 명령을 사용할 수 있다. macOS 자체는 직접 검증하지 않았다.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python verify_all.py
```

## 주 실험 다시 실행

```powershell
.\.venv\Scripts\python.exe prepare_data.py
.\.venv\Scripts\python.exe -m analysis.analyze
.\.venv\Scripts\python.exe -m web.build_view
.\.venv\Scripts\python.exe -m unittest -v tests.test_analysis tests.test_service
```

첫 명령은 최초 제출 커밋에서 6개년 자료를 내려받아 해시를 확인한다. 네트워크가 제한되면 [원본 폴더](https://github.com/minkipper/apriori-solar-fire-mining/tree/fd54d2215133e922f3a9c29fac060acfb4765203/final/data)의 소방청_화재현황_2020_2025.csv.gz를 baseline/data에 그대로 저장한다. 압축은 풀지 않는다.

`results/results.json`과 `patterns.html`이 다시 생성된다. 재산은 후보 72개 중 학습 4개, 평가 4개, 두 해 방향 유지 4개다. 인명은 각각 1개, 0개, 0개다.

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
python -m web.evaluate_agent
```

[선택적 Solar 연결](agent.md)은 환경 변수와 명시적인 활성화가 필요하다.

## 지도 결과 재생성

위의 의존성 설치와 prepare_data.py, analysis/analyze.py, web/build_view.py 실행 후 같은 환경에서 진행한다.

```bash
python -m analysis.train
python -m analysis.train_supplement
python -m analysis.cases
python -m analysis.cost
python -m web.evaluate_agent
python -m web.offline
python -m unittest -v tests.test_analysis tests.test_service tests.test_lsh_service tests.test_integration
python baseline/verify.py -v
```

`analysis/train.py`는 `results/evaluation.json`과 `results/profiles.json`, `analysis/cases.py`는 `results/matches.json`, `analysis/cost.py`는 `results/cost.json`, `web/offline.py`는 `demo.html`을 생성한다. [지도 실험 해석](service.md)을 참고한다. 서버는 결과를 시작 시 읽으므로 재생성한 후 다시 시작한다.

## 선택 사항 · 실제 건물 도형

전북 AL_D010_52_20261109의 .shp, .dbf, .prj를 같은 폴더에 둔다. 아래 경로를 보유한 파일에 맞게 바꾼다.

```bash
python -m web.import_map "AL_D010_52_20261109.shp"
python -m web.offline --local
```

local-view.html을 열면 로컬 지도를 확인할 수 있다. 동일 도형과 동일 속성의 중복은 한 동으로 합치고, 중복 속성이 충돌하면 점수를 보류하며 잘못된 도형은 제외한다. DBF/SHP 레코드가 잘렸거나 레코드 레이아웃·개수가 일치하지 않으면 전체 가져오기를 보류한다. 좌표계는 EPSG:5186의 정확한 식별자를 요구하며, 격자 중심 범위는 각 축 [중심-250, 중심+250)이다. 실제 도형 파일을 사용한 재검증이 아닌 모의 DBF/SHP 회귀 검증이다. 격자를 직접 지정하려면 `python -m web.import_map` 뒤의 파일 경로 다음에 --center 161750 372750처럼 EPSG:5186 좌표를 추가한다. 실제 도형 파일은 공개하지 않는다.


## Windows 줄바꿈과 데이터 검증

저장소와 생성기는 텍스트 파일에 LF를 사용한다. 고정 시험지의 원본 데이터 해시를 대조할 때 CRLF만 LF로 정규화한다. 그 밖의 차이는 검증 실패로 처리하며 이때 기존 평가 파일을 유지한다.

## 실제 외부 API 별도 검증

`.env.example`을 `.env`로 복사하여 키를 넣는다(기존 파일이 있으면 덮어쓰지 않는다). `DATA_GO_KR_API_KEY`와 이전 별칭 `BLDG_HUB_API_KEY` 중 하나만 필요하다. `VWORLD_DOMAIN`은 발급 당시 등록한 도메인과 일치시킨다. 기상청 키는 필요하지 않다.

```powershell
python verify_live.py --query "조치원역" --solar
```

실제 네트워크를 사용하는 별도 검사다. 공공 장소 검색 결과, 건물 도형 수·산정 수, 건축HUB 필지 조회와 고유 ID 여부, 기상 자료, Solar 피해별 근거 응답을 JSON으로 출력한다. 기본 검사는 정상적인 건축HUB 응답에서 동일 필지 표제부를 한 건 이상 확인하면 API 조회 성공으로 판정한다(`status=parcel_reference`). 이는 정확한 건물 ID의 1:1 연결이나 점수 갱신을 입증하지 않으며 `exact_id=false`를 그대로 표시한다. 응답은 정상이지만 해당 필지의 표제부가 없으면 `status=no_matching_records`, 필지 확인 불가 또는 실제 API 오류도 별도로 표시하고 종료 코드 1을 반환한다. 정확한 건물 ID 연결까지 요구하려면 `--require-exact-hub`를 명시한다. 조회 실패 및 필수 키 미설정은 종료 코드 1이다. 지도 산정 수는 기존·확장 모형을 구분하여 출력한다. 키나 원본 건축물대장 응답은 출력하지 않는다. `--solar`는 최대 네 번의 실제 API 호출을 허용한다. 이 명령의 실행 결과를 오프라인 자동 검사와 구분한다.

### 실제 UI 확인 순서

1. `python server.py --open` 실행 후 가상 건물 1동 클릭: 재산 94.0백분위, 인명 51.8백분위.
2. 직접 입력에서 구조 미확인 선택: 산정 보류. 재산·인명 전환과 `순위 근거` 질의의 백분위 일치.
3. VWorld 키가 있으면 공공 장소 검색 → GIS 분석용 건물 도형 선택. 건축HUB 참고가 필요하면 도형 선택 → 건축HUB 확인. 명시적인 PNU가 없으면 선택 도형 내부 좌표의 연속지적도에서 단일 필지 후보를 조회한다. 필요시 도로명주소 건물 레이어에서도 같은 방식으로 확인할 수 있다. 필지만 일치하는 자료는 참고 후보이며 점수는 바뀌지 않는다. 데이터 누락과 실패 안내 확인.
4. Solar 사용 선택 후 같은 공개 질문: 모드가 `Solar · 근거 선택`인지 확인한다. 호출에 실패한 로컬 답변과 구분한다.

Node.js가 이미 설치된 경우 `node test_ui.js`로 오프라인 및 실지도 화면의 DOM 계약(지도 선택, 피해 모드, 기상 단위, 결측, 근거 요청 경로)을 모의 응답과 함께 검사할 수 있다. 이 검사는 실제 브라우저 렌더링 또는 인증키 검증과 구분한다.

## 재산피해 모델 선택 재검증

원천 자료와 고정 의존성을 준비하고 `python -m analysis.evaluate_selection`, `python -m unittest -v tests.test_selection`을 실행한다. 2023년 개발 검증과 2024~2025년 회고적 평가 결과를 `results/selection-evaluation.json`에 저장하며 현재 지도 모델이나 결과를 변경하지 않는다. [실험 설계와 채택 판단](model-selection.md)을 참조한다.

## 교란 민감도 및 실제 데이터 알고리즘 비용 비교

원천 자료를 준비한 후 `python -X utf8 -m analysis.evaluate_robustness`, `python -m web.build_view`, `python -m web.evaluate_agent`, `python -m web.offline`, `python -m unittest -v tests.test_robustness`, `python -m analysis.benchmark_deployment`, `python -m unittest -v tests.test_deployment_benchmark`를 실행한다. 계산 시간은 환경에 따라 달라지므로 동일 결과 여부와 7회 중앙값 등 측정 조건을 확인한다. [민감도](robustness.md) · [배포 비용](deployment-benchmark.md).

## 전체 개선본 재현 순서

고정 의존성을 설치한 가상환경에서 아래 명령을 순서대로 실행한다. 시간 측정 파일은 기기에 따라 달라진다. 기존 결과를 비교하려면 별도 복제본에서 실행한다.

```bash
python prepare_data.py
python -m analysis.analyze
python -m analysis.train
python -m analysis.train_supplement
python -m analysis.cases
python -m analysis.evaluate_selection
python -m analysis.evaluate_gis_scope
python -X utf8 -m analysis.evaluate_robustness
python -m web.build_view
python -m web.evaluate_agent
python -m analysis.evaluate_permutation
python -m analysis.evaluate_stability
python -m web.benchmark_solar_peer
python -m analysis.cost
python -m analysis.benchmark_deployment
python -m web.build_verification
python -m web.offline
python verify_all.py
node test_ui.js # 선택: Node.js 설치 시
```


## 별도 검증 화면과 Agent 비교

`verification.html`을 브라우저에서 직접 열거나 지도에서 검증 → 전체 연구 검증과 근거 보기를 선택한다. 기존 결과와 무작위 대조군, 연도별 안정성, 별도 Agent 벤치마크를 같이 표시한다.

```bash
python -m analysis.evaluate_permutation
python -m analysis.evaluate_stability
python -m web.benchmark_solar_peer
python -m web.build_verification
python -m web.offline
```

위 통계 실험은 원천 자료가 필요하다. Agent 기본 테스트는 저장된 자료만 사용하며 키나 외부 호출이 필요 없다. 이전 실측 계약의 결과 solar-peer-benchmark.json과 정답표는 보존하며 변경된 사례 근거의 로컬 회귀도 보존한다. 위 명령은 기존 보고서를 덮지 않고 현재 정답표 대조 결과를 출력한다. **실제 Solar 비교는 별도 승인 및 키가 필요하며 최초 기준선 실행에서 미실행**이다. [실제 비교 명령과 비용 제한](solar-peer-benchmark.md)을 참조한다. 기본 재현 명령은 실제 API를 부르지 않는다.

확장 모형은 python -m analysis.train_supplement로 results/supplement.json을 재생성한다. python -m unittest tests.test_supplement는 저장된 조치원역 코드 조합을 다시 계산한다. 모형을 재생성한 뒤 python -m web.offline을 실행하고 서버를 다시 시작한다.


GIS 범주 제한 평가는 원천 자료와 의존성 준비 후 `python -m analysis.evaluate_gis_scope`로 재현하며 기존 모형 파일을 덮어쓰지 않는다. 선택 사항인 실제 브라우저 모의 응답 검사는 Python Playwright 및 Chromium을 별도로 설치한 환경에서 `python tests/browser_map_regression.py`로 수행한다. 외부 키와 실제 API는 사용하지 않는다.
