# Docker / Compose 실행

## 원격 서버에서 시작

Docker Engine과 Compose 플러그인이 설치된 서버의 프로젝트 폴더에서 실행합니다.

```sh
docker compose up -d --build --wait
docker compose ps
```

클라이언트 브라우저의 접속 주소는 `http://원격서버IP:8080`입니다. 원격 서버에 접속할 때 클라이언트의 `localhost`를 사용하면 클라이언트 자신을 가리킵니다. 서버 방화벽·보안그룹·네트워크에서 선택한 포트 접근이 가능해야 합니다.

## 주소와 포트 설정

`.env`는 선택 사항입니다. 기본값을 바꾸려면 `.env.example`을 복사한 뒤 수정합니다. 기존 `.env`가 있으면 필요한 값만 편집하세요.

```sh
cp .env.example .env
```

| 변수 | 기본값 | 의미 |
| --- | --- | --- |
| `LOTTO_BIND_ADDRESS` | `0.0.0.0` | Docker 호스트에서 포트를 열 주소 |
| `LOTTO_PORT` | `8080` | Docker 호스트에서 접속할 포트 |

컨테이너 내부 포트는 `8000`으로 고정합니다. 예를 들어 `LOTTO_PORT=18080`이면 `http://서버IP:18080`으로 접속합니다. 설정을 바꾼 뒤에는 `docker compose up -d --wait`로 컨테이너를 재생성합니다. `restart`만으로는 포트 설정이 바뀌지 않습니다.

```sh
docker compose config
docker compose up -d --wait
```

## SSH 터널로 접속

서버 포트를 외부 네트워크에 직접 열지 않고 접속하려면 서버의 `.env`에 `LOTTO_BIND_ADDRESS=127.0.0.1`을 설정하고 Compose를 다시 실행합니다. 이후 **클라이언트 PC**에서 SSH 연결에 쓰는 사용자·호스트를 대입합니다.

```sh
ssh -N -L 18080:127.0.0.1:8080 사용자@원격서버
```

클라이언트에서는 `http://localhost:18080`으로 엽니다. 서버의 `LOTTO_PORT`를 변경했다면 위 명령의 두 번째 포트 `8080`도 함께 변경합니다.

클립보드 API는 브라우저의 보안 컨텍스트가 필요하므로 일반 서버 IP의 HTTP 주소에서는 복사가 제한될 수 있습니다. 이 경우 앱의 CSV 저장을 사용하거나 localhost SSH 터널로 접속할 수 있습니다.

## 데이터와 이미지

- 이미지에는 실행 코드, 한글 글꼴, 앱이 사용하는 현재 JSON·CSV 데이터가 들어갑니다. 별도의 pip/npm 설치 단계는 없습니다.
- Compose는 호스트 프로젝트의 `./data`를 `/app/data`에 **읽기 전용**으로 마운트합니다. 실행 시에는 이미지에 포함된 데이터보다 이 폴더의 데이터가 우선합니다.
- 데이터 폴더가 없으면 Compose가 빈 폴더를 자동 생성하지 않고 오류를 냅니다. 원격 서버에는 코드와 함께 프로젝트의 `data` 폴더도 있어야 합니다.
- 이미지 빌드에는 Git 이력, `.env`, 원시 수집본, 과거 시각화, 테스트 파일이 포함되지 않습니다.
- 프로세스는 UID/GID `10001`로 실행하며 컨테이너 파일시스템은 읽기 전용입니다. 호스트 데이터 파일은 이 프로세스가 읽을 수 있는 권한이어야 합니다.

현재 데이터는 서버 시작 시 메모리로 읽습니다. 호스트에서 데이터와 분석을 갱신한 다음 컨테이너를 다시 시작하세요.

```sh
python3 scripts/bootstrap_lotto_data.py
python3 scripts/build_event_statistics.py --as-of YYYY-MM-DD
docker compose restart web
```

`YYYY-MM-DD`는 실제 기준일로 바꿉니다. 이 갱신 명령에는 호스트 Python이 필요합니다. 웹앱 컨테이너는 수집 작업을 자동 수행하지 않습니다. 공휴일·선거 데이터의 범위를 확장할 때에는 달력과 선거 목록도 갱신해야 합니다.

## 운영 명령

```sh
docker compose ps
docker compose logs --tail=100 -f web
docker compose restart web
docker compose down
```

`down`은 이 Compose 프로젝트의 컨테이너와 네트워크를 제거하며, 호스트의 `data` 폴더는 삭제하지 않습니다. 앱 코드를 수정한 경우에는 `docker compose up -d --build --wait`로 다시 빌드합니다. 기본 Python 이미지까지 갱신하려면 먼저 `docker compose build --pull`을 실행합니다.

`/api/health`를 Python 표준 라이브러리로 호출하는 이미지 헬스체크가 포함되어 있습니다. Compose의 `--wait`는 `healthy`가 될 때까지 기다립니다. 프로세스가 종료되면 `unless-stopped` 정책으로 재시작하지만, 프로세스가 살아 있는 상태에서 `unhealthy`가 된 것만으로 자동 재시작하지는 않습니다. 로그는 파일당 10MB, 최대 3개로 제한합니다.

## Docker 이미지 단독 실행

Compose 없이도 이미지에 포함된 데이터로 실행할 수 있습니다.

```sh
docker build -t lottery-kor:local .
docker run --rm --init --name lottery-kor-web -p 8080:8000 lottery-kor:local
```

Compose와 단독 실행 예시는 같은 호스트 포트를 사용하므로 한 번에 하나를 실행하거나 포트를 변경합니다. 현재 구성은 Python HTTP 서버를 그대로 감싼 첫 실행 환경이며 HTTPS·도메인·인증 프록시 설정은 포함하지 않습니다.

참고: [Dockerfile 명세](https://docs.docker.com/reference/dockerfile/), [Compose 서비스 명세](https://docs.docker.com/reference/compose-file/services/), [Compose 환경변수 치환](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/).
