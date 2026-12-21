"""
문학 자물쇠 - 엔진 API (프로그래밍 인터페이스)

웹 서비스(Spring Boot)가 호출하는 '엔진'. CLI가 화면에 출력하던 일을,
여기서는 전부 '데이터(dict/bytes)'로 돌려준다.

  lock(data, mode)    경로를 굴리고 공개 문장을 생성해 파일을 잠근다
  unlock(locked, key) 키로 파일을 연다
  riddle(locked)      잠긴 파일의 공개 문장(수수께끼)만 읽는다
  explain(key)        키에 담긴 문학 경로를 설명한다 (정답지 — 공개 금지)

비밀 관리
  - OpenAI API 키는 환경변수 OPENAI_API_KEY 로 받는다 (코드·저장소에 두지 않는다).
  - 규칙 DB(works.json 등)는 이 서버 안에서만 읽는다. 바깥으로 내보내지 않는다.
"""
from functools import lru_cache

import core
import locker
import litlock
from core import bits
from keys import make_key_string, decode_key
from main import build_nodes
from llm import LLMError


# ------------------------------------------------------------------ 예외 (계층별로 구분)
class EngineError(Exception):
    """엔진 공통 예외."""


class NotLockedError(EngineError):
    """문학 자물쇠로 잠근 파일이 아님."""


class WrongKeyError(EngineError):
    """키가 틀렸거나 파일이 변조됨."""


class GenerationError(EngineError):
    """공개 문장 생성 실패(AI 호출 등)."""


class DbVersionError(EngineError):
    """파일을 잠근 DB 버전과 지금 DB 버전이 다름."""


# ------------------------------------------------------------------ DB (한 번만 읽어 캐시)
@lru_cache(maxsize=1)
def _db():
    """규칙 DB를 한 번 읽어 둔다. 서버 기동 중 바뀌지 않는다."""
    return core.load_db()


@lru_cache(maxsize=1)
def _cfg():
    return litlock.load_config()


def db_version():
    _, options = _db()
    return options["version"]


# ------------------------------------------------------------------ 잠그기
def lock(data: bytes, mode=None, *, mock: bool = False, judge: bool = True) -> dict:
    """데이터를 잠근다.

    mode: 'forward'|'backward'|'mixed' 또는 '순행'|'역행'|'혼합' (None이면 주사위로)
    mock: True면 AI를 부르지 않고 가짜로 생성 (구조 검증·테스트용)

    돌려주는 것:
      {locked: bytes, key: str, public: str, bits: float, status: str, usage: dict}
    key 는 이 응답에서 한 번만 돌려준다. 저장하지 않는다. (키를 가진 사람만 열 수 있다)
    """
    works, options = _db()
    mode = litlock._mode(mode) if mode else None
    gen = litlock.make_generator(_cfg(), works, options, mock=mock, judge=judge,
                                 log=lambda *a, **k: None)
    state, path = locker.roll_path(works, options, mode)
    try:
        rec = gen.run(state, path)
    except LLMError as e:
        raise GenerationError(str(e)) from e
    raw, key = locker.lock_with_state(data, state, path, options, rec["public"])
    return {
        "locked": raw,
        "key": key,
        "public": rec["public"],
        "bits": round(bits(path), 2),
        "status": rec["status"],
        "usage": rec["usage"],
    }


# ------------------------------------------------------------------ 열기
def unlock(locked: bytes, key: str) -> bytes:
    """키로 파일을 연다. 평문 바이트를 돌려준다."""
    works, options = _db()
    try:
        version, _public, _header, _body = locker._read_header(locked)
    except ValueError as e:
        raise NotLockedError(str(e)) from e
    if version != options["version"]:
        raise DbVersionError(f"이 파일은 DB {version}로 잠겼는데, 지금 DB는 {options['version']}예요.")
    try:
        return locker.unlock_bytes(locked, key, works, options)
    except ValueError as e:
        raise WrongKeyError(str(e)) from e


# ------------------------------------------------------------------ 수수께끼 / 설명
def riddle(locked: bytes) -> str:
    """잠긴 파일에 붙은 공개 문장(수수께끼)만 읽는다. 키 계산에는 쓰지 않는 값."""
    try:
        _version, public_text, _header, _body = locker._read_header(locked)
    except ValueError as e:
        raise NotLockedError(str(e)) from e
    return public_text


def explain(key: str) -> dict:
    """키에 담긴 문학 경로를 풀어 설명한다. 정답지이므로 공개 화면에 쓰면 안 된다."""
    works, options = _db()
    try:
        state, path = decode_key(key, works, options, build_nodes(options))
    except Exception as e:
        raise WrongKeyError(f"키를 읽을 수 없어요: {e}") from e
    return {
        "work": f"{state.work()['작가']} 『{state.work()['작품명']}』",
        "sentence_id": state.sentence_id,
        "원문": state.sentence()["원문"],
        "배경": state.background,
        "모드": state.mode,
        "법칙": [f"{r} {op}" for r, op in state.rule_ops],
        "관점": [f"{v['인물']}·{v['정서']}·{v['루트']}" for v in state.views],
        "bits": round(bits(path), 2),
    }
