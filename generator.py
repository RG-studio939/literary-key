"""
문학 자물쇠 - 생성기

경로(state)를 받아 AI에게 단계별로 문장을 바꾸게 하고, 검사하고, 기록한다.

  [1] 배경 해석 + 법칙 ①   ─AI─▶ 문장 1 ─검사─▶ (어기면 고칠 점을 알려 주고 다시)
  [2] 법칙 ②               ─AI─▶ 문장 2 ─검사─▶ …
  …
  [n] 법칙 ⓝ               ─AI─▶ 문장 n        (순행은 원문, 역행은 평범한 문장으로 '고정')
  [n+1] 세 인물의 시선      ─AI─▶ 시선 3개 + 공개 문장 ─엄격 검사─▶ …
  [심사] AI가 단계마다 법칙이 제대로 적용·배제됐는지, 흔적이 남았는지, 공개 문장의 법칙 상태가 맞는지 채점
         → 지적받은 첫 단계부터 심사 의견을 알려 주고 다시 쓴다 (최대 judge_rounds번)

설계 원칙
  - 순행의 마지막 문장은 원문, 역행의 마지막 문장은 평범한 문장으로 고정한다.
    (AI에게 맡기지 않고 정의를 코드로 보장한다. AI는 그 사이의 다리만 놓는다.)
  - 공개 문장에는 인물 이름·작품명·지명·그/그녀·원문 어구가 들어갈 수 없다.
  - 모든 프롬프트, 응답, 검사 결과, 토큰 사용량을 기록한다. API 키는 어디에도 남기지 않는다.
"""
import json
import time
from pathlib import Path

import checks
from core import FORWARD, BACKWARD, MIXED, APPLY, REMOVE

HERE = Path(__file__).resolve().parent

# ------------------------------------------------------------------ 출력 형식 (JSON 스키마)
STEP_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["text", "changes"],
    "properties": {"text": {"type": "string"}, "changes": {"type": "string"}},
}
VIEWS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["views", "public"],
    "properties": {
        "views": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["text"],
            "properties": {"text": {"type": "string"}}}},
        "public": {"type": "string"},
    },
}
JUDGE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["steps", "leaks", "overall"],
    "properties": {
        "steps": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["index", "ok", "reason"],
            "properties": {"index": {"type": "integer"}, "ok": {"type": "boolean"}, "reason": {"type": "string"}}}},
        "leaks": {"type": "array", "items": {"type": "string"}},
        "overall": {"type": "string"},
    },
}

ROLE = ("너는 한국 문학의 표현 법칙을 정밀하게 다루는 문장 변환기다. "
        "주어진 문장에 지시받은 법칙 하나만 적용하거나 배제한다. 지시받지 않은 법칙은 건드리지 않는다. "
        "결과 문장은 자연스러운 한국어여야 한다.")
VIEW_ROLE = ("너는 한 장면을 여러 사람의 시선으로 다시 쓰는 작가다. 각 사람의 정서와, 그 사람이 장면의 속사정을 "
             "아는지 모르는지를 정확히 살려 쓴다. 누구의 이야기인지 짐작할 단서(이름, 성별, 나이, 신분, 지명, 원문 어구)는 "
             "절대 남기지 않는다.")


def load_laws():
    return json.loads((HERE / "laws.json").read_text(encoding="utf-8"))["법칙"]


def _law_block(laws, rule, op):
    L = laws[rule]
    how = L["적용"] if op == APPLY else L["배제"]
    s = f"[{rule}] {L['정의']}\n- {op}하는 법: {how}"
    if op == REMOVE:
        s += "\n- 반드시 함께 지울 흔적: " + ", ".join(L["흔적"])
    return s


class Generator:
    def __init__(self, llm, works, options, judge_llm=None, max_retries=3, prompt_version="g3", log=print,
                 judge_rounds=2):
        self.llm, self.judge_llm = llm, judge_llm
        self.works, self.options = works, options
        self.laws = load_laws()
        self.max_retries = max_retries
        self.judge_rounds = judge_rounds if judge_llm else 0     # 심사 지적 → 다시 쓰기를 최대 몇 번 할지
        self.prompt_version = prompt_version
        self.words = checks.forbidden_words(works, options)
        self.log = log

    # -------------------------------------------------------------- 공통: 검사하며 부르기
    def _call_checked(self, instructions, user_input, schema, name, checker, what):
        attempts = []
        feedback = ""
        for k in range(self.max_retries + 1):
            inp = user_input + (f"\n\n[이전 시도에서 고쳐야 할 점]\n{feedback}" if feedback else "")
            out = self.llm.json_call(instructions, inp, schema, name)
            problems = checker(out)
            attempts.append({"output": out, "problems": problems})
            if not problems:
                return out, attempts, True
            feedback = "\n".join(f"- {p}" for p in problems)
            self.log(f"    ↻ {what}: {', '.join(problems)[:120]} → 다시 시도 ({k + 1}/{self.max_retries})")
        return out, attempts, False

    # -------------------------------------------------------------- 2단계: 법칙 하나씩
    def _initial(self, state):
        s = state.sentence()
        present = set(s["들어있는 법칙"]) if state.mode in (BACKWARD, MIXED) else set()
        anchor = s["원문"] if state.mode == FORWARD else (s["평범한 문장"] if state.mode == BACKWARD else None)
        return present, anchor

    def _rule_steps(self, state, prefix=None, feedback=None):
        """법칙 조작을 차례로 한다.
        prefix   : 이미 확정된 앞 단계들 (심사 후 다시 쓸 때, 문제없는 앞부분은 그대로 둔다)
        feedback : {단계 번호: 심사 의견} — 그 단계를 다시 쓸 때 고칠 점으로 알려 준다"""
        ops = state.rule_ops
        present, anchor = self._initial(state)
        steps, text = [], state.start_text
        for st in prefix or []:                      # 확정된 앞부분을 그대로 이어받는다
            present = set(st["present_after"]); text = st["text"]; steps.append(st)
        feedback = feedback or {}

        for i, (rule, op) in enumerate(ops, 1):
            if i <= len(steps):
                continue
            before_present = sorted(present)
            present = (present - {rule}) if op == REMOVE else (present | {rule})

            if i == len(ops) and anchor is not None:          # 순행·역행의 도착점은 코드가 고정
                steps.append({"index": i, "rule": rule, "op": op, "text": anchor, "fixed": True,
                              "changes": "모드의 정의에 따라 도착 문장으로 고정", "attempts": [], "ok": True,
                              "present_after": sorted(present)})
                text = anchor
                self.log(f"  [{i}/{len(ops)}] {rule} {op} → 도착 문장 고정")
                continue

            lines = [f"지금 문장: {text}",
                     f"지금 문장에 들어 있는 법칙: {', '.join(before_present) or '없음'}",
                     f"이번에 할 일: [{rule} {op}]",
                     _law_block(self.laws, rule, op),
                     f"이번 일을 마친 뒤 문장에 남아 있어야 할 법칙: {', '.join(sorted(present)) or '없음 (아무 법칙 없는 건조한 문장)'}"]
            if i == 1:
                lines.append(f"배경 해석 (이 단계에서 문장의 뜻에 은근히 녹여라): {state.background_reading()}")
            if anchor is not None:
                goal = "원문" if state.mode == FORWARD else "평범한 문장"
                lines.append(f"참고 - 이 변환들이 끝나면 도착할 {goal}: {anchor}\n"
                             f"(이번 단계는 그 방향으로 가는 중간 단계다. 도착 문장을 그대로 베끼지 마라.)")
            if i in feedback:
                lines.append(f"[심사관의 지적 — 이번에는 반드시 고쳐라]\n{feedback[i]}")
            lines.append("출력: text에는 바꾼 문장 하나만, changes에는 무엇을 바꿨는지 한 줄로.")
            user_input = "\n".join(lines)

            out, attempts, ok = self._call_checked(
                ROLE, user_input, STEP_SCHEMA, "step",
                lambda o: checks.check_step(o["text"]), f"{rule} {op}")
            text = out["text"].strip()
            steps.append({"index": i, "rule": rule, "op": op, "text": text, "fixed": False,
                          "changes": out.get("changes", ""), "attempts": attempts, "ok": ok,
                          "present_after": sorted(present), "prompt": user_input,
                          "rewritten_by_judge": i in feedback})
            mark = "✓" if ok else "✗"
            self.log(f"  [{i}/{len(ops)}] {rule} {op} {mark}{' (심사 반영)' if i in feedback else ''} {text[:50]}…")
        return steps, text

    def _law_state(self, state, steps):
        """2단계가 끝난 뒤 살아 있어야 할 법칙과, 쓰면 안 되는 법칙."""
        keep = steps[-1]["present_after"] if steps else sorted(self._initial(state)[0])
        removed = [st["rule"] for st in steps if st["op"] == REMOVE and st["rule"] not in keep]
        others = [l for l in self.options["법칙"] if l not in keep and l not in removed]
        return keep, list(dict.fromkeys(removed)), others

    # -------------------------------------------------------------- 3단계: 세 인물의 시선 → 공개 문장
    def _views(self, state, text, steps, feedback=None):
        original = state.sentence()["원문"]
        route_desc = self.options["루트 설명"]
        keep, removed, others = self._law_state(state, steps)
        people = []
        for n, v in enumerate(state.views, 1):
            people.append(f"{n}. 정서: {v['정서']} / 상태: {route_desc[v['루트']]}"
                          f" / (참고용 인물 성격, 이름은 절대 쓰지 말 것: {v['인물']})")
        rules = "\n".join(f"- {r}" for r in self.options["공개 문장 규칙"])
        keep_lines = [f"  · {l}: {self.laws[l]['적용']}" for l in keep] or ["  · 없음 (어떤 법칙도 쓰지 않은 건조한 서술)"]
        ban_lines = [f"  · {l} — 흔적까지 금지: {', '.join(self.laws[l]['흔적'])}" for l in removed]
        lines = [
            f"바탕 문장: {text}",
            f"이 문장이 나온 작품의 정서(인물이 '안다'고 할 때 아는 내용): {state.background_reading()}",
            "아래 세 사람이 각자 바탕 문장의 상황을 바라보는 시선을 한 문장씩 써라.",
            *people,
            "그다음 세 시선을 자연스럽게 하나로 엮은 '공개 문장'을 한두 문장으로 써라.",
            "[법칙 상태 — 시선 문장과 공개 문장 모두 지켜라]",
            "(세 사람이 서로 다른 정서로 반응하는 것 자체는 법칙으로 치지 않는다. 법칙은 장면을 묘사하는 방식과 말투에만 적용된다. "
            "그러니 반응을 억지로 비슷하게 만들지 말고, 대신 묘사 안에서 두 대상을 맞세우거나 비꼬는 표현을 넣지 마라.)",
            "반드시 살려야 할 법칙 (바탕 문장에 있는 그대로, 공개 문장에서도 분명히 느껴지게):", *keep_lines,
        ]
        if ban_lines:
            lines += ["앞 단계에서 배제한 법칙 (다시 들어오면 안 된다):", *ban_lines]
        lines += [f"그 밖에 새로 들이지 말 법칙: {', '.join(others)}",
                  "공개 문장 규칙:", rules,
                  f"금지어(어떤 꼴로도 쓰지 말 것): {', '.join(self.words)}"]
        if feedback:
            lines.append(f"[심사관의 지적 — 이번에는 반드시 고쳐라]\n{feedback}")
        lines.append("출력: views에는 세 사람의 시선 문장, public에는 공개 문장.")
        user_input = "\n".join(lines)

        def checker(o):
            probs = []
            if len(o.get("views", [])) != len(state.views):
                probs.append(f"시선 문장은 정확히 {len(state.views)}개여야 함")
            for k, v in enumerate(o.get("views", []), 1):
                probs += [f"시선 {k}: {p}" for p in checks.check_view(v["text"], self.words, original)]
            probs += [f"공개 문장: {p}" for p in checks.check_public(o.get("public", ""), self.words, original)]
            return probs

        out, attempts, ok = self._call_checked(VIEW_ROLE, user_input, VIEWS_SCHEMA, "views", checker, "공개 문장")
        self.log(f"  [시선] {'✓' if ok else '✗'}{' (심사 반영)' if feedback else ''} {out.get('public', '')[:60]}…")
        return {"views": [v["text"] for v in out.get("views", [])], "public": out.get("public", "").strip(),
                "attempts": attempts, "ok": ok, "prompt": user_input, "rewritten_by_judge": bool(feedback)}

    # -------------------------------------------------------------- 심사
    def _judge(self, state, steps, final):
        if not self.judge_llm:
            return None
        n = len(steps)
        keep, removed, _ = self._law_state(state, steps)
        chain = [f"0. (시작) {state.start_text}"]
        for st in steps:
            tag = " (도착 문장 고정)" if st.get("fixed") else ""
            chain.append(f"{st['index']}. [{st['rule']} {st['op']}]{tag} {st['text']}")
        chain.append(f"{n + 1}. [공개 문장] {final['public']}")
        user_input = "\n".join([
            "아래는 한 문장에 법칙을 하나씩 적용하거나 배제한 뒤, 세 사람의 시선으로 다시 쓴 공개 문장까지의 과정이다.",
            *chain,
            f"단계 1~{n}: 지시된 법칙을 제대로 적용 또는 배제했는지 판단하라. "
            "배제한 법칙의 흔적이 그 단계 문장에 남아 있으면 ok=false로 하고, 무엇이 남았는지 구체적으로 이유에 써라.",
            f"단계 {n + 1} (공개 문장): 다음 법칙이 살아 있는지 — {', '.join(keep) or '없음'}. "
            f"다음 법칙이 다시 들어오지 않았는지 — {', '.join(removed) or '없음'}. 하나라도 어기면 ok=false.",
            "공개 문장의 법칙은 '장면을 어떻게 묘사하고 말하는가'로만 판단한다. 세 사람이 같은 장면에 서로 다른 정서·해석으로 반응하는 것은 이 단계의 구조이므로 그 자체를 대조로 보지 않는다. 인물의 정서가 조롱이나 분노여서 그 사람이 비웃거나 화내는 것도 그 자체로 풍자·해학으로 보지 않는다. 다만 장면 묘사나 말투 안에서 두 대상을 맞세우거나(대조), 대상을 비꼬아 희화화하면(풍자) 그 법칙이 들어온 것으로 본다.",
            "steps에는 1부터 " + str(n + 1) + "까지 모든 단계를 빠짐없이 넣어라.",
            "leaks에는 공개 문장에서 원래 작품이나 인물을 짐작하게 하는 단서가 있으면 적어라.",
            "법칙 사전:", *[_law_block(self.laws, l, REMOVE if l in removed else APPLY)
                        for l in dict.fromkeys([st["rule"] for st in steps] + keep)],
        ])
        out = self.judge_llm.json_call("너는 한국 문학 표현 법칙을 엄격하게 채점하는 심사관이다.",
                                       user_input, JUDGE_SCHEMA, "judge")
        return out

    def _failures(self, judge, steps):
        """심사에서 지적받은 단계. 도착 문장 고정 단계는 다시 쓸 수 없으니 뺀다."""
        if not judge:
            return {}
        fixed = {st["index"] for st in steps if st.get("fixed")}
        return {int(x["index"]): x["reason"] for x in judge.get("steps", [])
                if not x.get("ok", True) and int(x["index"]) not in fixed and 1 <= int(x["index"]) <= len(steps) + 1}

    # -------------------------------------------------------------- 전체
    def run(self, state, path):
        t0 = time.time()
        w, s = state.work(), state.sentence()
        self.log(f"▶ {w['작가']} 『{w['작품명']}』 {state.sentence_id} / {state.background} / {state.mode}")
        start_present = sorted(self._initial(state)[0])
        steps, text = self._rule_steps(state)
        final = self._views(state, text, steps)
        judge = self._judge(state, steps, final)
        rounds = []
        n = len(steps)

        for r in range(self.judge_rounds):
            fails = self._failures(judge, steps)
            rounds.append({"round": r + 1, "failures": fails, "overall": (judge or {}).get("overall", "")})
            if judge:
                where = ", ".join("공개 문장" if k == n + 1 else f"{k}단계" for k in sorted(fails))
                self.log(f"  [심사 {r + 1}회차] {'지적: ' + where + ' → 다시 씀' if fails else '통과'}")
            if not fails:
                break
            first = min(fails)
            if first <= n:                                       # 2단계 중 지적받은 첫 단계부터 다시
                step_fb = {k: v for k, v in fails.items() if k <= n}
                steps, text = self._rule_steps(state, prefix=steps[:first - 1], feedback=step_fb)
                final = self._views(state, text, steps, feedback=fails.get(n + 1))
            else:                                                # 공개 문장만 지적받음
                final = self._views(state, text, steps, feedback=fails[n + 1])
            judge = self._judge(state, steps, final)
        else:
            if judge:
                fails = self._failures(judge, steps)
                rounds.append({"round": self.judge_rounds + 1, "failures": fails, "overall": judge.get("overall", "")})
                where = ", ".join("공개 문장" if k == n + 1 else f"{k}단계" for k in sorted(fails))
                self.log(f"  [심사 마지막] {'지적 남음: ' + where + ' (검토 필요)' if fails else '통과'}")

        ok_all = all(st["ok"] for st in steps) and final["ok"]
        judge_ok = judge is None or not self._failures(judge, steps)
        return {
            "prompt_version": self.prompt_version,
            "model": getattr(self.llm, "model", "?"),
            "judge_model": getattr(self.judge_llm, "model", None) if self.judge_llm else None,
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "seconds": round(time.time() - t0, 1),
            "path": {
                "work_id": state.work_id, "작가": w["작가"], "작품명": w["작품명"],
                "sentence_id": state.sentence_id, "원문": s["원문"], "평범한 문장": s["평범한 문장"],
                "배경": state.background, "배경 읽기": state.background_reading(), "모드": state.mode,
                "법칙": [list(x) for x in state.rule_ops], "관점": state.views,
            },
            "start_text": state.start_text,
            "start_present": start_present,
            "steps": steps,
            "views": final["views"],
            "public": final["public"],
            "public_laws": dict(zip(("keep", "removed"), self._law_state(state, steps)[:2])),
            "view_attempts": final["attempts"],
            "checks_ok": ok_all,
            "judge": judge,
            "judge_rounds": rounds,
            "judge_ok": judge_ok,
            "status": "통과" if ok_all and judge_ok else ("검토 필요" if ok_all else "규칙 위반"),
            "usage": self.llm.usage.as_dict(),
            "judge_usage": self.judge_llm.usage.as_dict() if self.judge_llm and self.judge_llm is not self.llm else None,
        }
