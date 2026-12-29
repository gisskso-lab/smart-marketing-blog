#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""naver-sync — companion script for 스마트 오토랩 운영팀의 스마트 마케팅랩 작업일기 (smart-marketing-blog).

집 PC의 이미 로그인된 Chrome 프로필(Playwright persistent context)을 재사용해
`posts-queue/*.json` 의 글을 네이버 블로그 스마트에디터 ONE으로 옮겨
`draft`(임시저장) 또는 `publish`(발행) 합니다.

안전 기본값
  - config.json 의 mode 기본값은 "draft" (임시저장). 발행은 config 에서 mode를 바꾸거나
    `--publish` 플래그를 직접 줄 때만 동작합니다.
  - 로그인 자동화는 하지 않습니다. 로그인 화면이 뜨면 즉시 중단하고 안내만 합니다.
    (첫 1회는 `--login-check` 로 열린 브라우저 창에서 직접 로그인)

사용 예
  python sync_naver.py --dry-run            # 브라우저 없이 다음 글 1편 미리보기
  python sync_naver.py --login-check        # 로그인 상태 확인 (필요 시 수동 로그인 대기)
  python sync_naver.py                      # 다음 미처리 글 1편 임시저장 (기본)
  python sync_naver.py --pull               # git pull 후 실행
  python sync_naver.py --publish            # config mode와 무관하게 발행 모드로 실행 (주의)
  python sync_naver.py --mark-done 00-policy  # 수동 완료 처리
  python sync_naver.py --check-selectors    # 에디터 셀렉터 진단 (UI 변경 시)

네이버 약관·계정 제재 리스크는 본인 책임입니다. INSTALL.md 를 먼저 읽어 주세요.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import logging
import os
import random
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Optional

BASE_DIR = Path(__file__).resolve().parent
QUEUE_DIR = BASE_DIR / "posts-queue"
DEFAULT_CONFIG = BASE_DIR / "config.json"
EXAMPLE_CONFIG = BASE_DIR / "config.example.json"
STATE_FILE = BASE_DIR / "state.json"
LOG_DIR = BASE_DIR / "logs"
SHOT_DIR = LOG_DIR / "screenshots"

PLACEHOLDER_BLOG_ID = "YOUR_NAVER_BLOG_ID"
AUTH_COOKIES = ("NID_AUT", "NID_SES")
MYBLOG_PROBE_URL = "https://blog.naver.com/MyBlog.naver"
LOGIN_URL = "https://nid.naver.com/nidlogin.login"

# 네이버 글쓰기 주소 (2026-12 기준). 앞의 것이 계획서의 기본 주소.
WRITE_URLS = (
    "https://blog.naver.com/{blog_id}/postwrite",
    "https://blog.naver.com/{blog_id}?Redirect=Write",
)

# ---------------------------------------------------------------------------
# 스마트에디터 ONE 셀렉터 (UI가 바뀌면 이 dict만 고치면 됩니다)
# 후보는 위에서부터 시도해 처음 "보이는" 요소를 씁니다.
# ---------------------------------------------------------------------------
SEL: dict[str, Any] = {
    "editor_frame": ["#mainFrame", "iframe[title*='에디터']", "iframe#se2_iframe"],
    # 제목 입력 영역
    "title": [
        "[data-a11y-title='제목']",
        ".se-documentTitle .se-text-paragraph",
        "span.se-placeholder:has-text('제목')",
    ],
    "title_placeholder": [
        "[data-a11y-title='제목'] .se-placeholder",
        ".se-documentTitle .se-placeholder",
    ],
    # 본문 입력 영역
    "body": [
        "[data-a11y-title='본문']",
        ".se-component.se-text .se-text-paragraph",
        ".se-component-content .se-text-paragraph",
    ],
    "doc_component": [".se-component"],
    # 로그인 직후 뜨는 도움말 패널 / 작성중 글 복구 팝업 닫기
    "help_close": [
        "button.se-help-panel-close-button",
        "[class*='se-help-panel'] button[class*='close']",
    ],
    "recover_cancel": [
        ".se-popup-button-cancel",
        ".se-popup button[class*='cancel']",
        ".se-popup-container button:has-text('취소')",
    ],
    # 저장(임시저장) 버튼
    "save_draft": [
        "button[data-click-area='tpb.save']",
        "button[class*='save_btn']",
        ".save_btn__bzc5B",
    ],
    # 임시저장 개수 버튼 (aria-label 예: "임시저장된 글 보기, 3개")
    "save_count": ["button[class*='save_count_btn']", ".save_count_btn__ZTLNa"],
    # 발행 패널 열기 / 패널 본체 / 최종 발행 버튼
    "publish_open": [
        "button[data-click-area='tpb.publish']",
        "button[class*='publish_btn']",
        ".publish_btn__m9KHH",
    ],
    "publish_layer": ["div[class*='layer_publish']", ".layer_publish__vA9PX"],
    "publish_confirm": [
        "button[data-testid='seOnePublishBtn']",
        "button[data-click-area='tpb*i.publish']",
        "button[class*='confirm_btn']",
        ".confirm_btn__WEaBq",
    ],
    # 카테고리 드롭다운 (발행 패널 안에만 있음)
    "category_open": [
        "button[data-click-area='tpb*i.category']",
        "button[aria-label='카테고리 목록 버튼']",
        "button[class*='selectbox_button']",
        ".selectbox_button__jb1Dt",
    ],
    "category_items": [
        "div[class*='option_category'] li[class*='item__']",
        ".option_category___kpJc .item__sAGX9",
    ],
    "category_child_mark": "하위 카테고리",
    # 태그 입력란 (발행 패널 안에만 있음)
    "tag_input": ["input#tag-input", "input[placeholder*='태그']"],
    # 공개 설정 라디오 (발행 패널 안)
    "visibility": {
        "public": ["#open_public"],
        "neighbor": ["#open_neighbor"],
        "both_neighbor": ["#open_both_neighbor"],
        "private": ["#open_private"],
    },
}


# ---------------------------------------------------------------------------
# 로깅 / 공통 유틸
# ---------------------------------------------------------------------------
log = logging.getLogger("naver-sync")


def setup_logging() -> Path:
    """콘솔 + logs/sync-YYYYMMDD.log 에 동시에 기록."""
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"sync-{_dt.datetime.now():%Y%m%d}.log"
    log.setLevel(logging.INFO)
    log.handlers.clear()

    fmt_file = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fh.setFormatter(fmt_file)

    fmt_console = logging.Formatter("%(message)s")
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt_console)

    log.addHandler(fh)
    log.addHandler(sh)
    log.propagate = False
    return log_path


def now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def human_delay(cfg: dict, lo: float | None = None, hi: float | None = None) -> None:
    """사람처럼 보이는 짧은 대기 (기본 random 2~5초)."""
    if lo is None:
        lo = float(cfg.get("min_delay_sec", 2.0))
    if hi is None:
        hi = float(cfg.get("max_delay_sec", 5.0))
    if hi < lo:
        lo, hi = hi, lo
    time.sleep(random.uniform(max(0.0, lo), max(0.0, hi)))


def atomic_write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# 설정 / 상태 / 큐
# ---------------------------------------------------------------------------
DEFAULT_CONFIG_VALUES: dict[str, Any] = {
    "blog_id": PLACEHOLDER_BLOG_ID,
    "mode": "draft",
    "max_posts_per_run": 1,
    "chrome_profile_dir": "./chrome-profile",
    "headless": False,
    # 아래는 선택 항목 (config.json 에 없어도 기본값 사용)
    "typing_delay_ms": 20,
    "min_delay_sec": 2.0,
    "max_delay_sec": 5.0,
    "login_timeout_sec": 300,
    "select_category": False,
    "visibility": "",
    "channel": "",
}


def load_config(path: Path, for_execution: bool) -> dict:
    """config.json 을 읽는다. 실행 모드인데 파일이 없으면 멈춘다."""
    cfg = dict(DEFAULT_CONFIG_VALUES)
    source = None
    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            raise SystemExit(f"config.json 을 읽지 못했습니다: {path} ({e})")
        if not isinstance(raw, dict):
            raise SystemExit(f"config.json 형식이 잘못되었습니다: {path}")
        cfg.update(raw)
        source = path
    elif for_execution:
        raise SystemExit(
            "config.json 이 없습니다.\n"
            f"  {BASE_DIR / 'config.example.json'} 을 {BASE_DIR / 'config.json'} 로 복사한 뒤 "
            "본인 네이버 블로그 ID를 넣어 주세요."
        )
    elif EXAMPLE_CONFIG.exists():
        try:
            raw = json.loads(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
                source = EXAMPLE_CONFIG
        except Exception:
            pass
    cfg["_source"] = str(source) if source else "(기본값)"
    return cfg


def resolve_profile_dir(cfg: dict) -> Path:
    raw = Path(str(cfg.get("chrome_profile_dir", "./chrome-profile"))).expanduser()
    return raw if raw.is_absolute() else (BASE_DIR / raw).resolve()


def validate_execution_config(cfg: dict) -> None:
    blog_id = str(cfg.get("blog_id") or "").strip()
    if not blog_id or blog_id == PLACEHOLDER_BLOG_ID:
        raise SystemExit(
            "config.json 의 blog_id 가 아직 placeholder 입니다.\n"
            f"  {DEFAULT_CONFIG} 안의 \"blog_id\" 를 본인 네이버 블로그 ID 로 바꿔 주세요."
        )
    if any(ch.isspace() for ch in blog_id) or "/" in blog_id:
        raise SystemExit(f"blog_id 형식이 올바르지 않습니다: {blog_id!r}")
    mode = str(cfg.get("mode") or "draft").strip().lower()
    if mode not in ("draft", "publish"):
        raise SystemExit(f"config.json mode 는 \"draft\" 또는 \"publish\" 만 가능합니다: {mode!r}")
    try:
        n = int(cfg.get("max_posts_per_run", 1))
    except Exception:
        raise SystemExit("config.json max_posts_per_run 은 숫자여야 합니다.")
    if n < 1 or n > 10:
        raise SystemExit("max_posts_per_run 은 1~10 사이로 두세요.")


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"updated_at": None, "processed": {}}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception as e:
        raise SystemExit(
            f"state.json 을 읽지 못했습니다: {STATE_FILE} ({e})\n"
            "중복 발행을 막기 위해 중단합니다. state.json 을 백업하고 내용을 확인해 주세요."
        )
    if not isinstance(data, dict) or not isinstance(data.get("processed", {}), dict):
        raise SystemExit("state.json 형식이 잘못되었습니다. 파일을 확인해 주세요.")
    data.setdefault("processed", {})
    return data


def save_state(state: dict) -> None:
    state["updated_at"] = now_iso()
    atomic_write_json(STATE_FILE, state)


def mark_processed(state: dict, post_id: str, post: Optional[dict], mode: str, **extra: Any) -> None:
    entry: dict[str, Any] = {
        "done_at": now_iso(),
        "mode": mode,
        "title": (post or {}).get("title", ""),
        "category": (post or {}).get("category", ""),
    }
    entry.update(extra)
    state["processed"][post_id] = entry
    save_state(state)


def load_queue() -> list[dict]:
    """posts-queue/*.json 을 읽어 (created_at, id) 순으로 돌려준다."""
    posts: list[dict] = []
    if not QUEUE_DIR.exists():
        return posts
    for path in sorted(QUEUE_DIR.glob("*.json")):
        if path.name.startswith(("_", ".")):
            continue
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            log.error(f"큐 파일을 읽지 못했습니다: {path.name} ({e})")
            continue
        if not isinstance(obj, dict):
            continue
        pid = str(obj.get("id") or path.stem)
        title = str(obj.get("title") or "").strip()
        paras = obj.get("paragraphs")
        if not title or not isinstance(paras, list) or not paras:
            log.error(f"큐 파일 형식 오류(제목/본문 없음): {path.name}")
            continue
        # paragraphs: 문자열 배열을 기본으로, {"text": ...} 형태도 허용
        clean_paras: list[str] = []
        for p in paras:
            if isinstance(p, dict):
                p = p.get("text", "")
            if isinstance(p, str) and p.strip():
                clean_paras.append(p)
        if not clean_paras:
            log.error(f"큐 파일에 본문 문단이 없습니다: {path.name}")
            continue
        obj["id"] = pid
        obj["title"] = title
        obj["paragraphs"] = clean_paras
        obj["tags"] = [str(t).strip() for t in (obj.get("tags") or []) if str(t).strip()][:30]
        obj["category"] = str(obj.get("category") or "").strip()
        obj["_file"] = path.name
        posts.append(obj)
    posts.sort(key=lambda p: (str(p.get("created_at") or ""), str(p.get("id"))))
    return posts


def select_next_posts(queue: list[dict], state: dict, limit: int) -> list[dict]:
    processed = state.get("processed", {})
    todo = [p for p in queue if p["id"] not in processed]
    return todo[: max(0, int(limit))]


def post_char_count(post: dict) -> int:
    return len(post.get("title", "")) + sum(len(p) for p in post.get("paragraphs", []))


def post_chars_without_space(post: dict) -> str:
    return re.sub(r"\s+", "", post.get("title", "") + "".join(post.get("paragraphs", [])))


# ---------------------------------------------------------------------------
# git pull
# ---------------------------------------------------------------------------
def find_repo_root(start: Path) -> Optional[Path]:
    cur = start.resolve()
    for d in (cur, *cur.parents):
        if (d / ".git").exists():
            return d
    return None


def do_git_pull() -> None:
    repo = find_repo_root(BASE_DIR)
    if not repo:
        log.warning("git 저장소가 아니어서 --pull 을 건너뜁니다.")
        return
    log.info(f"git pull --ff-only ({repo}) ...")
    try:
        res = subprocess.run(
            ["git", "-C", str(repo), "pull", "--ff-only"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        )
    except Exception as e:
        log.warning(f"git pull 실행 실패: {e}")
        return
    if res.returncode == 0:
        out = (res.stdout or "").strip()
        log.info(f"git pull 완료: {out.splitlines()[-1] if out else '최신 상태'}")
    else:
        err = (res.stderr or res.stdout or "").strip()
        log.warning(f"git pull 실패 (로컬 큐로 계속 진행): {err[:300]}")


# ---------------------------------------------------------------------------
# dry-run
# ---------------------------------------------------------------------------
def cmd_dry_run(cfg: dict, state: dict, queue: list[dict], args: argparse.Namespace) -> int:
    mode = "publish" if args.publish else str(cfg.get("mode") or "draft").strip().lower()
    processed = state.get("processed", {})
    todo = [p for p in queue if p["id"] not in processed]
    limit = max(1, int(cfg.get("max_posts_per_run", 1)))

    print("[DRY-RUN] 브라우저를 열지 않고 큐만 확인합니다.")
    print(f"설정 파일      : {cfg.get('_source')}")
    if cfg.get("_source") != str(DEFAULT_CONFIG):
        print("                 (config.json 없음 → config.example.json 기본값 사용)")
    print(f"모드           : {mode}" + ("  (임시저장)" if mode == "draft" else "  (발행 — 되돌리기 어려움!)"))
    print(f"블로그 ID      : {cfg.get('blog_id')}")
    if str(cfg.get("blog_id")) == PLACEHOLDER_BLOG_ID:
        print("                 ※ placeholder 입니다. 실제 실행 전 config.json 에서 본인 ID로 바꿔 주세요.")
    print(f"큐             : {len(queue)}편 중 {len(queue) - len(todo)}편 처리됨, {len(todo)}편 대기")
    print(f"1회 최대 처리  : {limit}편")
    if not todo:
        print("다음 발행 글   : (없음 — 모든 글이 처리되었습니다)")
        return 0

    nxt = todo[0]
    profile = resolve_profile_dir(cfg)
    print("")
    print(f"다음 발행 글   : {nxt['id']}  ({nxt.get('_file')})")
    print(f"  제목         : {nxt['title']}")
    print(f"  카테고리     : {nxt['category'] or '(없음)'}")
    print(f"  태그({len(nxt['tags'])}개)   : {', '.join(nxt['tags']) if nxt['tags'] else '(없음)'}")
    print(f"  글자 수      : {post_char_count(nxt):,}자 (제목 포함, 본문 {len(nxt['paragraphs'])}문단)")
    print(f"  외부 링크    : {nxt.get('external_link') or '(없음)'}")
    print(f"  작성일       : {nxt.get('created_at') or '(없음)'}")
    print(f"  대상 URL     : {WRITE_URLS[0].format(blog_id=cfg.get('blog_id'))}")
    print(f"  프로필 폴더  : {profile}  ({'있음' if profile.exists() else '아직 없음'})")
    print(f"  예상 동작    : {'임시저장' if mode == 'draft' else '발행'} {min(limit, len(todo))}편")
    print("")
    print("큐 목록:")
    for i, p in enumerate(queue, 1):
        mark = "✓" if p["id"] in processed else ("→" if p is nxt else " ")
        print(f"  {mark} {i}. {p['id']} — {p['title']}")
    return 0


# ---------------------------------------------------------------------------
# Playwright (브라우저를 쓰는 명령에서만 지연 import)
# ---------------------------------------------------------------------------
class LoginRequired(RuntimeError):
    pass


class EditorError(RuntimeError):
    pass


def _pw():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return sync_playwright
    except Exception as e:  # pragma: no cover - 환경 의존
        raise SystemExit(
            "playwright 가 설치되어 있지 않습니다.\n"
            "  setup-windows.bat 을 먼저 실행하거나\n"
            "  python -m pip install -r requirements.txt && python -m playwright install chromium\n"
            f"  ({type(e).__name__}: {e})"
        )


def is_login_url(url: str) -> bool:
    u = url or ""
    return "nid.naver.com" in u or "nidlogin" in u


def launch_context(pw, cfg: dict, headless: Optional[bool] = None):
    profile_dir = resolve_profile_dir(cfg)
    profile_dir.mkdir(parents=True, exist_ok=True)
    use_headless = bool(cfg.get("headless", False)) if headless is None else bool(headless)
    kwargs: dict[str, Any] = dict(
        user_data_dir=str(profile_dir),
        headless=use_headless,
        viewport={"width": 1440, "height": 960},
        locale="ko-KR",
        timezone_id="Asia/Seoul",
        args=["--disable-blink-features=AutomationControlled"],
    )
    channel = str(cfg.get("channel") or "").strip()
    if channel:
        kwargs["channel"] = channel
    try:
        ctx = pw.chromium.launch_persistent_context(**kwargs)
    except Exception as e:
        raise SystemExit(
            "Chromium 브라우저를 실행하지 못했습니다.\n"
            "  python -m playwright install chromium 을 실행했는지 확인해 주세요.\n"
            f"  프로필 폴더: {profile_dir}\n  ({type(e).__name__}: {e})"
        )
    ctx.set_default_timeout(15000)
    return ctx


def get_page(ctx):
    return ctx.pages[0] if ctx.pages else ctx.new_page()


def auth_cookies_present(ctx) -> bool:
    try:
        cookies = ctx.cookies(["https://blog.naver.com", "https://www.naver.com", "https://nid.naver.com"])
    except Exception:
        try:
            cookies = ctx.cookies()
        except Exception:
            return False
    names = {c.get("name") for c in cookies}
    return all(n in names for n in AUTH_COOKIES)


def probe_myblog_logged_in(page) -> bool:
    """로그인 상태이면 MyBlog.naver 가 열리고, 아니면 nid.naver.com 으로 튕긴다."""
    try:
        page.goto(MYBLOG_PROBE_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(1500)
        return not is_login_url(page.url)
    except Exception:
        return not is_login_url(page.url)


def login_guidance() -> str:
    return (
        "네이버 로그인이 필요합니다.\n"
        "  이 스크립트는 로그인을 자동화하지 않습니다.\n"
        "  먼저 아래를 실행해 열린 브라우저 창에서 직접 로그인해 주세요:\n"
        "      python sync_naver.py --login-check\n"
        "  · 로그인 화면의 '로그인 상태 유지'를 꼭 체크하세요.\n"
        "  · 2차 인증(휴대폰 확인)이 나오면 직접 완료하세요."
    )


# --- DOM helpers -----------------------------------------------------------
def find_visible(scope, candidates: list[str], timeout: float = 3.0, poll: float = 0.25):
    """후보 셀렉터를 순서대로 시도해 처음 '보이는' 요소(로케이터)를 반환."""
    deadline = time.time() + max(0.0, timeout)
    while True:
        for sel in candidates:
            try:
                loc = scope.locator(sel)
                n = loc.count()
            except Exception:
                continue
            for i in range(min(n, 30)):
                cand = loc.nth(i)
                try:
                    if cand.is_visible():
                        return cand
                except Exception:
                    continue
        if time.time() >= deadline:
            return None
        time.sleep(poll)


def any_visible(scope, candidates: list[str], timeout: float = 0.0) -> bool:
    return find_visible(scope, candidates, timeout=timeout) is not None


def get_editor_frame(page):
    for sel in SEL["editor_frame"]:
        try:
            el = page.query_selector(sel)
        except Exception:
            el = None
        if el:
            try:
                fr = el.content_frame()
            except Exception:
                fr = None
            if fr:
                return fr
    return page.main_frame


def wait_for_editor(page, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        for sel in SEL["editor_frame"]:
            try:
                if page.query_selector(sel):
                    time.sleep(1.5)  # 프레임 내부 렌더 여유
                    return True
            except Exception:
                continue
        time.sleep(0.5)
    return False


def dismiss_popups(frame) -> None:
    for key in ("help_close", "recover_cancel"):
        btn = find_visible(frame, SEL[key], timeout=1.5)
        if btn:
            try:
                btn.click()
                time.sleep(0.4)
                log.info(f"팝업 닫음 ({key})")
            except Exception:
                pass


def save_screenshot(page, name: str) -> Optional[Path]:
    try:
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^0-9A-Za-z가-힣_.-]+", "_", name)[:80]
        path = SHOT_DIR / f"{safe}-{_dt.datetime.now():%Y%m%d-%H%M%S}.png"
        page.screenshot(path=str(path), full_page=False)
        return path
    except Exception as e:
        log.warning(f"스크린샷 저장 실패: {e}")
        return None


def draft_count(frame) -> Optional[int]:
    btn = find_visible(frame, SEL["save_count"], timeout=2.0)
    if not btn:
        return None
    try:
        aria = btn.get_attribute("aria-label") or ""
    except Exception:
        aria = ""
    m = re.search(r"(\d+)\s*개", aria)
    return int(m.group(1)) if m else None


def title_is_empty(frame) -> bool:
    return find_visible(frame, SEL["title_placeholder"], timeout=1.0) is not None


def doc_text_length(frame) -> int:
    try:
        text = frame.evaluate("() => document.body ? document.body.innerText : ''") or ""
        return len(re.sub(r"\s+", "", text))
    except Exception:
        return -1


def goto_editor(page, blog_id: str):
    """글쓰기 화면으로 이동해 에디터 프레임을 반환. 로그인 화면이면 LoginRequired."""
    last_reason = ""
    for tpl in WRITE_URLS:
        url = tpl.format(blog_id=blog_id)
        log.info(f"글쓰기 화면 열기: {url}")
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
        except Exception as e:
            last_reason = f"{type(e).__name__}: {e}"
            log.warning(f"페이지 이동 실패: {last_reason}")
            continue
        page.wait_for_timeout(1200)
        if is_login_url(page.url):
            raise LoginRequired(f"로그인 화면으로 이동됨: {page.url}")
        if wait_for_editor(page, timeout=20.0):
            frame = get_editor_frame(page)
            dismiss_popups(frame)
            return frame
        last_reason = f"에디터 프레임(#mainFrame)이 20초 안에 붙지 않음 (현재 URL: {page.url})"
        log.warning(last_reason)
    raise EditorError(last_reason or "글쓰기 화면을 열지 못했습니다.")


def open_publish_panel(page, frame) -> None:
    if any_visible(frame, SEL["publish_layer"], timeout=0.5):
        return
    opener = find_visible(frame, SEL["publish_open"], timeout=4.0)
    if not opener:
        raise EditorError("발행 버튼을 찾지 못했습니다 (SEL['publish_open'] 갱신 필요)")
    opener.click()
    for _ in range(24):
        if any_visible(frame, SEL["publish_layer"], timeout=0.25):
            time.sleep(0.6)
            return
        time.sleep(0.25)
    raise EditorError("발행 패널이 열리지 않았습니다 (SEL['publish_layer'] 갱신 필요)")


def close_publish_panel(page, frame) -> None:
    for _ in range(4):
        if not any_visible(frame, SEL["publish_layer"], timeout=0.3):
            return
        page.keyboard.press("Escape")
        time.sleep(0.6)


def clean_category(text: str) -> str:
    t = (text or "").strip()
    mark = SEL["category_child_mark"]
    if t.startswith(mark):
        t = t[len(mark):].strip()
    return t


def set_category(page, frame, name: str) -> bool:
    """발행 패널의 카테고리에서 name 과 정확히 같은 항목을 고른다. 못 찾으면 경고 후 False."""
    name = name.split(">")[-1].strip()
    open_publish_panel(page, frame)
    btn = find_visible(frame, SEL["category_open"], timeout=3.0)
    if not btn:
        log.warning("카테고리 버튼을 찾지 못했습니다 — 건너뜁니다.")
        return False
    try:
        if (btn.get_attribute("aria-expanded") or "") != "true":
            btn.click()
            time.sleep(1.0)
    except Exception:
        pass
    try:
        items = frame.locator(SEL["category_items"][0])
        n = items.count()
    except Exception:
        n = 0
    found = None
    names = []
    for i in range(min(n, 100)):
        it = items.nth(i)
        try:
            nm = clean_category(it.inner_text())
        except Exception:
            continue
        names.append(nm)
        if nm == name:
            found = it
            break
    if found is None:
        page.keyboard.press("Escape")
        time.sleep(0.4)
        log.warning(f"카테고리 '{name}' 을(를) 찾지 못했습니다 — 건너뜁니다. (있는 것: {', '.join(names[:15])})")
        return False
    try:
        found.click(timeout=5000)
    except Exception:
        try:
            found.evaluate("el => el.click()")
        except Exception:
            page.keyboard.press("Escape")
            return False
    time.sleep(0.8)
    log.info(f"카테고리 선택: {name}")
    return True


def set_visibility(page, frame, level: str) -> bool:
    cands = SEL["visibility"].get(level)
    if not cands:
        log.warning(f"알 수 없는 visibility 설정: {level!r} — 건너뜁니다.")
        return False
    open_publish_panel(page, frame)
    for sel in cands:
        try:
            if frame.locator(sel).count():
                frame.locator(sel).first.evaluate("e => e.click()")
                time.sleep(0.4)
                log.info(f"공개 설정: {level}")
                return True
        except Exception:
            continue
    log.warning(f"공개 설정 '{level}' 을(를) 찾지 못했습니다 — 건너뜁니다.")
    return False


def set_tags(page, frame, tags: list[str], cfg: dict) -> int:
    """발행 패널 안의 태그 입력란에 태그를 하나씩 입력."""
    if not tags:
        return 0
    open_publish_panel(page, frame)
    ti = find_visible(frame, SEL["tag_input"], timeout=3.0)
    if not ti:
        log.warning("태그 입력란을 찾지 못했습니다 — 태그를 건너뜁니다.")
        return 0
    delay = int(cfg.get("typing_delay_ms", 20))
    n = 0
    for t in tags[:30]:
        t = t.strip().lstrip("#").strip()
        if not t:
            continue
        try:
            ti.click()
            ti.press_sequentially(t, delay=delay)
            page.keyboard.press("Enter")
            time.sleep(0.35)
            n += 1
        except Exception as e:
            log.warning(f"태그 입력 실패({t}): {e}")
            break
        human_delay(cfg, 0.6, 1.5)
    log.info(f"태그 {n}개 입력")
    return n


# --- 글쓰기 ----------------------------------------------------------------
def fill_title(page, frame, title: str, cfg: dict) -> None:
    loc = find_visible(frame, SEL["title"], timeout=5.0)
    if not loc:
        raise EditorError("제목 입력 영역을 찾지 못했습니다 (SEL['title'] 갱신 필요)")
    loc.click()
    time.sleep(0.4)
    page.keyboard.type(title, delay=int(cfg.get("typing_delay_ms", 20)))
    time.sleep(0.4)
    if title_is_empty(frame):
        raise EditorError("제목이 입력되지 않았습니다 (placeholder 가 그대로 남아 있음)")
    log.info(f"제목 입력 완료 ({len(title)}자)")


ORDERED_RE = re.compile(r"^(\d+)\.\s+(.*)$", re.S)
BULLET_PREFIX = "• "


def _type_multiline(page, text: str, delay: int) -> None:
    """'\n' 로 나뉜 한 문단을 Shift+Enter(줄바꿈)로 이어 친다."""
    lines = text.split("\n")
    for j, line in enumerate(lines):
        if j > 0:
            page.keyboard.press("Shift+Enter")
            time.sleep(0.15)
        if line:
            page.keyboard.type(line, delay=delay)


def fill_body(page, frame, paragraphs: list[str], cfg: dict) -> None:
    body_loc = find_visible(frame, SEL["body"], timeout=8.0)
    if not body_loc:
        raise EditorError("본문 입력 영역을 찾지 못했습니다 (SEL['body'] 갱신 필요)")
    body_loc.click()
    time.sleep(0.4)
    delay = int(cfg.get("typing_delay_ms", 20))

    total = len(paragraphs)
    i = 0
    while i < total:
        para = paragraphs[i]

        # 1) 불릿 목록 묶음 ("• " 로 시작하는 연속 문단)
        if para.startswith(BULLET_PREFIX):
            run = []
            while i < total and paragraphs[i].startswith(BULLET_PREFIX):
                run.append(paragraphs[i][len(BULLET_PREFIX):])
                i += 1
            for j, item in enumerate(run):
                if j == 0:
                    page.keyboard.type("- ", delay=delay)
                _type_multiline(page, item, delay)
                page.keyboard.press("Enter")
                human_delay(cfg)
            # 빈 항목에서 한 번 더 Enter → 목록 빠져나오기
            page.keyboard.press("Enter")
            time.sleep(0.25)
            continue

        # 2) 번호 목록 묶음 ("1. ", "2. " ... 연속 문단)
        m = ORDERED_RE.match(para)
        if m:
            run = []
            while i < total:
                mm = ORDERED_RE.match(paragraphs[i])
                if not mm:
                    break
                run.append(mm.group(2))
                i += 1
            for j, item in enumerate(run):
                if j == 0:
                    page.keyboard.type("1. ", delay=delay)
                _type_multiline(page, item, delay)
                page.keyboard.press("Enter")
                human_delay(cfg)
            page.keyboard.press("Enter")
            time.sleep(0.25)
            continue

        # 3) 일반 문단 / 소제목(■, ▸) / 표 텍스트(줄바꿈 포함)
        _type_multiline(page, para, delay)
        i += 1
        if i < total:
            page.keyboard.press("Enter")
            time.sleep(0.25)
            human_delay(cfg)
        if i % 10 == 0:
            log.info(f"  본문 입력 진행: {i}/{total} 문단")

    time.sleep(0.5)
    expected = len(post_chars_without_space({"title": "", "paragraphs": paragraphs}))
    actual = doc_text_length(frame)
    if actual >= 0 and expected > 0:
        ratio = actual / expected
        if ratio < 0.6:
            raise EditorError(
                f"본문 입력이 덜 된 것 같습니다 (화면 글자 {actual}자 / 원문 {expected}자, {ratio:.0%}). "
                "에디터 포커스가 빠졌을 수 있습니다."
            )
    log.info(f"본문 입력 완료 ({total}문단, 원문 {expected:,}자)")


def verify_saved_draft(frame, before: Optional[int], after: Optional[int]) -> bool:
    """임시저장 성공 판정. 개수를 읽을 수 있으면 증가 여부로 판단."""
    if before is not None and after is not None:
        return after > before
    return True  # 개수를 못 읽는 경우 클릭 자체는 성공한 것으로 본다(로그에 경고)


def process_post(page, frame, post: dict, mode: str, cfg: dict) -> dict:
    """한 편을 에디터에 쓰고 draft/publish 까지 진행. 성공 시 결과 dict."""
    pid = post["id"]
    log.info("=" * 60)
    log.info(f"[{pid}] 시작 — {post['title']}")
    log.info(f"[{pid}] 모드: {mode}  "
             f"({len(post['paragraphs'])}문단, {post_char_count(post):,}자, 태그 {len(post['tags'])}개)")

    before_count = draft_count(frame)
    log.info(f"[{pid}] 임시저장 개수(전): {before_count}")

    fill_title(page, frame, post["title"], cfg)
    human_delay(cfg)
    fill_body(page, frame, post["paragraphs"], cfg)
    human_delay(cfg)

    # 카테고리/태그는 발행 패널 안에만 있다.
    try:
        open_publish_panel(page, frame)
        if cfg.get("select_category") and post.get("category"):
            set_category(page, frame, post["category"])
        if post.get("tags"):
            set_tags(page, frame, post["tags"], cfg)
        if mode == "publish" and cfg.get("visibility"):
            set_visibility(page, frame, str(cfg["visibility"]))
        if mode == "draft":
            close_publish_panel(page, frame)
    except EditorError as e:
        log.warning(f"[{pid}] 카테고리/태그 설정 중 문제: {e}")
        close_publish_panel(page, frame)

    human_delay(cfg)

    # ---- 최종 동작 ---------------------------------------------------------
    if mode == "draft":
        save = find_visible(frame, SEL["save_draft"], timeout=5.0)
        if not save:
            raise EditorError("임시저장(저장) 버튼을 찾지 못했습니다 (SEL['save_draft'] 갱신 필요)")
        save.click()
        page.wait_for_timeout(2500)
        after_count = draft_count(frame)
        ok = verify_saved_draft(frame, before_count, after_count)
        shot = save_screenshot(page, f"{pid}-draft")
        log.info(f"[{pid}] 임시저장 클릭 완료 — 임시저장 수 {before_count} → {after_count}")
        if not ok:
            raise EditorError(
                f"임시저장이 안 된 것 같습니다 (임시저장 수 {before_count} → {after_count}). "
                f"스크린샷: {shot}"
            )
        if before_count is None or after_count is None:
            log.warning(f"[{pid}] 임시저장 개수를 읽지 못해 클릭 성공만 확인했습니다. 브라우저/앱에서 꼭 확인하세요. 스크린샷: {shot}")
        else:
            log.info(f"[{pid}] 임시저장 확인용 스크린샷: {shot}")
        return {"mode": "draft", "draft_count_before": before_count, "draft_count_after": after_count}

    # publish mode (되돌리기 어려움)
    if title_is_empty(frame):
        raise EditorError("제목이 비어 있어 발행을 중단했습니다.")
    open_publish_panel(page, frame)
    confirm = find_visible(frame, SEL["publish_confirm"], timeout=5.0)
    if not confirm:
        raise EditorError("최종 발행 버튼을 찾지 못했습니다 (SEL['publish_confirm'] 갱신 필요)")
    log.warning(f"[{pid}] 발행 버튼 클릭 — 되돌리기 어려운 작업입니다.")
    confirm.click()
    page.wait_for_timeout(3000)
    still_open = any_visible(frame, SEL["publish_layer"], timeout=1.5)
    shot = save_screenshot(page, f"{pid}-publish")
    if still_open:
        raise EditorError(f"발행 패널이 닫히지 않았습니다 — 발행이 안 됐을 수 있습니다. 스크린샷: {shot}")
    log.info(f"[{pid}] 발행 완료. 스크린샷: {shot}")
    return {"mode": "publish", "url": page.url}


# --- 명령: --login-check ----------------------------------------------------
def cmd_login_check(cfg: dict, args: argparse.Namespace) -> int:
    sync_playwright = _pw()
    timeout = int(cfg.get("login_timeout_sec", 300))
    if bool(cfg.get("headless", False)):
        log.warning("--login-check 는 브라우저 창이 보여야 하므로 headless 를 끄고 실행합니다.")

    with sync_playwright() as pw:
        ctx = launch_context(pw, cfg, headless=False)
        try:
            page = get_page(ctx)
            if auth_cookies_present(ctx) and probe_myblog_logged_in(page):
                log.info("✅ 네이버 로그인 상태: 로그인됨")
                log.info(f"   프로필 폴더: {resolve_profile_dir(cfg)}")
                return 0

            # 로그인 페이지를 열어 사람이 직접 로그인하도록 둔다 (로그인 자동화 안 함).
            log.info("=" * 64)
            log.info("네이버 로그인이 확인되지 않았습니다.")
            log.info("곧 열리는 브라우저 창에서 '직접' 로그인해 주세요.")
            log.info("  · 로그인 화면의 '로그인 상태 유지' 를 꼭 체크하세요.")
            log.info("  · 2차 인증(휴대폰 확인)이 나오면 직접 완료하세요.")
            log.info(f"  · {timeout}초 안에 로그인하면 자동으로 감지해 프로필에 저장합니다.")
            log.info("=" * 64)
            try:
                page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            except Exception as e:
                log.warning(f"로그인 페이지 이동 실패: {e}")

            deadline = time.time() + timeout
            last_note = 0.0
            while time.time() < deadline:
                time.sleep(2.0)
                if auth_cookies_present(ctx):
                    time.sleep(1.5)
                    if probe_myblog_logged_in(page):
                        log.info("✅ 로그인 확인됨 — 이 프로필에 로그인 상태가 저장되었습니다.")
                        log.info(f"   프로필 폴더: {resolve_profile_dir(cfg)}")
                        return 0
                if time.time() - last_note > 30:
                    left = int(max(0, deadline - time.time()))
                    log.info(f"  ... 로그인 대기 중 ({left}초 남음)")
                    last_note = time.time()
            log.error("⏰ 로그인 확인 시간이 끝났습니다. 아무것도 저장하지 않고 종료합니다.")
            log.error("   다시 `python sync_naver.py --login-check` 를 실행해 주세요.")
            return 1
        finally:
            try:
                ctx.close()
            except Exception:
                pass


# --- 명령: --check-selectors ------------------------------------------------
SELECTOR_KEYS = (
    "editor_frame", "title", "title_placeholder", "body", "save_draft", "save_count",
    "publish_open", "publish_layer", "publish_confirm", "category_open", "tag_input",
)


def cmd_check_selectors(cfg: dict, args: argparse.Namespace) -> int:
    """에디터 UI가 바뀌었을 때 어느 셀렉터가 살아있는지 진단한다 (로그인 필요)."""
    validate_execution_config(cfg)
    sync_playwright = _pw()
    report: list[str] = []
    with sync_playwright() as pw:
        ctx = launch_context(pw, cfg)
        try:
            page = get_page(ctx)
            if not auth_cookies_present(ctx):
                log.error(login_guidance())
                return 2
            try:
                frame = goto_editor(page, str(cfg["blog_id"]))
            except LoginRequired:
                log.error(login_guidance())
                return 2
            except EditorError as e:
                shot = save_screenshot(page, "selector-editor-fail")
                log.error(f"에디터를 열지 못했습니다: {e}\n스크린샷: {shot}")
                return 1

            report.append(f"URL: {page.url}")
            for key in SELECTOR_KEYS:
                for sel in SEL[key]:
                    try:
                        n = frame.locator(sel).count()
                        vis = False
                        for i in range(min(n, 10)):
                            try:
                                if frame.locator(sel).nth(i).is_visible():
                                    vis = True
                                    break
                            except Exception:
                                continue
                    except Exception as e:
                        n, vis = -1, False
                    report.append(f"[{'OK ' if vis else '   '}] count={n:>3}  {key}: {sel}")

            # 발행 패널을 열어 패널 안 셀렉터도 확인
            try:
                open_publish_panel(page, frame)
                for key in ("publish_layer", "publish_confirm", "category_open", "tag_input"):
                    for sel in SEL[key]:
                        try:
                            n = frame.locator(sel).count()
                            vis = any(frame.locator(sel).nth(i).is_visible() for i in range(min(n, 10)))
                        except Exception:
                            n, vis = -1, False
                        report.append(f"[{'OK ' if vis else '   '}] count={n:>3}  {key}(패널): {sel}")
                close_publish_panel(page, frame)
            except Exception as e:
                report.append(f"발행 패널 열기 실패: {e}")

            # DOM 덤프도 남겨 둔다 (사람이 직접 확인용)
            try:
                dom = frame.content()
                LOG_DIR.mkdir(parents=True, exist_ok=True)
                (LOG_DIR / "editor-dom-snapshot.html").write_text(dom, encoding="utf-8")
                report.append(f"DOM 스냅샷: {LOG_DIR / 'editor-dom-snapshot.html'}")
            except Exception:
                pass
            shot = save_screenshot(page, "selector-check")
            report.append(f"스크린샷: {shot}")
            text = "\n".join(report)
            (LOG_DIR / "selector-report.txt").write_text(text + "\n", encoding="utf-8")
            print(text)
            log.info(f"셀렉터 진단 결과를 저장했습니다: {LOG_DIR / 'selector-report.txt'}")
            return 0
        finally:
            try:
                ctx.close()
            except Exception:
                pass


# --- 명령: 일반 실행 --------------------------------------------------------
def cmd_sync(cfg: dict, state: dict, queue: list[dict], args: argparse.Namespace) -> int:
    validate_execution_config(cfg)
    if args.pull:
        do_git_pull()
        queue = load_queue()

    mode = "publish" if args.publish else str(cfg.get("mode") or "draft").strip().lower()
    if mode == "publish":
        log.warning("⚠ 발행 모드로 실행합니다 — 글이 바로 공개됩니다 (되돌리기 어려움).")
    else:
        log.info("임시저장(draft) 모드로 실행합니다.")

    limit = int(cfg.get("max_posts_per_run", 1))
    targets = select_next_posts(queue, state, limit)
    if not targets:
        log.info("처리할 새 글이 없습니다. (모든 큐가 state.json 에서 처리됨)")
        return 0

    log.info(f"이번 실행 대상: {len(targets)}편 — {', '.join(p['id'] for p in targets)}")
    sync_playwright = _pw()
    rc = 0
    with sync_playwright() as pw:
        ctx = launch_context(pw, cfg)
        page = None
        try:
            page = get_page(ctx)
            if not auth_cookies_present(ctx):
                raise LoginRequired("브라우저 프로필에 네이버 로그인 쿠키가 없습니다.")
            # 쿠키가 있어도 만료됐을 수 있으니 MyBlog 로 한 번 확인
            if not probe_myblog_logged_in(page):
                raise LoginRequired("네이버 세션이 만료된 것 같습니다.")

            for idx, post in enumerate(targets):
                frame = None
                try:
                    frame = goto_editor(page, str(cfg["blog_id"]))
                    result = process_post(page, frame, post, mode, cfg)
                    mark_processed(state, post["id"], post, mode, **result)
                    log.info(f"[{post['id']}] ✅ 완료 — state.json 에 기록했습니다.")
                except LoginRequired:
                    raise
                except Exception as e:
                    shot = save_screenshot(page, f"{post['id']}-error") if page else None
                    log.error(f"[{post['id']}] ❌ 실패: {type(e).__name__}: {e}")
                    log.error(f"    스크린샷: {shot}")
                    log.debug(traceback.format_exc())
                    rc = 1
                    break
                if idx < len(targets) - 1:
                    log.info("다음 글 전에 잠시 쉬어 갑니다 ...")
                    human_delay(cfg)
        except LoginRequired as e:
            log.error(f"중단 — {e}\n\n{login_guidance()}")
            rc = 2
        finally:
            try:
                ctx.close()
            except Exception:
                pass

    processed_now = len(state.get("processed", {}))
    log.info("=" * 60)
    log.info(f"실행 종료 (exit={rc}) — 처리 누적 {processed_now}/{len(queue)}편")
    return rc


# --- 명령: --mark-done ------------------------------------------------------
def cmd_mark_done(state: dict, queue: list[dict], post_id: str) -> int:
    post_id = (post_id or "").strip()
    if not post_id:
        log.error("--mark-done 뒤에 글 id 를 적어 주세요. 예: --mark-done 00-policy")
        return 1
    post = next((p for p in queue if p["id"] == post_id), None)
    if not post:
        ids = ", ".join(p["id"] for p in queue)
        log.error(f"큐에 없는 id 입니다: {post_id}\n  있는 id: {ids}")
        return 1
    if post_id in state.get("processed", {}):
        log.info(f"이미 처리된 id 입니다: {post_id}")
        return 0
    mark_processed(state, post_id, post, "manual")
    log.info(f"✅ 수동 완료 처리: {post_id} — {post['title']}")
    return 0


# ---------------------------------------------------------------------------
def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="smart-marketing-blog posts-queue -> 네이버 블로그 임시저장/발행 (Playwright)",
    )
    p.add_argument("--dry-run", action="store_true", help="브라우저 없이 다음 글 1편 미리보기")
    p.add_argument("--login-check", action="store_true", help="로그인 상태 확인 (수동 로그인 대기)")
    p.add_argument("--mark-done", metavar="ID", help="수동으로 글을 처리 완료로 표시 (예: 00-policy)")
    p.add_argument("--check-selectors", action="store_true", help="에디터 셀렉터 진단 (UI 변경 시)")
    p.add_argument("--pull", action="store_true", help="실행 전 git pull --ff-only")
    p.add_argument("--publish", action="store_true", help="config mode와 무관하게 발행 모드로 실행 (주의)")
    p.add_argument("--config", metavar="PATH", help="config.json 경로 (기본: naver-sync/config.json)")
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = build_arg_parser().parse_args(argv)
    log_path = setup_logging()
    log.info(f"=== naver-sync 시작 {now_iso()} (python {sys.version.split()[0]}) ===")
    log.info(f"로그 파일: {log_path}")

    cfg_path = Path(args.config).expanduser() if args.config else DEFAULT_CONFIG
    # 설정: 실행 모드가 아니면 config.json 이 없어도 example 값으로 동작
    needs_real_config = not (args.dry_run or args.login_check or args.mark_done)
    try:
        cfg = load_config(cfg_path, for_execution=needs_real_config)
    except SystemExit as e:
        log.error(str(e))
        return 1
    state = load_state()
    queue = load_queue()

    if args.mark_done:
        return cmd_mark_done(state, queue, args.mark_done)
    if args.dry_run:
        return cmd_dry_run(cfg, state, queue, args)
    if args.login_check:
        return cmd_login_check(cfg, args)
    if args.check_selectors:
        return cmd_check_selectors(cfg, args)
    return cmd_sync(cfg, state, queue, args)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log.warning("사용자가 중단했습니다 (Ctrl+C).")
        sys.exit(130)
