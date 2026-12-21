"""엔진 API 자동 테스트 (가짜 AI로, OpenAI·인터넷 없이 돈 안 들고 돈다).

  pytest -q
"""
import base64
import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import engine
from engine_api import app

client = TestClient(app)
SECRET = "비밀 메시지: 1234".encode("utf-8")


# ------------------------------------------------------------------ 엔진 모듈 (직접 호출)
def test_lock_unlock_roundtrip():
    r = engine.lock(SECRET, mode="forward", mock=True)
    assert r["key"] and r["locked"] and r["public"]
    assert r["bits"] > 0
    opened = engine.unlock(r["locked"], r["key"])
    assert opened == SECRET


def test_wrong_key_fails():
    r = engine.lock(SECRET, mock=True)
    with pytest.raises(engine.WrongKeyError):
        engine.unlock(r["locked"], "v1-000000-0000")


def test_not_locked_file():
    with pytest.raises(engine.NotLockedError):
        engine.unlock(b"this is not a locked file", "v1-000000-0000")


def test_riddle_matches_public():
    r = engine.lock(SECRET, mock=True)
    assert engine.riddle(r["locked"]) == r["public"]


def test_explain_has_path():
    r = engine.lock(SECRET, mock=True)
    info = engine.explain(r["key"])
    assert info["work"] and info["모드"] and info["bits"] > 0


def test_public_sentence_is_not_the_key():
    # 공개 문장으로는 키를 만들 수 없어야 한다 (공개 문장은 키 계산에 안 쓰임)
    r = engine.lock(SECRET, mock=True)
    assert r["public"] not in r["key"]


# ------------------------------------------------------------------ HTTP API (FastAPI)
def _b64(b):
    return base64.b64encode(b).decode()


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_api_lock_unlock():
    res = client.post("/lock", json={"data_b64": _b64(SECRET), "mode": "forward", "mock": True})
    assert res.status_code == 200
    body = res.json()
    res2 = client.post("/unlock", json={"locked_b64": body["locked_b64"], "key": body["key"]})
    assert res2.status_code == 200
    assert base64.b64decode(res2.json()["data_b64"]) == SECRET


def test_api_unlock_wrong_key_422():
    res = client.post("/lock", json={"data_b64": _b64(SECRET), "mock": True})
    locked_b64 = res.json()["locked_b64"]
    res2 = client.post("/unlock", json={"locked_b64": locked_b64, "key": "v1-000000-0000"})
    assert res2.status_code == 422


def test_api_riddle():
    res = client.post("/lock", json={"data_b64": _b64(SECRET), "mock": True})
    body = res.json()
    res2 = client.post("/riddle", json={"locked_b64": body["locked_b64"]})
    assert res2.status_code == 200
    assert res2.json()["public"] == body["public"]
