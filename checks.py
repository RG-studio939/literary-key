"""
문학 자물쇠 - 자동 검사

생성기가 만든 문장이 공개 문장 규칙을 지켰는지 코드로 확인한다.
문학적 판단(법칙이 제대로 적용됐는가)은 AI 심사와 사람 검토가 맡고,
여기서는 기계로 확실히 잡을 수 있는 것만 잡는다.

  - 금지어   : 모든 작품의 인물 이름·작가·작품명·지명 (어느 작품의 경로든 전부 금지)
  - 대명사   : '그녀', '그는/그가/그를…' (모두 '그 사람'으로 써야 함)
  - 원문 어구: 원문과 6글자 이상 이어서 겹치는 부분, 원문의 특징적인 낱말
  - 길이     : 너무 짧거나 긴 문장
"""
import re
import unicodedata

HANGUL = r"가-힣"
PARTICLES = ("에서는", "에게서", "으로써", "에서", "에게", "으로", "부터", "까지", "처럼", "같이", "보다", "이나", "이고",
             "하고", "은", "는", "이", "가", "을", "를", "에", "의", "로", "도", "와", "과", "만", "고", "며", "서", "다",
             "요", "니다", "습니다", "었다", "았다", "였다", "었고", "았고", "하는", "하며")
COMMON = {"그러나", "이렇게", "그렇게", "마침내", "하나", "무엇", "사람", "사람들", "것은", "것이", "있음", "있는", "없는",
          "하여", "그리고", "때에는", "때에", "오늘", "어제", "가장", "마치", "모든", "자기", "우리", "그것", "이것"}


def _norm(s):
    return unicodedata.normalize("NFC", s)


def _squash(s):
    """한글만 남기고 띄어쓰기·문장부호를 없앤다 (겹침 비교용)."""
    return re.sub(f"[^{HANGUL}]", "", _norm(s))


def _stem(token):
    t = re.sub(f"[^{HANGUL}]", "", token)
    for p in sorted(PARTICLES, key=len, reverse=True):
        if t.endswith(p) and len(t) - len(p) >= 2:
            return t[: -len(p)]
    return t


# ------------------------------------------------------------------ 금지어 목록
def forbidden_words(works, options):
    words = set()
    for wid, w in works.items():
        words.update([w["작가"], w["작품명"]])
        words.update(w.get("금지어", []))
        words.update(options["인물"].get(wid, []))
    return sorted(words, key=len, reverse=True)


def _contains_word(text, word):
    if len(word) == 1:   # '님' 같은 한 글자는 낱말로 따로 쓰였을 때만
        return re.search(f"(?<![{HANGUL}]){re.escape(word)}(?:[은는이을의께도과와]|(?![{HANGUL}]))", text) is not None
    return word in text


# ------------------------------------------------------------------ 검사 함수
def check_forbidden(text, words):
    return [f"금지어 '{w}'" for w in words if _contains_word(_norm(text), w)]


PRONOUN = re.compile(f"그녀|(?<![{HANGUL}])그(?:는|가|를|의|에게|와|도|에겐|에게는)(?![{HANGUL}])")


def check_pronouns(text):
    found = sorted(set(PRONOUN.findall(_norm(text))))
    return [f"대명사 '{p}' (모두 '그 사람'으로)" for p in found]


def original_overlaps(text, original, n=6):
    """원문과 n글자 이상 이어서 겹치는 부분을 찾는다 (띄어쓰기 무시)."""
    a, b = _squash(original), _squash(text)
    hits, i = [], 0
    while i <= len(b) - n:
        if b[i:i + n] in a:
            j = i + n
            while j < len(b) and b[i:j + 1] in a:
                j += 1
            hits.append(b[i:j]); i = j
        else:
            i += 1
    return hits


def signature_words(original):
    """원문의 특징적인 낱말 (조사를 떼고 3글자 이상, 흔한 말 제외)."""
    out = []
    for tok in _norm(original).split():
        s = _stem(tok)
        if len(s) >= 3 and s not in COMMON and s not in out:
            out.append(s)
    return out


def check_original(text, original):
    probs = [f"원문 어구 '{h}'" for h in original_overlaps(text, original)]
    flat = _squash(text)
    for wd in signature_words(original):
        if wd in flat and not any(wd in p for p in probs):
            probs.append(f"원문 낱말 '{wd}'")
    return probs


def check_length(text, lo, hi):
    n = len(_norm(text).strip())
    if n < lo:
        return [f"너무 짧음 ({n}자, 최소 {lo}자)"]
    if n > hi:
        return [f"너무 김 ({n}자, 최대 {hi}자)"]
    return []


def check_step(text):
    """2단계 변환 문장: 길이만 본다.
    원문 자체에 인물 이름이 들어 있고(예: '승재는'), 2단계는 법칙만 바꾸는 단계라
    이름·원문 어구는 여기서 막지 않는다. 공개 직전의 3단계에서 모두 걸러 낸다."""
    return check_length(text, 8, 400)


def check_public(text, words, original):
    """공개 문장: 모든 규칙을 본다."""
    return (check_forbidden(text, words) + check_pronouns(text)
            + check_original(text, original) + check_length(text, 30, 320))


def check_view(text, words, original):
    return (check_forbidden(text, words) + check_pronouns(text)
            + check_original(text, original) + check_length(text, 8, 200))
