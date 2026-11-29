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
        src = f"팀원 낱말 자료 AI Hub {d.get('source_id', '')} {d.get('source_start_time', 0):.2f}-{d.get('source_end_time', 0):.2f}s (3D)"
        print(f"  {g}: {len(frames)}프레임 ({len(frames) / fps:.1f}초)" + (" (저장 안 함)" if a.dry else ""))
        if not a.dry:
            MotionDict.save_clip(a.out, g, normalize(frames), round(fps), source=src)


if __name__ == "__main__":
    main()
