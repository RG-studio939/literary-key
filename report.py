"""
문학 자물쇠 - 변환 과정 보고서 (HTML)

생성 기록(record) 하나를 한 장짜리 HTML로 그린다. 외부 파일이나 인터넷 없이 열린다.
  - 맨 위: 공격자가 보게 되는 공개 문장
  - 경로 요약, 법칙이 단계마다 켜지고 꺼지는 지도
  - 단계별 카드: 이전 문장과 달라진 부분을 색으로 표시 (지운 말은 줄, 새로 쓴 말은 형광)
  - 세 인물의 시선, AI 심사 결과, 토큰 사용량
※ 이 보고서는 경로 전체가 담긴 '정답지'다. 공개하면 자물쇠가 열린다.
"""
import difflib
import html

from core import APPLY


def _e(s):
    return html.escape(str(s))


def _diff(a, b):
    """낱말 단위로 a→b의 차이를 표시한다."""
    ta, tb = a.split(), b.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=ta, b=tb, autojunk=False).get_opcodes():
        if op == "equal":
            out.append(_e(" ".join(ta[i1:i2])))
        if op in ("delete", "replace"):
            out.append(f"<del>{_e(' '.join(ta[i1:i2]))}</del>")
        if op in ("insert", "replace"):
            out.append(f"<ins>{_e(' '.join(tb[j1:j2]))}</ins>")
    return " ".join(x for x in out if x)


def _law_map(rec):
    """법칙마다 단계별로 들어 있는지(●) 없는지(·)를 보여 주는 표."""
    steps = rec["steps"]
    cols = [rec.get("start_present", [])] + [st["present_after"] for st in steps]
    laws = []
    for col in cols:
        for l in col:
            if l not in laws:
                laws.append(l)
    for st in steps:
        if st["rule"] not in laws:
            laws.append(st["rule"])
    head = "".join(f"<th>{'시작' if k == 0 else k}</th>" for k in range(len(cols)))
    rows = []
    for l in laws:
        cells = []
        for k, col in enumerate(cols):
            on = l in col
            changed = k > 0 and steps[k - 1]["rule"] == l
            cls = ("on" if on else "off") + (" hit-apply" if changed and on else " hit-remove" if changed else "")
            cells.append(f"<td class='{cls}'>{'●' if on else '·'}</td>")
        rows.append(f"<tr><th class='law'>{_e(l)}</th>{''.join(cells)}</tr>")
    return f"<table class='map'><tr><th></th>{head}</tr>{''.join(rows)}</table>"


def render(rec, key=None, bits=None):
    p = rec["path"]
    status_cls = {"통과": "pass", "검토 필요": "warn", "규칙 위반": "fail"}.get(rec["status"], "warn")
    judge_steps = {s["index"]: s for s in (rec.get("judge") or {}).get("steps", [])}

    cards, prev = [], rec["start_text"]
    cards.append(f"""
    <div class='card start'>
      <div class='tag'>시작 · {'평범한 문장' if p['모드'] == '순행' else '원문'}</div>
      <p class='text'>{_e(prev)}</p>
    </div>""")
    for st in rec["steps"]:
        tries = len(st.get("attempts", []))
        retry = f"<span class='retry'>↻ {tries - 1}번 다시 씀</span>" if tries > 1 else ""
        j = judge_steps.get(st["index"])
        jv = ""
        if j:
            jv = f"<div class='judge {'ok' if j['ok'] else 'bad'}'>{'심사 통과' if j['ok'] else '심사 지적'} · {_e(j['reason'])}</div>"
        badge = "apply" if st["op"] == APPLY else "remove"
        cards.append(f"""
    <div class='card'>
      <div class='tag'><span class='n'>{st['index']}</span>
        <span class='badge {badge}'>{_e(st['rule'])} {_e(st['op'])}</span>
        {"<span class='fixed'>도착 문장 고정</span>" if st.get('fixed') else ''}
        {"<span class='rj'>심사 반영해 다시 씀</span>" if st.get('rewritten_by_judge') else ''}
        {"" if st['ok'] else "<span class='x'>규칙 위반</span>"} {retry}</div>
      <p class='text'>{_diff(prev, st['text'])}</p>
      <div class='note'>{_e(st.get('changes', ''))}</div>
      {jv}
    </div>""")
        prev = st["text"]

    views = "".join(f"""
      <div class='view'>
        <div class='who'>{_e(v['인물'])} <span>{_e(v['정서'])} · {_e(v['루트'])}</span></div>
        <p>{_e(t)}</p>
      </div>""" for v, t in zip(p["관점"], rec["views"]))

    leaks = (rec.get("judge") or {}).get("leaks") or []
    n = len(rec["steps"])
    pj = judge_steps.get(n + 1)
    pub_judge = (f"<div class='judge {'ok' if pj['ok'] else 'bad'}'>공개 문장 {'심사 통과' if pj['ok'] else '심사 지적'} · {_e(pj['reason'])}</div>"
                 if pj else "")
    pl = rec.get("public_laws") or {}
    law_state = (f"<div class='note'>공개 문장에 살아 있어야 할 법칙: {_e(', '.join(pl.get('keep', [])) or '없음')}"
                 f" · 다시 들어오면 안 되는 법칙: {_e(', '.join(pl.get('removed', [])) or '없음')}</div>") if pl else ""
    rounds = rec.get("judge_rounds") or []
    def _round_line(x):
        f = x.get("failures") or {}
        if not f:
            return f"<li>{x['round']}회차 심사 — 통과</li>"
        where = ", ".join("공개 문장" if int(k) == n + 1 else f"{k}단계" for k in sorted(map(int, f)))
        return f"<li>{x['round']}회차 심사 — 지적: {_e(where)}</li>"
    rounds_html = f"<ul class='rounds'>{''.join(_round_line(x) for x in rounds)}</ul>" if rounds else ""
    usage = rec.get("usage", {})
    key_html = f"<div class='key'>키 <code>{_e(key)}</code></div>" if key else ""
    bits_html = f" · {bits:.1f}비트" if bits else ""

    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>문학 자물쇠 · {_e(p['작품명'])} {_e(p['sentence_id'])}</title>
<style>
:root{{--ink:#1d1b19;--paper:#f6f1e7;--card:#fffdf8;--muted:#7a7166;--line:#e4dccd;
--apply:#2f7d5b;--apply-bg:#e3f2ea;--remove:#a8433c;--remove-bg:#f7e4e1;--gold:#b08a3e}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--paper);color:var(--ink);
font-family:"Noto Serif KR","Nanum Myeongjo","Batang",serif;line-height:1.75}}
.wrap{{max-width:880px;margin:0 auto;padding:48px 24px 80px}}
.secret{{font-family:system-ui,sans-serif;font-size:12px;letter-spacing:.08em;color:var(--remove);
border:1px solid var(--remove);display:inline-block;padding:2px 10px;border-radius:99px;margin-bottom:28px}}
.hero{{background:var(--ink);color:#f3ead8;border-radius:18px;padding:40px 44px;position:relative;overflow:hidden}}
.hero .label{{font-family:system-ui,sans-serif;font-size:12px;letter-spacing:.2em;color:var(--gold)}}
.hero p{{font-size:23px;line-height:1.8;margin:14px 0 0}}
.hero:after{{content:"鎖";position:absolute;right:28px;bottom:-30px;font-size:160px;opacity:.06}}
.meta{{display:flex;flex-wrap:wrap;gap:8px;margin:22px 0 6px;font-family:system-ui,sans-serif;font-size:13px}}
.chip{{background:var(--card);border:1px solid var(--line);padding:4px 12px;border-radius:99px}}
.chip b{{color:var(--muted);font-weight:500;margin-right:6px}}
.status{{font-weight:600}}.status.pass{{color:var(--apply)}}.status.warn{{color:var(--gold)}}.status.fail{{color:var(--remove)}}
.key{{font-family:system-ui,sans-serif;font-size:13px;color:var(--muted);margin-top:6px}}
.key code{{font-size:15px;color:var(--ink);background:var(--card);padding:2px 8px;border-radius:6px;border:1px solid var(--line)}}
h2{{font-size:15px;font-family:system-ui,sans-serif;letter-spacing:.12em;color:var(--muted);margin:46px 0 14px;font-weight:600}}
.orig{{background:var(--card);border-left:3px solid var(--gold);padding:14px 20px;border-radius:0 10px 10px 0}}
.orig small{{display:block;font-family:system-ui,sans-serif;color:var(--muted)}}
.map{{border-collapse:collapse;font-family:system-ui,sans-serif;font-size:13px;background:var(--card);border-radius:12px;overflow:hidden}}
.map th,.map td{{padding:6px 12px;text-align:center;border-bottom:1px solid var(--line)}}
.map th.law{{text-align:right;font-weight:500;color:var(--ink)}}
.map td.on{{color:var(--ink)}}.map td.off{{color:#cbbfae}}
.map td.hit-apply{{background:var(--apply-bg);color:var(--apply);font-weight:700}}
.map td.hit-remove{{background:var(--remove-bg);color:var(--remove);font-weight:700}}
.timeline{{position:relative;padding-left:26px}}
.timeline:before{{content:"";position:absolute;left:8px;top:10px;bottom:10px;width:2px;background:var(--line)}}
.card{{position:relative;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 20px;margin-bottom:14px}}
.card:before{{content:"";position:absolute;left:-24px;top:22px;width:12px;height:12px;border-radius:50%;background:var(--gold);border:3px solid var(--paper)}}
.card.start:before{{background:var(--ink)}}
.tag{{font-family:system-ui,sans-serif;font-size:13px;display:flex;gap:8px;align-items:center;flex-wrap:wrap;color:var(--muted)}}
.n{{font-weight:700;color:var(--ink)}}
.badge{{padding:2px 10px;border-radius:99px;font-weight:600}}
.badge.apply{{background:var(--apply-bg);color:var(--apply)}}.badge.remove{{background:var(--remove-bg);color:var(--remove)}}
.fixed{{border:1px dashed var(--muted);padding:1px 8px;border-radius:99px}}
.retry{{color:var(--gold)}}.x{{color:var(--remove);font-weight:700}}
.text{{font-size:17px;margin:10px 0 4px}}
del{{color:var(--remove);text-decoration:line-through;text-decoration-thickness:1.5px;opacity:.75}}
ins{{text-decoration:none;background:linear-gradient(transparent 55%,#f5df9a 55%)}}
.note{{font-family:system-ui,sans-serif;font-size:12.5px;color:var(--muted)}}
.judge{{font-family:system-ui,sans-serif;font-size:12.5px;margin-top:6px;padding:6px 10px;border-radius:8px}}
.judge.ok{{background:var(--apply-bg);color:var(--apply)}}.judge.bad{{background:var(--remove-bg);color:var(--remove)}}
.views{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}}
.view{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px}}
.view .who{{font-family:system-ui,sans-serif;font-weight:700;font-size:14px}}
.view .who span{{font-weight:400;color:var(--muted);margin-left:6px}}
.foot{{font-family:system-ui,sans-serif;font-size:12.5px;color:var(--muted);margin-top:40px;border-top:1px solid var(--line);padding-top:16px}}
.leak{{color:var(--remove)}}
.rj{{background:#f5ecd6;color:var(--gold);padding:1px 8px;border-radius:99px;font-weight:600}}
.rounds{{font-family:system-ui,sans-serif;font-size:13px;color:var(--muted);margin:0 0 10px;padding-left:18px}}
</style></head><body><div class="wrap">
<div class="secret">정답지 · 공개 금지 — 이 문서에는 자물쇠를 여는 경로가 모두 담겨 있습니다</div>

<div class="hero"><div class="label">수수께끼 · 공격자가 보게 되는 문장</div><p>{_e(rec['public'])}</p></div>

<div class="meta">
  <span class="chip"><b>작품</b>{_e(p['작가'])} 『{_e(p['작품명'])}』 {_e(p['sentence_id'])}</span>
  <span class="chip"><b>배경</b>{_e(p['배경'])}</span>
  <span class="chip"><b>모드</b>{_e(p['모드'])}</span>
  <span class="chip"><b>상태</b><span class="status {status_cls}">{_e(rec['status'])}</span>{bits_html}</span>
</div>
{key_html}

<h2>원문</h2>
<div class="orig">{_e(p['원문'])}<small>배경 읽기 — {_e(p['배경 읽기'])}</small></div>

<h2>법칙 지도 · 단계마다 켜지고(●) 꺼지는(·) 법칙</h2>
{_law_map(rec)}

<h2>변환 과정</h2>
<div class="timeline">{''.join(cards)}</div>

<h2>세 사람의 시선</h2>
<div class="views">{views}</div>
{law_state}
{pub_judge}

<h2>심사</h2>
{rounds_html}
<div class="orig">{_e((rec.get('judge') or {}).get('overall', '심사하지 않음'))}
{''.join(f"<small class='leak'>단서 의심 — {_e(l)}</small>" for l in leaks)}</div>

<div class="foot">생성 모델 {_e(rec['model'])} · 심사 모델 {_e(rec.get('judge_model') or '없음')} · 프롬프트 {_e(rec['prompt_version'])} ·
AI 호출 {usage.get('calls', 0)}회 · 토큰 입력 {usage.get('input_tokens', 0):,} / 출력 {usage.get('output_tokens', 0):,} ·
{rec['seconds']}초 · {_e(rec['created'])}</div>
</div></body></html>"""
