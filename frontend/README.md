# 문학 자물쇠 — 프론트엔드 (4차 · 바닐라 JS)

백엔드(Spring Boot, 8080)의 REST API를 `fetch`로 호출하는 한 페이지 웹.

| 파일 | 역할 |
|---|---|
| `index.html` | 잠그기 / 열기 / 수수께끼 탭 |
| `style.css` | 원고지(한국 문학)+낙관(인장) 디자인 |
| `app.js` | fetch 호출, 작업 상태 폴링, 다운로드, 백엔드 없을 때 데모 모드 |

## 화면

- **잠그기**: 파일+방식 → `POST /api/lock` → 작업 번호 → `GET /api/jobs/{id}` 폴링 → `GET /api/jobs/{id}/result` → 공개 문장·열쇠·잠긴 파일 내려받기
- **열기**: 잠긴 파일+열쇠 → `POST /api/unlock` → 원본 내려받기
- **수수께끼**: 잠긴 파일 → `POST /api/riddle` → 공개 문장

## 실행

정적 파일이라 서버만 있으면 된다. VS Code Live Server(기본 포트 5500) 권장 — 백엔드 CORS가 5500을 허용한다.

```bash
# 예: 파이썬 간이 서버
python -m http.server 5500
# http://localhost:5500
```

백엔드 주소를 바꾸려면 `app.js`의 `API_BASE` 또는 `window.LITKEY_API`를 설정.
백엔드에 연결되지 않으면 자동으로 **데모 모드**(예시 문장)로 보여 준다.
