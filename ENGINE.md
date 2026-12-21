# 문학 자물쇠 — 엔진 서비스 (0단계)

웹 서비스(길 A)의 **엔진**. Spring Boot 백엔드가 이 파이썬 서비스를 호출한다.
암호·경로·키 생성·AI 공개 문장 생성은 전부 여기서 돌고, Spring Boot는 웹·API·DB·작업 큐·인증을 맡는다. 실험(공격·채점)과 웹이 **같은 엔진 하나**를 공유한다.

## 구조

```
브라우저 ──> Spring Boot (8080) ──> 엔진 서비스 (8100, 내부) ──> OpenAI
             웹·API·DB·큐·인증        암호·경로·키·생성           공개 문장 생성
```

- 엔진 서비스는 바깥(브라우저)에 직접 열지 않는다. Spring Boot만 호출한다.
- **규칙 DB(works.json 등)는 엔진 안에서만** 읽는다. 프론트엔드로 내보내지 않는다 = 실험의 "규칙 비공개" 조건과 동일.
- **API 키는 환경변수 `OPENAI_API_KEY`**로 주입. 코드·저장소에 두지 않는다.

## 파일

| 파일 | 역할 |
|---|---|
| `engine.py` | 엔진 API. `lock` / `unlock` / `riddle` / `explain` 을 데이터로 반환, 예외를 계층별로 구분 |
| `engine_api.py` | FastAPI 내부 서비스. `/health` `/lock` `/unlock` `/riddle` (바이너리는 base64) |
| `tests/test_engine.py` | pytest 자동 테스트 (가짜 AI로, OpenAI·비용 없이) |
| `requirements-engine.txt` | 엔진 의존성 |
| `Dockerfile.engine` · `.dockerignore` | 6차 배포용 컨테이너 |

## 실행

```bash
pip install -r requirements-engine.txt
export OPENAI_API_KEY=sk-...          # 실제 생성에 필요 (mock=true면 불필요)
uvicorn engine_api:app --host 127.0.0.1 --port 8100
# 문서: http://127.0.0.1:8100/docs
```

Docker:
```bash
docker build -f Dockerfile.engine -t litkey-engine .
docker run -e OPENAI_API_KEY=sk-... -p 8100:8100 litkey-engine
```

## API 요약 (Spring Boot가 호출)

| 메서드 | 경로 | 입력 | 출력 |
|---|---|---|---|
| GET | `/health` | — | `{status, db_version}` |
| POST | `/lock` | `{data_b64, mode?, mock?}` | `{locked_b64, key, public, bits, status, usage}` |
| POST | `/unlock` | `{locked_b64, key}` | `{data_b64}` |
| POST | `/riddle` | `{locked_b64}` | `{public}` |

- `key`는 `/lock` 응답에서 **한 번만** 돌려준다. 서버가 저장하지 않는다(키를 가진 사람만 연다).
- `mode`: `forward|backward|mixed` (없으면 주사위).
- 오류 코드: 400 잘못된 입력/잠긴 파일 아님 · 409 DB 버전 불일치 · 422 키 틀림 · 502 생성 실패.

## 테스트

```bash
pytest -q        # 10개, OpenAI 없이 통과
```

## 다음 단계 (5차 · Spring Boot)

- `com.litkey` 패키지 · `LockJob` Entity · `LockJobRepository` · `LockService`(생성자 주입) · `LockController`
- 엔드포인트: `POST /api/lock`(업로드) · `GET /api/jobs/{id}` · `GET /api/jobs/{id}/result` · `POST /api/unlock` · `POST /api/riddle` · `GET /api/stats`
- 생성이 ~1분이므로 **작업 큐**(요청 → 작업 번호 반환 → 상태 조회)
- `WebConfig`(CORS) · `application.yml` · H2 · Bean Validation · 사용자 정의 예외 + `@RestControllerAdvice` · `@Transactional`
- 엔진 호출은 `WebClient`로 `http://engine:8100`
