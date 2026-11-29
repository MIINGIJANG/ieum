"""팀원이 보낸 낱말 파일 하나(AI Hub 원본 3D, 조원 형식) → 동작사전.

python scripts/data/import_word_3d.py <파일.json> [<파일.json> ...] [--dry]

파일: {"gloss","fps","source_id","source_start_time","source_end_time","landmarks": {pose/face/hand_*_keypoints_3d}}
  값은 점마다 카메라 기준 x,y,z (mm, +Y 아래) → ksl/motion.py load_team_clip 으로 읽고 normalize (어깨너비 단위, 목 원점)
글로스: 파일의 gloss 에 번호 1 을 붙임 (헹구다 → 헹구다1). 이미 있는 낱말(번호만 다른 것 포함)은 건드리지 않음.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ksl.motion import MotionDict, load_team_clip, normalize  # noqa: E402


HAND_PALM = 0.21      # 손목~가운뎃손가락 뿌리 길이 (어깨너비 단위, 동작사전 보통 값)


def fit_hands(frames, too_big=1.6):
    """손 점이 몸에 비해 너무 크면(손바닥 길이가 보통의 1.6배 넘음 = 손만 깊이를 잘못 잡은 자료) 보통 크기로 줄이고 몸의 손목에 붙임.
    손 모양(점 사이 방향)은 그대로. 바꾼 손 이름 목록을 돌려줌."""
    import math
    import statistics
    fixed = []
    for k, w in (("rh", 4), ("lh", 7)):
        L = [math.dist(f[k][0], f[k][9]) for f in frames if f.get(k) and f[k][0] and f[k][9]]
        if len(L) < 3 or statistics.median(L) < too_big * HAND_PALM:
            continue
        s = HAND_PALM / statistics.median(L)
        for f in frames:
            h, b = f.get(k), f.get("body")
            if not h or not h[0] or not b or not b[w]:
                continue
            f[k] = [None if p is None else [b[w][j] + (p[j] - h[0][j]) * s for j in range(len(p))] for p in h]
        fixed.append(k)
    return fixed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="data/sign/motions")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    md = MotionDict(a.out)
    for f in a.files:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        frames, fps, dim = load_team_clip(f)
        if dim != 3:
            print(f"  {f}: 3D 가 아님 → scripts/data/import_team_2d_words.py 를 쓰세요")
            continue
        g = d["gloss"] + "1"
        if md.resolve(g):
            print(f"  {g}: 이미 있음({md.resolve(g)}) → 그대로")
            continue
        sid = d.get('source_id', '')
        src = f"팀원 낱말 자료 {'국립국어원 수어사전' if sid.startswith('sldict') else 'AI Hub'} {sid} {d.get('source_start_time', 0):.2f}-{d.get('source_end_time', 0):.2f}s (3D)"
        frames = normalize(frames)
        fixed = fit_hands(frames)
        print(f"  {g}: {len(frames)}프레임 ({len(frames) / fps:.1f}초)" + (f" 손 크기 맞춤 {fixed}" if fixed else "") + (" (저장 안 함)" if a.dry else ""))
        if not a.dry:
            MotionDict.save_clip(a.out, g, frames, round(fps), source=src)


if __name__ == "__main__":
    main()
