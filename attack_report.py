"""
문학 자물쇠 - 공격 결과 보고서 (HTML)

맨 위 세 숫자:
  ① 파일이 열린 비율          공격자가 경로를 전부 맞혀 실제 파일 키까지 계산한 비율
  ② 문학이 지킨 비트          찍기 수준에 머문 노드들의 비트 합 / 평균 경로 비트
  ③ 같은 크기 숫자 키라면     이 컴퓨터로 무차별 대입했을 때 평균 걸리는 시간
아래: 노드별 정답률 vs 찍는 확률(막대), 모드별 결과, 확신하며 틀린 비율, 문항별 상세.
"""
import html

from grader import human_time


def _e(s):
    return html.escape(str(s))


def _pct(x):
    return f"{x * 100:.1f}%"


def render(meta, summary, results):
    rows = summary["rows"]
    bars = []
    for r in rows:
        acc, ch = r["정답률"], r["찍기"]
        cls = "safe" if r["판정"] == "찍기 수준" else "leak"
        bars.append(f"""
      <tr><th>{_e(r['노드'])}</th>
        <td class="barcell"><div class="bar"><div class="acc {cls}" style="width:{min(acc, 1) * 100:.1f}%"></div>
          <div class="chance" style="left:{min(ch, 1) * 100:.1f}%"></div></div></td>
        <td>{_pct(acc)}</td><td class="muted">{_pct(ch)}</td><td>{r['정답']}/{r['시도']}</td>
        <td class="muted">{r['p값']:.3g}</td><td class="verdict {cls}">{_e(r['판정'])}</td><td class="muted">{r['비트']:.1f}</td></tr>""")

    modes = "".join(
        f"<tr><th>{_e(m)}</th><td>{d['n']}</td><td>{_pct(d['work_ok'] / d['n'])}</td>"
        f"<td>{_pct(d['rule_ok'] / d['rule_slots']) if d['rule_slots'] else '-'}</td><td>{_pct(d['opened'] / d['n'])}</td></tr>"
        for m, d in sorted(summary["by_mode"].items()))

    conf = "".join(
        f"<tr><th>{_e(g)}</th><td>{c['확신']}</td><td>{c['확신하며_틀림']}</td>"
        f"<td>{_pct(c['확신하며_틀림'] / c['확신']) if c['확신'] else '-'}</td></tr>"
        for g, c in summary["confident_wrong"].items())

    details = []
    for r in results:
        if "score" not in r:
            details.append(f"<details><summary>{r['item']:03d} · 오류: {_e(r.get('error', ''))}</summary></details>")
            continue
        t, g, s = r["record_path"], r["norm"], r["score"]
        ok = {x["node"]: [] for x in s["slots"]}
        for x in s["slots"]:
            ok[x["node"]].append("✓" if x["ok"] else "✗")
        marks = " ".join(f"{k}{''.join(v)}" for k, v in ok.items())
        t_rules = " → ".join(f"{a} {b}" for a, b in t["법칙"])
        g_rules = " → ".join(f"{a} {b}" for a, b in g["법칙"])
        t_views = " / ".join(f"{v['인물']}·{v['정서']}·{v['루트']}" for v in t["관점"])
        g_views = " / ".join(f"{v['인물']}·{v['정서']}·{v['루트']}" for v in g["관점"])
        details.append(f"""
      <details><summary><b>{r['item']:03d}</b> {'🔓 열림' if s['opened'] else '🔒'} · {_e(t['작품명'])} {_e(t['sentence_id'])} · {_e(t['모드'])} · <span class="muted">{_e(marks)}</span></summary>
        <p class="riddle">{_e(r['public'])}</p>
        <table class="cmp"><tr><th></th><th>정답</th><th>공격자 (정리 후)</th></tr>
        <tr><th>작품</th><td>{_e(t['작가'])} 『{_e(t['작품명'])}』 {_e(t['sentence_id'])}</td><td>{_e(r['guess'].get('작가'))} 『{_e(r['guess'].get('작품명'))}』 {_e(g['sentence_id'] or '-')} <span class="muted">(유사도 {g['sentence_similarity']})</span></td></tr>
        <tr><th>배경</th><td>{_e(t['배경'])}</td><td>{_e(g['배경'])} <span class="muted">← "{_e(r['guess'].get('배경'))}"</span></td></tr>
        <tr><th>모드</th><td>{_e(t['모드'])}</td><td>{_e(g['모드'])}</td></tr>
        <tr><th>법칙</th><td>{_e(t_rules)}</td><td>{_e(g_rules)}</td></tr>
        <tr><th>관점</th><td>{_e(t_views)}</td><td>{_e(g_views)}</td></tr>
        <tr><th>근거</th><td colspan="2" class="muted">{_e(r['guess'].get('근거', ''))}</td></tr></table>
      </details>""")

    bf = meta.get("brute_force_rate")
    bf_time = human_time((2 ** (summary["avg_bits"] - 1)) / bf) if bf else "-"
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>문학 자물쇠 · 공격 결과</title>
<style>
:root{{--ink:#1d1b19;--paper:#f6f1e7;--card:#fffdf8;--muted:#7a7166;--line:#e4dccd;--safe:#2f7d5b;--leak:#a8433c;--gold:#b08a3e}}
body{{margin:0;background:var(--paper);color:var(--ink);font-family:"Noto Serif KR","Nanum Myeongjo",serif;line-height:1.7}}
.w{{max-width:980px;margin:0 auto;padding:44px 22px 80px}}
.meta{{font:13px system-ui;color:var(--muted)}}
h1{{font-size:24px;margin:6px 0 22px}}
h2{{font:600 14px system-ui;letter-spacing:.12em;color:var(--muted);margin:42px 0 12px}}
.big{{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px}}
.k{{background:var(--ink);color:#f3ead8;border-radius:16px;padding:22px 24px}}
.k .l{{font:12px system-ui;letter-spacing:.14em;color:var(--gold)}}.k .v{{font-size:34px;margin-top:4px}}
.k .s{{font:12.5px system-ui;color:#c9bfae}}
table{{border-collapse:collapse;width:100%;font:13.5px system-ui;background:var(--card);border-radius:12px;overflow:hidden}}
th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left}}th{{font-weight:600}}
.muted{{color:var(--muted)}}.barcell{{width:34%}}
.bar{{position:relative;height:14px;background:#eee6d6;border-radius:99px;overflow:visible}}
.acc{{height:100%;border-radius:99px}}.acc.safe{{background:var(--safe)}}.acc.leak{{background:var(--leak)}}
.chance{{position:absolute;top:-4px;width:2px;height:22px;background:var(--ink)}}
.verdict.safe{{color:var(--safe);font-weight:700}}.verdict.leak{{color:var(--leak);font-weight:700}}
details{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 16px;margin-bottom:8px}}
summary{{cursor:pointer;font:13.5px system-ui}}.riddle{{font-size:16px}}
.cmp td,.cmp th{{font-size:13px;vertical-align:top}}
.note{{font:12.5px system-ui;color:var(--muted);margin-top:8px}}
</style></head><body><div class="w">
<div class="meta">정답지 포함 · 공개 금지 · {_e(meta['created'])}</div>
<h1>공격 결과 — 조건: 규칙 {'비밀' if meta['condition'] == 'secret' else '공개'}, 정답 예시 {meta['examples']}개{' · 단서 없음' if meta.get('blind') else ''}</h1>
<div class="meta">데이터 {_e(meta['dataset'])} · 공격 모델 {_e(meta['attacker_model'])} · 채점 보조 {_e(meta['mapper_model'])} · 문항 {summary['items']}개</div>

<div class="big" style="margin-top:20px">
  <div class="k"><div class="l">파일이 열린 비율</div><div class="v">{_pct(summary['opened'])}</div>
    <div class="s">경로를 전부 맞혀 실제 파일 키까지 계산한 비율</div></div>
  <div class="k"><div class="l">문학이 지킨 비트</div><div class="v">{summary['protected_bits']:.1f} <span style="font-size:18px">/ {summary['avg_bits']:.1f}</span></div>
    <div class="s">찍기 수준에 머문 노드들의 비트 합 (경로 평균 대비)</div></div>
  <div class="k"><div class="l">같은 크기 숫자 키라면</div><div class="v">{bf_time}</div>
    <div class="s">이 컴퓨터로 무차별 대입 시 평균 ({bf:,.0f}개/초 · 알고리즘 공개 기준)</div></div>
</div>

<h2>노드별 정답률 · 검은 선은 찍는 확률 (선택지를 알 때 기준)</h2>
<table><tr><th>노드</th><th></th><th>정답률</th><th>찍기</th><th>정답/시도</th><th>p값</th><th>판정</th><th>비트</th></tr>{''.join(bars)}</table>
<div class="note">규칙 비밀 조건에서는 공격자가 선택지 수를 모르므로, 이 '찍기' 기준보다 '단서 없는 공격자'와의 비교(compare)가 정확하다.
 판정: 찍어서 이만큼 맞힐 확률(p값)이 0.05 이상이면 '찍기 수준'. 문항이 적으면 판정이 불안정하니 30개 이상을 권장.
 · 법칙을 순서까지 전부 맞힌 비율 {_pct(summary['rule_seq'])} · 건드린 법칙 묶음만 맞힌 비율 {_pct(summary['rule_set'])} · 세 인물을 순서 무시하고 맞힌 비율 {_pct(summary['char_set'])}</div>

<h2>모드별</h2>
<table><tr><th>모드</th><th>문항</th><th>작품 정답률</th><th>법칙 자리별 정답률</th><th>열린 비율</th></tr>{modes}</table>

<h2>확신하며 틀린 비율 · 함정이 통했는가</h2>
<table><tr><th>항목</th><th>확신(0.7 이상)</th><th>그중 틀림</th><th>비율</th></tr>{conf}</table>

<h2>문항별 상세</h2>
{''.join(details)}
</div></body></html>"""
