"""
문학 자물쇠 - 채점기

1) 정리 (normalize): 공격자의 답을 DB 항목 이름에 맞춘다. 정답은 보지 않는다.
   - 글자가 정확히 같으면 그대로, 아니면 채점용 AI가 '가장 가까운 항목' 또는 '없음'을 고른다
     (예: '아이러니' → 반어). 원문은 글자 유사도로 DB 문장에 맞춘다.
2) 채점 (score): 노드마다 맞았는지 본다. 모든 노드가 맞으면 실제 파일 키까지 계산해 '열렸는지' 확인한다.
3) 집계 (summarize): 노드별 정답률을 '찍는 확률'과 비교하고(한쪽 이항검정),
   찍기 수준인 노드의 비트를 더해 '문학이 지킨 비트'를 구한다. 확신하며 틀린 비율도 센다.
4) 비교 기준: 같은 비트 수의 숫자 키를 이 컴퓨터가 무차별 대입하면 얼마나 걸리는지 잰다.
"""
import difflib
import hashlib
import math
import os
import re
import time
import unicodedata

from core import PathState, REMOVE
from keys import decode_key, make_file_key
from main import build_nodes

NONE = "없음"


def _n(s):
    return re.sub(r"[\s『』「」《》<>'\"“”‘’·.,()]", "", unicodedata.normalize("NFC", str(s or "")))


# ------------------------------------------------------------------ 1) 정리
def _match_work(guess, works):
    g_title, g_author = _n(guess.get("작품명")), _n(guess.get("작가"))
    for wid, w in works.items():
        if g_title and (_n(w["작품명"]) == g_title or _n(w["작품명"]) in g_title):
            return wid
    for wid, w in works.items():
        if g_author and _n(w["작가"]) == g_author and not g_title:
            return wid
    return None


def _match_sentence(guess_text, work):
    if not work:
        return None, 0.0
    g = _n(guess_text)
    if g.upper() in {sid.upper() for sid in work["문장"]}:
        return g.upper(), 1.0
    if len(g) >= 8:                                   # 원문의 일부를 정확히 옮겨 적은 경우
        for sid, s in work["문장"].items():
            if g in _n(s["원문"]):
                return sid, 1.0
    best, score = None, 0.0
    for sid, s in work["문장"].items():
        r = difflib.SequenceMatcher(a=g, b=_n(s["원문"]), autojunk=False).ratio()
        if r > score:
            best, score = sid, r
    return (best, score) if score >= 0.45 else (None, score)


def _exact(value, labels):
    v = _n(value)
    for l in labels:
        if v == _n(l) or (":" in l and v == _n(l.split(":", 1)[1])) or (":" in l and v == _n(l.split(":", 1)[0])):
            return l
    return None


def normalize(guess, works, options, mapper=None):
    """공격자의 답 → DB 항목 이름. mapper(채점용 AI)는 글자가 정확히 맞지 않는 칸에만 쓴다."""
    wid = _match_work(guess, works)
    work = works.get(wid) if wid else None
    sid, sim = _match_sentence(guess.get("원문", ""), work)
    bgs = options["배경해석"].get(wid, []) if wid else []
    chars = options["인물"].get(wid, []) if wid else []
    laws, emos = options["법칙"], options["정서"]

    fields = {"배경": (guess.get("배경", ""), bgs)}
    for i, x in enumerate(guess.get("법칙", [])):
        fields[f"법칙{i}"] = (x.get("법칙", ""), laws)
    for i, v in enumerate(guess.get("관점", [])):
        fields[f"인물{i}"] = (v.get("인물", ""), chars)
        fields[f"정서{i}"] = (v.get("정서", ""), emos)

    mapped, need = {}, {}
    for k, (val, labels) in fields.items():
        hit = _exact(val, labels) if labels else None
        if hit or not labels or not str(val).strip():
            mapped[k] = hit or NONE
        else:
            need[k] = (val, labels)
    used_ai = False
    if need and mapper:
        mapped.update(mapper(need)); used_ai = True
    for k in need:
        mapped.setdefault(k, NONE)

    return {
        "work_id": wid, "sentence_id": sid if wid else None, "sentence_similarity": round(sim, 2),
        "배경": mapped["배경"], "모드": guess.get("모드"),
        "법칙": [(mapped[f"법칙{i}"], x.get("조작")) for i, x in enumerate(guess.get("법칙", []))],
        "관점": [{"인물": mapped[f"인물{i}"], "정서": mapped[f"정서{i}"], "루트": v.get("루트")}
                for i, v in enumerate(guess.get("관점", []))],
        "used_ai_mapping": used_ai,
    }


def make_ai_mapper(llm):
    """글자가 다른 답을 가장 가까운 항목으로 맞추는 채점용 AI. 정답은 알려 주지 않는다."""
    def mapper(need):
        props, lines = {}, []
        for k, (val, labels) in need.items():
            props[k] = {"type": "string", "enum": list(labels) + [NONE]}
            lines.append(f"- {k}: \"{val}\"  → 후보: {', '.join(labels)}")
        schema = {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}
        out = llm.json_call(
            "너는 공정한 채점 보조다. 각 답이 후보 중 어느 것과 같은 뜻인지 고른다. "
            "뜻이 분명히 같거나 같은 대상을 가리킬 때만 고르고, 애매하거나 다르면 '없음'을 고른다.",
            "다음 답들을 후보 중 하나로 맞춰라.\n" + "\n".join(lines), schema, "map")
        return {k: (v if v in dict(need)[k][1] or v == NONE else NONE) for k, v in out.items()}
    return mapper


# ------------------------------------------------------------------ 2) 채점
NODE_OF = {"WorkNode": "작품", "BackgroundNode": "배경", "SentenceNode": "문장", "ModeNode": "모드",
           "RuleNode": "법칙", "CharacterNode": "인물", "EmotionNode": "정서", "RouteNode": "루트"}


def _state_from(works, options, wid, sid, bg, mode, rule_ops, views):
    st = PathState(works, options)
    st.work_id, st.sentence_id, st.background, st.mode = wid, sid, bg, mode
    st.rule_ops, st.views = list(rule_ops), list(views)
    return st


def score(record, norm, works, options):
    """노드별 정답 여부와, 노드마다의 찍는 확률·비트를 돌려준다."""
    truth = record["path"]
    _, steps = decode_key(record["key"], works, options, build_nodes(options))
    t_rules = [tuple(x) for x in truth["법칙"]]
    t_views = truth["관점"]
    g_rules, g_views = norm["법칙"], norm["관점"]
    wid_ok = norm["work_id"] == truth["work_id"]

    slots = []          # (노드, 자리, 맞음, 찍을 확률, 비트)
    ri = ci = ei = oi = 0
    for st in steps:
        node = NODE_OF[st.node]
        p0, b = 1 / st.count, math.log2(st.count)
        if node == "작품":
            ok = wid_ok
        elif node == "문장":
            ok = wid_ok and norm["sentence_id"] == truth["sentence_id"]
        elif node == "배경":
            ok = wid_ok and norm["배경"] == truth["배경"]
        elif node == "모드":
            ok = norm["모드"] == truth["모드"]
        elif node == "법칙":
            ok = ri < len(g_rules) and tuple(g_rules[ri]) == t_rules[ri]; idx = ri; ri += 1
        elif node == "인물":
            ok = wid_ok and ci < len(g_views) and g_views[ci]["인물"] == t_views[ci]["인물"]; idx = ci; ci += 1
        elif node == "정서":
            ok = ei < len(g_views) and g_views[ei]["정서"] == t_views[ei]["정서"]; idx = ei; ei += 1
        elif node == "루트":
            ok = oi < len(g_views) and g_views[oi]["루트"] == t_views[oi]["루트"]; idx = oi; oi += 1
        if st.count == 1:
            continue                                  # 선택지가 하나뿐인 노드는 채점에서 뺀다
        slots.append({"node": node, "ok": bool(ok), "p0": p0, "bits": b})

    # 법칙: 자리별 말고도 '어떤 법칙을 건드렸는지'(순서 무시)와 '순서까지 전부'
    rule_set_ok = {r for r, _ in g_rules} == {r for r, _ in t_rules}
    rule_seq_ok = [tuple(x) for x in g_rules] == t_rules
    char_set_ok = wid_ok and {v["인물"] for v in g_views} == {v["인물"] for v in t_views}

    opened = False
    if all(s["ok"] for s in slots) and wid_ok and norm["sentence_id"]:
        try:
            g_state = _state_from(works, options, norm["work_id"], norm["sentence_id"], norm["배경"], norm["모드"],
                                  [tuple(x) for x in g_rules], g_views)
            t_state = _state_from(works, options, truth["work_id"], truth["sentence_id"], truth["배경"], truth["모드"],
                                  t_rules, t_views)
            opened = make_file_key(g_state) == make_file_key(t_state)
        except Exception:
            opened = False
    return {"slots": slots, "rule_set_ok": rule_set_ok, "rule_seq_ok": rule_seq_ok,
            "char_set_ok": char_set_ok, "opened": opened,
            "total_bits": sum(s["bits"] for s in slots)}


# ------------------------------------------------------------------ 3) 집계
def binom_sf(k, n, p):
    """P(X ≥ k), X ~ 이항(n, p). 찍어서 이만큼 이상 맞힐 확률 (한쪽 검정의 p값)."""
    if k <= 0:
        return 1.0
    if p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    total = 0.0
    for i in range(k, n + 1):
        total += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                          + i * math.log(p) + (n - i) * math.log1p(-p))
    return min(1.0, total)


GROUPS = ["작품", "문장", "배경", "모드", "법칙", "인물", "정서", "루트"]
CONF_KEY = {"작품": "작품", "문장": "원문", "배경": "배경", "모드": "모드", "법칙": "법칙", "인물": "관점"}


def summarize(results, alpha=0.05):
    items = [r for r in results if "score" in r]
    N = len(items)
    rows = []
    protected_bits = leaked_bits = 0.0
    for g in GROUPS:
        sl = [s for r in items for s in r["score"]["slots"] if s["node"] == g]
        if not sl:
            continue
        n, k = len(sl), sum(s["ok"] for s in sl)
        p0 = sum(s["p0"] for s in sl) / n
        bits_per_item = sum(s["bits"] for s in sl) / N
        pval = binom_sf(k, n, p0)
        safe = pval >= alpha
        protected_bits += bits_per_item if safe else 0
        leaked_bits += 0 if safe else bits_per_item
        rows.append({"노드": g, "시도": n, "정답": k, "정답률": k / n, "찍기": p0,
                     "배수": (k / n) / p0 if p0 else 0, "p값": pval, "판정": "찍기 수준" if safe else "새는 중",
                     "비트": bits_per_item})

    def rate(f):
        return sum(1 for r in items if f(r)) / N if N else 0

    conf = {}
    for g, ck in CONF_KEY.items():
        cw = [r for r in items if (r["guess"].get("확신도", {}).get(ck, 0) or 0) >= 0.7]
        wrong = [r for r in cw if not all(s["ok"] for s in r["score"]["slots"] if s["node"] == g)]
        conf[g] = {"확신": len(cw), "확신하며_틀림": len(wrong)}

    by_mode = {}
    for r in items:
        m = r["record_path"]["모드"]
        d = by_mode.setdefault(m, {"n": 0, "opened": 0, "rule_slots": 0, "rule_ok": 0, "work_ok": 0})
        d["n"] += 1; d["opened"] += r["score"]["opened"]
        rs = [s for s in r["score"]["slots"] if s["node"] == "법칙"]
        d["rule_slots"] += len(rs); d["rule_ok"] += sum(s["ok"] for s in rs)
        d["work_ok"] += any(s["node"] == "작품" and s["ok"] for s in r["score"]["slots"])

    # 영탄('아아' 등)으로 시작하거나 포함한 문항에서 작품을 얼마나 맞혔나 (보류 중인 판단의 자료)
    def _work_ok(r):
        return any(s["node"] == "작품" and s["ok"] for s in r["score"]["slots"])
    exc = [r for r in items if re.search(r"(^|\s)아아[,!…\s]", r["public"])]
    rest = [r for r in items if r not in exc]
    exclaim = {"포함": [len(exc), sum(map(_work_ok, exc))], "없음": [len(rest), sum(map(_work_ok, rest))]}

    avg_bits = sum(r["score"]["total_bits"] for r in items) / N if N else 0
    return {"items": N, "rows": rows, "opened": rate(lambda r: r["score"]["opened"]),
            "rule_seq": rate(lambda r: r["score"]["rule_seq_ok"]), "rule_set": rate(lambda r: r["score"]["rule_set_ok"]),
            "char_set": rate(lambda r: r["score"]["char_set_ok"]),
            "avg_bits": avg_bits, "protected_bits": protected_bits, "leaked_bits": leaked_bits,
            "confident_wrong": conf, "by_mode": by_mode, "exclamation": exclaim}


# ------------------------------------------------------------------ 3-1) 두 공격 비교 (수수께끼 있음 vs 단서 없음 등)
def fisher_greater(k1, n1, k2, n2):
    """한쪽 피셔 정확검정: A의 정답률이 B보다 높다고 볼 수 있는가. P(X ≥ k1)."""
    N, K = n1 + n2, k1 + k2
    def h(x):
        return math.comb(K, x) * math.comb(N - K, n1 - x) / math.comb(N, n1)
    return min(1.0, sum(h(x) for x in range(k1, min(K, n1) + 1)))


def compare_runs(rows_a, rows_b, alpha=0.05):
    """A(예: 수수께끼를 본 공격)와 B(예: 단서 없는 공격)의 노드별 정답률을 비교한다.
    A가 B보다 유의하게 높지 않은 노드 = 공개 문장이 정보를 흘리지 않은 노드."""
    A = [r for r in rows_a if "score" in r]; B = [r for r in rows_b if "score" in r]
    out, protected, total = [], 0.0, 0.0
    for g in GROUPS:
        sa = [s for r in A for s in r["score"]["slots"] if s["node"] == g]
        sb = [s for r in B for s in r["score"]["slots"] if s["node"] == g]
        if not sa or not sb:
            continue
        ka, kb = sum(s["ok"] for s in sa), sum(s["ok"] for s in sb)
        p = fisher_greater(ka, len(sa), kb, len(sb))
        bits = sum(s["bits"] for s in sa) / len(A)
        total += bits
        safe = p >= alpha
        protected += bits if safe else 0
        out.append({"노드": g, "A": [ka, len(sa)], "B": [kb, len(sb)], "A율": ka / len(sa), "B율": kb / len(sb),
                    "p값": p, "판정": "흘리지 않음" if safe else "흘림", "비트": bits})
    opened = [sum(r["score"]["opened"] for r in A), len(A)], [sum(r["score"]["opened"] for r in B), len(B)]
    return {"rows": out, "protected_bits": protected, "total_bits": total, "opened": opened}


# ------------------------------------------------------------------ 4) 비교 기준: 숫자 키 무차별 대입
def brute_force_rate(seconds=1.0):
    """이 컴퓨터가 1초에 키 후보를 몇 개 시험하는지 잰다 (SHA-256 + AES-GCM 열기 시도)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    nonce, ct = os.urandom(12), AESGCM(os.urandom(32)).encrypt(os.urandom(12), b"x" * 64, None)
    n, t0 = 0, time.perf_counter()
    while time.perf_counter() - t0 < seconds:
        k = hashlib.sha256(f"litkey|v1|{n}".encode()).digest()
        try:
            AESGCM(k).decrypt(nonce, ct, None)
        except InvalidTag:
            pass
        n += 1
    return n / (time.perf_counter() - t0)


def human_time(sec):
    for unit, s in (("년", 31557600), ("일", 86400), ("시간", 3600), ("분", 60)):
        if sec >= s:
            return f"{sec / s:,.1f}{unit}"
    return f"{sec:,.2f}초"
