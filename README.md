# 화재 피해 패턴 분석 지도 | Fire Damage Analysis

**어떤 건물에서 화재 피해가 더 컸을까?**

**오석일조 · 2026년 2학기 빅데이터개론 01팀 | 개인 개선본**

소방청 화재 기록을 분석해 두 건물 특성이 함께 나타날 때 피해가 얼마나 달랐는지 비교합니다. 지도에서 과거 화재 내 피해 상대 순위와 유사 사례를 확인하고, Upstage Solar Agent에 분석 근거를 질문할 수 있습니다. [최초 팀 제출본](https://github.com/minkipper/apriori-solar-fire-mining/tree/fd54d2215133e922f3a9c29fac060acfb4765203/final)을 바탕으로 통계·모형·서비스의 검증을 개선했습니다.

> 이 프로젝트는 **이미 발생한 화재의 피해를 분석**합니다. 개별 건물의 화재 발생 확률, 인과관계 또는 실제 사고 예방 효과를 추정하지 않습니다.

**[지도 체험 파일 다운로드](https://github.com/seenos/fire-damage-analysis/raw/refs/heads/main/demo.html)** · [분석 결과 화면](patterns.html) · [연구 검증 화면](verification.html) · [개선 내역](CHANGES.md) · [상세 문서](docs/README.md)

![오프라인 지도 실행 화면: 가상 건물 선택 및 과거 화재 피해 상대 순위](docs/images/demo-map.png)

*2026-12-25 저장소 구조 정리 전의 실제 가상 지도 실행 화면입니다(현재와 동일한 화면 구성). 위치와 건물 속성은 예시이며, 비교 통계는 실제 소방청 화재 자료에서 계산했습니다.*

## 1. 바로 실행하기

- **설치·API 키 없이:** `demo.html`을 다운로드해 브라우저에서 열고 건물을 선택합니다. `patterns.html`에서는 조합별 비교 통계를, `verification.html`에서는 질문별 검증 결과와 한계를 확인할 수 있습니다.
- **로컬 서비스:** 저장소를 내려받아 루트에서 `python server.py --open`을 실행합니다(Python 3.11 또는 3.12). 기본 지도는 원천 데이터와 API 키 없이 동작하며 종료는 Ctrl+C입니다.

실제 장소·건물 도형 검색(VWorld), 건축HUB 및 Solar 연동은 선택 사항입니다. `.env.example`을 `.env`로 복사해 본인 키를 입력하세요. 실제 키는 GitHub에 올리지 않습니다. GIS와 건축HUB의 동일 건물 식별자가 확인되지 않으면 참고 정보만 제공하며 점수는 변경하지 않습니다. [API 설정 및 실행 자세히 보기](docs/reproduction.md#실제-외부-api-별도-검증).

## 2. 기존 프로젝트에서 무엇을 개선했나?

| 문제 | 개선 |
|---|---|
| 장소 기준 표본에 건축·구조물 외 화재가 포함됨 | 화재 유형 기준으로 148,338건 선정 |
| 분석에 실제 소방대 도착 시간, 지도에는 추정 시간 사용 | 지도에서 확인 가능한 네 건물 특성으로 제한 |
| 피해 결과를 사용해 후보를 선택한 뒤 같은 자료로 검정 | 피해를 보지 않고 PCY 후보를 생성하고, 두 단일 조건 비교 및 Bonferroni 보정 |
| 높은 AUC가 실제 점검 대상 선별 개선을 보장하지 않음 | 동일 표본에서 AUC와 상위 10% 피해 비율을 함께 비교 |
| 건물 매칭 및 Agent의 근거가 불확실할 수 있음 | 미확인 속성 산정 보류, 고유 ID 확인, 검증된 근거만 표시 |

## 3. 분석 방법과 결과

2020–2025년 전체 화재 230,071건 중 건축·구조물 화재 148,338건을 분석했습니다. **2020–2023년 99,473건**으로 후보와 모형을 정하고, **2024–2025년 48,865건**으로 평가했습니다. 대형 재산피해는 학습 기간 전체 화재 피해액의 95백분위수인 3,549만 2천 원 이상으로 정의합니다.

1. **PCY:** 학습 지지도 0.5% 이상인 건물 특성 쌍을 탐색합니다.
2. **Fisher 검정 + Bonferroni:** 두 조건이 함께 있는 집단을 각각 한 조건만 있는 집단과 비교하고, 72쌍·2개 피해 목표를 보정합니다.
3. **시간 분할 검증:** 같은 기준으로 평가 기간을 다시 검정합니다. 재산피해 4쌍은 재현, 인명피해 1쌍은 재현 기준 미통과했습니다.
4. **Logistic Regression 및 대안 비교:** 전체 순위(AUC)와 상위 집단 선별(Precision@10%)을 구분합니다.
5. **MinHash·LSH와 Solar:** 사전 계산된 유사 사례 유형과 검증된 비교 통계를 지도에서 제공합니다.

대표 발견: **철골조 산업시설의 대형 재산피해 비율은 27.19%**로, 철골조 비산업시설(15.81%)과 비철골조 산업시설(16.63%)보다 높았습니다. 모두 이미 발생한 2024–2025년 화재 중 분류 가능한 사건이 분모입니다.

| 검증 항목 | 핵심 결과 |
|---|---|
| 전체 건축·구조물 화재 평가 표본 | 재산피해 주효과 → 복합 회귀 AUC 0.7415 → 0.7495 |
| 지도 산정 가능 평가 표본 32,372건 | 재산피해 AUC 0.7537 → 0.7585, 인명피해 주효과 AUC 0.5969 |
| 지도 상위 10% 선별 | 재산피해 25.30% → 25.12%; 개선 근거 없음. 추가 모형 비교에서도 확실한 우위 없음 |
| 교란 민감도 | 저층×공장시설과 공장시설 단독의 차이는 지역·연면적·연도 등 층화 후 사라짐 |
| 실제 입력 PCY·LSH | PCY는 후보 61.90% 감소, 그러나 직접 집계가 더 빠름. 배포 LSH는 114개 질의에서 전수 검색 상위 예시와 일치, 정확 프로필 조회 방법이 더 빠름 |
| 무작위 대조군 | 연도·시도 내 피해 표지를 함께 섞은 1,000회에서 실제 4쌍 이상 재현 0회. 조건부 대조 실험이며 인과효과·독립 검증 아님 |
| 연도별 재현 | 네 차례 모두 재현된 재산피해 조합은 철골조×산업시설 1쌍; 다른 조합은 일부 연도만 통과 |
| Solar Agent | 기존 로컬·모의 회귀 30/30. 별도 20문항은 규칙 수정 전 12개에서 수정 후 19개 통과, 범위 오류 2건에서 0건으로 감소. 별도 실측에서 Solar 호출 대상 11건 중 8건 채택, 3건 로컬 대체. 수정 후 대체된 3건만 재검사해 모두 Solar 응답으로 통과. 동일 문항 재사용으로 새 질문 성능과 Solar 우위는 미검증 |

[실험 결과](docs/experiments.md) · [모델 선택](docs/model-selection.md) · [교란 민감도](docs/robustness.md) · [알고리즘 비교](docs/deployment-benchmark.md) · [무작위 대조](docs/permutation.md) · [연도별 재현](docs/temporal-stability.md) · [별도 Agent 평가](docs/solar-peer-benchmark.md)

지도에서 **검증**을 열면 산정을 보류한 원인을 확인할 수 있습니다. 조치원역 주변 한 구역에서는 938동 중 146동(15.6%)만 산정할 수 있었습니다. [보류 792동의 원인과 분류 한계](docs/verification.md#coverage)

## 4. 재현과 검증

Windows PowerShell (가상환경 활성화나 관리자 권한 불필요):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe verify_all.py
```

Linux/macOS: `python3 -m venv .venv`, `source .venv/bin/activate`, `python -m pip install -r requirements.txt`, `python verify_all.py`. Windows 및 Linux에서 실행을 검증했으며 macOS는 미검증입니다.

**91개 자동 테스트 + 실제 로컬 HTTP 검사.** Node.js가 설치되어 있으면 `node test_ui.js`로 오프라인·지도 모의 DOM 검사도 실행할 수 있습니다. 원천 데이터 해시 확인 및 분석 재생성은 [재현 절차](docs/reproduction.md), 라이브 API 결과는 [검증 기록](docs/verification.md)을 참고하세요.

## 5. 저장소 구조

```text
README.md / CHANGES.md    프로젝트 소개 및 개선 이력
requirements.txt         분석·검증 의존성
server.py / verify_all.py 서비스 실행·오프라인 검증
demo.html / patterns.html / verification.html 설치 없는 지도·분석·검증 결과
benchmarks/              고정 Agent 질의·정답표
analysis/                분석, 모형, 유사 검색, 벤치마크
web/                     UI, Agent, 외부 API, HTML 생성기
results/                 집계·평가·모형·검증 결과 JSON
tests/                   자동 테스트 및 모의 UI 검사
docs/                    연구 설계, 결과, 실행·재현 가이드
baseline/                원본 비교 실험과 재사용 분석 코드
```

[파일별 역할과 문서 목차](docs/README.md) · [결과 JSON](results/)

## 6. 한계 및 출처

비화재 건물·노출 기간 자료가 없고 이미 확인한 평가 기간을 재사용했습니다. 지도 모형은 산정 가능 과거 화재에 한해 평가했으며 인명피해 순위는 탐색용입니다. 건물 단위 실제 GIS·건축HUB 연결과 독립적인 Solar 질의 정확도는 미확인입니다. [상세 한계](docs/limitations.md).

원 프로젝트는 오석일조 팀이 개발했으며 [원본 커밋 이력](https://github.com/minkipper/apriori-solar-fire-mining/commits/fd54d22/)을 보존합니다. 소방청 화재 자료는 원본 제출 커밋의 압축본을 해시 검증해 사용합니다([데이터 출처 및 정의](docs/dataset.md)). 이 저장소는 원본 전처리·PCY·LSH·검증 코드를 재사용하고, 생성형 AI를 코드 검토·실험·문서 작성에 활용했습니다. 원본 코드·공공데이터의 재배포 조건은 각 권리자와 출처의 이용 조건을 따릅니다. 별도 오픈소스 라이선스를 부여한 것은 아닙니다.
