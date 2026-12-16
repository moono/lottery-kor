# GitHub Pages

Python/Docker 앱과 같은 화면·데이터·생성 테마를 별도 API 서버 없이 제공합니다. 브라우저에서 보는 분석 기능, 라이트/다크, 복사·CSV 저장을 유지합니다.

## 정적 빌드

Python 3.10 이상만 필요하며 npm이나 런타임 서버 의존성이 없습니다.

```sh
python3 scripts/build_pages.py
python3 -m http.server 8081 --directory dist
```

`http://localhost:8081/`에서 확인합니다. `dist`는 Git에 포함하지 않는 빌드 산출물입니다. 덮어쓰기 실수를 방지하기 위해 출력 폴더가 비어 있어야 하며 `--output /tmp/새폴더`로 다른 위치를 지정할 수 있습니다. `file://`로 직접 열면 JSON 모듈 로딩이 제한되므로 HTTP 서버를 사용하세요.

빌더가 기존 `LotteryData`로 전체/최근 1년, 11개 테마, 12개월, 모든 행사·시점의 기준과 2·3·4개 조합을 산출합니다. `I'm feeling lucky`용 종합 점수와 비중도 함께 내보냅니다. 정적 모드의 JavaScript는 저장된 결과에서 필터링하고 Web Crypto의 무작위 값을 사용해 가중 추출합니다. 추출마다 후보를 제거하고 한 배치에서 동일 세트를 제거하는 규칙은 서버와 같습니다. 암호학적 무작위성은 복권 예측력을 의미하지 않습니다.

정적 파일에는 앱·글꼴·정규화된 JSON·통계·다운로드 CSV만 포함합니다. `.env`, Git 정보, 원시 미러 자료, 수집 스크립트는 배포하지 않습니다. 모든 앱·데이터·다운로드 경로가 상대 경로여서 `/lottery-kor/` 및 도메인 루트에서 동작합니다. 요청 실패 시 서버 모드로 자동 전환하지 않으며 오류를 표시합니다.

## GitHub에서 활성화

1. 변경 사항을 GitHub의 `main` 브랜치에 push합니다.
2. 저장소 **Settings → Pages → Build and deployment → Source**를 **GitHub Actions**로 선택합니다.
3. **Settings → Secrets and variables → Actions → Variables**에 `ENABLE_PAGES`를 값 `true`로 추가합니다.
4. **Actions → Deploy GitHub Pages → Run workflow**를 실행합니다.

이후 `main`의 앱·데이터·빌드 변경으로 자동 빌드·배포됩니다. 현재 origin 기준 기본 사이트 주소는 `https://moono.github.io/lottery-kor/`입니다. 배포가 성공한 실제 URL은 워크플로의 `github-pages` 환경에서도 확인할 수 있습니다. Pages를 켜지 않은 저장소에서는 배포가 생략되고 빌드 검증만 실행됩니다.

주간 갱신은 [데이터 갱신 문서](data-updates.md)를 참고하세요. 갱신된 데이터 커밋을 그대로 다시 빌드하며, 수동 재배포도 가능합니다. Pages 게시와 데이터 갱신은 각각 Actions의 성공 여부로 확인합니다. [GitHub 공식 배포 설명](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).

## 두 실행 방식

| 기능 | Python / Docker | Pages |
| --- | --- | --- |
| 통계 기준 산출 | 서버 시작 시 저장 데이터 로드 | 배포 시 같은 Python 코드로 산출 |
| 번호 생성 | 서버 `secrets.SystemRandom` | 브라우저 `crypto.getRandomValues` |
| API | 기존 `/api/*` 유지 | API 요청 없이 정적 JSON 사용 |
| 데이터 반영 | 수집 후 서버 재시작 | 데이터 커밋 후 다시 빌드·배포 |
| 사용자 테마 설정 | 브라우저 저장 | 브라우저 저장 |

## 브라우저 검증

Playwright와 Chromium이 설치된 환경에서 실제 빌드를 하위 경로로 제공합니다.

```sh
python3 scripts/build_pages.py --output /tmp/lottery-pages/lottery-kor
python3 -m http.server 8082 --directory /tmp/lottery-pages
```

다른 터미널에서 실행합니다.

```sh
python tests/pages_browser.py --url http://localhost:8082/lottery-kor/
python tests/browser_smoke.py --url http://localhost:8082/lottery-kor/
python tests/theme_browser.py --url http://localhost:8082/lottery-kor/
```

82개 생성 조건, 18개 조합 조회를 Python과 대조하고 각 테마의 100세트 생성, 종합 생성의 점수 및 동일 난수 입력의 결과 일치, API 요청 없음, CSV, 기존 UI·모바일·테마 동작을 검사합니다.
