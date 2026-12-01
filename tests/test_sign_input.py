"""카메라 수어 입력 시험판 (web/sign/): 파일이 다 있고, 모델 규격·산업안전 단어 목록이 맞는지."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIGN = ROOT / "web/sign"


def test_sign_input_files():
    for f in ["index.html", "app.js", "core.js", "engines.js", "landmark-worker.js", "eval.html", "eval.js", "custom_words.json",
              "domain.json", "models/model.onnx", "models/meta.json", "models/holistic_landmarker.task",
              "models/pose_landmarker_lite.task", "models/hand_landmarker.task",
              "lib/mediapipe/vision_bundle.mjs", "lib/mediapipe/vision_wasm_internal.wasm", "lib/ort/ort.wasm.min.mjs",
              "lib/ort/ort-wasm-simd-threaded.wasm"]:
        assert (SIGN / f).exists(), f
    meta = json.loads((SIGN / "models/meta.json").read_text(encoding="utf-8"))
    assert meta["feature_dim"] == 155 and meta["seq_len"] == 32 and len(meta["labels"]) == meta["num_classes"]
    app = (SIGN / "core.js").read_text(encoding="utf-8")
    assert "const SEQ_LEN = 32" in app and "POSE_KEYS = [0, 11, 12, 13, 14, 15, 16, 23, 24]" in app   # 팀원 landmarks.ts 와 같은 특징
    d = json.loads((SIGN / "domain.json").read_text(encoding="utf-8"))
    assert set(d["labels"]) <= set(meta["labels"]) and len(d["labels"]) > 100
    assert {"as": "안전모", "words": ["머리", "보호"]} in d["combos"] and d["to_doc"].get("입다") == "착용"
    assert len(d["questions"]) >= 10
    assert (SIGN / "models/model.onnx").stat().st_size < 16_000_000     # 가중치를 16비트로 저장한 모델 (scripts/model/shrink_sign_model.py)
    assert "mirror: true" in app and "class Handedness" in app           # 왼손잡이 대응


def test_service_worker_covers_boot_files():
    """오프라인 저장(web/sw.js)이 SOS 는 저장하지 않고, 답·동작·파일 목록을 다루는지."""
    sw = (ROOT / "web/sw.js").read_text(encoding="utf-8")
    assert '"/sos/"' in sw and "offline/manifest" in sw and "/motions" in sw and "/query" in sw
    boot = (ROOT / "frontend/src/boot.js").read_text(encoding="utf-8")       # 화면(React) 첫 로딩에서 등록·미리 저장
    assert 'register("./sw.js")' in boot and '"precache"' in boot


def test_react_build_is_committed():
    """화면은 React(frontend/)로 만들고 빌드 결과(web/index.html · web/app/)를 함께 올림: 빌드한 파일이 있고 예전 모듈·요소를 그대로 씀."""
    import re
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    js = re.findall(r'src="\./(app/[^"]+\.js)"', html)
    css = re.findall(r'href="\./(app/[^"]+\.css)"', html)
    assert js and css and all((ROOT / "web" / f).exists() for f in js + css)
    assert '<div id="root"></div>' in html and 'type="importmap"' in html and "./sign/popup.css" in html
    assert html.index('type="importmap"') < html.index('type="module"')               # three.js 경로가 모듈보다 먼저
    src = (ROOT / "frontend/src/App.jsx").read_text(encoding="utf-8")
    for el in ['id="q"', 'id="form"', 'id="qrow"', 'id="camBtn"', 'id="sosBtn"', 'id="panel"', 'id="sosPanel"', 'id="sosMap"',
               'id="sosInfo"', 'id="video"', 'id="overlay"', 'id="words"', 'id="suggest"', 'id="examples"', 'id="av"', 'id="stage"']:
        assert el in src, el                                                          # sign/app.js · sos.js · avatar.js 가 찾는 요소
