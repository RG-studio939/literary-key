"""
문학 자물쇠 - 공통 뼈대 (core)

모든 노드가 함께 쓰는 것들을 모아 둔 파일이다.
    - load_db      : works.json, options_v1.json 불러오기
    - PathState    : 노드들이 함께 들고 다니는 상태
    - RandomDice   : 잠글 때 쓰는 진짜 주사위
    - KeyDice      : 열 때 쓰는 주사위 (키에 적힌 번호를 읽음)
    - Node         : 모든 노드의 공통 틀
    - Step, walk   : 노드를 차례로 지나며 주사위를 굴리는 걷기 함수
    - bits         : 경로의 비트 수 계산

각 노드는 nodes/ 폴더에 노드 이름별 파일로 나뉘어 있다.
"""
import json
import math
import secrets
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent

FORWARD, BACKWARD, MIXED = "순행", "역행", "혼합"
APPLY, REMOVE = "적용", "배제"


# ------------------------------------------------------------------ DB 불러오기
def load_db(version="v1", validate=True):
    works = json.loads((HERE / "works.json").read_text(encoding="utf-8"))
    options = json.loads((HERE / f"options_{version}.json").read_text(encoding="utf-8"))
    assert options["version"] == version
    if validate:
        validate_db(works, options)
    return works, options


def validate_db(works, options):
    """DB 규칙을 검사한다. 작품을 추가하다 실수하면 여기서 바로 알려 준다."""
    errors = []
    laws = set(options["법칙"])
    k = options["관점 인물 수"]
    for wid, work in works.items():
        for key in ("작가", "작품명", "연도", "일대기", "문장"):
            if key not in work:
                errors.append(f"{wid}: '{key}' 칸이 없음")
        bgs = options["배경해석"].get(wid)
        chars = options["인물"].get(wid)
        if not bgs:
            errors.append(f"{wid}: options의 배경해석이 없음")
        if not chars:
            errors.append(f"{wid}: options의 인물이 없음")
        elif len(chars) < k:
            errors.append(f"{wid}: 인물이 {k}명보다 적음")
        bg_codes = {b.split(":")[0] for b in (bgs or [])}
        for sid, s in work.get("문장", {}).items():
            tag = f"{wid}/{sid}"
            for key in ("원문", "평범한 문장", "들어있는 법칙", "혼합 법칙", "법칙 근거", "배경별 읽기"):
                if key not in s:
                    errors.append(f"{tag}: '{key}' 칸이 없음")
            have = set(s.get("들어있는 법칙", []))
            mix = s.get("혼합 법칙", {"배제": [], "적용": []})
            if not have:
                errors.append(f"{tag}: 들어있는 법칙이 비어 있음")
            if have - laws:
                errors.append(f"{tag}: 법칙 목록에 없는 법칙 {sorted(have - laws)}")
            if set(s.get("법칙 근거", {})) != have:
                errors.append(f"{tag}: 법칙 근거와 들어있는 법칙이 다름")
            if not set(mix["배제"]) <= have:
                errors.append(f"{tag}: 혼합 '배제'에 원문에 없는 법칙이 있음")
            if set(mix["적용"]) & have:
                errors.append(f"{tag}: 혼합 '적용'에 원문에 이미 있는 법칙이 있음")
            if set(mix["적용"]) - laws:
                errors.append(f"{tag}: 혼합 '적용'에 법칙 목록에 없는 법칙이 있음")
            if len(mix["배제"]) + len(mix["적용"]) != len(have):
                errors.append(f"{tag}: 혼합 묶음 크기가 들어있는 법칙 수와 다름 (비트 수가 어긋남)")
            if set(s.get("배경별 읽기", {})) != bg_codes:
                errors.append(f"{tag}: 배경별 읽기가 배경해석 목록({sorted(bg_codes)})과 다름")
            for p in s.get("어울리는 인물", {}):
                if chars and p not in chars:
                    errors.append(f"{tag}: 어울리는 인물 '{p}'이 인물 목록에 없음")
    if errors:
        raise ValueError("DB 규칙 위반:\n  - " + "\n  - ".join(errors))


# ------------------------------------------------------------------ 상태
@dataclass
class PathState:
    """노드들이 함께 들고 다니는 상태. 노드는 이걸 보고 선택지를 정하고, 고른 뒤 이걸 바꾼다."""
    works: dict
    options: dict
    # 1단계
    work_id: str = None              # WorkNode
    background: str = None           # BackgroundNode
    # 2단계
    sentence_id: str = None          # SentenceNode
    mode: str = None                 # ModeNode
    start_text: str = None           # ModeNode: 변환을 시작하는 문장
    rules_present: set = field(default_factory=set)   # 지금 문장에 들어 있는 법칙
    rules_todo: list = field(default_factory=list)    # 아직 다루지 않은 법칙 (RuleNode가 하나씩 꺼냄)
    rule_ops: list = field(default_factory=list)      # 지금까지 한 법칙 조작 [(법칙, 적용/배제), ...]
    # 3단계
    views: list = field(default_factory=list)         # [{"인물":..., "정서":..., "루트":...}, ...]

    def work(self):
        return self.works[self.work_id]

    def sentence(self):
        return self.work()["문장"][self.sentence_id]

    def background_code(self):
        """'B2: 떠난 연인' → 'B2'"""
        return self.background.split(":")[0] if self.background else None

    def background_reading(self):
        """고른 배경 해석으로 이 문장을 어떻게 읽는지 (생성기에 넘길 재료)."""
        return self.sentence()["배경별 읽기"][self.background_code()]

    def pronoun(self, character=None):
        """공개 문장에서 인물을 부르는 말. 성별이 단서가 되지 않게 누구든 '그 사람'."""
        return "그 사람"


# ------------------------------------------------------------------ 주사위
class RandomDice:
    """잠글 때: 안전한 난수로 고른다. (random이 아니라 secrets를 쓴다)"""
    def roll(self, count):
        return secrets.randbelow(count)


class KeyDice:
    """열 때: 키에 적힌 '몇 번째를 골랐는지' 목록을 하나씩 읽는다."""
    def __init__(self, indices):
        self.indices = list(indices)
        self.pos = 0

    def roll(self, count):
        if self.pos >= len(self.indices):
            raise ValueError("키가 너무 짧아요.")
        i = self.indices[self.pos]
        self.pos += 1
        if not 0 <= i < count:
            raise ValueError("이 DB로는 만들 수 없는 키예요.")
        return i


# ------------------------------------------------------------------ 노드 공통 틀
class Node:
    name = "Node"
    label = "노드"

    def times(self, state):
        """이 노드를 몇 번 지나는가. 대부분 1번, RuleNode는 법칙 수만큼."""
        return 1

    def options(self, state):
        """지금 상태에서 고를 수 있는 것들의 목록."""
        raise NotImplementedError

    def apply(self, state, choice):
        """고른 것을 상태에 반영한다."""
        raise NotImplementedError



# ------------------------------------------------------------------ 걷기
@dataclass
class Step:
    node: str        # 노드 영어 이름
    label: str       # 노드 한글 이름
    index: int       # 몇 번째를 골랐나 (키에 들어가는 숫자)
    count: int       # 선택지가 몇 개였나 (비트 계산용)
    choice: str      # 고른 것의 이름 (파일 키의 재료)


def walk(nodes, state, dice, force=None):
    """노드를 차례로 지나며 주사위를 굴린다. 잠글 때와 열 때 똑같이 쓴다.
    force: {"ModeNode": "혼합"}처럼 특정 노드의 선택을 고정한다 (실험용).
           고정해도 선택지 수와 번호는 그대로 기록되므로 키에는 함께 들어간다."""
    path = []
    for node in nodes:
        for _ in range(node.times(state)):
            opts = node.options(state)
            if force and node.name in force:
                i = opts.index(force[node.name])
            else:
                i = dice.roll(len(opts))
            node.apply(state, opts[i])
            path.append(Step(node.name, node.label, i, len(opts), opts[i]))
    return path


def bits(path):
    return sum(math.log2(s.count) for s in path)

