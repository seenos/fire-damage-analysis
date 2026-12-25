# 실행과 재현

Python 3.11.9에서 실행했다. 아래 명령은 저장소 루트 기준이다. Windows PowerShell에서 가상환경을 활성화하지 않아도 된다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r baseline/requirements.txt
.\.venv\Scripts\python.exe -m unittest -v test_analysis
.\.venv\Scripts\python.exe baseline/verify.py -v
```

두 테스트 묶음은 각각 4개와 7개다. 저장된 결과를 확인하므로 원천 데이터 없이도 실행된다. 아래 명령의 python은 위 가상환경의 Python을 사용한다.

## 주 실험 다시 실행

```powershell
.\.venv\Scripts\python.exe prepare_data.py
.\.venv\Scripts\python.exe analyze.py
.\.venv\Scripts\python.exe build_view.py
.\.venv\Scripts\python.exe -m unittest -v test_analysis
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
