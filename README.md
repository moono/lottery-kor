# lottery-kor

한국 로또 6/45 분석을 위한 프로젝트입니다.

## 주간 자동 갱신과 GitHub Pages

- 데이터 출처의 토요일 갱신에서 하루 지난 **일요일 22:15 KST**에 수집합니다. 제공자 재시도 다음 날인 월요일 10:15, 지연 복구용 화요일 10:15에도 확인합니다. 두 출처를 대조하고 월별·행사별 통계를 함께 재생성하며 실패 시 기존 데이터를 유지합니다.
- GitHub Actions가 갱신 데이터의 검증·커밋과 선택적 Pages 재배포를 처리합니다. 원격 Docker 서버용 수집·재시작 래퍼도 제공합니다. [갱신 일정·운영 안내](docs/data-updates.md)
- `python3 scripts/build_pages.py`로 API 서버가 필요 없는 정적 앱을 빌드합니다. 기존 Docker 및 Python 실행 방식은 그대로 사용할 수 있습니다. [GitHub Pages 활성화·배포 안내](docs/github-pages.md)

## Docker Compose로 실행 (원격 서버)

원격 서버의 프로젝트 폴더에서 실행합니다. Docker Engine과 `docker compose` 플러그인이 필요하며, 서버에 Python을 별도로 설치할 필요는 없습니다.

```sh
docker compose up -d --build --wait
```

클라이언트 브라우저에서 **`http://원격서버IP:8080`**으로 접속합니다. 기본 바인딩은 `0.0.0.0:8080`이며, 서버의 해당 TCP 포트에 접근할 수 있는 네트워크 환경이어야 합니다. 컨테이너 내부 앱은 `0.0.0.0:8000`에서 실행합니다.

포트를 바꾸려면 `.env.example`을 `.env`로 복사한 뒤 `LOTTO_PORT`를 수정하고 다시 `docker compose up -d --wait`를 실행합니다. `.env` 없이도 기본값으로 실행됩니다.

```sh
cp .env.example .env
docker compose config
docker compose ps
docker compose logs -f web
docker compose down
```

위 명령은 각각 설정 파일 준비·확인, 상태 확인, 로그 보기, 중지에 사용합니다. `./data`는 읽기 전용으로 마운트되므로 컨테이너를 교체해도 프로젝트의 데이터는 유지됩니다. 데이터를 갱신한 뒤에는 `docker compose restart web`, 앱 코드를 변경한 뒤에는 `docker compose up -d --build --wait`를 실행합니다.

SSH 터널, 이미지 단독 실행 및 데이터 갱신 방법은 [Docker 실행 안내](docs/docker.md)를 참고하세요.

## 웹앱 실행

Python 3.10 이상에서 별도의 패키지 설치 없이 실행합니다. 저장된 데이터를 읽으며 외부 API나 데이터베이스는 필요하지 않습니다.

```sh
python3 -m webapp.server
```

브라우저에서 **http://127.0.0.1:8000**을 엽니다. 포트를 바꾸려면 `--port 8080`을 지정합니다. 기본값은 로컬 주소에만 연결합니다.

- **번호 만들기**: **I'm feeling lucky** 종합 생성과 무작위·다빈도·저빈도·최근 1년·2개/3개 조합·월별·명절/공휴일/선거·판매량·당첨금 등 11개 테마. 1·5·10·15·20세트 또는 1~100세트 직접 입력. 세트 내 번호 및 한 배치 내 세트 중복 방지, 전체/개별 복사, CSV 저장. 종합 생성은 기간·시기·행사·금액·2~4개 조합을 반영하며 항목별 비중과 세트별 점수 내역을 확인할 수 있습니다.
- **번호 출현 통계**: 번호별 횟수·출현율, 해당 번호가 나온 추첨, 홀짝 구성, 번호 합 분포.
- **함께 나온 번호**: 2·3·4개 조합 순위, 최소 출현 횟수 필터, 특정 번호의 동반 출현, 실제 추첨 조회.
- **연간 추첨 기록**: 최근 1년 또는 각 연도별 날짜×번호 히트맵, 번호 강조, 회차 선택.
- **월별 패턴**: 12개월×45개 번호의 출현율과 실제 횟수, 선택한 월을 생성 테마로 연결.
- **명절·이벤트**: 설·추석·공휴일·긴 연휴·선거 종류별 전/중/후 비교, 표본 수와 전체 기간 기준값, 생성 조건 연결.
- **판매·당첨금**: 판매액·계산한 판매 게임 수·1등 당첨금·당첨 게임 수 추이, 회차별 조회.

전체 이력과 최근 1년을 전환할 수 있습니다. 기준일은 저장된 분석 데이터의 `as_of`이며 새 데이터 반영 시 한국 날짜로 갱신합니다. 페이지를 열 때 외부 출처를 직접 수집하지 않습니다.

상단의 **자동 · 라이트 · 다크** 버튼으로 테마를 바꿀 수 있습니다. 기본값은 브라우저 설정을 따르는 자동이며, 수동 선택은 브라우저에 저장됩니다. 통계 색상과 번호·버튼의 글자 대비도 테마에 맞춰 조정합니다.

번호 생성 방식과 화면 구성, API는 [웹앱 설명](webapp/README.md)을 참고하세요. 테마 생성은 과거 통계를 활용한 선택 규칙으로 당첨 확률을 높이는 예측 모델이 아닙니다.

## 검증

```sh
python3 -m unittest discover -s tests -v
```

브라우저 통합 검증은 선택 사항이며 Playwright와 Chromium이 필요합니다. 앱 서버를 실행한 상태에서 실행합니다.

```sh
uv run --with playwright python -m playwright install chromium
uv run --with playwright python tests/browser_smoke.py
uv run --with playwright python tests/theme_browser.py
```

검증은 생성 테마·중복·CSV·복사·집계 조건 연결과 320/390/768/1440px 화면을 확인합니다. 실행 결과와 화면 캡처는 기본적으로 `/tmp/lottery-web-check`에 저장됩니다.

테마 검증은 브라우저 설정 추적·선택 저장·다른 탭 동기화·저장소 제한 환경과 라이트/다크의 텍스트 대비를 확인하며, 결과는 `/tmp/lottery-theme-check`에 저장됩니다. 두 브라우저 검증 스크립트는 `--url`로 Docker 앱 주소도 지정할 수 있습니다.

## 저장된 데이터

초기 데이터와 열 정의, 출처, 검증 범위는 [data/README.md](data/README.md)를 참고하세요.

- [통합 CSV](data/lotto_draws.csv): 회차별 번호, 등위별 당첨금·당첨 게임 수, 판매금액과 계산한 판매 게임 수
- [통합 JSON](data/lotto_draws.json)
- [수집 메타데이터](data/metadata.json)

월별·설날·추석·공휴일·선거일 전후 번호 통계는 [행사별 분석 설명](data/analysis/README.md)과 [집계 JSON](data/analysis/event_statistics.json)에 저장되어 있습니다.

번호·금액과 관련 통계를 함께 갱신하려면 다음 명령을 실행합니다.

```sh
python3 scripts/update_lotto_data.py
```

데이터를 갱신한 뒤 웹앱 서버를 다시 시작해야 반영됩니다. Docker에서는 `bash scripts/update_data_and_restart.sh`가 변경이 있을 때 재시작까지 처리합니다. 초기 적재용 `bootstrap_lotto_data.py`도 유지하며, 공휴일·선거 달력은 비정기 발표를 검토한 뒤 별도로 갱신합니다.
