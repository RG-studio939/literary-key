"""
문학 자물쇠 - 엔진 서비스 (내부 HTTP API, FastAPI)

Spring Boot 백엔드가 이 서비스를 호출한다. 바깥(브라우저)에 직접 열지 않는다.
규칙 DB와 AI 생성은 이 서비스 안에서만 돌고, 결과만 Spring Boot로 넘긴다.

실행
  OPENAI_API_KEY=sk-... uvicorn engine_api:app --host 127.0.0.1 --port 8100
문서
  http://127.0.0.1:8100/docs  (FastAPI 자동 생성)

바이너리(잠긴 파일/평문)는 base64 문자열로 주고받는다.
"""
import base64

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import engine

app = FastAPI(title="문학 자물쇠 엔진", version="1.0")


# ------------------------------------------------------------------ 요청/응답 모델
class LockRequest(BaseModel):
    data_b64: str = Field(..., description="잠글 파일 내용 (base64)")
    mode: str | None = Field(None, description="forward|backward|mixed (없으면 주사위)")
    mock: bool = Field(False, description="True면 AI 없이 가짜 생성 (테스트용)")


class LockResponse(BaseModel):
    locked_b64: str
    key: str
    public: str
    bits: float
    status: str
    usage: dict


class UnlockRequest(BaseModel):
    locked_b64: str
    key: str


class UnlockResponse(BaseModel):
    data_b64: str


class RiddleRequest(BaseModel):
    locked_b64: str


# ------------------------------------------------------------------ 엔드포인트
@app.get("/health")
def health():
    return {"status": "ok", "db_version": engine.db_version()}


@app.post("/lock", response_model=LockResponse)
def lock(req: LockRequest):
    try:
        data = base64.b64decode(req.data_b64)
    except Exception:
        raise HTTPException(status_code=400, detail="data_b64 가 올바른 base64가 아니에요.")
    try:
        r = engine.lock(data, req.mode, mock=req.mock)
    except engine.GenerationError as e:
        raise HTTPException(status_code=502, detail=f"공개 문장 생성 실패: {e}")
    except engine.EngineError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return LockResponse(
        locked_b64=base64.b64encode(r["locked"]).decode(),
        key=r["key"], public=r["public"], bits=r["bits"],
        status=r["status"], usage=r["usage"],
    )


@app.post("/unlock", response_model=UnlockResponse)
def unlock(req: UnlockRequest):
    try:
        locked = base64.b64decode(req.locked_b64)
    except Exception:
        raise HTTPException(status_code=400, detail="locked_b64 가 올바른 base64가 아니에요.")
    try:
        data = engine.unlock(locked, req.key)
    except engine.NotLockedError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except engine.DbVersionError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except engine.WrongKeyError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return UnlockResponse(data_b64=base64.b64encode(data).decode())


@app.post("/riddle")
def riddle(req: RiddleRequest):
    try:
        locked = base64.b64decode(req.locked_b64)
    except Exception:
        raise HTTPException(status_code=400, detail="locked_b64 가 올바른 base64가 아니에요.")
    try:
        public = engine.riddle(locked)
    except engine.NotLockedError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"public": public}
