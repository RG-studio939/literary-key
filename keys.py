"""
문학 자물쇠 - 키 만들기

경로(Path)  ──▶  표준 문자열  ──SHA-256──▶  파일 키 (AES-256 키, 32바이트)
     │
     └──▶  키 번호 목록  ──혼합 진법──▶  큰 수 하나  ──base58──▶  키 문자열 (v1-XXXXXX-…-CCCC)

- 파일 키는 경로의 '문학적 이름들'(작가, 작품, 원문, 배경 해석, 법칙 조작, 인물·정서·루트)로 만든다.
  공격자가 공개 문장을 해석해서 이 이름들을 전부 맞혀야만 파일 키를 계산할 수 있다.
- 키 문자열은 '몇 번째를 골랐는지'를 짧게 적은 것이다. 갈림길마다 선택지 수가 한 자리를 차지한다
  (시계가 큰 수를 시·분·초로 나누는 것과 같은 원리). 끝의 4글자는 오타를 잡는 확인 글자다.
"""
import hashlib
import unicodedata

from core import PathState, walk

BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


# ------------------------------------------------------------------ 경로 → 표준 문자열 → 파일 키
def path_to_text(state, version="v1"):
    """같은 경로라면 언제나 글자 하나 다르지 않은 같은 문자열이 나와야 한다."""
    w, s = state.work(), state.sentence()
    lines = [
        f"litkey|{version}",
        f"작품:{w['작가']}/{w['작품명']}",
        f"문장:{s['원문']}",
        f"배경:{state.background.split(':', 1)[1].strip()}",
        f"모드:{state.mode}",
    ]
    lines += [f"법칙:{rule}:{op}" for rule, op in state.rule_ops]
    lines += [f"관점:{v['인물']}:{v['정서']}:{v['루트']}" for v in state.views]
    return unicodedata.normalize("NFC", "\n".join(lines))   # 한글 표기 통일


def make_file_key(state, version="v1"):
    return hashlib.sha256(path_to_text(state, version).encode("utf-8")).digest()


# ------------------------------------------------------------------ 키 번호 ↔ 큰 수 (혼합 진법)
def path_to_number(path):
    """[번호들]과 [선택지 수들]을 큰 수 하나로 묶는다."""
    n = 0
    for step in reversed(path):
        n = n * step.count + step.index
    return n


class NumberDice:
    """열 때: 큰 수에서 갈림길마다 한 자리씩 꺼낸다 (선택지 수로 나눈 나머지)."""
    def __init__(self, number):
        self.n = number

    def roll(self, count):
        i, self.n = self.n % count, self.n // count
        return i


# ------------------------------------------------------------------ 큰 수 ↔ 키 문자열
def _b58(n):
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = BASE58[r] + s
    return s or BASE58[0]


def _unb58(s):
    n = 0
    for ch in s:
        if ch not in BASE58:
            raise ValueError(f"키에 쓸 수 없는 글자 '{ch}'가 있어요.")
        n = n * 58 + BASE58.index(ch)
    return n


def _checksum(version, n):
    h = hashlib.sha256(f"{version}:{n}".encode()).digest()[:4]
    return _b58(int.from_bytes(h, "big")).rjust(4, BASE58[0])[:4]


def make_key_string(path, version="v1"):
    n = path_to_number(path)
    body = _b58(n)
    groups = "-".join(body[i:i + 6] for i in range(0, len(body), 6))
    return f"{version}-{groups}-{_checksum(version, n)}"


def parse_key_string(key):
    parts = key.strip().split("-")
    if len(parts) < 3:
        raise ValueError("키 형식이 아니에요.")
    version, check, body = parts[0], parts[-1], "".join(parts[1:-1])
    n = _unb58(body)
    if _checksum(version, n) != check:
        raise ValueError("키가 손상됐거나 잘못 옮겨 적었어요. (확인 글자 불일치)")
    return version, n


# ------------------------------------------------------------------ 키 문자열 → 경로 되살리기
def decode_key(key, works, options, nodes):
    """키 문자열에서 경로와 상태를 되살린다. 이 DB로 만들 수 없는 키면 오류."""
    version, n = parse_key_string(key)
    if version != options["version"]:
        raise ValueError(f"이 키는 DB {version}용인데, 지금 DB는 {options['version']}예요.")
    dice = NumberDice(n)
    state = PathState(works, options)
    path = walk(nodes, state, dice)
    if dice.n != 0:
        raise ValueError("이 DB로는 만들 수 없는 키예요.")
    return state, path
