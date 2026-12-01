# 🏡 똑똑이 비서실

류류님의 오늘을 한 화면에 모은 작은 대시보드입니다.

- 라이브: https://rayrayryuuryuu.github.io/secretary-room/
- 저장소: **공개**입니다. 개인 일정·메모는 이 저장소 파일에 들어 있지 않습니다.

## 구조 (2026-12-01 개편)

`index.html` 한 파일입니다.

- `#authGate` — 학습·성장 다이어리와 **같은 계정**(Supabase `qnvtnbeoqnbykwmqlasp` Auth)으로 로그인합니다. 회원가입 버튼은 없습니다.
- `#appRoot` — 로그인 전에는 `hidden` 이라 앱이 부팅되지 않고, 일정·할 일·정보·메모가 화면에도 DOM에도 그려지지 않습니다.
- 세션은 `localStorage['ttokttok-sb-session-v1']` 에만 두고 만료 전에 refresh token 으로 갱신합니다.

## 개인 데이터는 Supabase에 있습니다

`public.secretary_state` (기존 `diary_entries` / `diary_profiles` 와 별개 테이블)

| 컬럼 | 내용 |
|---|---|
| `user_id` uuid PK | `auth.users(id)` 참조. RLS 정책 `auth.uid() = user_id` 로 본인 행만 읽고 씁니다. |
| `content` jsonb | 운영 데이터 — `date`, `schedule[]`, `guide_blocks[]`, `check_default[]`, `groups[]`, `info[]`, `apps[]` |
| `prefs` jsonb | 사용자 조작 상태 — `check`(직접 추가·삭제·완료), `sched`(스케줄 완료), `todo`(할 일 완료), `hidden`(숨긴 안내: `key`·`label`·`text`·`at`), `memo`, `info`(정보 줄 별표 `starred`·직접 수정 `edits`) |
| `updated_at` timestamptz | 마지막 갱신 |

- 브라우저는 로그인 토큰으로 `GET/PATCH /rest/v1/secretary_state` 를 호출합니다. 체크·스케줄 완료·할 일 완료·숨긴 안내·메모·정보 별표/수정은 `localStorage` 와 DB에 함께 저장됩니다(이 기기에서 바로 보이고, 다른 기기에서도 이어짐).
- `할 일`은 체크하면 목록에서 숨겨지고, `완료 항목 다시 보기` 토글로 다시 볼 수 있습니다. `정보`는 `☆`로 그 줄을 카드 맨 위로 고정하고 `✎`로 제목·내용을 고칠 수 있습니다.
- 익명(비로그인) 키로는 이 테이블을 읽을 수 없습니다(`permission denied`).

### 데이터를 갱신하는 방법 (자동 업데이트용)

콘텐츠는 토큰이 있어야 하는 RPC 두 개로만 바꿉니다. 토큰은 DB의 `public.secretary_config`(RLS·권한 회수로 직접 읽기 불가)에 있고, **이 저장소에는 없습니다**.

```bash
# content 쓰기
curl -s -X POST "https://qnvtnbeoqnbykwmqlasp.supabase.co/rest/v1/rpc/secretary_set_content" \
  -H "apikey: sb_publishable_g6ueqIKFG3WiRBcqoHUvYg_YDoqb9tQ" \
  -H "Authorization: Bearer sb_publishable_g6ueqIKFG3WiRBcqoHUvYg_YDoqb9tQ" \
  -H "Content-Type: application/json" \
  --data-binary @payload.json     # {"p_token":"…","p_content":{…}}

# content + prefs 읽기 (숨긴 안내·완료 상태 확인용)
curl -s -X POST "https://qnvtnbeoqnbykwmqlasp.supabase.co/rest/v1/rpc/secretary_get_state" \
  -H "apikey: sb_publishable_g6ueqIKFG3WiRBcqoHUvYg_YDoqb9tQ" \
  -H "Authorization: Bearer sb_publishable_g6ueqIKFG3WiRBcqoHUvYg_YDoqb9tQ" \
  -H "Content-Type: application/json" -d '{"p_token":"…"}'
```

`content` 를 쓰면 화면은 5분 안(또는 탭을 다시 열 때) 새 내용으로 다시 그립니다. `schedule` 항목의 `t`+`s`, `guide_blocks` 항목의 `label`+`text` 가 숨김·완료 상태의 키이므로, 문구를 고치면 그 항목의 숨김/완료 상태는 초기화됩니다.

## 화면과 기능

- **오늘의 주요일정** — `스케쥴`(줄을 누르면 완료 → 회색 취소선, 한 번 더 누르면 해제) · `check`(직접 추가/삭제) · `안내`(날씨 배지 + 오늘·다가오는 일정·신청 마감·소식)
- **안내 항목 숨기기** — 왼쪽으로 스와이프(터치) 또는 항목에 마우스를 올려 나오는 `×`(PC) → 하단에 `실행 취소` 토스트(6초). 숨긴 항목은 `숨긴 안내 N개 다시 보기`로 한 번에 되돌립니다.
- **버튼 4개** — 할 일 / 정보 / 어플 / 메모
- **날씨** — 안내 배지를 누르면 상세(세종·서울, 72시간 강수, 시간대별, 10일). Open-Meteo를 브라우저에서 직접 부릅니다.
- **헤더** — 📖 다이어리 버튼, 헤더 가로 스와이프(48px)로 다이어리 이동, 로그아웃.

## 테스트 (Playwright)

개인정보가 없는 샘플 데이터(`test-fixture.json`)로 Supabase 응답을 가로채 검증합니다.

```bash
python3 -m http.server 8765        # 이 폴더에서
BASE=http://127.0.0.1:8765/ python3 test_gate.py        # 게이트·소스 비노출
BASE=http://127.0.0.1:8765/ python3 test_after_login.py # 로그인 후 화면·이동·날씨·헤더 스와이프·로그아웃
BASE=http://127.0.0.1:8765/ python3 test_app_db.py      # DB 로딩·스케줄 완료·스와이프 숨김/실행취소·저장
```

## ⚠️ 고칠 때 꼭 지킬 것

1. `#authGate` / `#appRoot[hidden]` 구조와 인증 IIFE(`showApp()` 뒤 `bootSecretary()` 한 번 부팅)를 그대로 둡니다.
2. **개인 일정·메모를 `index.html` 에 다시 적어 넣지 않습니다.** 데이터는 DB(`secretary_state.content`)에만 둡니다.
3. 공개 저장소이므로 본명·집 주소·전화번호·계정·진단명·아이 학교/반 같은 신상은 어디에도 넣지 않습니다(`<meta name="robots" content="noindex,nofollow">`).
4. `.top-actions`(다이어리·로그아웃)와 `bindHeaderSwipe()`, Open-Meteo 날씨 모달은 유지합니다.
