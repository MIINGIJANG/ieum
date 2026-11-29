"""수어 동작이 없어 회색(또는 지문자)으로 나온 단어 기록 → 다음에 어떤 수어를 추가할지 근거.

    {"missing": {"글로스": {"count": 횟수, "last": "2026-10-27T08:00:00", "examples": ["그 단어가 나온 문장", ...]}},
     "substitutes": {"글로스": {"used": ["대신 보여준 수어", ...], "count", "last", "examples"}}}   ← 대체 표현으로 보여준 단어 (검수용)
- 파일: KSL_MISSING_LOG (기본 data/logs/missing_glosses.json). 서버가 다시 시작해도 이어서 셈
  (Hugging Face Space 는 재시작하면 파일이 지워짐 → 오래 모으려면 /missing 결과를 내려받아 두기)
- 같은 문장은 예시에 한 번만, 예시는 단어마다 최근 3개
"""
import contextlib
import json
import os
import threading
import time
from pathlib import Path

MAX_EXAMPLES = 3


class MissingLog:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("KSL_MISSING_LOG", "data/logs/missing_glosses.json"))
        self._lock = threading.Lock()
        self.version = 0                          # 저장할 때마다 +1 (ksl/logsync.py 가 바뀐 것만 올림)
        self._cap = threading.local()             # capture(): 미리 만든 답(예시 질문)은 기록하지 않고 모아 둠
        try:
            obj = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            obj = {}
        if isinstance(obj.get("missing"), dict):
            self.data, self.subs = obj["missing"], obj.get("substitutes", {})
        else:                                     # 예전 형식: 글로스 → 기록
            self.data, self.subs = obj, {}

    @staticmethod
    def _bump(store, g, now, text, extra=None):
        e = store.setdefault(g, {"count": 0, "last": now, "examples": []})
        e["count"] += 1
        e["last"] = now
        if extra:
            e.update(extra)
        if text and text not in e["examples"]:
            e["examples"] = (e["examples"] + [text])[-MAX_EXAMPLES:]

    @contextlib.contextmanager
    def capture(self):
        """이 안에서 생긴 기록은 파일에 쓰지 않고 목록으로 돌려줌 → 나중에 실제로 물어보면 replay(목록)."""
        calls = []
        prev = getattr(self._cap, "calls", None)
        self._cap.calls = calls
        try:
            yield calls
        finally:
            self._cap.calls = prev

    def replay(self, calls):
        for name, args in calls:
            getattr(self, name)(*args)

    def _captured(self, name, args):
        calls = getattr(self._cap, "calls", None)
        if calls is None:
            return False
        calls.append((name, args))
        return True

    def record(self, glosses, texts=None):
        """glosses: 동작이 없는 글로스들, texts: 같은 순서로 그 글로스가 나온 문장 (없으면 None)."""
        if not glosses or self._captured("record", (list(glosses), list(texts) if texts else None)):
            return
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        with self._lock:
            for i, g in enumerate(glosses):
                self._bump(self.data, g, now, texts[i] if texts and i < len(texts) else None)
            self._save()

    def record_sub(self, gloss, used, text=None):
        """대체 표현으로 보여준 단어: gloss 대신 used(글로스 목록)를 보여줌."""
        if self._captured("record_sub", (gloss, list(used), text)):
            return
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        with self._lock:
            self._bump(self.subs, gloss, now, text, {"used": list(used)})
            self._save()

    def snapshot(self):
        """지금 기록 전체 (JSON 글자)."""
        with self._lock:
            return json.dumps({"missing": self.data, "substitutes": self.subs}, ensure_ascii=False, indent=1)

    def merge(self, obj):
        """다른 곳(예전 서버)에 저장해 둔 기록을 합침: 단어마다 횟수는 큰 쪽, 예시는 합쳐서 최근 3개."""
        if not isinstance(obj, dict) or not isinstance(obj.get("missing"), dict):
            return
        with self._lock:
            for mine, theirs in ((self.data, obj["missing"]), (self.subs, obj.get("substitutes") or {})):
                for g, e in theirs.items():
                    m = mine.get(g)
                    if m is None:
                        mine[g] = e
                        continue
                    m["count"] = max(m["count"], e.get("count", 0))
                    m["last"] = max(m.get("last", ""), e.get("last", ""))
                    ex = [x for x in e.get("examples", []) if x not in m["examples"]] + m["examples"]
                    m["examples"] = ex[-MAX_EXAMPLES:]
            self._save()

    def _save(self):
        self.version += 1
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"missing": self.data, "substitutes": self.subs}, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            pass                                  # 쓸 수 없는 곳(읽기 전용)이면 메모리에만

    def prune(self, has_sign):
        """지금은 수어로 나오는 단어(동작 추가·단어표 연결)를 기록에서 지움. has_sign(글로스) → True 면 지움. 지운 글로스 목록."""
        with self._lock:
            gone = [g for store in (self.data, self.subs) for g in list(store) if has_sign(g)]
            for store in (self.data, self.subs):
                for g in gone:
                    store.pop(g, None)
            if gone:
                self._save()
        return gone

    def prune_examples(self, ok):
        """지금 방식으로는 나오지 않는 예시 문장(표 조각·조항 번호·글로스 나열 등)을 지움. ok(문장) → False 면 지움.
        예시가 하나도 남지 않은 단어는 기록에서도 지움 (예전 방식에서만 나오던 단어). 지운 글로스 목록."""
        gone = []
        with self._lock:
            changed = False
            for store in (self.data, self.subs):
                for g in list(store):
                    ex = store[g].get("examples") or []
                    keep = [x for x in ex if ok(x)]
                    if len(keep) != len(ex):
                        changed = True
                        if keep:
                            store[g]["examples"] = keep
                        else:
                            store.pop(g); gone.append(g)
            if changed:
                self._save()
        return gone

    def top(self, n=100, subs=False):
        with self._lock:
            items = sorted((self.subs if subs else self.data).items(), key=lambda kv: (-kv[1]["count"], kv[0]))
        return [{"gloss": g, **v} for g, v in items[:n]]
