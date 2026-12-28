# 소순근의 스마트 마케팅랩 작업일기

**라이브**: https://gisskso-lab.github.io/smart-marketing-blog/

소상공인·도소매 사장님의 재고관리, 검색 노출, 업무 자동화를 직접 만들어 보고 겪은 것을 그대로 적는 작업 일기.
스마트 스위트(랩3형제) — **스마트 오토랩**(엑셀·구글시트 템플릿) · **스마트 마케팅랩**(검색 진단·운영) · **스마트 비즈랩**(구독형 도소매 ERP, 준비 중) — 의 작업 기록을 담습니다.

0원 정적 블로그입니다. HTML · CSS · 아주 작은 JS만 쓰고, GitHub Pages(`main` 브랜치 루트)로 배포합니다. 별도 빌드 도구나 Jekyll은 쓰지 않습니다(`.nojekyll`).

## 구조

```
smart-marketing-blog/
├── index.html                        홈 — 카테고리 7개 탭 필터 · 글 카드 목록
├── style.css                         공통 스타일 (에디토리얼 종이 느낌, 모바일 대응)
├── favicon.svg                       스마트 마케팅랩 심볼 (막대 3개 + 우상단 점)
├── posts/
│   ├── 00-policy.html                [공지] 이 블로그의 원칙
│   ├── 01-smart-autolab-diary.html   재고관리 엑셀 템플릿을 처음 내놓기까지
│   ├── 02-smart-bizlab-diary.html    중소 도소매 ERP를 다시 만들고 있는 이유
│   ├── 03-inventory-breaking-points.html  재고관리 엑셀이 무너지는 세 지점
│   └── 04-googlesheet-dashboard-guide.html 구글시트 재고관리 대시보드 만드는 순서
├── guides/
│   └── reorder-point-guide.html      무료 발주점(안전재고·권장 발주량) 계산기 랜딩
├── link-hub/
│   ├── index.html                    무료 미니앱·템플릿 링크 허브
│   └── privacy.html                  개인정보 처리방침
├── images/                           직접 만든 상품 화면 이미지
├── rss.xml                           RSS 2.0 피드
├── sitemap.xml                       사이트맵
├── robots.txt                        크롤링 허용 + 사이트맵 위치
└── .nojekyll                         Jekyll 빌드 비활성화
```

## 카테고리 코드

| 코드 | 이름 | 카드 `data-cats` |
|---|---|---|
| 01 | 작업 일기 | `01` |
| 02 | 업체 리뷰·방문기 | `02` |
| 03 | 스마트 오토랩 | `03` |
| 04 | 스마트 비즈랩 | `04` |
| 05 | 마케팅·업무 팁 | `05` |
| 06 | 공지·질문 | `06` |
| 07 | 일상 \| 바다·음악·차·AI | `07` |

한 글이 두 카테고리에 걸리면 `data-cats="01 03"`처럼 공백으로 나열합니다. 탭 필터는 이 값으로 카드를 거릅니다.

## 글 추가하는 법

1. `posts/`에 기존 글 하나를 복사해 `NN-영문-slug.html`로 저장합니다.
   - `<head>`의 `title` · `description` · `canonical` · `og:url`을 새 주소로 바꿉니다.
   - `<article class="post theme-autolab">`의 테마 클래스를 그 글에 맞게 고릅니다.
     (`theme-autolab` 초록 / `theme-bizlab` 파랑 / `theme-marketing` 주황)
   - 이전 글·다음 글 링크(`post-nav`)를 고칩니다.
2. `index.html`에 `<article class="post-card" data-cats="...">` 카드를 추가합니다.
   (카테고리 칩, 날짜 `<time datetime="YYYY-MM-DD">`, 제목 링크, 요약, `읽기 →`)
3. `rss.xml`에 `<item>`을, `sitemap.xml`에 `<url>`을 추가합니다.
4. `main` 브랜치에 커밋·푸시하면 1~2분 뒤 Pages에 자동 반영됩니다.
   - Pages 설정: **Settings → Pages → Deploy from a branch → main / (root)**

## 글쓰기 규칙

- 협찬·대가성 글은 **제목 또는 첫 줄**에 분명한 한국어로 표시합니다. (예: "이 글은 OO 업체로부터 ○O을 제공받아 작성한 글입니다. #광고 #협찬")
- 조건을 걸고 후기를 받지 않습니다. 대가성 리뷰로 평점을 쌓지 않습니다.
- **외부 링크는 글 맨 끝에 하나만** 둡니다. 내부 글 링크는 자유롭게 둡니다.
- 과장·절대 표현을 쓰지 않습니다. 확인하지 않은 숫자·지어낸 체험담을 쓰지 않습니다.
- 바뀌는 정보(가격·영업시간 등)에는 확인한 날짜를 적습니다.
- "이런 분께는 안 맞아요"와 다른 대안을 함께 적습니다.

전체 원칙: [`posts/00-policy.html`](posts/00-policy.html)

## 색·글꼴

- 배경 `#FAFAF8` · 본문 `#1F2937` · 선 `#E7E5DF`
- 랩3형제 포인트 컬러 — 스마트 오토랩 `#0B8A5F` · 스마트 마케팅랩 `#D9480F` · 스마트 비즈랩 `#1D4ED8`
- 글꼴 — Pretendard (CDN) + 시스템 글꼴 fallback
