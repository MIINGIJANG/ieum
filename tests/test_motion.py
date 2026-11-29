"""동작 이어붙이기 (ksl/motion.py compose): 단어 사이 연결 구간 표시·멈춤·떨림 필터, 손 모양 군집 파일."""
import json
import math
import random

from ksl.motion import MotionDict, _despike, _hand_basis, _one_euro, _smooth_hand_rot, _stabilize_fingers, compose

from conftest import ROOT

md = MotionDict(ROOT / "data/sign/motions")


def test_transition_marks():
    m = compose(["위험1", "조심1", "입다1"], md)
    tr = [(i, f["tr"]) for i, f in enumerate(m["frames"]) if "tr" in f]
    assert tr, "단어 사이 연결 프레임이 없음"
    for i, t in tr:
        assert t["a"] < i < t["b"] and 0 < t["t"] < 1
        assert "tr" not in m["frames"][t["a"]] and "tr" not in m["frames"][t["b"]]   # 양 끝은 실제 동작 프레임
    seg = m["segments"]
    assert all(s["has_motion"] for s in seg) and seg[0]["end"] < seg[1]["start"]
    assert m["frames"][seg[0]["end"]] == m["frames"][seg[0]["end"] + 1]             # 단어 끝 멈춤


def test_longer_transition_for_longer_move():
    """손이 멀리 움직일수록 연결이 길어짐."""
    a = {"body": [[0, -0.5, 0]] + [[0, 0, 0]] * 3 + [[0.0, 0.5, 0]] + [[0, 0, 0]] * 2 + [[0.5, 1.0, 0]]}
    near = dict(a, body=[p[:] for p in a["body"]]); near["body"][4] = [0.1, 0.5, 0]
    far = dict(a, body=[p[:] for p in a["body"]]); far["body"][4] = [0.0, -0.8, 0]

    class D:
        def __init__(self, clips): self.clips = clips
        def get(self, g): return self.clips.get(g)
    clip = lambda f: {"fps": 30, "frames": [f] * 6}
    n = lambda b: sum("tr" in f for f in compose(["x", "y"], D({"x": clip(a), "y": clip(b)}))["frames"])
    assert n(far) > n(near)


def test_one_euro_reduces_jitter_keeps_motion():
    random.seed(0)
    frames, true = [], []
    for i in range(60):
        x = 0.0 if i < 30 else 1.0                                  # 가만히 있다가 한 번 크게 움직임
        true.append(x)
        frames.append({"body": [[x + random.gauss(0, 0.02), 0.5]] * 8})
    out = _one_euro(frames)
    jit = lambda fs: math.sqrt(sum((f["body"][0][0] - t) ** 2 for f, t in zip(fs[5:28], true[5:28])) / 23)
    assert jit(out) < jit(frames) * 0.7                             # 가만히 있을 때 떨림 줄어듦
    assert abs(out[45]["body"][0][0] - 1.0) < 0.05                  # 움직인 뒤엔 금방 따라감


def test_hand_flip_removed():
    """손바닥 앞뒤가 한 프레임만 뒤집힌 추정 → 손 방향이 튀지 않게 (손가락 모양·손목 위치는 그대로)."""
    hand = [[0, 0, 0]] + [[0.02 * (i % 4), -0.02 * (i // 4 + 1), 0.01 * (i % 3)] for i in range(20)]
    hand[5], hand[9], hand[17] = [-0.03, -0.08, 0], [0, -0.09, 0], [0.04, -0.07, 0]
    flip = [[p[0], p[1], -p[2]] if i else p for i, p in enumerate(hand)]
    flip[17] = [-0.04, -0.07, 0.0]; flip[5] = [0.03, -0.08, 0.0]       # 손바닥이 반대로
    frames = [{"rh": hand} for _ in range(5)] + [{"rh": flip}] + [{"rh": hand} for _ in range(5)]
    out = _smooth_hand_rot(frames)
    ang = lambda A, B: math.degrees(math.acos(max(-1, min(1, ((A.T @ B).trace() - 1) / 2))))
    B = [_hand_basis(f["rh"]) for f in out]
    assert max(ang(B[i], B[i + 1]) for i in range(len(B) - 1)) < 20
    assert out[5]["rh"][0] == hand[0]


def test_despike_depth_jump():
    """2D 영상에서 깊이를 추정한 자료: 한 프레임만 앞뒤 깊이가 튐 → 앞뒤 프레임 쪽으로 (천천히 움직이는 건 그대로)."""
    body = lambda z: [[0, 0, 0]] * 4 + [[-0.2, 0.1, z]] + [[0, 0, 0]] * 3
    zs = [-0.4, -0.42, -0.44, -0.1, -0.46, -0.48, -0.5]
    out = _despike([{"body": body(z)} for z in zs])
    assert abs(out[3]["body"][4][2] - (-0.44)) < 0.03
    assert [f["body"][4][2] for i, f in enumerate(out) if i != 3] == [z for i, z in enumerate(zs) if i != 3]


def test_stabilize_fingers():
    """같은 손 모양 + 떨림 → 손가락 굽힘 떨림이 줄고 마디 길이는 일정, 손 모양이 바뀌면 바뀐 모양을 따라감."""
    random.seed(1)
    import numpy as np

    def hand(curl):
        pts = [[0.0, 0.0, 0.0]]
        for f, x in enumerate([-0.04, -0.02, 0.0, 0.02, 0.04]):
            p, d = np.array([x, -0.05 if f else -0.02, 0.0]), np.array([0.0, -1.0, 0.0])
            for j in range(4):
                a = curl * (j > 0)
                d = np.array([0.0, -math.cos(a * j), -math.sin(a * j)])
                p = p + 0.025 * d if j else p
                pts.append([float(v) + random.gauss(0, 0.004) for v in p])
        return pts

    frames = [{"rh": hand(0.1 if i < 15 else 0.9)} for i in range(30)]
    out = _stabilize_fingers(frames)

    def bend(h, a, b, c):
        u, v = np.subtract(h[b], h[a]), np.subtract(h[c], h[b])
        return math.degrees(math.acos(max(-1, min(1, u @ v / np.linalg.norm(u) / np.linalg.norm(v)))))
    jit = lambda fs: np.mean([abs(bend(fs[i + 1]["rh"], 5, 6, 7) - 2 * bend(fs[i]["rh"], 5, 6, 7) + bend(fs[i - 1]["rh"], 5, 6, 7))
                              for i in range(1, 29) if i not in (14, 15)])
    assert jit(out) < jit(frames) * 0.5
    L = [math.dist(f["rh"][7], f["rh"][8]) for f in out]
    assert max(L) - min(L) < 1e-3
    assert bend(out[25]["rh"], 5, 6, 7) > bend(out[5]["rh"], 5, 6, 7) + 20     # 굽힌 모양으로 바뀜


def test_finger_pose_human_range():
    """손가락이 뒤로 접힌(가운데 마디 160°) 추정 → 사람 손가락 범위(가운데 마디 110°) 안으로."""
    import numpy as np
    def hand(fold):
        pts = [[0.0, 0.0, 0.0]]
        for x in (-0.04, -0.02, 0.0, 0.02, 0.04):
            base = np.array([x, -0.08, 0.0])
            pts += [list(base), list(base + [0, -0.03, 0]), list(base + [0, -0.03 + 0.025 * fold[0], 0.025 * fold[1]]),
                    list(base + [0, -0.03 + 0.04 * fold[0], 0.04 * fold[1]])]
        return pts
    ok = [{"rh": hand((-1, 0))} for _ in range(4)]                   # 편 손
    bad = {"rh": hand((math.cos(math.radians(20)), -math.sin(math.radians(20))))}   # 160° 로 접힘
    out = _stabilize_fingers(ok + [bad] + ok)
    P = np.array(out[4]["rh"])
    u, v = P[6] - P[5], P[7] - P[6]
    assert math.degrees(math.acos(u @ v / np.linalg.norm(u) / np.linalg.norm(v))) < 115


def test_removed_glosses(tmp_path, monkeypatch):
    """검수에서 뺀 글로스는 동작사전에 없고, 다시 저장도 안 됨. 새 파일 번호는 지운 번호와 겹치지 않음."""
    import ksl.motion as km
    for g in km.REMOVED:
        assert md.resolve(g) is None
    monkeypatch.setattr(km, "REMOVED", {"뺀글로스9"})                    # 지금은 뺀 글로스가 없어서 예시로
    REMOVED = km.REMOVED
    for g in REMOVED:
        assert md.resolve(g) is None
    MotionDict.save_clip(tmp_path, "가1", [{"body": None}])
    MotionDict.save_clip(tmp_path, "나1", [{"body": None}])
    idx = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    del idx["가1"]
    (tmp_path / "index.json").write_text(json.dumps(idx), encoding="utf-8")
    MotionDict.save_clip(tmp_path, "다1", [{"body": None}])
    MotionDict.save_clip(tmp_path, next(iter(REMOVED)), [{"body": None}])
    idx = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert idx["다1"] != idx["나1"] and not (set(idx) & REMOVED)


def test_handshapes_file():
    d = json.loads((ROOT / "web/handshapes.json").read_text(encoding="utf-8"))
    assert len(d["centers"]) >= 8 and all(len(c) == 15 for c in d["centers"])
    assert 5 < d["scale"] < 40


def test_load_mediapipe_avatar(tmp_path):
    """MediaPipe 후처리 좌표(y 위 +, z 카메라 쪽 +, 깊이 과장) → 공통 형식: y 아래 +, 팔 길이가 3D 자료 정도로 맞춰짐."""
    import numpy as np
    from ksl.motion import load_mediapipe_avatar
    T = 10
    pose = np.zeros((T, 33, 3))
    pose[:, 11] = [0.5, 0, 0]; pose[:, 12] = [-0.5, 0, 0]; pose[:, 0] = [0, 0.66, 0.5]
    pose[:, 14] = [-0.7, -0.6, 2.0]; pose[:, 16] = [-0.4, -0.2, 6.0]                 # 오른 팔꿈치·손목: 깊이가 과장됨
    pose[:, 13] = [0.7, -0.6, 2.0]; pose[:, 15] = [0.4, -0.2, 6.0]
    hand = np.tile(np.linspace([0, 0, 0], [0.05, 0.3, 0.1], 21), (T, 1, 1))
    d = {"fps": 30, "pose": pose.tolist(), "left_hand": (hand + pose[:, 15:16]).tolist(), "right_hand": (hand + pose[:, 16:17]).tolist(),
         "left_hand_rest_weight": [1.0] * T, "right_hand_rest_weight": [0.0] * T}
    p = tmp_path / "w.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    frames, fps, dim = load_mediapipe_avatar(p)
    b = frames[0]["body"]
    assert dim == 3 and fps == 30 and frames[0]["lh"] is None and frames[0]["rh"]
    assert b[0][1] < b[1][1] and b[4][1] > b[1][1]                                    # 코는 목 위, 손목은 목 아래 (y 아래 +)
    arm = math.dist(b[2], b[3]) + math.dist(b[3], b[4])
    assert 1.2 < arm < 2.0 and b[4][2] < 0                                            # 팔 길이 정상, 손은 몸 앞 (z 음수)


def test_trim_rest():
    """사전 영상처럼 앞뒤에 손을 내린 구간이 붙은 클립: 손을 든 구간만 (앞뒤 pad 프레임)."""
    from ksl.motion import trim_rest
    down, up = [0, 1.5, 0], [0, 0.3, 0]
    frames = [{"body": [[0, 0, 0]] * 4 + [w] + [[0, 0, 0]] * 2 + [down]} for w in [down] * 10 + [up] * 5 + [down] * 10]
    out = trim_rest(frames, pad=2)
    assert len(out) == 9 and out[2]["body"][4] == up and out[-3]["body"][4] == up


def test_team_3d_words():
    """팀원 3D 처리본(2026-11-03)에서 가져온 단어: 동작이 있고, 이 저장소 좌표 기준(+Y 아래)으로 코가 목보다 위."""
    from ksl.motion import MotionDict
    md = MotionDict(ROOT / "data/sign/motions")
    for g in ["소음1", "추락1", "찾다1", "못하다1", "아직1"]:
        c = md.get(g)
        assert c and c["frames"], g
        f = next(x for x in c["frames"] if x.get("body") and x["body"][0] and x["body"][1])
        assert f["body"][0][1] < f["body"][1][1] - 0.2, g                     # 코가 목보다 위 (뒤집히지 않음)
    assert md.get("문서1") is None and md.get("안전모1") is None              # 어색해서 뺀 단어, 검수에서 뺀 단어


def test_sign_pauses_and_compose_hold():
    """문장 끝·절 끝 뒤 쉼: sign_pauses 가 위치를 고르고, compose 가 그만큼 프레임을 늘림."""
    from ksl.motion import MotionDict, compose
    from ksl.pipeline import sign_pauses, SENT_PAUSE, CLAUSE_PAUSE
    p = sign_pauses(["가", "가", "가", "나"], ["위험이", "있으면", "착용합니다", "그리고"], 4)
    assert p == [0.0, CLAUSE_PAUSE, SENT_PAUSE, 0.0]
    md = MotionDict(ROOT / "data/sign/motions")
    gs = ["소음1", "추락1"]
    a = compose(gs, md)
    b = compose(gs, md, pauses=[SENT_PAUSE, 0.0])
    fps, hold = a["fps"], 0.07
    extra = round((hold + SENT_PAUSE) * fps) - round(hold * fps)          # 단어 끝 멈춤 프레임이 늘어난 만큼
    assert len(b["frames"]) - len(a["frames"]) == extra
    assert b["segments"][1]["start"] - a["segments"][1]["start"] == extra


def test_team_3d_words_20261105():
    """2026-11-05 추가 전달본(자료목록.json): 점검을 통과한 단어는 동작이 있고, 뺀 단어(짧은 조각·이상 자세·동음이의)는 없음."""
    from ksl.motion import MotionDict
    md = MotionDict(ROOT / "data/sign/motions")
    for g in ["환기1", "해체0", "청소1", "화상1", "재료0", "중요1"]:
        c = md.get(g)
        assert c and len(c["frames"]) >= 8, g
    for g in ["밀폐0", "양1", "구멍0", "동시1"]:
        assert md.get(g) is None, g


def test_team_2d_words_20261113():
    """2026-11-13 낱말 자료(2D 관절 점 → 깊이 추정): 물건·마다·바르다·바닥·진동. '후'는 이미 있던 동작 그대로."""
    from ksl.motion import MotionDict
    md = MotionDict(ROOT / "data/sign/motions")
    for g in ["물건1", "마다1", "바르다1", "바닥1", "진동1"]:
        c = md.get(g)
        assert c and len(c["frames"]) >= 8 and "2D→3D" in c["source"], g
        f = next(x for x in c["frames"] if x.get("body") and x["body"][0] and x["body"][1])
        assert f["body"][0][1] < f["body"][1][1] - 0.2, g                     # 코가 목보다 위
        assert all(len(p) == 3 for x in c["frames"] for p in (x.get("body") or []) if p), g   # 깊이가 채워짐
    assert "팀원 3D처리본" in md.get("후1")["source"]


def test_number_glosses_and_signbridge_words():
    """숫자 수어: 한국식 읽기 + '2미터' 는 블록 하나에 숫자·단위 동작 (group), '방법들' 은 방법 수어."""
    from ksl.motion import MotionDict
    from ksl.pipeline import SignWords, number_glosses
    assert number_glosses("342") == ["수:3", "수:백", "수:4", "수:십", "수:2"]
    assert number_glosses("10") == ["수:십"] and number_glosses("0302") == ["수:0", "수:3", "수:0", "수:2"]
    md = MotionDict(ROOT / "data/sign/motions")
    for g in ["수:0", "수:9", "수:십", "미터0", "종류0", "고려", "안전1"]:
        assert md.get(g), g
    units = SignWords().analyze("다른 방법들을 고려한다.")
    assert any(u["gloss"] == "방법" and u["word"].startswith("방법들") for u in units)


def test_clean_clip_cache():
    """동작 정리 결과 저장(_clean_clip): 두 번째부터는 저장한 것을 그대로, 결과는 매번 새로 계산한 것과 같음."""
    import json
    from ksl import motion as M
    md = M.MotionDict(ROOT / "data/sign/motions")
    clip = md.get("소음1")
    a = M._clean_clip(clip, clip.get("fps", 30))
    assert M._clean_clip(clip, clip.get("fps", 30)) is a
    fresh = M._relax_low_hands(M._one_euro(M._stabilize_fingers(M._smooth_hand_rot(M._despike(M._filter_face(
        M._fix_hands(clip["frames"]))), 30)), 30))
    assert json.dumps(a, sort_keys=True) == json.dumps(fresh, sort_keys=True)


def test_team_3d_words_20261117():
    """2026-11-17 웹사이트_신규수어자료(64단어): 점검을 통과한 61개는 동작이 있고, 뺀 3개(고정·도착·바람)는 없음."""
    from ksl.motion import MotionDict
    md = MotionDict(ROOT / "data/sign/motions")
    for g in ["용접", "불꽃", "특성", "선택", "올바르다", "완벽", "그렇다", "상담0", "피1", "가죽", "고무", "개월", "즉시0", "탱크0", "황산"]:
        c = md.get(g)
        assert c and len(c["frames"]) >= 8, g
    for g in ["고정0", "도착1", "바람1#"]:
        assert md.get(g) is None, g


def test_team_words_20261117_in_sentences(pipe):
    """표기가 다른 말 연결: 상의해야 → 상담, 혈액 → 피, 가죽제 → 가죽, 6개월 → 6 + 개월. 윗옷 '상의'는 의논 수어로 가지 않음."""
    g = lambda s: pipe.sign_sentence(s)["gloss"]
    assert "상담0" in g("세정제 사용 시 제조자와 상의해야 합니다.")
    assert "상담0" not in g("방열상의는 상체에 입습니다.")
    assert "피1" in g("혈액이 분출될 가능성이 있는 작업입니다.")
    assert "가죽" in g("가죽제안전화는 발을 보호합니다.")
    assert g("정화통은 6개월마다 교체합니다.")[:3] == ["수:6", "개월", "마다"]


def test_team_3d_words_20261127():
    """2026-11-27 추가 단어(목록 파일 없음): 7개 추가, 고열은 뺌. '아니다, 않다' 는 부정 글로스(안하다)로 → '~하지 않다' 가 회색이 아님."""
    from ksl.motion import MotionDict
    md = MotionDict(ROOT / "data/sign/motions")
    for g in ["안하다", "얼굴1", "목1", "발0", "깊이1", "냉방1", "자외선1"]:
        c = md.get(g)
        assert c and len(c["frames"]) >= 8, g
    assert md.get("고열1") is None


def test_negation_has_motion(pipe):
    r = pipe.sign_sentence("보호구를 착용하지 않으면 다칠 수 있습니다.")
    assert "안하다" in r["gloss"] and pipe.motion.get("안하다")
    assert "얼굴1" in pipe.sign_sentence("눈과 안면 보호용입니다.")["gloss"]          # 안면 → 얼굴 수어


def test_team_words_20261129(pipe):
    """2026-11-29: 헹구다(AI Hub 3D 파일 하나), 전용 추가. 용접용 → 용접 + 전용 (대체 표현, 화면에는 한 블록)."""
    assert pipe.motion.get("헹구다1") and pipe.motion.get("전용1")
    r = pipe.sign_sentence("용접용 안면보호구를 착용합니다.")
    assert r["gloss"][:2] == ["용접", "전용1"] and r["sub_of"][:2] == ["용접용", "용접용"]


def test_ttae_20261129(pipe):
    """'때' 새 자료(AI Hub 3D): 단어표의 때2 가 이 동작으로 나옴 (예전 동작은 부자연스러워 뺐었음)."""
    assert pipe.motion.get("때2")
    assert "때2" in pipe.sign_sentence("작업할 때 안전모를 착용합니다.")["gloss"]
    assert pipe.has_sign("때2")


def test_worker_20261129(pipe):
    """'근로자' 새 자료(팀원 MediaPipe 수정본): 근로자가 근로자1 동작으로 나옴 (직원은 2026-11-29 부터 직원1) (예전 동작은 손목이 꺾여 뺐었음)."""
    assert pipe.motion.get("근로자1")
    assert "근로자1" in pipe.sign_sentence("신규 근로자는 교육을 받아야 합니다.")["gloss"]
    assert pipe.has_sign("근로자1")


def test_team_words_20261129b(pipe):
    """팀원 낱말 자료(2026-11-29): 따뜻하다·받다·직원 동작, 온수 = 따뜻하다 + 물."""
    for g in ["따뜻하다1", "받다1", "직원1"]:
        assert pipe.motion.get(g), g
    assert "직원1" in pipe.sign_sentence("직원은 보호구를 착용해야 합니다.")["gloss"]
    gl = pipe.sign_sentence("온수로 헹구어 냅니다.")["gloss"]
    i = gl.index("따뜻하다1")
    assert gl[i + 1] == "물1", gl


def test_team_words_20261129c(pipe):
    """팀원 낱말 자료(국립국어원 수어사전, 2026-11-29): 헝겊·장갑. 손 점이 몸보다 2배쯤 커서 보통 크기로 맞춰 넣음."""
    import math
    for g in ["헝겊1", "장갑1"]:
        c = pipe.motion.get(g)
        assert c, g
        f = next(x for x in c["frames"] if x.get("rh"))
        assert math.dist(f["rh"][0], f["rh"][9]) < 0.3, g
    assert pipe.has_sign("장갑")
    assert "장갑1" in pipe.sign_sentence("장갑을 착용합니다.")["gloss"]


def test_team_words_20261129d(pipe):
    """팀원 낱말 자료(2026-11-29): 물질·성질·중간·통제(수어사전), 제거(AI Hub 문장에서 '제거하다' 구간). 정화통 = 방독마스크 + 유해가스 + 제거 + 물건."""
    for g in ["물질1", "성질1", "중간1", "통제1", "제거1"]:
        assert pipe.motion.get(g), g
    for w in ["물질", "성질", "중간", "통제"]:
        assert pipe.has_sign(w), w
    gl = pipe.sign_sentence("정화통은 6개월마다 교체해야 합니다.")["gloss"]
    i = gl.index("마스크1")
    assert gl[i:i + 5] == ["마스크1", "나쁘다1", "가스1", "제거1", "물건1"], gl


def test_team_words_20261129e(pipe):
    """팀원 낱말 자료(2026-11-29): 만들다(AI Hub 3D)·필터(수어사전). 제조사·제조자 = 만들다 + 사람."""
    for g in ["만들다1", "필터1"]:
        assert pipe.motion.get(g), g
    assert pipe.has_sign("필터")
    for w in ("제조사", "제조자"):
        gl = pipe.sign_sentence(f"{w}가 제공한 박스에 보관합니다.")["gloss"]
        i = gl.index("만들다1")
        assert gl[i + 1] == "사람1", gl


def test_team_words_20261129f(pipe):
    """2026-11-29: 감소(팀원 MediaPipe)·독(AI Hub 문장에서 '독1' 구간). 중성 = 중간 + 성질, 제독 = 독 + 감소, 나다 → 발생(일어나다0),
    방열 = 고열(뜨겁다) + 막다 (방열복·방열장갑은 옷·장갑까지)."""
    for g in ["감소1", "독1"]:
        assert pipe.motion.get(g), g
    g = lambda t: pipe.sign_sentence(t)["gloss"]
    assert g("중성 세제로 닦습니다.")[:2] == ["중간1", "성질1"]
    assert g("제독 작업을 합니다.")[:2] == ["독1", "감소1"]
    assert "일어나다0" in g("사고가 나면 신고합니다.")
    assert g("방열복을 착용합니다.")[:3] == ["뜨겁다1", "막다1", "옷1"]
    assert g("방열장갑을 낍니다.")[:3] == ["뜨겁다1", "막다1", "장갑1"]


def test_heat_cold_protection_compounds(pipe):
    """방열 = 고열(뜨겁다) + 막다 + 물건(신발·모자는 머리), 방한 = 추위 + 막다 + 물건 (추위 동작이 들어오면 보임)."""
    g = lambda t: pipe.sign_sentence(t)["gloss"]
    assert g("방열화를 신습니다.")[:3] == ["뜨겁다1", "막다1", "신발1"]
    assert g("방열두건을 씁니다.")[:3] == ["뜨겁다1", "막다1", "머리0"]
    assert pipe.sign_words.analyze("방한화를 신습니다.")[0]["gloss"] == "방한화"      # 추위 동작이 들어오면 substitutes.csv 의 방한 줄을 켬


def test_cloth_is_heonggeop(pipe):
    """'천'(옷감)은 헝겊 동작으로. 어절이 정확히 '천·천으로…' 일 때만 ('천천히'·'천장' 은 그대로)."""
    assert "헝겊1" in pipe.sign_sentence("깨끗한 천으로 닦습니다.")["gloss"]
    assert "헝겊1" not in pipe.sign_sentence("천천히 걸어갑니다.")["gloss"]


def test_daejeon_static(pipe):
    """대전(정전기가 쌓임) = 전기 + 쌓다 (쌓다: 국립국어원 수어사전, 2026-11-29)."""
    assert pipe.motion.get("쌓다1")
    gl = pipe.sign_sentence("대전을 막는 신발을 신습니다.")["gloss"]
    i = gl.index("전기1")
    assert gl[i + 1] == "쌓다1", gl
    assert pipe.has_sign("대전")


def test_face_shield(pipe):
    """보안면 = 보호 + 안면(얼굴)."""
    gl = pipe.sign_sentence("용접할 때 보안면을 착용합니다.")["gloss"]
    i = gl.index("보호1")
    assert gl[i + 1] == "얼굴1", gl


def test_facility_improvement_phrase(pipe):
    """'설비개선 등' = 설비 + 고치다 + 여러 가지(다양). 설비·고치다는 국립국어원 수어사전 (2026-11-29)."""
    r = pipe.sign_sentence("설비개선 등으로 작업환경을 개선해야 합니다.")
    assert r["gloss"][:3] == ["설비1", "고치다1", "다양1"] and r["words"][2] == "등"
    assert "따뜻하다1" in pipe.sign_sentence("따뜻한 곳에 둡니다.")["gloss"]


def test_sldict_depth_fitted(pipe):
    """국립국어원 수어사전 자료는 깊이(z)가 크게 잡혀 팔이 앞으로 뻗어 보였음 → z 를 줄여 팔 길이를 다른 동작과 맞춤."""
    import math
    import statistics
    for g in ["헝겊1", "장갑1", "쌓다1", "설비1", "고치다1"]:
        F = pipe.motion.get(g)["frames"]
        assert statistics.median(math.dist(f["body"][2], f["body"][3]) for f in F) < 1.0, g


def test_prepare(pipe):
    """갖추다 → 준비."""
    assert "준비1" in pipe.sign_sentence("필터를 충분히 갖추어 두어야 합니다.")["gloss"]
    assert pipe.has_sign("갖추다")


def test_guideline(pipe):
    """지침 = 규칙 + 대로 (대로: 국립국어원 수어사전, 2026-11-29)."""
    gl = pipe.sign_sentence("보호구 사용 지침을 따라야 합니다.")["gloss"]
    i = gl.index("규칙1")
    assert gl[i + 1] == "대로1", gl
    assert pipe.has_sign("지침")


def test_after(pipe):
    """이후 → 후 (후1 은 이미 있던 동작)."""
    assert "후1" in pipe.sign_sentence("사용한 이후에는 점검합니다.")["gloss"]
    assert pipe.has_sign("이후")
