"""
문학 자물쇠 - 공격 실험 v2 (14편 DB로 재측정)

한 번에: 배치 생성(3개 모드) → 합치기 → 4개 조건으로 공격 → 비교.
실제 실행은 OpenAI 키가 필요하다 (생성·공격 모두). PC에서 돌린다.

  python experiment_v2.py                 # 모드당 14개(총 42개), 실제 AI
  python experiment_v2.py --n 20          # 모드당 20개로 키우기
  python experiment_v2.py --mock          # 가짜 AI로 체이닝만 확인 (비용 없음)
  python experiment_v2.py --stage attack --dataset runs/v2_all.jsonl   # 생성은 건너뛰고 공격만
  python experiment_v2.py --stage gen --modes mixed --n 13 --append    # 한도로 끊긴 혼합만 이어 채우기

조건 4개
  blind   단서 없음 (틀만 주고 추측)        ← 비교 기준선
  secret  수수께끼만 봄 (규칙 비밀)
  ex5     수수께끼 + 정답 예시 5개
  public  규칙 공개
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
PY = sys.executable
MODES = ["forward", "backward", "mixed"]


def run(args, **kw):
    print(">>", " ".join(str(a) for a in args))
    return subprocess.run([PY, str(HERE / "litlock.py"), *args], check=True, **kw)


def newest(pattern):
    files = sorted(RUNS.glob(pattern), key=lambda p: p.stat().st_mtime)
    return files[-1] if files else None


def gen_batches(n, mock, modes, append):
    """고른 모드로 배치를 만들어 하나의 jsonl로 합친다.

    append=True 면 기존 v2_all.jsonl 뒤에 이어 붙이고 번호도 이어 간다
    (예: 지출 한도로 혼합이 1개만 됐을 때 --modes mixed --append 로 채우기).
    """
    jsonls = []
    for mode in modes:
        cmd = ["batch", "--n", str(n), "--mode", mode, "--quiet"]
        if mock:
            cmd.append("--mock")
        run(cmd)
        jsonls.append(newest("batch_*.jsonl"))
        time.sleep(0.2)

    merged = RUNS / "v2_all.jsonl"
    rows = []
    if append and merged.exists():
        rows = [json.loads(l) for l in merged.read_text(encoding="utf-8").splitlines() if l.strip()]
        print(f"[이어받기] 기존 {len(rows)}개에 이어 붙여요.")
    for jl in jsonls:
        for line in jl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    with merged.open("w", encoding="utf-8") as out:
        for i, rec in enumerate(rows, 1):
            rec["item"] = i
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"\n[합침] {len(rows)}개 → {merged}\n")
    return merged


def attack_all(dataset, model, mock):
    """4개 조건으로 공격. 각 조건의 요약 파일 경로를 돌려준다."""
    base = ["attack", str(dataset)]
    if model:
        base += ["--model", model]
    conditions = {
        "blind":  base + ["--blind"],
        "secret": base + ["--condition", "secret"],
        "ex5":    base + ["--condition", "secret", "--examples", "5"],
        "public": base + ["--condition", "public"],
    }
    summaries = {}
    for name, cmd in conditions.items():
        if mock:
            cmd = cmd + ["--mock", "oracle" if name == "public" else "random"]
        print(f"\n===== 조건: {name} =====")
        run(cmd)
        summaries[name] = newest("attack_*_summary.json")
        time.sleep(0.2)
    return summaries


def compare(summaries):
    """핵심 비교 3가지 (공격 jsonl 기준)."""
    def jsonl_of(summary):
        return str(summary).replace("_summary.json", ".jsonl") if summary else None
    pairs = [
        ("secret", "blind",  "수수께끼 봄", "단서 없음"),
        ("ex5",    "secret", "예시 5개",   "예시 없음"),
        ("public", "secret", "규칙 공개",  "규칙 비밀"),
    ]
    for a, b, la, lb in pairs:
        fa, fb = jsonl_of(summaries.get(a)), jsonl_of(summaries.get(b))
        if fa and fb and Path(fa).exists() and Path(fb).exists():
            print(f"\n===== 비교: {la} vs {lb} =====")
            run(["compare", fa, fb, "--label-a", la, "--label-b", lb])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=14, help="모드당 생성 개수 (총 3×n)")
    ap.add_argument("--model", help="공격용 모델 (config보다 우선, 강한 공격자 실험용)")
    ap.add_argument("--mock", action="store_true", help="가짜 AI로 체이닝만 확인")
    ap.add_argument("--stage", choices=["all", "gen", "attack"], default="all")
    ap.add_argument("--dataset", help="--stage attack 일 때 쓸 합친 jsonl")
    ap.add_argument("--modes", default="forward,backward,mixed",
                    help="생성할 모드 (쉼표로). 예: --modes mixed (혼합만)")
    ap.add_argument("--append", action="store_true",
                    help="기존 v2_all.jsonl 뒤에 이어 붙이기 (한도로 끊긴 모드 채우기)")
    args = ap.parse_args()
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]

    RUNS.mkdir(exist_ok=True)
    t0 = time.time()

    if args.stage in ("all", "gen"):
        dataset = gen_batches(args.n, args.mock, modes, args.append)
    else:
        dataset = Path(args.dataset)

    if args.stage == "gen":
        print(f"\n생성 완료: {dataset}")
        return

    summaries = attack_all(dataset, args.model, args.mock)
    compare(summaries)

    print("\n" + "=" * 60)
    print(f"끝. {time.time() - t0:.0f}초")
    print("노드별 정답률·찍기·p값은 각 조건의 공격 출력에, 비교는 compare 출력에 있어요.")
    print(f"원자료: {RUNS}/attack_*_summary.json , {RUNS}/compare_*.json")


if __name__ == "__main__":
    main()
