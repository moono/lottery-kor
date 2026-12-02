# 로또 6/45 초기 데이터

한 회차를 한 행으로 저장한 당첨번호·당첨금·판매 데이터입니다. 최신 수집 범위와 시각은 `metadata.json`을 기준으로 확인합니다.

## 파일

| 파일 | 내용 |
| --- | --- |
| `lotto_draws.csv` | 엑셀·pandas용 통합 데이터. UTF-8 BOM, 헤더 포함 |
| `lotto_draws.json` | CSV와 같은 열을 가진 객체 배열. UTF-8 |
| `raw/lotto_data.json` | 금액·판매 정보의 출처 JSON 응답 원본 |
| `raw/project_l.json` | 번호와 날짜를 대조한 출처 JSON 응답 원본 |
| `metadata.json` | 출처 URL, 수집 시각, SHA-256, 검증 결과, 결측 항목 |

## 열과 단위

| 열 | 의미 |
| --- | --- |
| `draw_no` | 회차. 고유 키 |
| `draw_date` | 한국 기준 추첨일, `YYYY-MM-DD` |
| `number_1` ~ `number_6` | 오름차순 당첨번호. 실제 공 추첨 순서가 아님 |
| `bonus_number` | 보너스 번호 |
| `sales_amount_krw` | 회차 전체 판매금액, 원 단위 정수 |
| `game_price_krw` | 판매량 계산에 적용한 1게임 가격, 원 |
| `sold_games_derived` | 판매금액 ÷ 당시 게임 가격으로 계산한 판매 게임 수 |
| `rank_1_winners` ~ `rank_5_winners` | 등위별 당첨 게임 수. 서로 다른 사람 수가 아님 |
| `rank_1_prize_krw` ~ `rank_5_prize_krw` | 등위별 1게임당 세전 당첨금, 원 단위 정수 |
| `rank_1_auto_winners` | 자동 선택 1등 당첨 게임 수 |
| `rank_1_semi_auto_winners` | 반자동 선택 1등 당첨 게임 수 |
| `rank_1_manual_winners` | 수동 선택 1등 당첨 게임 수 |

판매 게임 수는 원본에서 직접 제공한 수량이 아닌 파생값입니다. 구매자 수나 종이 복권 장수가 아닙니다. [정부의 가격 변경 발표](https://m.korea.kr/news/policyNewsView.do?newsId=60009911)의 2004년 8월 1일 인하를 기준으로 1~87회는 2,000원, 88회(2004년 8월 7일)부터는 1,000원을 적용합니다. 모든 회차에서 판매금액이 해당 가격으로 나누어떨어지는지 검사합니다.

## 출처와 검증 범위

- 주 자료: [papaya5rhw1984/lotto-data](https://github.com/papaya5rhw1984/lotto-data), [전체 JSON](https://papaya5rhw1984.github.io/lotto-data/all.json).
- 번호 대조 자료: [youngeun9100/project-l-data](https://github.com/youngeun9100/project-l-data), [전체 JSON](https://raw.githubusercontent.com/youngeun9100/project-l-data/main/data/winning_numbers.json).
- 공식 기준: [동행복권 추첨결과](https://www.dhlottery.co.kr/lt645/result).

두 공개 저장소는 동행복권과 별개의 비공식 자료입니다. 전체 회차의 날짜·당첨번호·보너스를 서로 비교하고, 회차 연속성, 주간 추첨일, 번호 범위·중복, 금액 자료형을 검증합니다. 두 저장소의 수집 경로가 독립적인지는 확인하지 않았으므로, 서로 일치해도 공식 원본의 정확성을 보증하지 않습니다.

금액·판매 데이터는 주 자료 한 곳에서 가져왔으며 공식 원본이나 별도 금액 자료와 대조하지 않았습니다. 조사 당시 공식 사이트 직접 요청은 HTTP 503으로 실패했습니다. 출처별 다운로드 완료 시각과 원본 해시는 `metadata.json`에 기록합니다.

원본에서 누락된 값은 **JSON `null`, CSV 빈칸**으로 보존합니다. 당첨자가 없다는 의미의 `0`으로 임의 변경하지 않습니다. 초기 스냅샷에는 일부 등위의 당첨금·당첨 게임 수가 함께 비어 있고, 자동·반자동·수동 구분 역시 빈 항목이 있습니다. 정확한 회차·등위와 열별 결측 수는 `metadata.json`에 기록되어 있습니다.

등위별 당첨금에 고정 금액을 일괄 적용하지 않고 당시 원본 값을 보존합니다. CSV를 읽을 때는 금액과 수량을 nullable 정수형으로 다루는 것을 권장합니다.

## 다시 수집하기

정기 갱신은 `python3 scripts/update_lotto_data.py`를 사용합니다. 통계 재생성까지 검증한 뒤 반영하고 동일 자료는 다시 쓰지 않습니다. 출처 일정과 실패 처리, GitHub Actions 및 Docker 운영 방법은 [갱신 안내](../docs/data-updates.md)에 있습니다. 아래 명령은 초기 적재 도구입니다.

프로젝트 루트에서 Python 3 표준 라이브러리만으로 실행합니다.

```sh
python3 scripts/bootstrap_lotto_data.py
```

두 출처를 다시 내려받고 검증한 뒤 위 데이터 파일들을 교체합니다. 다운로드나 검증이 실패하면 기존 스냅샷을 교체하지 않습니다. 두 출처의 최신 회차가 다르면 실패하므로 같은 회차까지 갱신된 뒤 재실행해야 합니다.
