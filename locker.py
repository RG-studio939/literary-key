"""
문학 자물쇠 - 파일 잠그기와 열기

잠그기:  주사위 → 경로 → 파일 키로 AES-256-GCM 잠금 → 잠긴 파일(.locked) + 키 문자열
열기:    키 문자열 → 경로 되살리기 → 같은 파일 키 → 열기

잠긴 파일 구조
    [MAGIC 8바이트 "LITLOCK2"]
    [DB 버전 길이 1바이트][DB 버전]
    [공개 문장 길이 4바이트][공개 문장 (UTF-8)]    ← 공격자도 볼 수 있는 수수께끼
    [nonce 12바이트][암호문]
  머리 부분(공개 문장 포함)은 암호화의 '추가 인증 데이터'로 묶여서,
  누가 공개 문장을 바꿔 치면 파일이 열리지 않는다.
  공개 문장은 키 계산에 쓰지 않는다. (공개된 것으로 키를 만들면 누구나 열 수 있으므로)

사용법
  python locker.py lock   <파일> [--mode 순행|역행|혼합] [--public "공개 문장"] [--show]
  python locker.py unlock <파일.locked> <키> [--out 저장할이름]
  python locker.py explain <키>                 # 키에 담긴 문학 경로 보기
  python locker.py riddle  <파일.locked>        # 잠긴 파일의 공개 문장 보기
"""
import argparse
import os
import struct
import sys
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import load_db, PathState, RandomDice, walk, bits
from keys import make_file_key, make_key_string, decode_key, path_to_text
from main import build_nodes

MAGIC = b"LITLOCK2"


# ------------------------------------------------------------------ 잠긴 파일 머리
def _pack_header(version, public_text):
    v = version.encode()
    p = public_text.encode("utf-8")
    return MAGIC + bytes([len(v)]) + v + struct.pack(">I", len(p)) + p


def _read_header(raw):
    if not raw.startswith(MAGIC):
        raise ValueError("문학 자물쇠로 잠근 파일이 아니에요.")
    pos = len(MAGIC)
    vlen = raw[pos]; pos += 1
    version = raw[pos:pos + vlen].decode(); pos += vlen
    (plen,) = struct.unpack(">I", raw[pos:pos + 4]); pos += 4
    public_text = raw[pos:pos + plen].decode("utf-8"); pos += plen
    return version, public_text, raw[:pos], raw[pos:]


# ------------------------------------------------------------------ 잠그기 / 열기
def lock_with_state(data, state, path, options, public_text=""):
    """이미 정해진 경로(state, path)로 데이터를 잠근다. (잠긴 바이트, 키 문자열)을 돌려준다."""
    version = options["version"]
    header = _pack_header(version, public_text)
    nonce = os.urandom(12)
    ct = AESGCM(make_file_key(state, version)).encrypt(nonce, data, header)
    return header + nonce + ct, make_key_string(path, version)


def roll_path(works, options, mode=None):
    """주사위로 경로를 만든다. mode를 주면 모드만 고정한다 (모드도 키에 들어간다)."""
    state = PathState(works, options)
    force = {"ModeNode": mode} if mode else None
    path = walk(build_nodes(options), state, RandomDice(), force=force)
    return state, path


def lock_bytes(data, works, options, mode=None, public_text=""):
    """데이터를 잠그고 (잠긴 바이트, 키 문자열, 경로, 상태)를 돌려준다.
    mode를 주면 모드만 그 값으로 고정하고 나머지는 주사위로 고른다 (실험용).
    모드도 키에 들어가므로 열 때는 모드를 몰라도 된다."""
    state, path = roll_path(works, options, mode)
    raw, key = lock_with_state(data, state, path, options, public_text)
    return raw, key, path, state


def unlock_bytes(raw, key, works, options):
    version, public_text, header, body = _read_header(raw)
    if version != options["version"]:
        raise ValueError(f"이 파일은 DB {version}로 잠겼는데, 지금 DB는 {options['version']}예요.")
    state, _ = decode_key(key, works, options, build_nodes(options))
    try:
        return AESGCM(make_file_key(state, version)).decrypt(body[:12], body[12:], header)
    except InvalidTag:
        raise ValueError("열 수 없어요. 이 파일의 키가 아니거나, 파일이 변조됐어요.")


# ------------------------------------------------------------------ 보여 주기
def describe(state, path):
    w, s = state.work(), state.sentence()
    lines = [
        f"작품: {w['작가']}, 『{w['작품명']}』 / {state.sentence_id}",
        f"원문: {s['원문']}",
        f"배경: {state.background} → {state.background_reading()}",
        f"모드: {state.mode}",
        "법칙: " + " → ".join(f"{r} {op}" for r, op in state.rule_ops),
        "관점: " + " / ".join(f"{v['인물']}·{v['정서']}·{v['루트']}" for v in state.views),
        f"경로 크기: {bits(path):.1f}비트",
    ]
    return "\n".join(lines)


# ------------------------------------------------------------------ 명령
def main():
    p = argparse.ArgumentParser(description="문학 자물쇠")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("lock"); a.add_argument("file")
    a.add_argument("--mode", choices=["순행", "역행", "혼합"])
    a.add_argument("--public", default="", help="잠긴 파일에 붙일 공개 문장 (지금은 직접 입력, 나중엔 생성기)")
    a.add_argument("--show", action="store_true", help="문학 경로와 표준 문자열도 출력")
    a = sub.add_parser("unlock"); a.add_argument("file"); a.add_argument("key"); a.add_argument("--out")
    a = sub.add_parser("explain"); a.add_argument("key")
    a = sub.add_parser("riddle"); a.add_argument("file")
    args = p.parse_args()

    works, options = load_db()
    try:
        if args.cmd == "lock":
            data = Path(args.file).read_bytes()
            raw, key, path, state = lock_bytes(data, works, options, args.mode, args.public)
            out = Path(args.file + ".locked")
            out.write_bytes(raw)
            print(f"잠금 완료: {out}")
            print(f"키: {key}")
            if args.show:
                print(describe(state, path))
                print("--- 표준 문자열 (파일 키의 재료) ---")
                print(path_to_text(state))
        elif args.cmd == "unlock":
            data = unlock_bytes(Path(args.file).read_bytes(), args.key, works, options)
            out = Path(args.out or args.file.removesuffix(".locked") + ".opened")
            out.write_bytes(data)
            print(f"열기 완료: {out}")
        elif args.cmd == "explain":
            state, path = decode_key(args.key, works, options, build_nodes(options))
            print(describe(state, path))
        elif args.cmd == "riddle":
            _, public_text, _, _ = _read_header(Path(args.file).read_bytes())
            print(public_text or "(공개 문장 없음)")
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
