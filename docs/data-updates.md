# 주간 데이터 갱신

## 확인한 출처 일정

2026-12-02에 각 저장소의 공개 GitHub Actions 설정을 확인했습니다. 아래는 **한국 시간(Asia/Seoul)**이며, 실제 완료 시각이 보장되는 것은 아닙니다.

| 자료 | 제공자 정기 실행 | 제공자 보강 재시도 | 이 프로젝트 수집 |
| --- | --- | --- | --- |
| 번호·당첨금·판매액: `papaya5rhw1984/lotto-data` | 토요일 22:00 | 일요일 10:00 | 일요일 22:15 / 월요일 10:15 |
| 번호·날짜 대조: `youngeun9100/project-l-data` | 토요일 21:30 | 일요일 09:30 | 일요일 22:15 / 월요일 10:15 |

근거: [lotto-data 워크플로](https://github.com/papaya5rhw1984/lotto-data/blob/main/.github/workflows/update.yml), [project-l-data 워크플로](https://github.com/youngeun9100/project-l-data/blob/main/.github/workflows/update-lotto.yml).

두 자료를 반드시 대조하므로 늦게 갱신되는 출처를 기준으로 **24시간 + 15분**을 기다린 후 함께 가져옵니다. 앞선 출처에는 24시간 + 45분이 됩니다. `lotto-data`의 목요일 일정은 연금복권을 위한 일정이므로 로또 주간 수집 기준에서 제외합니다. 화요일 10:15에는 지연 복구용으로 한 번 더 재시도합니다. 업스트림 일정이 바뀌면 이 문서와 `.github/workflows/update-data.yml`, 호스트 cron을 함께 수정하세요.

공휴일은 `holidays==0.110` 규칙과 공식 자료로 검토한 2002~2027년 달력이고, 선거는 검증된 전국 단위 선거 목록입니다. 두 자료에는 주간 발표 시각이 없습니다. 법정·임시 공휴일 또는 선거 발표는 비정기이므로 임의로 “발표 다음 날” 수집된다고 간주하지 않습니다. 변경 발표를 확인한 뒤 `requirements-events.txt`, `scripts/generate_kr_event_calendar.py`, `data/events/elections.csv`를 검토·갱신하고 달력을 재생성하세요. 주간 루틴은 달력·선거 파일의 해시 변경도 감지해 통계를 재생성하며, 달력의 마지막 연도를 넘기면 오류로 중단합니다. [공휴일 라이브러리](https://holidays.readthedocs.io/en/latest/auto_gen_docs/south_korea/), [선거 실시현황](https://www.index.go.kr/unity/potal/main/EachDtlPageDetail.do?idx_cd=1747).

## 실행과 보존 정책

```sh
python3 scripts/update_lotto_data.py --report /tmp/lottery-update.json
```

- 두 출처를 병렬 다운로드하며 네트워크/JSON 오류는 최대 3회 시도합니다.
- 회차 연속성, 추첨일, 번호·보너스 일치, 금액 자료형, 판매량 계산을 검사합니다.
- 출처 간 회차 차이, 과거 회차 삭제, 이미 지난 추첨의 누락, 미래 추첨, 기존 당첨번호 변경은 실패로 처리합니다. 양쪽이 함께 뒤처져도 성공으로 표시하지 않습니다.
- 과거 금액 정정은 허용하며 통계도 다시 만듭니다. 누락된 금액은 `null`로 유지합니다.
- 임시 폴더에서 월별·행사별 JSON/CSV까지 재생성하고 검증한 뒤 파일별로 교체합니다. 다운로드·검증 실패 시 기존 파일을 유지하고, 교체 중 일반적인 I/O 오류가 나면 이미 교체한 파일도 복구합니다. 여러 파일을 하나의 원자적 트랜잭션으로 교체하는 방식은 아니므로 반영 도중 서버를 수동 재시작하지 마세요.
- 동일 데이터 재실행은 파일이나 수집 시각을 바꾸지 않습니다. 실행 결과는 표준 출력과 `--report`에 남고, 데이터 출처 메타데이터는 실제 내용이 바뀔 때 갱신됩니다.
- 최근 1년 기준일은 새 데이터/달력이 반영되는 날의 한국 날짜입니다. `--as-of YYYY-MM-DD`는 재현용입니다.
- 같은 체크아웃에서 겹치는 실행은 파일 잠금으로 순차 처리합니다.

`data/analysis/event_statistics_validation.json`과 `outputs/`는 초기 분석 당시의 검증·시각화 기록입니다. 주간 루틴이 이 과거 기록을 다시 생성하지는 않습니다. 웹앱은 갱신된 `event_statistics.json`을 사용합니다.

## GitHub Actions

`.github/workflows/update-data.yml`을 기본 브랜치에 올리면 위 시간에 자동 실행됩니다. UTC cron은 `15 13 * * 0`, `15 1 * * 1`, `15 1 * * 2`입니다. Actions 탭의 **Update lottery data → Run workflow**로 수동 실행할 수도 있습니다.

새 데이터는 검증 후 봇 커밋으로 저장합니다. 저장소 정책에서 `GITHUB_TOKEN`의 contents 쓰기와 기본 브랜치 push를 허용해야 합니다. 보호 브랜치가 직접 push를 막으면 게시 단계가 실패하며 강제 push하지 않습니다. 변경 사항이 없으면 커밋·배포를 생략합니다.

저장소 변수 `ENABLE_PAGES=true`이면 데이터 커밋 후 Pages 배포 워크플로를 직접 호출합니다. `GITHUB_TOKEN`으로 만든 push는 다른 push 워크플로를 실행하지 않기 때문에 이 연결이 필요합니다. 배포는 갱신된 커밋 SHA를 사용합니다.

GitHub 일정은 부하에 따라 지연되거나 누락될 수 있고 공개 저장소는 60일간 활동이 없으면 schedule이 비활성화될 수 있습니다. 실패한 실행은 Actions에서 확인하고 재실행하세요. [GitHub schedule 설명](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

## 현재 원격 Docker 서버

GitHub Actions의 데이터 변경은 별도 원격 서버의 체크아웃까지 자동 전달하지 않습니다. 서버 자체에서 수집할 때는 아래 래퍼를 사용합니다. Python 3.10 이상과 Docker Compose가 필요합니다.

```sh
bash scripts/update_data_and_restart.sh
```

검증을 통과한 데이터가 마지막으로 재시작한 스냅샷과 다를 때 `web`을 재시작하고 healthy 상태를 확인합니다. 첫 실행도 한 번 재시작하며, 재시작 실패 시 다음 실행에서 다시 시도합니다. 상태는 Git에서 제외된 `.cache/`에 저장합니다. 호스트 파일은 갱신하지만 Git 커밋이나 push는 하지 않습니다. 나중에 원격 변경을 pull할 때 로컬 `data/` 변경과 충돌할 수 있으므로 서버 수집과 Git pull 중 데이터 동기화 방식을 정해서 운영하세요.

UTC로 실행하는 호스트의 사용자 crontab 예시입니다. 프로젝트 절대 경로를 실제 경로로 바꿉니다. `crontab -e`로 기존 항목을 보존하면서 추가하세요.

```cron
15 13 * * 0 /bin/bash /mnt/data_ssd/git-repos/lottery-kor/scripts/update_data_and_restart.sh >> /tmp/lottery-kor-update.log 2>&1
15 1 * * 1,2 /bin/bash /mnt/data_ssd/git-repos/lottery-kor/scripts/update_data_and_restart.sh >> /tmp/lottery-kor-update.log 2>&1
```

호스트 시간대가 KST라면 각각 `15 22 * * 0`, `15 10 * * 1,2`를 사용합니다. cron은 브라우저 시간대가 아닌 **호스트 시간대**를 사용합니다. `crontab -l`과 `/tmp/lottery-kor-update.log`로 확인합니다.
