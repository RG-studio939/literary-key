# 문학 자물쇠 — 백엔드 (5차 · Spring Boot)

웹·REST API·DB·작업 큐·예외 처리를 맡는 Spring Boot 서버. 암호·경로·키·AI 생성은 파이썬 엔진 서비스(8100)를 `WebClient`로 호출한다.

```
브라우저 ──> Spring Boot (8080) ──> 엔진 서비스 (8100, 내부) ──> OpenAI
```

## 계층 구조 (AIVLE 5차 미니프로젝트 패턴 그대로)

| 계층 | 클래스 | 역할 |
|---|---|---|
| Domain | `LockJob`, `JobStatus` | 잠금 작업 엔티티 (상태·공개문장·비트·잠긴파일·키) |
| Repository | `LockJobRepository` | `JpaRepository` 상속 |
| Service | `LockService` (생성자 주입), `GenerationWorker` (`@Async`) | 잠금/열기/수수께끼, 비동기 생성 |
| Engine | `EngineClient` (`WebClient`) | 파이썬 엔진 호출, 오류를 `EngineException`으로 변환 |
| Controller | `LockController` | REST 엔드포인트 |
| Exception | `GlobalExceptionHandler` (`@RestControllerAdvice`) | 404/400/409/422/502 정제 |
| Config | `WebConfig` | CORS |

## API 정의서

| 메서드 | 경로 | 입력 | 출력 | 설명 |
|---|---|---|---|---|
| POST | `/api/lock` | multipart `file`, `mode?` | `{jobId, status}` | 잠금 요청 → 작업 번호 (생성은 비동기) |
| GET | `/api/jobs/{id}` | — | `{jobId, status, publicSentence, bits, error}` | 작업 상태 폴링 |
| GET | `/api/jobs/{id}/result` | — | `{status, key, lockedB64, publicSentence}` | 완료 결과 (키·잠긴 파일 **한 번만**) |
| POST | `/api/unlock` | multipart `file`(.locked), `key` | 평문 파일 다운로드 | 키로 열기 (동기) |
| POST | `/api/riddle` | multipart `file`(.locked) | `{publicSentence}` | 수수께끼 보기 |

오류 코드: 400 잘못된 입력 · 404 작업 없음 · 409 DB 버전 불일치 · 422 키 틀림 · 502 생성 실패.

## 비동기 생성 흐름

생성이 문항당 ~1분이라 바로 응답하지 않는다.

1. `POST /api/lock` → 작업 저장(PENDING) + `GenerationWorker.generate()`를 **별도 스레드**(`@Async`)로 시작 → `{jobId}` 즉시 반환
2. 프론트가 `GET /api/jobs/{id}`를 주기적으로 조회 (PENDING → DONE/FAILED)
3. DONE이면 `GET /api/jobs/{id}/result`로 키·잠긴 파일을 **한 번** 받고, 서버는 즉시 지운다

> `@Async`는 다른 빈에서 호출해야 동작하므로 `GenerationWorker`를 `LockService`와 분리했다. `createJob`은 일부러 트랜잭션을 걸지 않는다 — `save`가 먼저 커밋되어야 비동기 스레드가 그 작업을 찾을 수 있기 때문.

## 보안 설계

- **규칙 DB(works.json 등)는 엔진 안에만.** Spring Boot·프론트엔드는 보지 못한다 = 실험의 "규칙 비공개" 조건.
- **키는 result에서 한 번만** 내려주고 서버가 지운다 (키를 가진 사람만 열 수 있다는 모델). *데모 단순화이며, 운영에선 서버가 키를 아예 보관하지 않도록 바꾼다.*
- OpenAI 키는 엔진 서비스의 환경변수에만.

## 추가 도구

| 도구 | 위치 | 쓰임 |
|---|---|---|
| **Swagger/OpenAPI** | `/swagger-ui.html`, 명세 `/v3/api-docs` | API를 눈으로 보고 바로 호출·테스트 |
| **Actuator + 메트릭** | `/actuator/health`, `/actuator/metrics`, `/actuator/prometheus` | 응답 지연시간·처리량(`http.server.requests`) — 통신 직무 지표 |
| **Docker Compose** | 루트 `docker-compose.yml` | 엔진+백엔드 한 번에 실행 (6차 밑작업) |
| **Gradle Wrapper** | `./gradlew` | Gradle 설치 없이 빌드 (버전 8.7 고정) |
| **컨트롤러 테스트** | `src/test/.../LockControllerTest` | `@WebMvcTest` 슬라이스 테스트 (엔진·DB 없이) |

## 실행

```bash
# 방법 1) 도커로 한 번에 (엔진 + 백엔드)
OPENAI_API_KEY=sk-... docker compose up --build
#   백엔드 http://localhost:8080 · Swagger http://localhost:8080/swagger-ui.html

# 방법 2) 따로 실행
#   엔진 (리포지토리 루트)
export OPENAI_API_KEY=sk-...
uvicorn engine_api:app --host 127.0.0.1 --port 8100
#   백엔드
cd backend
./gradlew bootRun        # 윈도우: gradlew.bat bootRun
./gradlew test           # 컨트롤러 테스트
```

## 다음 단계 (4차 · 프론트엔드, 바닐라 JS)

잠그기 → 작업 번호 → 상태 폴링 → 결과(키·파일) 화면, 열기 화면, 수수께끼 화면. `fetch`로 위 API 호출, CORS는 `WebConfig`에 열어 둠.
