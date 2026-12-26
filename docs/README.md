# 연구 및 실행 문서

## 처음 살펴볼 문서
| 문서 | 내용 |
|---|---|
| [연구 설계](research.md) | 연구 질문, 비교군, 통계 검정 |
| [데이터](dataset.md) | 데이터 출처, 모집단, 학습/평가, 피해 정의 |
| [실험 결과](experiments.md) | 복합 조건과 단일 조건, 기존 비교 실험 |
| [모델 선택](model-selection.md) | 동일 표본에서 AUC·상위 집단 선별 및 신뢰구간 |
| [교란 민감도](robustness.md) | 피해 기준, 지역·연면적 층화 |
| [알고리즘 비용](deployment-benchmark.md) | 동일 입력·출력 PCY/LSH 및 단순 대안 |
| [무작위 대조군](permutation.md) | 1,000회 조건부 순열 및 전체 규칙 채택 검증 |
| [연도별 안정성](temporal-stability.md) | 과거 학습, 다음 해 검증을 네 차례 반복 |
| [해석 한계](limitations.md) | 검증되지 않은 주장과 배포 한계 |

## 실행 및 평가
| 문서 | 내용 |
|---|---|
| [실행·재현](reproduction.md) | 원천 데이터 다운로드, 분석 재생성, 로컬 및 외부 API |
| [지도 적용](service.md) | 지도 입력, 순위와 산정 보류, 실제 GIS/건축HUB |
| [GIS 코드 대응 범위 제한 평가](gis-scope-evaluation.md) | 입력 충족 표본과 숫자 코드 대응 대리 표본 비교 |
| [Solar Agent](agent.md) | 도구 선택, 검증된 근거, 질문 평가 |
| [별도 Solar 비교](solar-peer-benchmark.md) | 고정 20문항, 로컬 기준선 및 실제 API 평가 방법 |
| [연구 검증 화면](../verification.html) | 연구 질문·판정 기준·결과·근거를 보이는 독립 HTML |
| [검증 기록](verification.md) | 버전별 테스트·브라우저·라이브 연결 범위 |
| [제출 전 검토](final-review.md) | 연구·실행의 강점과 남은 제약 |
| [변경 내역](../CHANGES.md) | 원팀 제출본 대비 개선 사항 |

## 파일 역할

- `server.py`, `verify_all.py`, `verify_live.py`, `ask.py`, `prepare_data.py`는 루트 실행 진입점.
- `analysis/`: 복합 조건 검정, 모형 학습, 유사 사례 색인, 비용 및 민감도 실험.
- `web/`: 지도 클라이언트, Agent, API, 설정, HTML 생성. `index.html`은 서버용 템플릿이고 `demo.html`, `patterns.html`, `verification.html`은 루트에서 독립적으로 열 수 있다.
- `results/`: 집계, 모델 프로필, 유사 사례, 실험·Agent 검증 JSON. 실행에 필요하거나 결과의 재현성을 증명하므로 유지한다.
- `tests/`: Python 단위 및 통합 테스트, Node 모의 DOM. 루트 `node test_ui.js`는 호환 실행 명령.
- `baseline/`: 팀 제출 자료와 비교용 실험 및 현재 분석에서도 사용하는 원본 처리 함수. `reference.json`은 최초 제출 기록, `data/validation_report.json`은 재실행 기록으로 동일해도 검증 근거로 유지한다. 현재 결과는 `results/`로 구분한다.

파일 개편 전 버전은 [4bcb71a](https://github.com/seenos/fire-damage-analysis/tree/4bcb71a2bf1a8ef6627cf58cb32e920250665de9)에서 확인할 수 있다. 기존 루트의 연구용 실행 명령 대신 [새 재현 절차](reproduction.md)의 `python -m analysis.…` 또는 `python -m web.…` 명령을 사용한다.
