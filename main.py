"""
문학 자물쇠 - 노드 조립과 시험 실행

1단계 (작가와 배경)       WorkNode → BackgroundNode
2단계 (문장과 법칙)       SentenceNode → ModeNode → RuleNode × n
3단계 (등장인물)          (CharacterNode → EmotionNode → RouteNode) × 3

실행: python main.py
    1) 모드별 예시 경로 하나씩 보여 주기
    2) 모든 작품 × 문장 × 모드 조합을 빠짐없이 시험하기
    3) 작품·문장별 비트 수 표
"""
import math
import secrets

from core import (load_db, PathState, RandomDice, KeyDice, walk, bits,
                  FORWARD, BACKWARD, MIXED)
from nodes import (WorkNode, BackgroundNode, SentenceNode, ModeNode, RuleNode,
                   CharacterNode, EmotionNode, RouteNode)

MODES = (FORWARD, BACKWARD, MIXED)


def build_nodes(options, mode=None):
    """1~3단계 노드. mode를 주면 모드를 고정한다 (실험용)."""
    stage1 = [WorkNode(), BackgroundNode()]
    stage2 = [SentenceNode(), ModeNode(mode), RuleNode()]
    stage3 = [CharacterNode(), EmotionNode(), RouteNode()] * options["관점 인물 수"]
    return stage1 + stage2 + stage3


# ------------------------------------------------------------------ 시험용 주사위
class ScriptDice:
    """앞쪽 몇 번은 정해 준 번호로, 그 뒤는 진짜 난수로 고른다.
    (None이면 그 자리도 난수) — 특정 작품·문장을 골라 시험할 때 쓴다."""
    def __init__(self, script):
        self.script = list(script)

    def roll(self, count):
        if self.script:
            i = self.script.pop(0)
            if i is not None:
                return i
        return secrets.randbelow(count)


# ------------------------------------------------------------------ 검사
def check_path(works, options, mode, state, path):
    """한 경로가 규칙대로인지 확인한다."""
    s = state.sentence()
    if state.mode == FORWARD:
        assert state.rules_present == set(s["들어있는 법칙"]), "순행은 원문에 도착해야 함"
    elif state.mode == BACKWARD:
        assert state.rules_present == set(), "역행은 평범한 문장에 도착해야 함"
    assert len({v["인물"] for v in state.views}) == len(state.views), "인물 중복"
    assert len({v["정서"] for v in state.views}) == len(state.views), "정서 중복"
    assert all(v["인물"] in options["인물"][state.work_id] for v in state.views), "다른 작품의 인물"
    assert state.background_reading(), "배경별 읽기 없음"
    # 키 번호만으로 같은 경로가 복원되는지
    again = walk(build_nodes(options, mode), PathState(works, options), KeyDice([p.index for p in path]))
    assert [p.choice for p in again] == [p.choice for p in path], "복원 실패"


# ------------------------------------------------------------------ 1) 예시
def demo(works, options):
    for mode in MODES:
        print(f"\n===== {mode} =====")
        state = PathState(works, options)
        path = walk(build_nodes(options, mode), state, RandomDice())
        check_path(works, options, mode, state, path)
        w, s = state.work(), state.sentence()
        print(f"  작품: {w['작가']}, 『{w['작품명']}』 / 문장 {state.sentence_id}")
        print(f"  원문: {s['원문']}")
        print(f"  배경: {state.background} → {state.background_reading()}")
        print(f"  시작 문장: {state.start_text}")
        print("  법칙: " + " → ".join(f"{r} {op}" for r, op in state.rule_ops))
        print(f"  도착 후 남은 법칙: {sorted(state.rules_present) or '없음 (평범한 문장)'}")
        print("  관점: " + " / ".join(f'{v["인물"]}·{v["정서"]}·{v["루트"]}' for v in state.views))
        print(f"  전체 {bits(path):.1f}비트, 키 번호 {[p.index for p in path]}")


# ------------------------------------------------------------------ 2) 전체 조합 시험
def test_all(works, options, repeats=30):
    work_ids = list(works)
    total = 0
    for wi, wid in enumerate(work_ids):
        sids = list(works[wid]["문장"])
        for si, sid in enumerate(sids):
            for mode in MODES:
                for _ in range(repeats):
                    state = PathState(works, options)
                    # 순서: 작품 → 배경(난수) → 문장 → 나머지(난수)
                    path = walk(build_nodes(options, mode), state, ScriptDice([wi, None, si]))
                    assert (state.work_id, state.sentence_id) == (wid, sid)
                    check_path(works, options, mode, state, path)
                    total += 1
    print(f"\n===== 전체 조합 시험 =====")
    print(f"  작품 {len(work_ids)}편 × 문장 × 모드 3 × {repeats}회 = {total}개 경로 모두 통과")


# ------------------------------------------------------------------ 3) 비트 표
def bit_table(works, options):
    print("\n===== 작품·문장별 비트 (모드 고정, 세 모드 동일) =====")
    k = options["관점 인물 수"]
    n_emo = len(options["정서"])
    perm = lambda n, r: math.prod(range(n - r + 1, n + 1))
    for wid, work in works.items():
        common = (math.log2(len(works))                                   # 작품
                  + math.log2(len(options["배경해석"][wid]))               # 배경
                  + math.log2(len(work["문장"]))                           # 문장
                  + math.log2(perm(len(options["인물"][wid]), k))          # 인물 (중복 없음)
                  + math.log2(perm(n_emo, k))                             # 정서 (중복 없음)
                  + k * math.log2(len(options["루트"])))                  # 루트
        print(f"  [{wid} {work['작품명']}]")
        for sid, s in work["문장"].items():
            n = len(s["들어있는 법칙"])
            rule_bits = math.log2(math.factorial(n))
            print(f"    {sid}: 법칙 {n}개 {rule_bits:.1f} + 공통 {common:.1f} = {rule_bits + common:.1f}비트")


if __name__ == "__main__":
    works, options = load_db()          # 불러올 때 DB 규칙 검사도 함께 한다
    demo(works, options)
    test_all(works, options)
    bit_table(works, options)
