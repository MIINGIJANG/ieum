"""수어 동작(키포인트) 데이터: 공통 형식 · 변환 · 동작사전 · 이어붙이기.

공통 프레임 형식 (아바타/웹이 받는 형태)
    {"body": [[x, y(, z)], ... 8개], "lh": [[x, y(, z)], ... 21개] | null, "rh": [...] | null}
    - body 순서: BODY_JOINTS (코, 목, 오른어깨, 오른팔꿈치, 오른손목, 왼어깨, 왼팔꿈치, 왼손목)
    - 손 21점 순서는 OpenPose 손 = MediaPipe 손 (손목 0, 엄지 1-4, 검지 5-8, 중지 9-12, 약지 13-16, 소지 17-20)
    - 좌표 정규화: 목(neck)=원점, 어깨너비=1, x 오른쪽 +, y 아래 +, z 카메라에서 멀어지는 쪽 +
      (AI Hub 3D 키포인트의 카메라 좌표계 그대로. 2D 데이터는 z 없음)
      → 사람·카메라 거리가 달라도 같은 크기로 이어붙일 수 있음
    - 'r'/'l' 은 수어자 본인 기준 오른손/왼손
"""
import json
import math
import re
from pathlib import Path

BODY_JOINTS = ["nose", "neck", "r_shoulder", "r_elbow", "r_wrist", "l_shoulder", "l_elbow", "l_wrist"]
HAND_EDGES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
              (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]
BODY_EDGES = [(0, 1), (1, 2), (2, 3), (3, 4), (1, 5), (5, 6), (6, 7)]
FPS = 30


# ---------------------------------------------------------------- 정규화
def normalize(frames):
    """프레임 리스트를 '클립 전체 기준' 하나의 원점/스케일로 정규화 (클립 안 움직임은 보존)."""
    necks, widths = [], []
    for f in frames:
        b = f["body"]
        if b and b[1] and b[2] and b[5]:
            necks.append(b[1])
            widths.append(math.dist(b[2], b[5]))
    if not necks:
        return frames
    med = lambda xs: sorted(xs)[len(xs) // 2]
    dim = min(len(n) for n in necks)
    c = [med([n[i] for n in necks]) for i in range(dim)]
    s = med(widths) or 1.0

    def tr(pts):
        if pts is None:
            return None
        return [None if p is None else [round((p[i] - c[i]) / s, 4) for i in range(min(dim, len(p)))] for p in pts]

    out = []
    for f in frames:
        g = {k: v for k, v in f.items() if k not in ("body", "lh", "rh", "face", "fk")}
        g.update({"body": tr(f["body"]), "lh": tr(f.get("lh")), "rh": tr(f.get("rh"))})
        if f.get("fk"):
            g["fk"] = tr(f["fk"])
        out.append(g)
    return out


# ---------------------------------------------------------------- 2D → 3D (깊이 추정)
HAND_BONES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11), (11, 12),
              (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20)]
ARM_BONES = [(2, 3), (3, 4), (5, 6), (6, 7)]          # 오른 어깨-팔꿈치, 팔꿈치-손목, 왼쪽 같음


def bone_lengths(clips3d):
    """3D 클립들(정규화된 것)에서 뼈 길이 중앙값 → 2D 클립 깊이 추정에 사용."""
    import statistics
    arm = {b: [] for b in ARM_BONES}
    hand = {b: [] for b in HAND_BONES}
    for frames in clips3d:
        for f in frames:
            b = f.get("body") or []
            for i, j in ARM_BONES:
                if i < len(b) and j < len(b) and b[i] and b[j] and len(b[i]) > 2:
                    arm[(i, j)].append(math.dist(b[i], b[j]))
            for k in ("lh", "rh"):
                h = f.get(k)
                if not h:
                    continue
                for i, j in HAND_BONES:
                    if h[i] and h[j] and len(h[i]) > 2:
                        hand[(i, j)].append(math.dist(h[i], h[j]))
    med = lambda xs, d: statistics.median(xs) if xs else d
    return {"arm": {b: med(v, 0.45) for b, v in arm.items()}, "hand": {b: med(v, 0.06) for b, v in hand.items()}}


def lift_2d(frames, L):
    """2D(정규화) 클립에 깊이를 추정해 3D 로: 3D 클립의 뼈 길이를 알고 있으므로
    화면에서 짧아 보이는 만큼 앞(카메라 쪽, z 음수)으로 나온 것으로 봄 (수어는 몸 앞에서 하므로 앞쪽으로 가정).
    손가락은 손바닥 방향으로 같은 비율만큼만 앞으로 (뒤로 꺾인 손가락이 생기지 않게)."""
    def depth(a, b, length):
        d = math.dist(a[:2], b[:2])
        return math.sqrt(max(0.0, length * length - d * d))

    # 뼈 길이: 이 클립 안에서 화면상 가장 길게 보인 길이(= 화면과 나란할 때의 실제 길이)와
    # 3D 자료의 길이를 클립 크기에 맞춘 값 중 큰 것 (2D 정규화 크기가 3D 와 조금 달라서 클립 기준으로 맞춤)
    def p95(xs):
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(0.95 * len(xs)))] if xs else 0.0
    arm_len, hand_len = {}, {}
    for (i, j) in ARM_BONES:
        arm_len[(i, j)] = max(p95([math.dist(f["body"][i][:2], f["body"][j][:2]) for f in frames
                                   if f.get("body") and f["body"][i] and f["body"][j]]), L["arm"][(i, j)])
    palm2d = p95([math.dist(f[k][0][:2], f[k][9][:2]) for f in frames for k in ("rh", "lh") if f.get(k) and f[k][0] and f[k][9]])
    hs = palm2d / L["hand"][(0, 9)] if palm2d else 1.0
    for (i, j) in HAND_BONES:
        hand_len[(i, j)] = max(p95([math.dist(f[k][i][:2], f[k][j][:2]) for f in frames for k in ("rh", "lh")
                                    if f.get(k) and f[k][i] and f[k][j]]), L["hand"][(i, j)] * hs)
    out = []
    for f in frames:
        g = dict(f)
        b = f.get("body")
        if b:
            nb = [None if p is None else [p[0], p[1], 0.0] for p in b]
            if nb[0]:
                nb[0][2] = -0.4                                    # 코는 목보다 앞
            for sho, elb, wri in ((2, 3, 4), (5, 6, 7)):
                if nb[sho] and nb[elb]:
                    nb[elb][2] = round(nb[sho][2] - 0.5 * depth(nb[sho], nb[elb], arm_len[(sho, elb)]), 4)
                if nb[elb] and nb[wri]:
                    nb[wri][2] = round(nb[elb][2] - depth(nb[elb], nb[wri], arm_len[(elb, wri)]), 4)
            g["body"] = nb
        for k, wi in (("rh", 4), ("lh", 7)):
            h = f.get(k)
            if not h:
                continue
            wz = g["body"][wi][2] if g.get("body") and g["body"][wi] else 0.0
            nh = [None if p is None else [p[0], p[1], 0.0] for p in h]
            if nh[0]:
                nh[0][2] = wz
            for i, j in HAND_BONES:                                 # 뿌리→끝 순서라 부모 깊이가 먼저 정해짐
                if nh[i] and nh[j]:
                    nh[j][2] = round(nh[i][2] - 0.6 * depth(nh[i], nh[j], hand_len[(i, j)]), 4)
            g[k] = nh
        out.append(g)
    return out


def load_mediapipe_avatar(path, L=None, ref_nose=0.524):
    """MediaPipe Holistic 후처리 JSON (팀원 postprocess.py 결과: 국립국어원 수어사전 영상 등) → 공통 프레임.

    입력: {"fps", "pose": [[33점 x,y,z]], "left_hand"/"right_hand": [[21점]], "left_hand_rest_weight"/"right_hand_rest_weight": [0~1]}
          좌표 = 어깨 중점 원점, 어깨너비 단위, +X 화면 오른쪽, +Y 위, +Z 카메라 쪽. left_hand = 수어자 왼손
    - y 는 아래가 + 로, z 는 카메라에서 멀어지는 쪽이 + 로 뒤집음
    - MediaPipe 의 깊이(z)는 x·y 보다 몇 배 크게 나와서(손목이 몸 앞 3~6 어깨너비) 그대로 쓰면 팔이 쭉 뻗음
      → 팔·손가락 뼈 길이가 3D 동작 자료(L, bone_lengths)와 맞도록 깊이 배율을 클립마다 따로 맞춤 (몸·손 각각)
    - MediaPipe 어깨 점은 AI Hub(OpenPose) 보다 안쪽에 잡혀 어깨너비가 좁게 나옴 → 어깨너비 단위로 재면 얼굴·손·팔이 20~30% 크게 나옴
      → 목→코 높이가 AI Hub 3D 자료 중앙값(ref_nose, 어깨너비 단위)과 같아지도록 어깨를 뺀 모든 점을 목 기준으로 줄임
    - rest_weight 0.5 이상인 손은 손 모양 없음(None) → 아바타가 힘 뺀 손으로
    - 얼굴 점 "fk": [코, 왼눈, 오른눈] → 아바타가 얼굴 근처 손을 얼굴 크기 기준으로 맞춤 (눈앞·턱 등 닿는 자리가 맞게)
    반환: (frames, fps, 3)"""
    import numpy as np
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    P = np.array(d["pose"], float)
    H = {"lh": np.array(d["left_hand"], float), "rh": np.array(d["right_hand"], float)}
    W = {"lh": d.get("left_hand_rest_weight") or [0.0] * len(P), "rh": d.get("right_hand_rest_weight") or [0.0] * len(P)}
    flip = np.array([1.0, -1.0, -1.0])
    arm_ref = {(12, 14): 0.87, (14, 16): 0.84, (11, 13): 0.87, (13, 15): 0.84}
    if L:                                                       # 3D 자료의 실제 뼈 길이 (오른/왼 어깨-팔꿈치, 팔꿈치-손목)
        arm_ref = {(12, 14): L["arm"][(2, 3)], (14, 16): L["arm"][(3, 4)], (11, 13): L["arm"][(5, 6)], (13, 15): L["arm"][(6, 7)]}

    def fit_z(pairs_xy_dz, ref):                                # 깊이 배율: 뼈 길이가 기준에 가장 가까워지는 값
        best, bs = None, 1.0
        for sc in np.linspace(0.0, 1.5, 151):
            err = sum((math.sqrt(xy2 + (sc * dz) ** 2) - r) ** 2 for xy2, dz, r in pairs_xy_dz)
            if best is None or err < best:
                best, bs = err, sc
        return bs
    pairs = []
    for (i, j), r in arm_ref.items():
        for t in range(len(P)):
            v = P[t, j] - P[t, i]
            pairs.append((v[0] ** 2 + v[1] ** 2, v[2], r))
    sb = fit_z(pairs, None)
    hand_ref = {b: (L["hand"][b] if L else None) for b in HAND_BONES}
    sh = {}
    for k, A in H.items():
        pp = []
        palm = np.median(np.linalg.norm(A[:, 9, :2] - A[:, 0, :2], axis=1))
        ref_palm = L["hand"][(0, 9)] if L else 0.255
        for (i, j) in HAND_BONES:
            r = (hand_ref[(i, j)] / ref_palm * palm) if hand_ref[(i, j)] else None
            if not r:
                continue
            for t in range(len(A)):
                if W[k][t] >= 0.5:
                    continue
                v = A[t, j] - A[t, i]
                pp.append((v[0] ** 2 + v[1] ** 2, v[2], r))
        sh[k] = fit_z(pp, None) if pp else sb
    noses = [(P[t, 11, 1] + P[t, 12, 1]) / 2 - P[t, 0, 1] for t in range(len(P))]
    k_s = float(np.clip(ref_nose / max(1e-6, -float(np.median(noses))), 0.6, 1.0)) if ref_nose else 1.0   # 위가 + 라 코는 음수 쪽
    frames = []
    for t in range(len(P)):
        p = P[t] * flip
        p[:, 2] *= sb
        neck = (p[11] + p[12]) / 2
        keep = p[[11, 12]].copy()
        p = neck + (p - neck) * k_s                               # 어깨 말고 모두 줄임 (어깨너비 단위 맞추기)
        p[[11, 12]] = keep
        body = [p[0], neck, p[12], p[14], p[16], p[11], p[13], p[15]]
        f = {"body": [[round(float(v), 4) for v in q] for q in body],
             "fk": [[round(float(v), 4) for v in p[i]] for i in (0, 2, 5)]}
        for k, wi in (("rh", 16), ("lh", 15)):
            if W[k][t] >= 0.5:
                f[k] = None
                continue
            rel = (H[k][t] - H[k][t][0]) * flip * k_s
            rel[:, 2] *= sh[k]
            f[k] = [[round(float(v), 4) for v in (p[wi] + q)] for q in rel]
        frames.append(f)
    return frames, float(d.get("fps", FPS)), 3


def palm_to_face(frames, near=2.5, far=4.5, back=0.2):
    """얼굴 앞 손의 손바닥이 얼굴(몸 가운데) 쪽을 보게 손을 손가락 축으로 돌림 (손가락 방향·모양·손목 자리는 그대로).
    MediaPipe 가 눈앞에서 손을 동그랗게 만드는 장면(보안경 등)의 손바닥 방향을 앞(카메라)으로 잘못 잡는 일이 있어 손으로 보정.
    얼굴 점(fk)이 있는 프레임만, 손이 두 눈 가운데에서 눈 사이 거리 near 배 안이면 완전히, far 배 밖이면 그대로, 그 사이는 섞음."""
    import numpy as np

    def rot(axis, ang):
        a = axis / np.linalg.norm(axis)
        K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
        return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K

    out = [dict(f) for f in frames]
    for f in out:
        fk = f.get("fk")
        if not fk or not fk[1] or not fk[2]:
            continue
        C = (np.array(fk[1]) + np.array(fk[2])) / 2
        e = math.dist(fk[1][:2], fk[2][:2])
        for k, inward in (("rh", 1.0), ("lh", -1.0)):          # 오른손은 +x 쪽이 몸 가운데, 왼손은 -x 쪽
            h = f.get(k)
            if not h or any(p is None for p in h) or e < 1e-3:
                continue
            P = np.array(h, float)
            hc = (P[0] + P[9]) / 2
            t = (np.linalg.norm(hc - C) / e - near) / (far - near)
            w = 1 - min(1.0, max(0.0, t))
            w = w * w * (3 - 2 * w)
            if w <= 0:
                continue
            fd = P[9] - P[0]; fd /= np.linalg.norm(fd)
            n = np.cross(fd, P[17] - P[5]) * inward                # 손바닥 쪽 (오른손 기준 부호를 왼손에 맞춤)
            tgt = np.array([inward, 0.0, back])                    # 몸 가운데 쪽 + 조금 몸 쪽 (z + 는 카메라에서 멀어지는 쪽)
            proj = lambda v: v - fd * (v @ fd)
            a, b = proj(n), proj(tgt)
            if np.linalg.norm(a) < 1e-6 or np.linalg.norm(b) < 1e-6:
                continue
            a /= np.linalg.norm(a); b /= np.linalg.norm(b)
            ang = math.atan2(np.cross(a, b) @ fd, a @ b) * w
            Rm = rot(fd, ang)
            f[k] = [[round(float(v), 4) for v in (P[0] + Rm @ (p - P[0]))] for p in P]
    return out


def load_team_clip(path):
    """조원 형식(글로스 1개 = JSON 1개) 읽기.

    {"gloss", "fps", "landmarks": {"pose_keypoints_3d": [[75]...], "hand_right_keypoints_3d": [[63]...], ...}}
    - *_3d: 점마다 x,y,z (mm, 카메라 좌표계, 신뢰도 없음)
    - *_2d: 점마다 x,y,신뢰도 (픽셀)
    반환: (frames, fps, dim)  dim = 3 또는 2
    """
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    L = d["landmarks"]
    if "pose" in L:      # 조원 형식 2 (2026-10-10): landmarks = {pose, face, right_hand, left_hand} 픽셀 x,y,신뢰도
        L = {"pose_keypoints_2d": L["pose"], "face_keypoints_2d": L.get("face") or [],
             "hand_right_keypoints_2d": L.get("right_hand") or [], "hand_left_keypoints_2d": L.get("left_hand") or []}
    dim = 3 if any(k.endswith("_3d") for k in L) else 2
    sfx = "_3d" if dim == 3 else "_2d"

    def pts(row, n):
        if not row:
            return None
        out = []
        for i in range(n):
            x, y, t = row[3 * i: 3 * i + 3]
            if dim == 3:
                out.append([x, y, t] if (x or y or t) else None)
            else:
                out.append([x, y] if t >= 0.1 and (x or y) else None)
        return out if sum(p is not None for p in out) >= 5 else None

    pose = L.get("pose_keypoints" + sfx) or []
    rh = L.get("hand_right_keypoints" + sfx) or []
    lh = L.get("hand_left_keypoints" + sfx) or []
    face = L.get("face_keypoints" + sfx) or []
    frames = []
    for i in range(len(pose)):
        b25 = pts(pose[i], 25)
        frames.append({"body": b25[:8] if b25 else None,
                       "rh": pts(rh[i], 21) if i < len(rh) else None,
                       "lh": pts(lh[i], 21) if i < len(lh) else None,
                       "face": pts(face[i], 70) if i < len(face) else None})
    return frames, float(d.get("fps", FPS)), dim


# ---------------------------------------------------------------- 표정 (비수지 표현)
# OpenPose 얼굴 70점: 17-21 오른눈썹, 22-26 왼눈썹, 36-41 오른눈, 42-47 왼눈, 48-59 바깥입술, 60-67 안쪽입술
def _mid(ps):
    ps = [p for p in ps if p]
    return [sum(c) / len(ps) for c in zip(*ps)] if ps else None


def face_features(f):
    """얼굴 점 → 크기에 상관없는 원시 특징 (눈 사이 거리로 나눔). 없으면 None."""
    if not f:
        return None
    need = [36, 39, 42, 45, 48, 54, 62, 66, 19, 24, 37, 38, 40, 41, 43, 44, 46, 47]
    if any(f[i] is None for i in need):
        return None
    re_, le = _mid(f[36:42]), _mid(f[42:48])
    iod = math.dist(re_, le) or 1.0
    eye_open = (math.dist(f[37], f[41]) + math.dist(f[38], f[40]) + math.dist(f[43], f[47]) + math.dist(f[44], f[46])) / (2 * (math.dist(f[36], f[39]) + math.dist(f[42], f[45])))
    feat = {
        "mouth_open": math.dist(f[62], f[66]) / iod,
        "mouth_width": math.dist(f[48], f[54]) / iod,
        "eye_open": eye_open,
        "brow": (math.dist(f[19], re_) + math.dist(f[24], le)) / (2 * iod),
    }
    if len(re_) == 3:   # 3D 면 머리 방향 (three.js 좌표: x 오른쪽, y 위, z 카메라 쪽)
        V = lambda p: [p[0], -p[1], -p[2]]
        x = [a - b for a, b in zip(V(le), V(re_))]                        # 오른눈 → 왼눈
        mouth = _mid([f[48], f[54], f[62], f[66]])
        y = [a - b for a, b in zip(V(_mid([re_, le])), V(mouth))]         # 입 → 눈
        fwd = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
        n = math.sqrt(sum(c * c for c in fwd)) or 1
        fwd = [c / n for c in fwd]
        feat["yaw"] = math.degrees(math.atan2(fwd[0], fwd[2]))
        feat["pitch"] = math.degrees(math.asin(max(-1, min(1, fwd[1]))))
        feat["roll"] = math.degrees(math.atan2(x[1], x[0]))
    return feat


def calibrate_expressions(clips):
    """모든 클립의 얼굴 특징 분포로 0~1 표정 값과 머리 각도를 계산해 frame['expr'], frame['head'] 에 기록.
    (사람마다 얼굴 생김새가 달라서, 절대값 대신 전체 데이터에서의 상대 위치로 판단)"""
    vals = {}
    for frames in clips:
        for f in frames:
            f["_ff"] = face_features(f.get("face"))
            for k, v in (f["_ff"] or {}).items():
                vals.setdefault(k, []).append(v)
    pct = lambda k, q: sorted(vals[k])[min(len(vals[k]) - 1, int(q * len(vals[k])))] if vals.get(k) else 0
    clip01 = lambda v: round(max(0.0, min(1.0, v)), 3)
    for frames in clips:
        for f in frames:
            ff = f.pop("_ff")
            if not ff:
                continue
            mo, mw, eo, br = ff["mouth_open"], ff["mouth_width"], ff["eye_open"], ff["brow"]
            span = lambda a, b: (b - a) or 1e-6
            f["expr"] = {
                "aa": clip01((mo - pct("mouth_open", .3)) / span(pct("mouth_open", .3), pct("mouth_open", .97))),
                "ou": clip01((pct("mouth_width", .5) - mw) / span(pct("mouth_width", .03), pct("mouth_width", .5)) * 0.8),
                "ee": clip01((mw - pct("mouth_width", .5)) / span(pct("mouth_width", .5), pct("mouth_width", .97)) * 0.6),
                "blink": clip01((pct("eye_open", .5) - eo) / span(pct("eye_open", .03), pct("eye_open", .5)) * 0.9),
                "surprised": clip01((br - pct("brow", .5)) / span(pct("brow", .5), pct("brow", .97)) * 0.7),
                "angry": clip01((pct("brow", .5) - br) / span(pct("brow", .03), pct("brow", .5)) * 0.5),
            }
            if "yaw" in ff:
                f["head"] = [round(max(-30, min(30, ff[k] - pct(k, .5))), 1) for k in ("yaw", "pitch", "roll")]



# ---------------------------------------------------------------- OpenPose (AI Hub) 읽기
def _triples(arr, conf_th, n_points):
    if not arr:
        return None
    step = len(arr) // n_points if len(arr) % n_points == 0 else 3   # 2D: x,y,c / 3D: x,y,z,c
    pts = []
    for i in range(0, len(arr) - step + 1, step):
        x, y, c = arr[i], arr[i + 1], arr[i + step - 1]
        pts.append([x, y] if c >= conf_th and (x or y) else None)
    return pts


def openpose_frame(d, conf_th=0.1):
    """OpenPose JSON 한 프레임 → 공통 형식. people 이 list 든 dict 든 처리, *_2d 우선."""
    p = d.get("people", d)
    if isinstance(p, list):
        if not p:
            return {"body": None, "lh": None, "rh": None}
        p = p[0]
    get = lambda k: p.get(f"{k}_2d") or p.get(k) or p.get(f"{k}_3d")
    body25 = _triples(get("pose_keypoints"), conf_th, 25)
    body = [body25[i] if body25 and i < len(body25) else None for i in range(8)] if body25 else None
    hands = {s: _triples(get(f"hand_{s}_keypoints"), conf_th, 21) for s in ("left", "right")}
    for s in hands:   # 손 점이 거의 없으면 손 안 보임 처리
        if hands[s] and sum(x is not None for x in hands[s]) < 5:
            hands[s] = None
    return {"body": body, "lh": hands["left"], "rh": hands["right"]}


def load_openpose(path):
    """폴더(프레임별 *_keypoints.json) 또는 프레임 배열 JSON 파일 → 프레임 리스트."""
    path = Path(path)
    if path.is_dir():
        files = sorted(path.glob("*.json"), key=lambda f: [int(x) for x in re.findall(r"\d+", f.stem)] or [0])
        return [openpose_frame(json.loads(f.read_text(encoding="utf-8"))) for f in files]
    d = json.loads(path.read_text(encoding="utf-8"))
    frames = d if isinstance(d, list) else d.get("frames") or d.get("data") or [d]
    return [openpose_frame(f) for f in frames]


# ---------------------------------------------------------------- MediaPipe 결과 → 공통 형식
def mediapipe_frame(pose_lms, hand_lms_list, w, h):
    """pose_lms: 33개 랜드마크(정규화 좌표), hand_lms_list: [21개 랜드마크, ...]."""
    if not pose_lms:
        return {"body": None, "lh": None, "rh": None}
    P = lambda i: [pose_lms[i].x * w, pose_lms[i].y * h]
    ls, rs = P(11), P(12)   # MediaPipe 11=왼어깨, 12=오른어깨 (수어자 기준)
    neck = [(ls[0] + rs[0]) / 2, (ls[1] + rs[1]) / 2]
    body = [P(0), neck, rs, P(14), P(16), ls, P(13), P(15)]
    lh = rh = None
    for hand in hand_lms_list or []:
        pts = [[p.x * w, p.y * h] for p in hand]
        # MediaPipe 의 Left/Right 라벨은 셀카(좌우반전) 기준이라 헷갈림 → 손목과 더 가까운 쪽으로 배정
        d_r, d_l = math.dist(pts[0], body[4]), math.dist(pts[0], body[7])
        if d_r <= d_l and rh is None:
            rh = pts
        elif lh is None:
            lh = pts
        else:
            rh = rh or pts
    return {"body": body, "lh": lh, "rh": rh}


def trim_idle(frames, pad=3):
    """앞뒤로 손이 안 보이는 구간 잘라내기 (사전 영상의 준비/마무리 자세 제거)."""
    vis = [i for i, f in enumerate(frames) if f.get("lh") or f.get("rh")]
    if not vis:
        return frames
    return frames[max(0, vis[0] - pad): vis[-1] + pad + 1]


def trim_rest(frames, y_rest=1.0, pad=3):
    """사전 영상처럼 앞뒤에 손을 내리고 쉬는 구간이 붙은 클립에서, 손을 든 구간(손목이 허리선 y_rest 보다 위)만 남김.
    손이 계속 보여서 trim_idle 로는 안 잘리는 자료용. 이어붙일 때 손 올리기·내리기는 compose 가 따로 만듦."""
    up = [i for i, f in enumerate(frames)
          if f.get("body") and any(f["body"][w] and f["body"][w][1] < y_rest for w in (4, 7) if w < len(f["body"]))]
    if not up:
        return frames
    return frames[max(0, up[0] - pad): up[-1] + pad + 1]


# ---------------------------------------------------------------- 동작사전
def _strip_num(g):
    return re.sub(r"[_\-]?\d+#?$", "", g)


# 검수에서 빼기로 한 글로스 (동작이 너무 부자연스러움) — 동작사전에 다시 저장하지 않음, 화면에는 회색 단어로만
REMOVED = set()   # 지금은 없음 (물건1·발0·때2 는 새 자료로 다시 넣음)


class MotionDict:
    """motions/ 폴더: index.json + 글로스별 <id>.json ({"gloss","fps","frames","source"})."""

    def __init__(self, root):
        self.root = Path(root)
        idx = self.root / "index.json"
        self.index = json.loads(idx.read_text(encoding="utf-8")) if idx.exists() else {}
        self._cache = {}
        self._norm = {}
        for g in self.index:          # '위험1', '낙하물0#' → '위험', '낙하물' 로도 찾을 수 있게
            self._norm.setdefault(_strip_num(g), g)

    def resolve(self, g):
        return g if g in self.index else self._norm.get(_strip_num(g))

    def __contains__(self, g):
        return self.resolve(g) is not None

    def get(self, g):
        g = self.resolve(g)
        if g is None:
            return None
        if g not in self._cache:
            self._cache[g] = json.loads((self.root / self.index[g]).read_text(encoding="utf-8"))
        return self._cache[g]

    @staticmethod
    def save_clip(root, gloss, frames, fps=FPS, source=None):
        if gloss in REMOVED:
            print(f"  {gloss}: 검수에서 뺀 글로스라 저장 안 함 (ksl/motion.py REMOVED)")
            return
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        idx_p = root / "index.json"
        index = json.loads(idx_p.read_text(encoding="utf-8")) if idx_p.exists() else {}
        # 파일명은 번호 (한글/특수문자 경로 문제 방지). 지운 글로스가 있어도 겹치지 않게 가장 큰 번호 다음
        nums = [int(v[:5]) for v in index.values() if v[:5].isdigit()]
        name = index.get(gloss) or f"{max(nums, default=-1) + 1:05d}.json"
        (root / name).write_text(json.dumps({"gloss": gloss, "fps": fps, "frames": frames, "source": source},
                                            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        index[gloss] = name
        idx_p.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- 이어붙이기
def _resample(frames, n):
    """n 프레임으로 다시 뽑기. 프레임 사이는 보간 (느리게 재생할 때 같은 프레임이 반복돼 끊겨 보이지 않게)."""
    if n <= 0 or not frames:
        return []
    if len(frames) == n:
        return frames
    out = []
    for i in range(n):
        x = i * (len(frames) - 1) / max(n - 1, 1)
        k = min(int(x), len(frames) - 2) if len(frames) > 1 else 0
        out.append(_lerp(frames[k], frames[k + 1], x - k) if len(frames) > 1 else frames[0])
    return out


def _one_euro(frames, fps=FPS, min_cutoff=1.5, beta=0.5, d_cutoff=1.0):
    """관절 좌표 떨림 줄이기: One Euro 필터 (Casiez 2012).
    천천히 움직일 땐 많이 걸러 떨림을 없애고, 빠르게 움직일 땐 덜 걸러 늦게 따라가지 않음
    (이동평균은 둘 중 하나만 됨: 많이 거르면 빠른 동작이 뭉개지고, 적게 거르면 떨림이 남음).
    단위: 좌표는 어깨너비=1, 속도는 어깨너비/초. 점이 안 보인 프레임(None)에서는 그 점의 필터를 처음부터 다시 시작."""
    if len(frames) < 3:
        return frames
    te = 1.0 / fps
    alpha = lambda cutoff: 1.0 / (1.0 + (1.0 / (2 * math.pi * cutoff)) / te)
    out = [dict(f) for f in frames]
    for k in ("body", "lh", "rh"):
        state = {}                                         # (점 번호) → (이전 값, 이전 속도)
        for f in out:
            pts = f.get(k)
            if not pts:
                state.clear()
                continue
            new = []
            for j, p in enumerate(pts):
                if p is None:
                    state.pop(j, None)
                    new.append(None)
                    continue
                prev = state.get(j)
                if prev is None:
                    state[j] = (list(p), [0.0] * len(p))
                    new.append(list(p))
                    continue
                xp, dxp = prev
                dx = [(a - b) / te for a, b in zip(p, xp)]
                ad = alpha(d_cutoff)
                dxh = [ad * a + (1 - ad) * b for a, b in zip(dx, dxp)]
                speed = math.sqrt(sum(v * v for v in dxh[:2]))
                a = alpha(min_cutoff + beta * speed)
                xh = [a * u + (1 - a) * v for u, v in zip(p, xp)]
                state[j] = (xh, dxh)
                new.append([round(v, 4) for v in xh])
            f[k] = new
    return out


def _relax_low_hands(frames, y_rest=1.15):
    """수어를 하지 않고 아래로 내린 손(손목이 허리 아래)은 손 모양 데이터를 버림 → 아바타가 힘 뺀 손으로 둠.
    (내린 손의 추정 좌표는 떨림이 커서 손목이 꺾이거나 다리에 파묻혀 어색해 보임)"""
    out = []
    for f in frames:
        b = f.get("body")
        if b:
            f = dict(f)
            for wi, k in ((4, "rh"), (7, "lh")):
                if wi < len(b) and b[wi] and b[wi][1] > y_rest:
                    f[k] = None
        out.append(f)
    return out


def _fix_hands(frames, ratio=0.7):
    """손 점이 한꺼번에 뭉친 프레임(손바닥 길이가 평소의 70% 미만 = 추정 실패)은 가장 가까운 정상 프레임의 손으로 바꿈."""
    import statistics
    out = [dict(f) for f in frames]
    for k in ("rh", "lh"):
        L = [math.dist(f[k][0], f[k][9]) if f.get(k) and f[k][0] and f[k][9] else None for f in frames]
        good = [x for x in L if x]
        if len(good) < 3:
            continue
        med = statistics.median(good)
        ok = [x is not None and x >= ratio * med for x in L]
        for i, f in enumerate(out):
            if f.get(k) and not ok[i]:
                near = min((j for j in range(len(out)) if ok[j]), key=lambda j: abs(j - i), default=None)
                f[k] = frames[near][k] if near is not None else None
    return out


def _despike(frames, half=2, thr=0.15):
    """관절 위치가 한두 프레임만 튄 것 지우기 (2D 영상에서 깊이를 추정한 자료는 앞뒤 깊이가 프레임마다 크게 튐).
    앞뒤 half 프레임의 중앙값에서 thr(어깨너비 단위) 넘게 벗어난 몸 관절은 중앙값으로,
    손은 손목이 벗어나면 손 모양은 그대로 두고 손 전체를 옮김."""
    import statistics
    n = len(frames)
    if n < 3:
        return frames
    out = [dict(f) for f in frames]

    def med(get, i, c):
        vals = [v[c] for v in (get(j) for j in range(max(0, i - half), min(n, i + half + 1))) if v is not None and len(v) > c]
        return statistics.median(vals) if len(vals) >= 3 else None

    nb = max((len(f.get("body") or []) for f in frames), default=0)
    for jt in range(nb):
        get = lambda j: (frames[j].get("body") or [None] * nb)[jt] if jt < len(frames[j].get("body") or []) else None
        for i in range(n):
            p = get(i)
            if p is None:
                continue
            m = [med(get, i, c) for c in range(len(p))]
            if None in m:
                continue
            if math.dist(p, m) > thr:
                out[i]["body"] = list(out[i]["body"])
                out[i]["body"][jt] = [round(v, 4) for v in m]
    for k in ("rh", "lh"):
        get = lambda j: frames[j][k][0] if frames[j].get(k) and frames[j][k][0] else None
        for i in range(n):
            p = get(i)
            if p is None:
                continue
            m = [med(get, i, c) for c in range(len(p))]
            if None not in m and math.dist(p, m) > thr:
                dv = [a - b for a, b in zip(m, p)]
                out[i][k] = [None if q is None else [round(a + b, 4) for a, b in zip(q, dv)] for q in frames[i][k]]
    return out


def _hand_basis(h):
    """손 방향(3×3 회전): x = 손목→가운데 손가락 뿌리, z = x × (검지 뿌리→새끼 뿌리). 점이 모자라면 None."""
    import numpy as np
    if not h or any(i >= len(h) or h[i] is None or len(h[i]) < 3 for i in (0, 5, 9, 17)):
        return None
    f = np.subtract(h[9], h[0]); sd = np.subtract(h[17], h[5])
    z = np.cross(f, sd)
    if np.linalg.norm(f) < 1e-6 or np.linalg.norm(z) < 1e-6:
        return None
    x = f / np.linalg.norm(f); z = z / np.linalg.norm(z)
    return np.stack([x, np.cross(z, x), z], 1)


def _smooth_hand_rot(frames, fps=FPS, half=2, vmax=540.0):
    """손 방향 튐 잡기. 3D 추정 손은 손바닥이 옆을 볼 때 앞뒤가 뒤집혀 한 프레임에 100°~170° 도는 일이 잦음
    (실제 손목은 그렇게 못 돎) → 아바타 손목이 팍 튐.
    1) 앞뒤 half 프레임 안에서 회전의 '중앙값'(Weiszfeld, 튀는 값에 끌려가지 않음)
    2) 프레임당 회전을 vmax(도/초)로 제한, 앞→뒤·뒤→앞 두 번 해서 평균 (한쪽으로 늦어지지 않게)
    손가락 모양은 그대로 두고 손 전체를 손목 둘레로 돌려서 바꿈."""
    import numpy as np

    def proj(M):                                   # 가장 가까운 회전 행렬
        u, _, vt = np.linalg.svd(M)
        R = u @ vt
        if np.linalg.det(R) < 0:
            u[:, -1] *= -1
            R = u @ vt
        return R

    def toward(A, B, lim):                         # A 에서 B 쪽으로 최대 lim 라디안
        D = A.T @ B
        ang = math.acos(max(-1.0, min(1.0, (np.trace(D) - 1) / 2)))
        if ang <= lim or ang < 1e-9:
            return B
        w = np.array([D[2, 1] - D[1, 2], D[0, 2] - D[2, 0], D[1, 0] - D[0, 1]])
        n = np.linalg.norm(w)
        if n < 1e-9:                               # 180° 근처: 축을 정할 수 없음 → 그대로
            return A
        k = w / n
        K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
        return A @ (np.eye(3) + math.sin(lim) * K + (1 - math.cos(lim)) * K @ K)

    out = [dict(f) for f in frames]
    lim = math.radians(vmax) / fps
    for k in ("rh", "lh"):
        B = [_hand_basis(f.get(k)) for f in frames]
        i = 0
        while i < len(B):                          # 손이 계속 보이는 구간마다
            if B[i] is None:
                i += 1
                continue
            j = i
            while j < len(B) and B[j] is not None:
                j += 1
            run = B[i:j]
            med = []
            for t in range(len(run)):
                W = run[max(0, t - half): t + half + 1]
                M = proj(sum(W))
                for _ in range(6):
                    wts = [1.0 / max(1e-3, np.linalg.norm(X - M)) for X in W]
                    M = proj(sum(w * X for w, X in zip(wts, W)))
                med.append(M)
            fw, bw = [med[0]], [med[-1]]
            for t in range(1, len(med)):
                fw.append(toward(fw[-1], med[t], lim))
            for t in range(len(med) - 2, -1, -1):
                bw.append(toward(bw[-1], med[t], lim))
            bw.reverse()
            for t in range(len(run)):
                Rn = proj(fw[t] + bw[t])
                Q = Rn @ run[t].T
                if (np.trace(Q) - 1) / 2 > math.cos(math.radians(0.5)):
                    continue
                h = frames[i + t][k]
                o = np.array(h[0])
                out[i + t][k] = [None if p is None else [round(v, 4) for v in (o + Q @ (np.array(p) - o))] for p in h]
            i = j
    return out


FINGER_CHAINS = [[0, 1, 2, 3, 4], [0, 5, 6, 7, 8], [0, 9, 10, 11, 12], [0, 13, 14, 15, 16], [0, 17, 18, 19, 20]]


def _finger_angles(D):
    """손 안쪽 좌표의 마디 방향 D[(a,b)] → 손가락 15마디 굽힘 각도(도), 아바타·build_handshapes 와 같은 계산."""
    import numpy as np
    out = []
    for ch in FINGER_CHAINS:
        for j in range(3):
            u, v = D[(ch[j], ch[j + 1])], D[(ch[j + 1], ch[j + 2])]
            out.append(math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(u, v)))))))
    return out


# 손가락 관절 범위(도): [손바닥 쪽으로 굽힘 최대, 손등 쪽 젖힘 허용, 옆으로 꺾임 허용]. 엄지는 굽힘만 봄
_FINGER_LIMITS = {0: (95, 20, 22), 1: (110, 8, 12), 2: (85, 10, 12)}
_THUMB_MAX = (70, 75, 85)


def _fix_finger_pose(dl, R, palm):
    """손가락 한 프레임 손 모양을 사람이 할 수 있는 모양으로.
    3D 추정은 손가락 끝 점의 앞뒤 깊이가 잘못 잡혀 손가락이 뒤로 접히거나(가운데 마디 150~170°) 옆으로 꺾이는 일이 잦음
    → 마디마다 '그대로'와 '카메라 앞뒤만 뒤집은 것' 중 관절 범위를 덜 벗어나는 쪽을 고르고, 그래도 남는 건 범위 안으로.
    dl: 손 안쪽 좌표 마디 방향, R: 손 방향, palm: 손바닥 쪽 방향(손 안쪽 좌표 z 의 부호)."""
    import numpy as np
    n = np.array([0.0, 0.0, palm])
    nrm = lambda v: v / max(np.linalg.norm(v), 1e-9)

    def cost(p, c, j, thumb):
        bend = math.degrees(math.acos(max(-1.0, min(1.0, float(p @ c)))))
        if thumb:
            return max(0.0, bend - _THUMB_MAX[j])
        mx, back, side = _FINGER_LIMITS[j]
        perp = c - p * float(p @ c)
        lat = nrm(np.cross(p, n))
        b_ = math.degrees(math.asin(max(-1.0, min(1.0, float(-perp @ n))))) if np.linalg.norm(perp) > 1e-6 else 0.0   # 손등 쪽
        s_ = math.degrees(math.asin(max(-1.0, min(1.0, abs(float(perp @ lat))))))
        return max(0.0, bend - mx) + max(0.0, b_ - back) * 2 + max(0.0, s_ - side)

    def clampc(p, c, j, thumb):
        if thumb:
            mx = math.radians(_THUMB_MAX[j])
        else:
            mx_d, back, side = _FINGER_LIMITS[j]
            lat = nrm(np.cross(p, n)); up = nrm(np.cross(lat, p))          # up: 손바닥 쪽 (p 에 수직)
            x, y, z = float(c @ p), float(c @ up), float(c @ lat)
            y = max(y, -math.sin(math.radians(back)) * math.hypot(x, y))
            zl = math.sin(math.radians(side)) * math.sqrt(x * x + y * y + z * z)
            z = max(-zl, min(zl, z))
            c = nrm(p * x + up * y + lat * z)
            mx = math.radians(mx_d)
        ang = math.acos(max(-1.0, min(1.0, float(p @ c))))
        if ang > mx:
            axis = c - p * float(p @ c)
            c = nrm(p * math.cos(mx) + nrm(axis) * math.sin(mx))
        return c

    out = dict(dl)
    for fi, ch in enumerate(FINGER_CHAINS):
        thumb = fi == 0
        for j in range(3):
            ps, cs = (ch[j], ch[j + 1]), (ch[j + 1], ch[j + 2])
            p, c = out[ps], out[cs]
            v = R @ c; v[2] = -v[2]
            cf = R.T @ v                                               # 카메라 앞뒤만 뒤집은 것
            if cost(p, cf, j, thumb) + 1.0 < cost(p, c, j, thumb):
                c = cf
                # 뒤집힌 점 뒤의 마디들도 같이 뒤집힘 (그 점 기준 상대 방향은 유지)
            out[cs] = clampc(p, c, j, thumb)
    return out


def _stabilize_fingers(frames, keep=0.2, min_len=3):
    """손가락 떨림 줄이기. 손 방향(손등 기준)은 그대로 두고 손 모양만 손 안쪽 좌표에서 다룸
    (손 전체가 움직일 때 생기는 위치 떨림이 손 모양에 섞이지 않게).
      1) 마디 방향을 손 안쪽 좌표로 바꿔 시간 방향으로 부드럽게 (앞뒤 대칭 가우시안: 늦어지지 않음)
      2) 수어 손 모양은 몇 가지로 정해져 있고 한 단어 안에서 대개 그대로이거나 한두 번 바뀜
         → 굽힘 각도가 바뀌는 지점을 찾아(최적 구간 나누기) 구간마다 중앙값 모양으로 고정,
            바뀌는 곳은 앞뒤 모양을 최소 저크 곡선으로 이어 줌. 원래 움직임은 keep 만큼만 남김
      3) 마디 길이는 단어(클립)마다 중앙값으로 고정 (2D→3D 추정은 길이가 늘었다 줄었다 함),
         손바닥(손목→손가락 뿌리)은 굳은 부분이라 클립 전체 중앙값 모양
    손가락 점이 빠진 프레임은 그대로 둠."""
    import numpy as np
    n = len(frames)
    if n < 3:
        return frames
    out = [dict(f) for f in frames]
    segs = [(ch[j], ch[j + 1]) for ch in FINGER_CHAINS for j in range(4)]
    palm = {s for s in segs if s[0] == 0 and s[1] != 1}                    # 엄지 뿌리(0→1)는 움직이는 마디
    for k in ("rh", "lh"):
        idx, B, Dl, L = [], [], [], []
        for i, f in enumerate(frames):
            h = f.get(k)
            R = _hand_basis(h)
            if R is None or any(h[j] is None or len(h[j]) < 3 for j in range(21)):
                continue
            P = np.array(h, dtype=float)
            dl, ln = {}, {}
            for a, b in segs:
                v = P[b] - P[a]
                ln[(a, b)] = float(np.linalg.norm(v))
                dl[(a, b)] = R.T @ v / max(ln[(a, b)], 1e-6)
            idx.append(i); B.append(R); Dl.append(dl); L.append(ln)
        m = len(idx)
        if m < 3:
            continue
        # 0) 사람이 할 수 있는 손 모양으로: 손바닥 쪽(손 안쪽 z 부호)은 많이 굽힌 마디들이 향하는 쪽 (손가락은 대개 손바닥 쪽으로 굽음)
        votes = []
        for dl in Dl:
            for ch in FINGER_CHAINS[1:]:
                p, c = dl[(ch[1], ch[2])], dl[(ch[2], ch[3])]
                if float(p @ c) < math.cos(math.radians(30)):
                    votes.append(float(c[2] - p[2] * float(p @ c)))
        side = 1.0 if (np.median(votes) if votes else 1.0) >= 0 else -1.0
        Dl = [_fix_finger_pose(dl, R, side) for dl, R in zip(Dl, B)]
        length = {s: float(np.median([x[s] for x in L])) for s in segs}
        nrm = lambda v: v / max(np.linalg.norm(v), 1e-9)
        # 1) 가우시안 (σ = 1 프레임)
        g = np.exp(-0.5 * np.arange(-3, 4) ** 2)
        sm = []
        for t in range(m):
            d = {}
            for s in segs:
                acc, wsum = np.zeros(3), 0.0
                for o, w in zip(range(-3, 4), g):
                    if 0 <= t + o < m:
                        acc += w * Dl[t + o][s]; wsum += w
                d[s] = nrm(acc / wsum)
            sm.append(d)
        # 2) 굽힘 각도로 구간 나누기: 비용 = 구간 안 제곱 편차 합 + 구간마다 벌점 (떨림 크기에 맞춤)
        A = np.array([_finger_angles(d) for d in sm])
        raw = np.array([_finger_angles(d) for d in Dl])
        noise = max(4.0, float(np.median(np.abs(raw - A))) * 1.4826)          # 떨림 크기(도)
        pen = 15 * 40.0 * noise ** 2
        cs, cs2 = np.vstack([np.zeros(15), np.cumsum(A, 0)]), np.vstack([np.zeros(15), np.cumsum(A ** 2, 0)])
        cost = lambda a, b: float(np.sum(cs2[b] - cs2[a] - (cs[b] - cs[a]) ** 2 / (b - a)))
        best, prev = [0.0] + [math.inf] * m, [0] * (m + 1)
        for b in range(1, m + 1):
            for a in range(0, b):
                if b - a < min_len and not (a == 0 and b == m):
                    continue
                c = best[a] + cost(a, b) + pen
                if c < best[b]:
                    best[b], prev[b] = c, a
        cuts, b = [], m
        while b > 0:
            cuts.append((prev[b], b)); b = prev[b]
        cuts.reverse()
        med = [{s: nrm(np.median([sm[t][s] for t in range(a, b)], 0)) for s in segs} for a, b in cuts]
        # 구간 경계: 앞뒤 모양을 최소 저크 곡선으로 (짧은 구간이면 그 절반까지만)
        tgt = [None] * m
        for c, (a, b) in enumerate(cuts):
            for t in range(a, b):
                tgt[t] = med[c]
        for c in range(1, len(cuts)):
            bnd = cuts[c][0]
            w = max(1, min(3, (cuts[c - 1][1] - cuts[c - 1][0]) // 2, (cuts[c][1] - cuts[c][0]) // 2))
            for t in range(bnd - w, bnd + w):
                u = _min_jerk((t - (bnd - w) + 0.5) / (2 * w))
                tgt[t] = {s: nrm(med[c - 1][s] * (1 - u) + med[c][s] * u) for s in segs}
        palm_d = {s: nrm(np.median([d[s] for d in Dl], 0)) for s in palm}
        # 3) 고정 길이로 다시 세우기 (손목 위치·손 방향은 원래 것)
        for t, i in enumerate(idx):
            h = frames[i][k]
            P = [None] * 21
            P[0] = np.array(h[0], dtype=float)
            for ch in FINGER_CHAINS:
                for a, b in zip(ch[:-1], ch[1:]):
                    s = (a, b)
                    d = palm_d[s] if s in palm else nrm(tgt[t][s] + keep * (sm[t][s] - tgt[t][s]))
                    P[b] = P[a] + length[s] * (B[t] @ d)
            out[i][k] = [[round(float(v), 4) for v in p] for p in P]
    return out


def _filter_face(frames, win=5):
    """고개 각도·표정: 손이 얼굴을 가리면 얼굴 추정이 튐(예: 고개 -30° → +29°) → 중앙값으로 튀는 값 제거 후 부드럽게."""
    import statistics
    n = len(frames)
    if n < 3:
        return frames
    out = [dict(f) for f in frames]
    h = win // 2
    heads = [f.get("head") for f in frames]
    if all(heads):
        med = [[statistics.median(heads[j][c] for j in range(max(0, i - h), min(n, i + h + 1))) for c in range(3)]
               for i in range(n)]
        for i in range(n):
            a, b, c = med[max(0, i - 1)], med[i], med[min(n - 1, i + 1)]
            out[i]["head"] = [round((x + 2 * y + z) / 4, 1) for x, y, z in zip(a, b, c)]
    exprs = [f.get("expr") for f in frames]
    if all(exprs):
        for k in exprs[0]:
            med = [statistics.median(exprs[j].get(k, 0) for j in range(max(0, i - h), min(n, i + h + 1))) for i in range(n)]
            for i in range(n):
                out[i]["expr"] = dict(out[i]["expr"])
                out[i]["expr"][k] = round(med[i], 3)
    return out


def _ease(t):
    return t * t * (3 - 2 * t)     # 천천히 출발해서 천천히 멈춤 (smoothstep)


def _min_jerk(t):
    return t * t * t * (10 - 15 * t + 6 * t * t)     # 가속도 변화가 가장 작은 곡선 (사람이 손을 옮길 때와 비슷)


def _wrist_gap(fa, fb):
    """두 프레임 손목 사이 거리 중 큰 것 (어깨너비 단위) → 단어 사이 연결 시간 정할 때."""
    ba, bb = fa.get("body") or [], fb.get("body") or []
    d = [math.dist(ba[i][:2], bb[i][:2]) for i in (4, 7) if i < len(ba) and i < len(bb) and ba[i] and bb[i]]
    return max(d) if d else 0.5


def _hand_turn(fa, fb):
    """두 프레임 손 방향 차이 중 큰 것 (0~1, 1 = 180°) → 손을 많이 돌려야 하면 연결을 길게."""
    import numpy as np
    out = 0.0
    for k in ("rh", "lh"):
        A, B = _hand_basis(fa.get(k)), _hand_basis(fb.get(k))
        if A is not None and B is not None:
            out = max(out, math.acos(max(-1.0, min(1.0, (np.trace(A.T @ B) - 1) / 2))) / math.pi)
    return out


def _lerp_pts(a, b, t):
    if a is None or b is None:
        return b if t >= 0.5 else a
    return [None if (p is None or q is None) else [round(u + (v - u) * t, 4) for u, v in zip(p, q)]
            for p, q in zip(a, b)]


def _lerp(fa, fb, t):
    out = {k: _lerp_pts(fa.get(k), fb.get(k), t) for k in ("body", "lh", "rh")}
    if fa.get("fk") and fb.get("fk"):
        out["fk"] = _lerp_pts(fa["fk"], fb["fk"], t)
    ea, eb = fa.get("expr"), fb.get("expr")
    if ea or eb:
        ea, eb = ea or {}, eb or {}
        out["expr"] = {k: round(ea.get(k, 0) + (eb.get(k, 0) - ea.get(k, 0)) * t, 3) for k in set(ea) | set(eb)}
    ha, hb = fa.get("head"), fb.get("head")
    if ha or hb:
        ha, hb = ha or [0, 0, 0], hb or [0, 0, 0]
        out["head"] = [round(a + (b - a) * t, 1) for a, b in zip(ha, hb)]
    return out


def neutral_frame():
    """손을 내린 기본 자세 (동작 데이터가 없는 글로스 자리에 사용)."""
    body = [[0, -0.5, -0.4], [0, 0, 0], [-0.5, 0, 0], [-0.58, 0.85, 0], [-0.55, 1.6, -0.05],
            [0.5, 0, 0], [0.58, 0.85, 0], [0.55, 1.6, -0.05]]
    return {"body": body, "lh": None, "rh": None}


_CLEAN = {}     # 동작 클립 → 정리한 프레임 (같은 낱말은 질문이 달라도 결과가 같아서 한 번만 계산. 정리가 이어붙이기 시간의 95% 이상)


def _clean_clip(clip, cf):
    """클립 정리 (손 방향 뒤집힘 → 튀는 점 → 손 회전 → 손가락 안정화 → One Euro → 낮은 손 힘 빼기). 결과는 저장해 두고 다시 씀.
    MotionDict 가 클립을 한 번만 읽어 같은 객체를 주므로 객체 id 로 찾음 (객체를 같이 들고 있어 id 가 재사용되지 않음)."""
    hit = _CLEAN.get(id(clip))
    if hit is not None and hit[0] is clip and hit[1] == cf:
        return hit[2]
    src = _relax_low_hands(_one_euro(_stabilize_fingers(_smooth_hand_rot(_despike(_filter_face(_fix_hands(clip["frames"]))), cf)), cf))
    if len(_CLEAN) > 2000:
        _CLEAN.clear()
    _CLEAN[id(clip)] = (clip, cf, src)
    return src


def compose(glosses, mdict: MotionDict, fps=FPS, transition=0.25, missing_sec=0.6, speed=0.8, skip_missing=True,
            lead=0.45, lead_out=0.8, hold=0.07, fingerspell=None, fs_words=None, dur_range=(0.6, 1.4), dur_keep=0.25,
            pauses=None, end_hold=0.4):
    """글로스 순서대로 동작 클립을 이어붙임.

    - speed: 재생 속도 (조원 자료는 문장 수어에서 단어만 잘라 0.4~0.8초로 짧음 → 0.8배로 조금 천천히)
    - dur_range: 단어 길이 맞추기 (초). 사전 영상에서 잘라 온 단어는 2~5초로 길고, 문장에서 자른 단어는 0.3초로 짧기도 해서
      문장 안에서 빨라졌다 느려졌다 함 → 위보다 길면 넘는 부분을 dur_keep 만큼만 남기고, 아래보다 짧으면 모자란 만큼의 절반 늘림
    - 클립 사이: 손이 멀리 움직이거나 손을 많이 돌릴수록 길게 (transition × 0.6~1.8), 최소 저크 곡선으로 보간.
      연결 프레임에는 tr={"a": 앞 단어 마지막 프레임, "b": 뒤 단어 첫 프레임, "t": 0~1} → 아바타는 두 자세의 '회전'을 섞음
      (관절 좌표를 직선으로 섞으면 팔이 짧아졌다 길어지고 손목이 꺾임)
    - 단어 끝에서 hold 초 동안 멈춤 (수어의 '멈춤-움직임-멈춤' 리듬: 단어 경계가 보임)
    - pauses: 글로스마다 그 단어 뒤에 더 멈출 초 (문장 끝·'-면'/'-고' 절 끝). 쉼과 리듬이 이해도를 올림 (Huenerfauth 2009)
    - end_hold: 마지막 단어의 마지막 손 모양을 유지하는 초 (문장 끝 강조)
    - 처음·끝: 손을 내린 기본 자세에서 lead 초 동안 올라오고, 끝나면 lead_out 초 동안 천천히 내려감 (갑자기 튀지 않게)
    - 관절 좌표 떨림은 One Euro 필터로 줄임
    skip_missing=True: 동작이 없는 글로스는 건너뜀 (프레임 없음, segment 의 start/end = None)
    fingerspell: 지문자 손 모양 표(ksl/fingerspell.py, data/sign/fingerspell.json) — 주면 동작이 없는 글로스를 지문자로
                 (segment 에 "fingerspell": true, "fs_text": 쓴 말, "fs_verified": 손 모양 검수 여부)
    fs_words: 주면 이 글로스들만 지문자로 (나머지 동작 없는 글로스는 예전처럼 회색)
    반환: {"fps", "frames", "segments": [{"gloss","start","end","has_motion"}]}  (start/end 는 프레임 번호)
    """
    frames, segments = [], []
    n_lead = max(1, round(lead * fps))
    n_out = max(1, round(lead_out * fps))

    def toward_rest(f, t):      # t=0 이면 동작 그대로, 1 이면 기본 자세. 아바타가 관절 회전을 기본 자세 쪽으로 섞음
        out = dict(f)
        out["rest"] = round(t, 3)
        if f.get("expr"):
            out["expr"] = {k: round(v * (1 - t), 3) for k, v in f["expr"].items()}
        if f.get("head"):
            out["head"] = [round(v * (1 - t), 1) for v in f["head"]]
        return out

    for gi, g in enumerate(glosses):
        clip = mdict.get(g) if mdict else None
        if clip and str(clip.get("source", "")).endswith("(2D)"):
            clip = None        # 깊이 추정을 하지 않은 2D 자료는 손가락·팔 방향이 뒤틀려 보여서 쓰지 않음 ('2D→3D' 로 저장된 것은 사용)
        fs = None
        if not (clip and clip["frames"]) and fingerspell and (fs_words is None or g in fs_words):
            from .fingerspell import frames_for, jamo, spell_text
            word = spell_text(g)
            fsf = frames_for(word, fingerspell, fps)
            if fsf:
                used = {j.rstrip("+") for j in jamo(word, fingerspell)}
                fs = {"fingerspell": True, "fs_text": word,
                      "fs_verified": all(fingerspell["shapes"].get(j, {}).get("verified") for j in used)}
        if fs:
            seg, has = fsf, True                                         # 지문자 (이미 깨끗한 손 점이라 떨림 거르기 안 함)
        elif clip and clip["frames"]:
            cf = clip.get("fps", fps)
            src = _clean_clip(clip, cf)
            dur = len(src) / cf / speed
            lo, hi = dur_range or (0, 1e9)
            if dur > hi:
                dur = hi + (dur - hi) * dur_keep
            elif dur < lo:
                dur = lo - (lo - dur) * 0.5
            n = max(2, round(dur * fps))
            seg = _resample(src, n)
            has = True
        elif skip_missing:
            # 동작이 없는 글로스(지문자 FS: 포함): 재생에서 건너뜀 → 웹에서 회색 단어로만 표시
            segments.append({"gloss": g, "start": None, "end": None, "has_motion": False})
            continue
        else:
            seg = [neutral_frame()] * max(2, round(missing_sec * fps))     # 기본 자세 유지
            has = False
        if frames:
            a, b = frames[-1], seg[0]
            dur = transition * min(1.8, max(0.6, 0.5 + 0.6 * _wrist_gap(a, b) + 0.5 * _hand_turn(a, b)))
            n_tr = max(2, round(dur * fps))
            ia, ib = len(frames) - 1, len(frames) + n_tr
            for i in range(n_tr):
                u = (i + 1) / (n_tr + 1)
                f = _lerp(a, b, _min_jerk(u))
                f["tr"] = {"a": ia, "b": ib, "t": round(u, 3)}
                frames.append(f)
        elif has:
            frames += [toward_rest(seg[0], 1 - _ease(i / n_lead)) for i in range(n_lead)]   # 기본 자세 → 첫 동작
        start = len(frames)
        frames += seg
        segments.append({"gloss": g, "start": start, "end": len(frames) - 1, "has_motion": has, **(fs or {})})
        if has and hold > 0:
            extra = (pauses[gi] if pauses and gi < len(pauses) else 0) or 0
            frames += [dict(seg[-1])] * max(1, round((hold + extra) * fps))             # 단어 끝 멈춤 (+ 문장·절 끝 쉼)
    if frames:
        last = frames[-1]
        frames += [last] * round(end_hold * fps)                                                 # 마지막 손 모양 유지 (문장 끝)
        frames += [toward_rest(last, _ease((i + 1) / n_out)) for i in range(n_out)]             # 마지막 동작 → 기본 자세 (천천히)
    return {"fps": fps, "frames": frames, "segments": segments}