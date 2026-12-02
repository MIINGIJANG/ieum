"""서버 API: 켜지는지, 질문·문장·동작 응답 형식 (번역 모델 없이)."""
import importlib
import os

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client(index_path):
    os.environ.update(KSL_INDEX=str(index_path), KSL_CKPT="no-model.pt", KSL_NO_WARMUP="1")
    os.environ.pop("ANTHROPIC_API_KEY", None)
    import api
    importlib.reload(api)
    with TestClient(api.app) as c:
        yield c


def test_health(client):
    r = client.get("/health").json()
    assert r["ok"] and r["chunks"] > 50 and r["motion_glosses"] > 50


def test_query_ask(client):
    r = client.post("/query", json={"text": "보호구 보관할 때 온도랑 습도는?"}).json()
    assert r["mode"] == "ask" and r["sources"]
    seg = r["motion"]["segments"]
    assert len(seg) == sum(len(s["gloss"]) for s in r["sentences"])
    assert all("nms" in x for x in seg)
    assert r["motion"]["frames"]


def test_query_refuses_chitchat(client):
    assert client.post("/query", json={"text": "안녕하세요"}).json()["mode"] == "none"


def test_motion(client):
    r = client.post("/motion", json={"glosses": ["위험1", "없는단어"]}).json()
    assert r["frames"] and [s["has_motion"] for s in r["segments"]] == [True, False]   # 지문자는 기본 꺼짐 → 회색


def test_missing(client):
    client.post("/query", json={"text": "방독마스크 정화통은 언제 교체해야 하나요?"})
    r = client.get("/missing").json()
    assert r["total_words"] > 0 and r["items"] and r["items"][0]["count"] >= 1
    assert all("gloss" in x and "examples" in x for x in r["items"])


def test_utf8_header(client):
    assert "charset=utf-8" in client.get("/health").headers["content-type"]


def test_query_prefetch_cache(client):
    q = "보안경은 언제 써야 해요?"
    before = client.get("/missing").json()["total_count"]
    a = client.post("/query", json={"text": q, "prefetch": True}).json()     # 미리 받기: 기록 안 함
    assert client.get("/missing").json()["total_count"] == before
    assert client.post("/query", json={"text": q, "seen": True}).json() == {"ok": True}   # 보였을 때: 기록만
    b = client.post("/query", json={"text": q}).json()                        # 같은 질문은 캐시
    assert a == b


def test_motions_batch(client):
    r = client.post("/motions", json={"glosses": ["위험1", "위험1", "없는단어"]}).json()
    assert set(r) == {"위험1", "없는단어"}                                  # 같은 단어는 한 번
    assert r["위험1"]["frames"] and r["위험1"]["segments"][0]["has_motion"]
    assert not r["없는단어"]["segments"][0]["has_motion"]


def test_blocks_check(client):
    r = client.get("/blocks_check").json()
    assert r["total"] == len(r["rows"]) > 0 and all("problems" in x and "blocks" in x for x in r["rows"])


def test_sos_not_configured(client, monkeypatch):
    monkeypatch.delenv("DATA_GO_KR_KEY", raising=False)
    assert client.get("/sos/nearest", params={"lat": 35.8, "lng": 128.5}).status_code == 503
    assert client.get("/sos/config").json()["er"] is False
    st = client.get("/sos/status").json()
    assert st["failed"] >= 1 and st["recent_errors"][0]["stage"] == "config"


def test_web_files_precompressed(client):
    """웹 파일은 미리 압축해 둔 것을 보내고, 바뀌지 않았으면 304 (ksl/webfiles.py)."""
    import gzip
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "web/sign/core.js").read_bytes()
    r = client.get("/sign/core.js", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["content-encoding"] == "gzip" and r.headers["cache-control"] == "no-cache"
    assert r.content == src and int(r.headers["content-length"]) < len(src)            # 클라이언트가 풀어 준 내용 = 원본
    again = client.get("/sign/core.js", headers={"Accept-Encoding": "gzip", "If-None-Match": r.headers["etag"]})
    assert again.status_code == 304
    plain = client.get("/sign/core.js", headers={"Accept-Encoding": "identity"})        # 압축을 못 받는 클라이언트는 원본
    assert plain.status_code == 200 and "content-encoding" not in plain.headers and plain.content == src
    png = client.get("/favicon-32.png", headers={"Accept-Encoding": "gzip"})            # 이미 압축된 형식은 그대로
    assert png.status_code == 200 and "content-encoding" not in png.headers and png.headers["cache-control"] == "no-cache"
    assert gzip.decompress(gzip.compress(src)) == src
    assert client.get("/", headers={"Accept-Encoding": "gzip"}).headers["content-type"].startswith("text/html")


def test_offline_manifest(client):
    """오프라인 저장용 파일 목록: 파일마다 해시, 미리 저장할 목록에서 점검 페이지·안 쓰는 모델은 뺌."""
    m = client.get("/offline/manifest")
    assert m.headers["cache-control"] == "no-store"
    m = m.json()
    files, pre = m["files"], set(m["precache"])
    assert files["/"] == files["/index.html"] and len(m["version"]) == 12
    for need in ["/", "/sos.js", "/sign/app.js", "/sign/core.js", "/sign/popup.css", "/sign/models/model.onnx", "/sign/models/hand_landmarker.task",
                 "/sign/lib/ort/ort-wasm-simd-threaded.wasm", "/models/avatar.glb", "/vendor/three/three.module.js"]:
        assert need in pre, need
    for skip in ["/sign/models/holistic_landmarker.task", "/models/avatar.vrm", "/blocks.html", "/sign/eval.html"]:
        assert skip in files and skip not in pre, skip
    assert all(u in files for u in pre)


def test_client_log_keeps_no_personal_info(client):
    """화면 쪽 기록: 건수·시간만, 기기는 큰 분류만, 주소 뒤 ?… 는 지움."""
    ua = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"}
    assert client.post("/client/log", json={"kind": "boot", "times": {"total": 4200, "camera": 3000, "x": 1}}, headers=ua).status_code == 204
    assert client.post("/client/log", json={"kind": "error", "msg": "fail https://a.b/c?lat=35.1&key=SECRET", "where": "app.js:1"}, headers=ua).status_code == 204
    assert client.post("/client/log", content=b"not json").status_code == 204
    assert client.post("/client/log", json={"kind": "모르는것", "msg": "x"}).status_code == 204
    st = client.get("/client/status").json()
    assert st["boot"]["아이폰 Safari"]["total"]["median_ms"] == 4200 and "x" not in st["boot"]["아이폰 Safari"]
    assert {"kind": "error", "device": "아이폰 Safari", "count": 1} in st["errors"]
    dump = str(st)
    assert "SECRET" not in dump and "35.1" not in dump and "iPhone OS" not in dump


def test_web_manifest(client):
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200 and "manifest+json" in m.headers["content-type"]
    for icon in m.json()["icons"]:
        assert client.get("/" + icon["src"].lstrip("./")).status_code == 200
    assert 'rel="manifest"' in client.get("/").text


def test_guard_limits_and_budget(monkeypatch):
    """남용 막기: 같은 곳에서 1분에 N번까지, Claude 하루 한도."""
    from ksl import guard
    assert all(guard.allow("t", "a", 3) for _ in range(3)) and not guard.allow("t", "a", 3)
    assert guard.allow("t", "b", 3)                                   # 다른 곳은 따로 셈
    monkeypatch.setenv("LLM_DAILY_MAX", "2")
    monkeypatch.setitem(guard._day, "date", None)
    assert guard.llm_budget() and guard.llm_budget() and not guard.llm_budget()
    assert not guard.llm_budget(spend=False)
    monkeypatch.setenv("LLM_DAILY_MAX", "100")
    with guard.no_llm():                                             # 한도를 넘은 곳의 요청: Claude 를 쓰지 않음
        assert not guard.llm_budget()
    assert guard.llm_budget()


def test_over_limit_still_answers(client, monkeypatch):
    """한도를 넘어도 거절하지 않고 비용 없는 방식으로 답함."""
    from ksl import guard
    monkeypatch.setattr(guard, "allow", lambda *a, **k: False)
    r = client.post("/query", json={"text": "귀마개 1종은 어떤 것인가요?"})
    assert r.status_code == 200 and r.json()["mode"] == "ask" and r.json()["answer_mode"] != "llm"
    assert client.post("/ask", json={"question": "정화통은 언제 교체해요?"}).status_code == 200


def test_query_is_bounded(client):
    """아주 긴 입력·이상한 값도 그대로 처리되지 않게 (비용·부하)."""
    r = client.post("/query", json={"text": "정화통 " * 5000, "beam": 999})
    assert r.status_code == 200 and len(r.json().get("question", "")) <= 300
    assert client.get("/sos/nearest?lat=999&lng=0").status_code == 422


def test_missing_log_drops_words_that_now_have_signs(client):
    """동작을 넣었거나 단어표로 연결한 단어는 '수어 없는 단어' 기록에서 지움 (숫자 + 단위로 나뉘는 것 포함)."""
    import api
    log = api.pipe.missing
    log.data.update({"6개월": {"count": 5, "last": "", "examples": []}, "안면": {"count": 3, "last": "", "examples": []},
                     "핏테스트": {"count": 1, "last": "", "examples": []}})
    got = {x["gloss"] for x in client.get("/missing?n=500").json()["items"]}
    assert "핏테스트" in got and "6개월" not in got and "안면" not in got
    log.data.pop("핏테스트", None)


def test_query_refuses_noun_fragments(pipe):
    """질문도 문장도 아닌 이름씨 조각('보호구 착용')은 답하지 않음. 꾸밈말이 있는 질문형 조각은 그대로 답함."""
    for q in ["보호구 착용", "정화통", "보호구 착용 방법"]:
        assert pipe.query(q)["mode"] == "none", q
    assert pipe.query("시끄러운 작업장에서 쓰는 보호구")["mode"] == "ask"
    assert pipe.query("보호구는 어떻게 관리해요?")["mode"] == "ask"


def test_has_sign_counts_substitutes(pipe):
    """대체 표현으로 모두 동작이 나오는 말(정화통·중성·온수·제조자)은 '수어 없는 단어'에서 빠짐."""
    for g in ["정화통", "중성", "온수", "제조자"]:
        assert pipe.has_sign(g), g
    assert not pipe.has_sign("투명성")


def test_missing_log_drops_old_style_examples(pipe, tmp_path):
    """수어 없는 단어 기록: 지금 방식으로 나오지 않는 예시(글로스 나열·표 조각·조항)는 지우고, 예시가 다 빠진 단어도 지움."""
    from ksl.missing import MissingLog
    m = MissingLog(tmp_path / "m.json")
    m.record(["부딪히다"], ["조심 부딪히다"])
    m.record(["516조"], ["강렬한 소음작업 청력보호구 제516조 제1항 진동작업 방진장갑"])
    m.record(["투명성"], ["화학 세정제는 투명성에 영향을 줄 수 있으므로 제조자와 상의해야 합니다."])
    m.record(["투명성"], ["조심 투명성"])
    gone = m.prune_examples(pipe.sign_sentence_ok)
    assert set(gone) == {"부딪히다", "516조"}
    assert m.data["투명성"]["examples"] == ["화학 세정제는 투명성에 영향을 줄 수 있으므로 제조자와 상의해야 합니다."]


def test_translate(client):
    """번역 모드: 아무 문장이나 수어 단어·동작으로 (문서 검색 없이). 안전 문서 밖 문장도 답이 아니라 번역이라 그대로 나옴"""
    r = client.post("/translate", json={"text": "안전모를 착용하세요. 내일 병원에 가요."}).json()
    assert r["mode"] == "translate" and len(r["sentences"]) == 2
    assert all(s["gloss"] for s in r["sentences"]) and r["motion"] and r["motion"]["frames"]
    assert client.post("/translate", json={"text": "   "}).json()["sentences"] == []
