# K-뉴딜 아카데미 분석 페이지 (2026)

K-뉴딜 아카데미의 언론 보도와 과정 배정 현황을 살펴보는 인터랙티브 페이지 모음입니다.

- `news.html` — 언론 보도 분석 페이지. `data/news.json`을 읽어 통계를 계산
  - `data/news.json` — 뉴스 데이터. 구글 시트 내용이 바뀐 날에만 다시 만들어짐
  - `scripts/sync_sheet.py` — 구글 시트(news 탭)를 읽어 `data/news.json`으로 바꾸는 동기화 스크립트
  - `.github/workflows/sync-news.yml` — 매일 03:10, 07:10(한국 시간)에 동기화를 돌리는 GitHub Actions
- `knd_map.html` — 지역·분야·기업 배정 현황 페이지
  - `css/style.css` — 스타일
  - `js/data.js` — 과정·지도 데이터 (`window.KND_DATA`)
  - `js/app.js` — 지도·차트·표 렌더링 및 필터 로직
- `knd_news.jpg`, `knd_map.jpg` — 링크 미리 보기 이미지

웹에서 보기
- 언론 보도 분석: https://hkitcampus.github.io/26_knd/news.html
- 지역·분야·기업 배정 현황: https://hkitcampus.github.io/26_knd/knd_map.html

## 뉴스 데이터 갱신

- 기사 수집과 반응 판정은 Muse가 구글 시트의 `news` 탭에 기록합니다.
- GitHub Actions가 매일 03:10과 07:10(한국 시간)에 `scripts/sync_sheet.py`를 실행해 시트를 읽습니다.
- 시트 내용이 지난번과 같으면 아무것도 바꾸지 않습니다. 바뀐 날에만 `data/news.json`을 다시 만들어 커밋하고, 그 시각이 페이지의 "마지막 업데이트"로 표시됩니다.
- 시트를 읽지 못하거나 열 이름이 바뀌었거나 기사 수가 크게 줄면 기존 내용을 그대로 두고 실패로 끝납니다.
- 시트 주소는 저장소에 적지 않습니다. 저장소 Settings > Secrets and variables > Actions에 `SHEET_ID`라는 비밀값으로 시트 ID를 넣어야 동작합니다.
- 바로 반영하려면 Actions 탭에서 이 워크플로를 수동 실행합니다.
- 매체군 코드(`g`): `h` 한경 계열, `d` 지정 언론사, `a` 머니투데이 계열, `o` 그 밖의 매체
