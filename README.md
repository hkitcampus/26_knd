# K-뉴딜 아카데미 분석 페이지 (2026)

K-뉴딜 아카데미의 언론 보도와 과정 배정 현황을 살펴보는 인터랙티브 페이지 모음입니다.

- `news.html` — 언론 보도 분석 페이지. `data/news.json`을 읽어 통계를 계산
  - `data/news.json` — 뉴스 데이터 (2026-09-01 이후, 매일 자동으로 쌓임)
  - `scripts/collect_news.py` — 구글 뉴스 RSS 수집기
  - `.github/workflows/collect-news.yml` — 매일 00:00(한국 시간)에 수집기를 돌리는 GitHub Actions
- `knd_map.html` — 지역·분야·기업 배정 현황 페이지
  - `css/style.css` — 스타일
  - `js/data.js` — 과정·지도 데이터 (`window.KND_DATA`)
  - `js/app.js` — 지도·차트·표 렌더링 및 필터 로직
- `knd_news.jpg`, `knd_map.jpg` — 링크 미리 보기 이미지

웹에서 보기
- 언론 보도 분석: https://hkitcampus.github.io/26_knd/news.html
- 지역·분야·기업 배정 현황: https://hkitcampus.github.io/26_knd/knd_map.html

## 뉴스 자동 수집

- GitHub Actions가 매일 00:00(한국 시간)에 `scripts/collect_news.py`를 실행해 새 기사만 `data/news.json`에 더하고 커밋합니다.
- 처음 실행할 때는 2026-09-01부터 전체를 훑습니다. 전체를 다시 훑으려면 Actions 탭에서 워크플로를 수동 실행하면서 `backfill`을 켭니다.
- 자동 수집 기사는 제목에 쓰인 낱말로 반응(긍정·부정·중립)을 나눕니다. 틀린 분류는 `data/news.json`에서 해당 기사의 `s` 값을 고치면 되고, `src`를 `manual`로 바꿔 두면 직접 확인한 기사로 집계됩니다.
- 매체군 코드(`g`): `h` 한경 계열, `d` 지정 언론사, `a` 머니투데이 계열, `o` 그 밖의 매체
