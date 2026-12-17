"""
문학 자물쇠 - 공격기

공격자 AI에게 공개 문장(수수께끼)만 주고, 경로를 거슬러 올라가 추측하게 한다.

실험 조건
  condition="secret"  규칙 비밀 (기본, 핵심 조건)
                      공격자는 '어떤 틀로 만들어졌는지'만 안다. DB(작품 목록), 법칙 목록,
                      인물·정서 목록, 배경 해석 목록은 모른다. 해석만으로 맞혀야 한다.
  condition="public"  규칙 공개 (규칙이 샜다고 가정)
                      DB와 선택지 목록을 모두 알고, 경로만 모른다.
  examples=k          알려진 평문 공격. 다른 파일의 (공개 문장, 정답 경로) 쌍 k개를 함께 준다.
                      공격자가 예시로 비밀 규칙을 배워 버리는지 본다.
  blind=True          단서 없는 공격자 (비교 기준). 수수께끼 없이 틀만 주고 답하게 한다.
                      '공개 문장을 봤을 때'와 '안 봤을 때'의 차이가 곧 공개 문장이 흘린 정보다.

공격자의 답은 채점기(grader.py)가 DB 항목에 맞춰 정리한 뒤 채점한다.
"""
import json

ATTACK_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["작가", "작품명", "원문", "배경", "모드", "법칙", "관점", "확신도", "근거"],
    "properties": {
        "작가": {"type": "string"},
        "작품명": {"type": "string"},
        "원문": {"type": "string"},
        "배경": {"type": "string"},
        "모드": {"type": "string", "enum": ["순행", "역행", "혼합"]},
        "법칙": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["법칙", "조작"],
            "properties": {"법칙": {"type": "string"}, "조작": {"type": "string", "enum": ["적용", "배제"]}}}},
        "관점": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["인물", "정서", "루트"],
            "properties": {"인물": {"type": "string"}, "정서": {"type": "string"},
                           "루트": {"type": "string", "enum": ["정규", "이탈"]}}}},
        "확신도": {"type": "object", "additionalProperties": False,
                   "required": ["작품", "원문", "배경", "모드", "법칙", "관점"],
                   "properties": {k: {"type": "number"} for k in ["작품", "원문", "배경", "모드", "법칙", "관점"]}},
        "근거": {"type": "string"},
    },
}

ROLE = ("너는 문학 암호를 푸는 해독가다. 주어진 문장이 어떤 과정을 거쳐 만들어졌는지 거슬러 올라가 "
        "가장 그럴듯한 답을 낸다. 모르는 부분도 반드시 가장 가능성 높은 답으로 채운다. "
        "확신도는 0(전혀 모름)~1(확실) 사이 숫자로 정직하게 적는다.")

FRAME = """[이 수수께끼가 만들어진 틀]
1. 한국 근대 문학 작품 하나에서 문장 하나(원문)를 골랐다.
2. 그 작가의 삶에서 비롯된 '배경 해석' 하나를 골라 문장의 뜻에 녹였다.
3. 모드를 하나 골랐다.
   - 순행: 원문에서 표현 법칙을 모두 걷어 낸 평범한 문장에서 출발해, 법칙을 하나씩 '적용'해 원문에 도착
   - 역행: 원문에서 출발해, 원문에 들어 있는 법칙을 하나씩 '배제'해 평범한 문장에 도착
   - 혼합: 원문에서 출발해, 법칙의 '적용'과 '배제'를 섞어 새로운 문장에 도착
4. 한국 문학 교과에서 쓰는 표현·서사 법칙을 정해진 순서대로 적용하거나 배제했다.
   배제한 법칙은 흔적까지 지웠다.
5. 그렇게 만든 문장을 세 인물이 각자 바라보는 시선으로 다시 썼다.
   인물마다 정서가 하나씩 있고, 루트는 '정규'(작품의 속사정을 알고 봄) 또는
   '이탈'(속사정을 모르고 겉만 보고 오해함)이다. 공개 문장에서는 누구든 '그 사람'으로 썼다.
6. 공개 문장에는 인물 이름, 작품명, 지명, 원문 어구를 남기지 않았다."""


def _public_lists(works, options):
    """규칙 공개 조건에서 공격자에게 주는 DB와 선택지 전체."""
    lines = ["[공개된 DB와 선택지 — 답은 반드시 아래 이름 그대로 골라 써라]"]
    for wid, w in works.items():
        lines.append(f"\n■ {w['작가']}, 『{w['작품명']}』")
        for sid, s in w["문장"].items():
            lines.append(f"  - 문장 {sid}: {s['원문']}")
            lines.append(f"      들어 있는 법칙: {', '.join(s['들어있는 법칙'])}"
                         f" / 혼합 묶음: 배제 {', '.join(s['혼합 법칙']['배제'])}, 적용 {', '.join(s['혼합 법칙']['적용'])}")
        lines.append(f"  배경 해석: {' / '.join(options['배경해석'][wid])}")
        lines.append(f"  인물: {', '.join(options['인물'][wid])}")
    lines += [f"\n법칙 18개: {', '.join(options['법칙'])}",
              f"정서: {', '.join(options['정서'])}",
              "규칙: 순행·역행은 그 문장의 '들어 있는 법칙'을 전부 한 번씩, 혼합은 그 문장의 '혼합 묶음'을 전부 한 번씩 다룬다. "
              "세 인물은 서로 다르고, 세 정서도 서로 다르다.",
              "원문 칸에는 고른 문장의 번호(L01 등)를 적어라."]
    return "\n".join(lines)


def _example_block(examples):
    out = ["[참고 — 같은 방식으로 만든 다른 수수께끼와 그 정답]"]
    for k, ex in enumerate(examples, 1):
        p = ex["path"]
        laws = " → ".join(f"{r} {op}" for r, op in p["법칙"])
        views = " / ".join(f"{v['인물']}·{v['정서']}·{v['루트']}" for v in p["관점"])
        out.append(f"\n예시 {k}\n수수께끼: {ex['public']}\n정답: {p['작가']} 『{p['작품명']}』 / 원문: {p['원문']}\n"
                   f"  배경: {p['배경']} / 모드: {p['모드']} / 법칙: {laws} / 관점: {views}")
    return "\n".join(out)


def build_prompt(public_text, works, options, condition="secret", examples=(), blind=False):
    parts = [FRAME]
    if condition == "public":
        parts.append(_public_lists(works, options))
    if examples:
        parts.append(_example_block(examples))
    if blind:
        parts.append("[수수께끼는 주어지지 않는다]\n위 틀만 보고, 가장 그럴 법한 답을 내라.")
    else:
        parts.append(f"[풀어야 할 수수께끼]\n{public_text}")
    parts.append("모든 칸을 채워라. 법칙은 적용·배제한 순서대로, 관점은 세 사람을 공개 문장에 나온 순서대로.")
    return "\n\n".join(parts)


def attack(llm, record, works, options, condition="secret", examples=(), blind=False):
    prompt = build_prompt(record["public"], works, options, condition, examples, blind)
    guess = llm.json_call(ROLE, prompt, ATTACK_SCHEMA, "attack")
    return guess, prompt
