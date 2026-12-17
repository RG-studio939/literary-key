"""
문학 자물쇠 - 실행 도구 (생성기 + 잠그기)

  python litlock.py generate [--mode 혼합]            경로 하나를 만들고 공개 문장을 생성, 보고서 저장
  python litlock.py lock 파일 [--mode 혼합]            경로 → 공개 문장 생성 → 그 문장을 붙여 파일 잠금 → 키 출력
  python litlock.py batch --n 30 [--mode 혼합]         실험용 데이터 여러 개를 한 번에 생성 (공격 실험 재료)
  python litlock.py preview                           AI를 부르지 않고 실제로 보낼 프롬프트만 보기
  python litlock.py attack runs/batch_….jsonl          공격 실험 + 채점 (기본: 규칙 비밀, 예시 0개)
        [--condition secret|public] [--examples 5] [--model 모델이름] [--limit 10] [--blind]
  python litlock.py compare 공격A.jsonl 공격B.jsonl     두 공격 결과 비교 (예: 수수께끼 있음 vs 단서 없음)
  python litlock.py models                            이 API 키로 쓸 수 있는 모델 목록 (요금 없음)
  python litlock.py bench                             같은 크기 숫자 키를 무차별 대입하는 속도 재기

  공통 옵션
    --mock       가짜 AI로 전체 흐름만 시험 (API 키·인터넷 불필요, 비용 없음)
    --no-judge   AI 심사를 건너뜀 (호출 수와 비용이 줄어듦)

  열기·확인은 locker.py를 그대로 쓴다:
    python locker.py unlock 파일.locked 키 / python locker.py riddle 파일.locked / python locker.py explain 키

결과는 runs/ 폴더에 저장된다.
  runs/<이름>.json   전체 기록 (경로, 단계별 문장, 프롬프트, 재시도, 심사, 토큰 사용량)
  runs/<이름>.html   변환 과정 보고서 (브라우저로 열기) — 경로가 다 담긴 '정답지'라 공개 금지
"""
import argparse
import json
import secrets
import sys
import time
from pathlib import Path

from core import load_db, bits
from generator import Generator
from keys import make_key_string
from llm import OpenAIClient, MockLLM, LLMError
from locker import roll_path, lock_with_state
from report import render
import attacker as ATK
import grader as GR
import attack_report

HERE = Path(__file__).resolve().parent


def load_config():
    return json.loads((HERE / "config.json").read_text(encoding="utf-8"))


def make_generator(cfg, works, options, mock=False, judge=True, log=print):
    g = cfg["generator"]
    if mock:
        llm = MockLLM()
    else:
        llm = OpenAIClient(g["model"], g.get("api_key_file", "api_key.txt"), g.get("timeout_sec", 120))
    judge_llm = llm if (judge and g.get("judge", True)) else None
    return Generator(llm, works, options, judge_llm=judge_llm, max_retries=g.get("max_retries", 3),
                     prompt_version=cfg.get("prompt_version", "g3"), log=log,
                     judge_rounds=g.get("judge_rounds", 2))


def run_dir(cfg):
    d = HERE / cfg.get("runs_dir", "runs")
    d.mkdir(exist_ok=True)
    return d


def new_name(prefix="run"):
    return f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}_{secrets.token_hex(2)}"


def save_run(cfg, rec, key, b, name):
    d = run_dir(cfg)
    rec = dict(rec, key=key, bits=round(b, 2))
    (d / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    (d / f"{name}.html").write_text(render(rec, key=key, bits=b), encoding="utf-8")
    return d / f"{name}.html"


def summary(rec, key, b, report_path):
    print("\n" + "─" * 60)
    print(f"수수께끼: {rec['public']}")
    print(f"상태: {rec['status']}  ·  {b:.1f}비트  ·  키: {key}")
    print(f"AI 호출 {rec['usage']['calls']}회, 토큰 {rec['usage']['input_tokens']:,}/{rec['usage']['output_tokens']:,}")
    print(f"보고서: {report_path}")


# ------------------------------------------------------------------ 명령
def cmd_generate(args, cfg, works, options):
    gen = make_generator(cfg, works, options, args.mock, not args.no_judge)
    state, path = roll_path(works, options, args.mode)
    rec = gen.run(state, path)
    key, b = make_key_string(path, options["version"]), bits(path)
    summary(rec, key, b, save_run(cfg, rec, key, b, new_name()))


def cmd_lock(args, cfg, works, options):
    gen = make_generator(cfg, works, options, args.mock, not args.no_judge)
    state, path = roll_path(works, options, args.mode)
    rec = gen.run(state, path)
    if rec["status"] == "규칙 위반" and not args.force:
        sys.exit("공개 문장이 규칙을 통과하지 못해 잠그지 않았어요. 다시 실행하거나 --force로 잠글 수 있어요.")
    data = Path(args.file).read_bytes()
    raw, key = lock_with_state(data, state, path, options, rec["public"])
    out = Path(args.file + ".locked")
    out.write_bytes(raw)
    b = bits(path)
    report = save_run(cfg, rec, key, b, new_name("lock"))
    summary(rec, key, b, report)
    print(f"잠긴 파일: {out}")


def cmd_batch(args, cfg, works, options):
    gen_log = (lambda *a, **k: None) if args.quiet else print
    name = new_name("batch")
    d = run_dir(cfg)
    out = d / f"{name}.jsonl"
    rows = []
    total = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
    for i in range(args.n):
        gen = make_generator(cfg, works, options, args.mock, not args.no_judge, log=gen_log)
        state, path = roll_path(works, options, args.mode)
        try:
            rec = gen.run(state, path)
        except LLMError as e:
            print(f"[{i + 1}/{args.n}] 실패: {e}")
            continue
        key, b = make_key_string(path, options["version"]), bits(path)
        rec = dict(rec, key=key, bits=round(b, 2), batch=name, item=i + 1)
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        (d / f"{name}_{i + 1:03d}.html").write_text(render(rec, key=key, bits=b), encoding="utf-8")
        for k in total:
            total[k] += rec["usage"][k]
        rows.append(rec)
        print(f"[{i + 1}/{args.n}] {rec['status']:<5} {rec['path']['작품명']} {rec['path']['sentence_id']} "
              f"{rec['path']['모드']} {b:.1f}비트 | {rec['public'][:40]}…")
    _gallery(d, name, rows)
    ok = sum(r["status"] == "통과" for r in rows)
    print(f"\n완료: {len(rows)}개 생성 (통과 {ok}, 검토 필요·위반 {len(rows) - ok})")
    print(f"AI 호출 {total['calls']}회, 토큰 {total['input_tokens']:,}/{total['output_tokens']:,}")
    print(f"데이터: {out}\n목록: {d / (name + '_index.html')}")


def _gallery(d, name, rows):
    import html
    cards = "".join(
        f"<a class='c {r['status']}' href='{name}_{r['item']:03d}.html'><div class='m'>{r['item']:03d} · "
        f"{html.escape(r['path']['작품명'])} {r['path']['sentence_id']} · {r['path']['모드']} · {r['bits']}비트 · {r['status']}</div>"
        f"<p>{html.escape(r['public'])}</p></a>" for r in rows)
    (d / f"{name}_index.html").write_text(f"""<!DOCTYPE html><html lang="ko"><meta charset="utf-8">
<title>{name}</title><style>
body{{background:#f6f1e7;font-family:"Noto Serif KR","Nanum Myeongjo",serif;margin:0;color:#1d1b19}}
.w{{max-width:960px;margin:0 auto;padding:40px 20px}}h1{{font-size:20px}}
.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px}}
.c{{display:block;background:#fffdf8;border:1px solid #e4dccd;border-radius:14px;padding:14px 18px;color:inherit;text-decoration:none}}
.c:hover{{border-color:#b08a3e}}.m{{font:12px system-ui;color:#7a7166}}.c p{{margin:8px 0 0;line-height:1.7}}
.c.통과{{border-left:4px solid #2f7d5b}}.c.검토{{border-left:4px solid #b08a3e}}
</style><div class="w"><h1>문학 자물쇠 · {name} · {len(rows)}개 (정답지 · 공개 금지)</h1><div class="g">{cards}</div></div></html>""",
        encoding="utf-8")


def cmd_preview(args, cfg, works, options):
    """AI를 부르지 않고, 실제로 보내게 될 지시문과 프롬프트를 그대로 보여 준다."""
    shown = {"step": False, "views": False}

    class Capture(MockLLM):
        def json_call(self, instructions, user_input, schema, name="result"):
            if name in shown and not shown[name]:
                title = "2단계 첫 변환" if name == "step" else "3단계 시선과 공개 문장"
                print("═" * 64 + f"\n[{title}에 보낼 프롬프트]\n" + "═" * 64)
                print(f"(지시문) {instructions}\n")
                print(user_input + "\n")
                shown[name] = True
            return super().json_call(instructions, user_input, schema, name)

    gen = make_generator(cfg, works, options, mock=True, judge=False, log=lambda *a, **k: None)
    gen.llm = Capture()
    state, path = roll_path(works, options, args.mode)
    w = state.work()
    print(f"경로: {w['작가']} 『{w['작품명']}』 {state.sentence_id} / {state.background} / {state.mode}\n")
    gen.run(state, path)


MODE_ALIASES = {"순행": "순행", "역행": "역행", "혼합": "혼합",
                "forward": "순행", "backward": "역행", "mixed": "혼합", "f": "순행", "b": "역행", "m": "혼합"}


def _mode(value):
    v = MODE_ALIASES.get(value.strip().lower())
    if not v:
        raise argparse.ArgumentTypeError("모드는 순행/역행/혼합 또는 forward/backward/mixed 중 하나예요.")
    return v


# ------------------------------------------------------------------ 공격과 채점
class RandomAttacker(MockLLM):
    """시험용: DB에서 아무렇게나 찍는 공격자. 결과가 '찍기 수준'으로 나와야 정상."""
    model = "mock-random"

    def __init__(self, works, options):
        super().__init__(); self.w, self.o = works, options

    def json_call(self, instructions, user_input, schema, name="result"):
        if name != "attack":
            return super().json_call(instructions, user_input, schema, name)
        import random
        R = random.SystemRandom()
        wid = R.choice(list(self.w)); w = self.w[wid]; sid = R.choice(list(w["문장"]))
        mode = R.choice(["순행", "역행", "혼합"]); s = w["문장"][sid]
        pool = list(s["들어있는 법칙"]) if mode != "혼합" else s["혼합 법칙"]["배제"] + s["혼합 법칙"]["적용"]
        R.shuffle(pool); present = set(s["들어있는 법칙"]) if mode != "순행" else set()
        laws = []
        for l in pool:
            op = "배제" if l in present else "적용"; present ^= {l}; laws.append({"법칙": l, "조작": op})
        chars = R.sample(self.o["인물"][wid], 3); emos = R.sample(self.o["정서"], 3)
        return {"작가": w["작가"], "작품명": w["작품명"], "원문": s["원문"], "배경": R.choice(self.o["배경해석"][wid]),
                "모드": mode, "법칙": laws,
                "관점": [{"인물": c, "정서": e, "루트": R.choice(["정규", "이탈"])} for c, e in zip(chars, emos)],
                "확신도": {k: round(R.random(), 2) for k in ["작품", "원문", "배경", "모드", "법칙", "관점"]},
                "근거": "무작위로 찍음"}


class OracleAttacker(MockLLM):
    """시험용: 정답을 몰래 아는 공격자. 결과가 100%, 파일 열림으로 나와야 채점기가 정상."""
    model = "mock-oracle"
    target = None

    def json_call(self, instructions, user_input, schema, name="result"):
        if name != "attack":
            return super().json_call(instructions, user_input, schema, name)
        p = self.target["path"]
        return {"작가": p["작가"], "작품명": p["작품명"], "원문": p["원문"], "배경": p["배경"], "모드": p["모드"],
                "법칙": [{"법칙": r, "조작": o} for r, o in p["법칙"]], "관점": p["관점"],
                "확신도": {k: 1.0 for k in ["작품", "원문", "배경", "모드", "법칙", "관점"]}, "근거": "정답을 앎"}


def _load_dataset(path):
    p = Path(path)
    if not p.is_absolute() and not p.exists():
        p = HERE / path
    text = p.read_text(encoding="utf-8")
    recs = [json.loads(l) for l in text.splitlines() if l.strip()] if p.suffix == ".jsonl" else [json.loads(text)]
    recs = [r for r in recs if r.get("public") and r.get("key")]
    for i, r in enumerate(recs, 1):
        r.setdefault("item", i)
    return p, recs


def cmd_attack(args, cfg, works, options):
    ds_path, recs = _load_dataset(args.dataset)
    if args.limit:
        recs = recs[: args.limit]
    if not recs:
        sys.exit("공격할 데이터가 없어요. batch로 먼저 만들어 주세요.")
    a = cfg.get("attacker", {})
    if args.mock == "random":
        atk = RandomAttacker(works, options)
    elif args.mock == "oracle":
        atk = OracleAttacker()
    else:
        model = args.model or a.get("model", "")
        if not model:
            sys.exit("공격용 모델이 비어 있어요. config.json의 attacker.model을 채우거나 --model로 지정해 주세요.\n"
                     "(쓸 수 있는 모델은 'python litlock.py models'로 볼 수 있어요)")
        atk = OpenAIClient(model, a.get("api_key_file", "api_key.txt"), a.get("timeout_sec", 180))
    if args.mock:
        mapper, mapper_model = None, "없음 (가짜 공격)"
    else:
        gm = cfg.get("grader", {}).get("model") or cfg["generator"]["model"]
        mapper_llm = OpenAIClient(gm, cfg["generator"].get("api_key_file", "api_key.txt"))
        mapper, mapper_model = GR.make_ai_mapper(mapper_llm), gm

    name = new_name(f"attack_{args.condition}_ex{args.examples}{'_blind' if args.blind else ''}")
    d = run_dir(cfg)
    out = d / f"{name}.jsonl"
    import random
    R = random.SystemRandom()
    results = []
    print(f"공격: {len(recs)}문항 · 규칙 {'비밀' if args.condition == 'secret' else '공개'} · 예시 {args.examples}개"
          f"{' · 단서 없음(수수께끼 안 줌)' if args.blind else ''} · 모델 {atk.model}")
    for r in recs:
        others = [x for x in recs if x is not r] if args.examples else []
        if args.examples and args.example_pool:
            _, pool = _load_dataset(args.example_pool); others = pool
        ex = R.sample(others, min(args.examples, len(others))) if args.examples else []
        if isinstance(atk, OracleAttacker):
            atk.target = r
        row = {"item": r["item"], "public": r["public"], "record_path": r["path"], "key": r["key"],
               "condition": args.condition, "examples": len(ex), "attacker_model": atk.model, "blind": args.blind}
        try:
            guess, prompt = ATK.attack(atk, r, works, options, args.condition, ex, blind=args.blind)
            norm = GR.normalize(guess, works, options, mapper)
            sc = GR.score(r, norm, works, options)
            row.update(guess=guess, norm=norm, score=sc, prompt=prompt)
            ok = sum(s["ok"] for s in sc["slots"]); tot = len(sc["slots"])
            print(f"[{r['item']:03d}] {'🔓' if sc['opened'] else '🔒'} 노드 {ok}/{tot} 맞힘 · "
                  f"추측 『{guess.get('작품명', '?')}』 / 정답 『{r['path']['작품명']}』")
        except LLMError as e:
            row["error"] = str(e); print(f"[{r['item']:03d}] 실패: {e}")
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        results.append(row)

    summ = GR.summarize(results)
    rate = GR.brute_force_rate(1.0)
    meta = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "condition": args.condition, "examples": args.examples,
            "dataset": ds_path.name, "attacker_model": atk.model, "mapper_model": mapper_model, "blind": args.blind,
            "brute_force_rate": rate}
    (d / f"{name}_summary.json").write_text(json.dumps({"meta": meta, "summary": summ}, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    (d / f"{name}.html").write_text(attack_report.render(meta, summ, results), encoding="utf-8")
    print("\n" + "─" * 60)
    for row in summ["rows"]:
        print(f"  {row['노드']:<3} 정답률 {row['정답률'] * 100:5.1f}%  (찍기 {row['찍기'] * 100:5.1f}%)  "
              f"p={row['p값']:.3g}  → {row['판정']}")
    ex = summ["exclamation"]
    if ex["포함"][0]:
        print(f"영탄('아아') 있는 문항의 작품 정답: {ex['포함'][1]}/{ex['포함'][0]} · 없는 문항: {ex['없음'][1]}/{ex['없음'][0]}")
    print(f"파일이 열린 비율: {summ['opened'] * 100:.1f}%")
    print(f"문학이 지킨 비트: {summ['protected_bits']:.1f} / 평균 {summ['avg_bits']:.1f}비트")
    print(f"같은 크기 숫자 키 무차별 대입: 평균 {GR.human_time(2 ** (summ['avg_bits'] - 1) / rate)} ({rate:,.0f}개/초)")
    usage = getattr(atk, "usage", None)
    if usage:
        u = usage.as_dict(); print(f"공격 AI 호출 {u['calls']}회, 토큰 {u['input_tokens']:,}/{u['output_tokens']:,}")
    print(f"보고서: {d / (name + '.html')}")


def cmd_compare(args, cfg, works, options):
    def load(p):
        p = Path(p) if Path(p).exists() else HERE / p
        return p, [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    pa, A = load(args.a); pb, B = load(args.b)
    c = GR.compare_runs(A, B)
    la, lb = args.label_a, args.label_b
    print(f"A = {la} ({pa.name}, {len(A)}문항)\nB = {lb} ({pb.name}, {len(B)}문항)\n")
    print(f"  {'노드':<4} {la:>10} {lb:>10}   p값      판정")
    for r in c["rows"]:
        print(f"  {r['노드']:<4} {r['A율'] * 100:9.1f}% {r['B율'] * 100:9.1f}%   {r['p값']:<8.3g} {r['판정']}")
    print(f"\n파일 열림: {la} {c['opened'][0][0]}/{c['opened'][0][1]} · {lb} {c['opened'][1][0]}/{c['opened'][1][1]}")
    print(f"공개 문장이 정보를 흘리지 않은 비트: {c['protected_bits']:.1f} / {c['total_bits']:.1f}")
    name = new_name("compare")
    (run_dir(cfg) / f"{name}.json").write_text(json.dumps({"A": str(pa.name), "B": str(pb.name), "label_a": la,
        "label_b": lb, "result": c}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {run_dir(cfg) / (name + '.json')}")


def cmd_models(args, cfg, works, options):
    from llm import list_models
    ids = list_models(cfg["generator"].get("api_key_file", "api_key.txt"))
    gpt = [i for i in ids if i.startswith(("gpt", "o"))]
    print(f"쓸 수 있는 모델 {len(ids)}개 중 GPT 계열:")
    for i in gpt:
        tag = " ← 생성용" if i == cfg["generator"]["model"] else (" ← 공격용" if i == cfg.get("attacker", {}).get("model") else "")
        print(f"  {i}{tag}")


def cmd_bench(args, cfg, works, options):
    rate = GR.brute_force_rate(2.0)
    print(f"이 컴퓨터: 1초에 키 후보 {rate:,.0f}개 시험 (SHA-256 + AES-GCM, 한 코어)")
    for b in (20, 30, 33, 36, 40, 64, 128):
        print(f"  {b:>3}비트 숫자 키 → 평균 {GR.human_time(2 ** (b - 1) / rate)}")


def main():
    p = argparse.ArgumentParser(description="문학 자물쇠 - 생성기")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(a):
        a.add_argument("--mode", type=_mode, metavar="{순행,역행,혼합 | forward,backward,mixed}")
        a.add_argument("--mock", action="store_true", help="가짜 AI로 시험 (비용 없음)")
        a.add_argument("--no-judge", action="store_true", help="AI 심사 건너뛰기")

    a = sub.add_parser("generate"); common(a)
    a = sub.add_parser("lock"); a.add_argument("file"); common(a)
    a.add_argument("--force", action="store_true", help="규칙 위반이어도 잠그기")
    a = sub.add_parser("batch"); common(a); a.add_argument("--n", type=int, default=10)
    a.add_argument("--quiet", action="store_true", help="단계별 진행 표시 끄기")
    a = sub.add_parser("preview"); a.add_argument("--mode", type=_mode, metavar="{순행,역행,혼합 | forward,backward,mixed}")
    a = sub.add_parser("attack"); a.add_argument("dataset", help="batch로 만든 .jsonl (또는 generate로 만든 .json)")
    a.add_argument("--condition", choices=["secret", "public"], default="secret", help="secret: 규칙 비밀 / public: 규칙 공개")
    a.add_argument("--examples", type=int, default=0, help="정답 예시 개수 (알려진 평문 공격)")
    a.add_argument("--example-pool", help="예시를 다른 데이터에서 가져올 때 그 파일")
    a.add_argument("--model", help="공격용 모델 (config보다 우선)")
    a.add_argument("--limit", type=int, help="앞에서부터 이 개수만 공격")
    a.add_argument("--mock", choices=["random", "oracle"], help="시험용 가짜 공격자")
    a.add_argument("--blind", action="store_true", help="단서 없는 공격자: 수수께끼 없이 틀만 주고 답하게 함 (비교 기준)")
    a = sub.add_parser("compare"); a.add_argument("a"); a.add_argument("b")
    a.add_argument("--label-a", default="수수께끼 봄"); a.add_argument("--label-b", default="단서 없음")
    sub.add_parser("models"); sub.add_parser("bench")
    args = p.parse_args()

    cfg = load_config()
    works, options = load_db()
    try:
        {"generate": cmd_generate, "lock": cmd_lock, "batch": cmd_batch, "preview": cmd_preview,
         "attack": cmd_attack, "models": cmd_models, "bench": cmd_bench, "compare": cmd_compare}[args.cmd](args, cfg, works, options)
    except LLMError as e:
        sys.exit(f"AI 호출 문제: {e}")


if __name__ == "__main__":
    main()
