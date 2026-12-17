"""
문학 자물쇠 - AI 연결부

- OpenAIClient : OpenAI Responses API를 표준 라이브러리(urllib)만으로 부른다.
                 구조화 출력(JSON 스키마)을 요청하고, 모델이 지원하지 않으면 일반 JSON 지시로 물러난다.
                 429/5xx는 잠깐 기다렸다 다시 시도한다. 토큰 사용량을 모아 둔다.
- MockLLM      : 인터넷·API 키 없이 전체 흐름을 시험하는 가짜 AI.

API 키 규칙
- 키는 config.json에 적지 않는다. api_key_file(기본: api_key.txt) 또는 환경 변수 OPENAI_API_KEY에서 읽는다.
- 키는 화면·기록·보고서 어디에도 남기지 않는다. 오류 메시지에서도 가린다.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
API_URL = "https://api.openai.com/v1/responses"


class LLMError(RuntimeError):
    pass


def load_api_key(key_file="api_key.txt"):
    env = os.environ.get("OPENAI_API_KEY", "").strip()
    if env:
        return env
    p = Path(key_file)
    if not p.is_absolute():
        p = HERE / p
    if not p.exists():
        raise LLMError(f"API 키 파일을 찾을 수 없어요: {p.name} (V1 폴더에 두거나 config.json의 api_key_file을 고쳐 주세요)")
    content = p.read_text(encoding="utf-8-sig").strip()
    if not content:
        raise LLMError(f"{p.name}가 비어 있어요.")
    # 메모와 함께 적어 둔 경우도 있으니, 'sk-'로 시작하는 조각을 찾는다. 없으면 첫 줄을 쓴다.
    for token in re.split(r"[\s=:\"']+", content):
        if token.startswith("sk-"):
            return token
    return content.splitlines()[0].strip()


def _mask(text, key):
    return text.replace(key, "***") if key else text


class Usage:
    def __init__(self):
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def add(self, usage):
        self.calls += 1
        if usage:
            self.input_tokens += int(usage.get("input_tokens", 0) or 0)
            self.output_tokens += int(usage.get("output_tokens", 0) or 0)

    def as_dict(self):
        return {"calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens}


class OpenAIClient:
    def __init__(self, model, key_file="api_key.txt", timeout=120):
        if not model:
            raise LLMError("모델 이름이 비어 있어요. config.json을 확인해 주세요.")
        self.model = model
        self.key = load_api_key(key_file)
        self.timeout = timeout
        self.usage = Usage()
        self._schema_ok = True          # 구조화 출력을 지원하지 않으면 False로 바꿔 둔다

    def _post(self, body):
        req = urllib.request.Request(
            API_URL, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    @staticmethod
    def _output_text(resp):
        if isinstance(resp.get("output_text"), str):
            return resp["output_text"]
        parts = []
        for item in resp.get("output", []) or []:
            for c in item.get("content", []) or []:
                if c.get("type") in ("output_text", "text") and "text" in c:
                    parts.append(c["text"])
        return "".join(parts)

    def json_call(self, instructions, user_input, schema, name="result"):
        """지시문과 입력을 보내고 JSON(dict)을 돌려받는다."""
        body = {"model": self.model, "instructions": instructions, "input": user_input}
        if self._schema_ok:
            body["text"] = {"format": {"type": "json_schema", "name": name, "schema": schema, "strict": True}}
        else:
            body["instructions"] = instructions + "\n\n반드시 다음 JSON 스키마에 맞는 JSON 하나만 출력하라:\n" + json.dumps(schema, ensure_ascii=False)
        delay = 2
        for attempt in range(5):
            try:
                resp = self._post(body)
                self.usage.add(resp.get("usage"))
                text = self._output_text(resp)
                return _parse_json(text)
            except urllib.error.HTTPError as e:
                detail = _mask(e.read().decode("utf-8", "replace"), self.key)
                if e.code == 400 and self._schema_ok and ("json_schema" in detail or "format" in detail):
                    self._schema_ok = False                       # 구조화 출력 미지원 → 일반 JSON 지시로
                    return self.json_call(instructions, user_input, schema, name)
                if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                    time.sleep(delay); delay *= 2; continue
                if e.code == 401:
                    raise LLMError("API 키가 올바르지 않아요 (401). api_key.txt를 확인해 주세요.")
                if e.code == 404:
                    raise LLMError(f"모델 '{self.model}'을 쓸 수 없어요 (404). config.json의 model을 확인해 주세요.")
                raise LLMError(f"API 오류 {e.code}: {detail[:400]}")
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < 4:
                    time.sleep(delay); delay *= 2; continue
                raise LLMError(f"연결 실패: {_mask(str(e), self.key)}")
            except json.JSONDecodeError:
                if attempt < 4:
                    continue
                raise LLMError("AI가 JSON 형식으로 답하지 않았어요.")
        raise LLMError("여러 번 시도했지만 응답을 받지 못했어요.")


def list_models(key_file="api_key.txt", timeout=30):
    """이 API 키로 쓸 수 있는 모델 이름 목록 (요금 없음)."""
    key = load_api_key(key_file)
    req = urllib.request.Request("https://api.openai.com/v1/models", headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return sorted(m["id"] for m in json.loads(r.read().decode("utf-8"))["data"])
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise LLMError("API 키가 올바르지 않아요 (401).")
        raise LLMError(f"API 오류 {e.code}")
    except urllib.error.URLError as e:
        raise LLMError(f"연결 실패: {_mask(str(e), key)}")


def _parse_json(text):
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0) if m else text)


# ------------------------------------------------------------------ 시험용 가짜 AI
class MockLLM:
    """API 없이 흐름을 시험한다. 법칙 이름을 표시만 해 둔 문장을 돌려준다.
    fail_first=True면 첫 응답에 일부러 금지어를 넣어, 재시도 흐름이 도는지 시험할 수 있다."""
    model = "mock"

    def __init__(self, fail_first=False):
        self.usage = Usage()
        self.fail_first = fail_first
        self._n = 0

    def json_call(self, instructions, user_input, schema, name="result"):
        self.usage.add({"input_tokens": len(instructions) + len(user_input), "output_tokens": 40})
        self._n += 1
        props = schema.get("properties", {})
        if name == "step":
            op = re.search(r"이번에 할 일: \[(.+?)\]", user_input)
            text = f"(가짜 변환 {self._n}: {op.group(1) if op else '?'}) 그 사람은 흐린 물가에 오래 서 있었다."
            if self.fail_first and self._n == 1:
                text = "그녀는 군산의 물가에 서 있었다."
            return {"text": text, "changes": "가짜 변경 설명"}
        if name == "views":
            return {"views": [{"text": f"가짜 시선 {i + 1}: 그 사람은 말없이 물을 바라보았다."} for i in range(3)],
                    "public": "흐린 물이 바다로 빠지는 곳에서, 그 사람은 감탄했고 또 그 사람은 부러워했으며 물가의 그 사람은 혀를 찼다."}
        if name == "judge":
            return {"steps": [{"index": i, "ok": True, "reason": "가짜 심사"} for i in range(20)],
                    "leaks": [], "overall": "가짜 심사: 문제 없음"}
        return {k: "" for k in props}
