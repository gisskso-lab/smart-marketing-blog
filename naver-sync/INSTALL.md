# naver-sync — 집 PC에서 네이버 블로그로 임시저장/발행 (5분 세팅)

> ⚠️ **약관·제재 리스크 고지**
> 자동화 프로그램 사용은 네이버 이용약관 제한 대상일 수 있으며, 본 스크립트는 본인 책임하에 `draft(임시저장)` 모드로 1편 먼저 테스트 후 운영하세요.
> 네이버가 에디터 UI를 바꾸면 멈출 수 있고, 계정 제한(저품질 등) 위험도 있습니다. 기본값은 **임시저장(draft) 1편/회**이며, 로그인 자동화는 하지 않습니다.

이 폴더는 `smart-marketing-blog` 저장소(원고 창고)의 글을 집 PC의 로그인된 브라우저 프로필(Playwright)로
네이버 블로그 스마트에디터 ONE에 옮겨 **임시저장(기본)** 또는 **발행**하는 로컬 도구입니다.

```
naver-sync/
├── sync_naver.py          메인 스크립트 (Python 3 + playwright)
├── config.example.json    설정 예시 (복사해서 config.json 으로)
├── posts-queue/           네이버로 옮길 글 큐 (JSON 5편)
├── requirements.txt       playwright>=1.48
├── setup-windows.bat      Windows 1회 세팅 (가상환경·패키지·브라우저·config 복사)
├── run-once.bat           git pull → sync_naver.py → 최근 로그 출력
├── .gitignore             config.json / state.json / chrome-profile/ / logs/ 제외
└── INSTALL.md             이 문서
```

> `config.json`, `state.json`, `chrome-profile/`, `logs/` 는 **로컬 전용**이며 `.gitignore` 로 커밋에서 빠집니다.
> 이 폴더의 어떤 파일에도 네이버 ID·비밀번호·이메일·전화번호를 적지 마세요. (블로그 ID는 `config.json` 에만)

---

## 준비물

- Windows 10/11 PC (평소 쓰는 집 PC)
- **Python 3.10 이상** — <https://www.python.org/downloads/> 에서 설치할 때 **“Add python.exe to PATH” 체크**
- **Git for Windows** — <https://git-scm.com/download/win> (이미 받은 저장소가 있으면 최신 상태로 `git pull` 만)
- 평소 쓰는 크롬은 필요 없습니다. Playwright가 자체 Chromium을 설치하며, 첫 1회만 그 창에서 직접 로그인합니다.
  (설치된 Chrome을 쓰고 싶으면 `config.json` 에 `"channel": "chrome"` 을 추가하세요.)

---

## 5분 세팅 (순서대로)

### ① 저장소 받기

이미 클론한 폴더가 있으면 `git pull` 만 하면 됩니다.

```bat
cd %USERPROFILE%
git clone https://github.com/gisskso-lab/smart-marketing-blog.git
cd smart-marketing-blog\naver-sync
```

### ② `setup-windows.bat` 실행

탐색기에서 `naver-sync\setup-windows.bat` 를 더블클릭하거나, 명령 프롬프트에서:

```bat
cd %USERPROFILE%\smart-marketing-blog\naver-sync
setup-windows.bat
```

이 파일이 하는 일:
1. `.venv` 가상환경 생성
2. `pip install -r requirements.txt` (playwright 설치)
3. `playwright install chromium` (브라우저 설치, 처음엔 몇 분 걸릴 수 있음)
4. `config.example.json` → `config.json` 복사 (**없을 때만** — 있으면 덮어쓰지 않음)

### ③ `config.json` 에 블로그 ID 넣기

메모장으로 `naver-sync\config.json` 을 열어 `blog_id` 를 본인 네이버 블로그 ID로 바꿉니다.

```json
{
  "blog_id": "YOUR_NAVER_BLOG_ID",
  "mode": "draft",
  "max_posts_per_run": 1,
  "chrome_profile_dir": "./chrome-profile",
  "headless": false
}
```

- `blog_id`: `https://blog.naver.com/` 뒤에 오는 **블로그 ID** (닉네임 아님)
- `mode`: **`draft` 그대로 두세요.** `"publish"` 로 바꾸면 곧바로 발행됩니다(되돌리기 어려움).
- `max_posts_per_run`: 한 번에 옮길 글 수(기본 1편)
- `headless`: 첫 세팅·테스트는 `false`(창 보임) 권장. 익숙해지면 `true` 도 가능(단, UI 확인이 어려움)

> 선택 항목(없어도 기본값 사용): `typing_delay_ms`(기본 20ms/글자), `min_delay_sec`·`max_delay_sec`(기본 2~5초),
> `login_timeout_sec`(기본 300초), `select_category`(기본 false), `visibility`(publish 시 `public`/`neighbor`/`both_neighbor`/`private`), `channel`(예: `"chrome"`)

### ④ 첫 1회 수동 로그인

```bat
cd %USERPROFILE%\smart-marketing-blog\naver-sync
.venv\Scripts\python.exe sync_naver.py --login-check
```

- 브라우저 창이 열리면 **그 창에서 직접** 네이버에 로그인합니다.
  - 로그인 화면의 **“로그인 상태 유지”를 꼭 체크**(안 하면 몇 시간 뒤 만료될 수 있음)
  - 2차 인증(휴대폰 확인)이 나오면 직접 완료
- 로그인이 확인되면 자동으로 감지해 `chrome-profile/` 에 저장하고 창을 닫습니다(최대 5분 대기).
- 이미 로그인되어 있으면 “로그인됨”만 출력하고 끝납니다.
- 이 스크립트는 비밀번호를 저장·입력하지 않습니다. 로그인 쿠키가 들어 있는 `chrome-profile/` 는 **절대 커밋/공유하지 마세요**(.gitignore 처리됨).

### ⑤ 미리보기 → 실제 1편 임시저장 테스트

```bat
.venv\Scripts\python.exe sync_naver.py --dry-run
```

다음 처리할 1편의 제목·카테고리·태그·글자 수·모드가 출력됩니다(브라우저 안 열림).

확인 후 실제로 1편 임시저장:

```bat
.venv\Scripts\python.exe sync_naver.py
```

- `mode: draft` 이므로 **임시저장**만 됩니다 (발행 안 됨).
- 네이버 블로그 → 글쓰기 → **임시저장 글 목록**에서 내용을 확인하고, 괜찮으면 그때 직접 발행하세요.
- 성공하면 `state.json` 에 기록되어 다음 실행 때는 그 글이 건너뛰어집니다. (성공 스크린샷은 `logs/screenshots/`)

> 글 1편은 사람처럼 타이핑하느라 수 분 걸릴 수 있습니다(문단 사이 2~5초 대기, 기본값).
> 테스트만 빠르게 하고 싶으면 `config.json` 에 `"min_delay_sec": 0.3, "max_delay_sec": 0.8` 를 잠시 넣으세요.

### ⑥ Windows 작업 스케줄러 등록 (하루 1회)

관리자 권한 없는 일반 명령 프롬프트에서 아래 **한 줄** (경로는 본인 클론 위치에 맞게):

```bat
schtasks /Create /TN "NaverBlogSync" /TR "\"%USERPROFILE%\smart-marketing-blog\naver-sync\run-once.bat\"" /SC DAILY /ST 09:00 /F
```

- 매일 09:00 에 `run-once.bat` 실행 → `git pull` → 미처리 글 1편 임시저장 → 최근 로그 출력
- 지금 바로 테스트: `schtasks /Run /TN "NaverBlogSync"`
- 등록 확인: `schtasks /Query /TN "NaverBlogSync" /V /FO LIST`
- 삭제: `schtasks /Delete /TN "NaverBlogSync" /F`
- PC가 꺼져 있거나 예약 시각에 로그인 상태가 아니면 그날은 건너뜁니다(작업 스케줄러 기본). 필요하면 작업 속성에서 “예약된 시작 시간을 놓친 경우 가능한 한 빨리 작업 실행”을 켜세요.
- 발행이 아니라 **임시저장만** 하므로, 매일 쌓인 임시저장 글을 보고 직접 발행하면 됩니다.

---

## 명령어 정리

| 명령 | 하는 일 |
|---|---|
| `python sync_naver.py --dry-run` | 브라우저 없이 다음 글 1편·모드·글자 수 출력 |
| `python sync_naver.py --login-check` | 로그인 상태 확인(필요 시 수동 로그인 대기) |
| `python sync_naver.py` | 다음 미처리 글 `max_posts_per_run`편을 **draft(기본)** 또는 publish |
| `python sync_naver.py --pull` | 실행 전 `git pull --ff-only` 후 실행 |
| `python sync_naver.py --publish` | config mode와 무관하게 발행 모드로 실행 ⚠️ 되돌리기 어려움 |
| `python sync_naver.py --mark-done 00-policy` | 직접 올렸거나 건너뛸 글을 수동 완료 처리 |
| `python sync_naver.py --check-selectors` | 에디터 UI 변경 시 셀렉터 진단 + DOM 스냅샷 저장 |
| `python sync_naver.py --config 다른경로.json` | 다른 설정 파일 사용 |

> 위 예의 `python` 은 `setup-windows.bat` 이 만든 `.venv\Scripts\python.exe` 를 뜻합니다.
> `run-once.bat` 은 이 가상환경 파이썬을 자동으로 골라 씁니다.

---

## 동작 방식 (안전장치 포함)

1. `posts-queue/*.json` 을 `created_at` → `id` 순으로 읽고, `state.json` 에 없는 **가장 오래된 미처리 글**을 고릅니다.
2. `https://blog.naver.com/{blog_id}/postwrite` 로 이동(안 되면 `?Redirect=Write` 로 폴백).
   **로그인 페이지가 뜨면 즉시 중단**하고 `--login-check` 안내만 출력합니다. 로그인 자동화 없음.
3. 제목 입력 → 본문 문단 입력(문단마다 Enter, 표는 ` | ` 로 이은 여러 줄, 목록은 목록으로 변환) → 사람처럼 2~5초 대기.
4. 카테고리·태그는 발행 패널에서 입력합니다. 카테고리 자동 선택은 기본 꺼짐(`select_category: true` 시 블로그에 같은 이름의 카테고리가 있어야 동작). 태그는 큐의 태그를 그대로 넣습니다.
5. `draft` 모드: **저장(임시저장)** 버튼 클릭 → 임시저장 개수 증가를 확인 → `state.json` 기록.
   `publish` 모드: 발행 패널 → **발행** 클릭 → 패널이 닫혔는지 확인 → `state.json` 기록.
6. 실패하면 `logs/screenshots/` 에 그 시점 스크린샷을 남기고 그 글은 state에 기록하지 않습니다(다음 실행 때 재시도).

> 이미지 파일은 업로드하지 않습니다. 큐에는 사진 자리표시(`[사진] 캡션`)만 글자로 들어가 있습니다.
> 표는 네이버 표 컴포넌트가 아니라 `셀 | 셀 | 셀` 형태의 텍스트 줄로 들어갑니다.

---

## 스마트에디터 UI가 바뀌었을 때 — selector 확인 방법

네이버가 에디터를 바꾸면 제목/본문/저장 버튼을 못 찾고 멈춥니다. 이때:

1. **진단 실행** (로그인 필요):

   ```bat
   .venv\Scripts\python.exe sync_naver.py --check-selectors
   ```

   - `logs/selector-report.txt` 에 셀렉터별 `[OK ] / [   ] count=N` 결과가 저장됩니다.
   - `logs/editor-dom-snapshot.html`(에디터 DOM), `logs/screenshots/selector-check-*.png` 도 남습니다.
2. 어느 셀렉터가 실패했는지 확인합니다. 예: `[   ] count=  0  title: [data-a11y-title='제목']`
3. `sync_naver.py` 맨 위의 `SEL` dict 에서 해당 키의 후보 목록을 고칩니다. (다른 파일에는 셀렉터 없음)
   - 크롬에서 글쓰기 화면을 열고 **F12 → 요소 선택 도구**로 제목/본문/저장 버튼을 직접 찍어
     `data-click-area`, `data-a11y-title`, `class`, `aria-label` 등을 확인한 뒤 목록에 추가하면 됩니다.
4. 다시 `--check-selectors` 로 `[OK ]` 인지 확인 → `--dry-run` → 실제 1편으로 확인.

> UI가 자주 바뀌면 `git pull` 로 최신 `sync_naver.py` 를 먼저 받으세요.
> `logs/selector-report.txt` 와 `editor-dom-snapshot.html` 을 전달해 주면 셀렉터를 맞추는 데 바로 쓸 수 있습니다.

---

## 자주 겪는 문제

| 증상 | 확인 |
|---|---|
| `playwright 가 설치되어 있지 않습니다` | `setup-windows.bat` 재실행 또는 `.venv\Scripts\python.exe` 로 실행 |
| `Chromium 브라우저를 실행하지 못했습니다` | `python -m playwright install chromium` 재실행 |
| `네이버 로그인이 필요합니다` | `.venv\Scripts\python.exe sync_naver.py --login-check` 로 직접 로그인 |
| 로그인은 됐는데 금방 만료됨 | 로그인 시 **“로그인 상태 유지”** 체크 여부 확인 후 `--login-check` 다시 |
| `제목/본문 입력 영역을 찾지 못했습니다` | 에디터 UI 변경 가능성 → `--check-selectors` → `SEL` 수정 |
| `임시저장이 안 된 것 같습니다` | `logs/screenshots/` 스크린샷 확인. 팝업이 떠 있으면 닫고 재시도 |
| 같은 글이 다시 처리됨 | `state.json` 확인. 이미 올렸으면 `--mark-done <id>` |
| 작업 스케줄러가 안 돌았음 | PC가 켜져 있고 사용자가 로그인한 세션인지 확인. `schtasks /Query /TN "NaverBlogSync" /V /FO LIST` |

---

## 보안·개인정보 메모

- 공개 저장소에 들어가는 것은 `sync_naver.py`, `config.example.json`, `posts-queue/*.json`, `.bat`, `INSTALL.md` 뿐입니다.
- `blog_id`(네이버 ID), 로그인 쿠키(`chrome-profile/`), 실행 기록(`state.json`, `logs/`)은 `.gitignore` 로 커밋에서 제외됩니다.
- `config.example.json` 에는 `"YOUR_NAVER_BLOG_ID"` placeholder만 있습니다. 실제 ID는 로컬 `config.json` 에만 적으세요.
- 네이버 약관·계정 제재 리스크는 본인 책임입니다. 처음에는 반드시 **draft 모드 1편**으로 확인한 뒤 운영하세요.
