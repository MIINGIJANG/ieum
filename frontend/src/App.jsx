// 이음 화면 (React). 모양·동작은 예전 web/index.html 과 같음.
// 첫 화면(제목·입력창·SOS·예시 질문) → 질문을 보내면 입력창이 위로 올라가고 결과(아바타·단어 블록·답변·출처)가 아래에서 올라옴.
// 카메라 수어 입력(web/sign/app.js)·SOS(web/sos.js)·아바타(web/avatar.js)는 예전 파일을 그대로 불러다 쓰므로,
// 그 파일들이 찾는 화면 요소(id)는 예전과 똑같이 둠.
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { answers, fetchExamples, fetchWords, preloadPages, prefetchAnswer, query, warmServer } from "./api.js";
import { bootSteps, loadExternal, offlinePrecache, signals } from "./boot.js";
import { SHOW, currentShown, markAsked, setPool, visibleExamples } from "./examples.js";
import { state as player, loadPlayback, play, stop } from "./player.js";
import { Answer, Controls, Glosses, Sources, buildItems } from "./Results.jsx";
import { SR, fitPlaceholder, makeVoice, touch } from "./voice.js";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { ModeSwitch } from "@/components/ui/mode-switch";
import { ArrowIcon, CameraIcon, MicIcon } from "./icons.jsx";
import { TranslatePane } from "./Translate.jsx";
import { balanceRows } from "./layout.js";

const $ = (id) => document.getElementById(id);
let answersDone;                                // 예시 질문 답 미리 받기가 끝나면 null (그 뒤로 새로 보이는 예시는 그때그때 받음)
const answersReady = new Promise((r) => { answersDone = r; });


// 로딩 화면 제목을 첫 화면 제목과 같은 높이에
function placeBoot() {
  const inn = $("bootIn"), h = document.querySelector(".hero h1");
  if (inn && h) { inn.style.top = `${h.getBoundingClientRect().top}px`; inn.classList.add("placed"); }
}

// 첫 화면 → 결과 화면: 입력창은 제자리에서 위로 미끄러지고(FLIP), 결과는 아래에서 올라옴
function showResults() {
  if (document.body.classList.contains("result")) return;
  // 입력창과 예시 질문은 함께 제자리에서 위로 미끄러지고(FLIP), 입력창 위 안내는 서서히 나타남
  const moving = [$("qrow"), $("examples")];
  const y0 = moving.map((el) => el.getBoundingClientRect().top);
  document.body.classList.replace("landing", "result");
  const ease = { duration: 550, easing: "cubic-bezier(.2,.8,.2,1)" };
  moving.forEach((el, i) => {
    const dy = y0[i] - el.getBoundingClientRect().top;
    el.animate([{ transform: `translateY(${dy}px)` }, { transform: "none" }], ease);
  });
  // 안내 문구·아바타: 아래 40px에서 올라오며 서서히 나타남 (입력창·예시 질문보다 0.1초 늦게)
  for (const el of [document.querySelector(".notice"), $("av")])
    el.animate([{ transform: "translateY(40px)", opacity: 0 }, { transform: "none", opacity: 1 }], { ...ease, delay: 100, fill: "backwards" });
}

function Boot({ show, progress }) {
  if (!show) return null;
  return (
    <div className="boot" id="boot" role="status" aria-live="polite">
      <div className="in" id="bootIn">
        <h1>이음</h1>
        <Progress value={progress} aria-label="첫 로딩 진행률" />
        <p id="bootMsg">아바타를 준비하는 중…</p>
      </div>
    </div>
  );
}

const TEAM = ["김은학", "김주형", "이서영", "장민기", "정지혜"].sort((a, b) => a.localeCompare(b, "ko"));   // 화면 맨 아래 가운데, 가나다 순

export default function App() {
  const [booting, setBooting] = useState(true);
  const [bootProgress, setBootProgress] = useState(0);   // 첫 로딩 막대 (0~100)
  const [examples, setExamples] = useState(() => visibleExamples());
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  // 모드: 채팅(지금의 산업안전 질문) · 번역(말·글 ↔ 수어, 아직 내용 없음). body 의 data-mode 로도 알림
  const [mode, setMode] = useState("chat");
  const qRef = useRef(null), olRef = useRef(null), voice = useRef(null);
  const items = useRef([]);
  if (data && data.mode !== "none" && items.current.data !== data) { items.current = buildItems(data); items.current.data = data; }
  const shownItems = data && data.mode !== "none" ? items.current : [];

  // 예시 질문 다시 그리기 (지금 보이는 것 중 숨길 것만 바꿈). 로딩 뒤 새로 보이는 예시는 그때 답을 미리 받아 둠
  const renderExamples = () => {
    const list = visibleExamples();
    if (answersDone === null) list.forEach((e) => prefetchAnswer(e.question).catch(() => {}));
    flushSync(() => setExamples([...list]));
  };

  // SOS 팝업이 떠 있는 동안은 질문 보내기·마이크를 막음 (SOS 는 SOS 버튼으로만 닫힘)
  const sosOpen = () => !!window.__sos?.isOpen?.();
  // 모드 화면 전환: 이전 모드의 화면(data-pane, 안의 팝업까지 전부)은 0.3초 동안 흐려지며 함께 내려가고, 다음 모드의 화면은 그대로 올라옴.
  //  곡선은 모드 전환 블럭과 같음. 도중에 다시 바꾸면 지금 상태에서 그대로 반대로 (CSS 전환이라 이어서 되돌아감)
  //  다 닫힌 요소는 자리도 비움(display: none) → 다시 열 때는 자리를 먼저 돌려놓고 열림
  const avMove = useRef(0);
  // 팀원 이름: 늘 페이지 맨 아래(바닥에서 12px). 팝업이 페이지를 늘리고 줄이는 동안에도 매 프레임 따라감 (휴대폰 시트는 화면에 붙어 있어 제외)
  const teamRef = useRef(null);
  useEffect(() => {
    let raf = 0, last = "";
    const tick = () => {
      raf = requestAnimationFrame(tick);
      const el = teamRef.current, app = document.querySelector(".app");
      if (!el || !app) return;
      // 페이지 끝 = 내용·팝업 끝(+ 이름 자리 40px)과 팝업이 늘려 둔 페이지 길이(min-height) 중 큰 쪽.
      //  팝업이 닫히는 중이면 늘려 둔 길이는 지금 화면 아래 끝까지만 (화면이 원래 자리로 올라가는 동안 이름도 같이 따라옴)
      let end = app.getBoundingClientRect().bottom + scrollY + 40;
      for (const p of document.querySelectorAll("#panel, #sosPanel")) {
        if (p.hidden || p.classList.contains("embedded") || getComputedStyle(p).position === "fixed") continue;
        end = Math.max(end, p.getBoundingClientRect().bottom + scrollY + 40);
      }
      const de = document.documentElement, body = document.body;
      let minH = body.dataset.mode === "translate" ? 0 : Math.max(parseFloat(de.style.minHeight) || 0, parseFloat(body.style.minHeight) || 0);
      const closing = (body.classList.contains("sign-open") && !window.__sign?.isOpen?.()) || (body.classList.contains("sos-open") && !window.__sos?.isOpen?.());
      if (closing) minH = Math.min(minH, scrollY + innerHeight);
      end = Math.max(end, minH);
      const top = `max(${Math.ceil(end - 28)}px, calc(100svh - 28px - env(safe-area-inset-bottom)))`;
      if (top !== last) { el.style.top = top; last = top; }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);
  const paneTimer = useRef(0);
  useLayoutEffect(() => {
    const panes = [...document.querySelectorAll(".app > [data-pane]")];
    document.body.classList.add("mode-anim");
    clearTimeout(paneTimer.current);
    // 끝맺음: 실제로 다 닫히거나 열린 순간(투명도 전환 끝)에. 화면 갱신이 늦어져도(카메라 인식 중 등) 도중에 끊기지 않게.
    //  전환 끝 신호가 안 오는 경우(이미 그 상태였음 등)를 위해 넉넉한 시간 뒤에도 한 번
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      for (const el of panes) { el.removeEventListener("transitionend", onEnd); if (el.dataset.pane !== mode) el.dataset.state = "gone"; }
      document.body.classList.remove("mode-anim");
      if (mode === "chat") dispatchEvent(new Event("resize"));   // 다 올라온 뒤 팝업 자리 등을 다시 맞춤 (올라오는 도중에 재면 12px 아래에 남음)
    };
    const onEnd = (e) => { if (e.target === e.currentTarget && e.propertyName === "opacity") finish(); };
    for (const el of panes) {
      el.addEventListener("transitionend", onEnd);
      if (el.dataset.pane === mode) {
        if (el.dataset.state === "gone") { el.dataset.state = "off"; el.getBoundingClientRect(); }   // 자리 돌려놓기 → 다음 줄에서 열림
        delete el.dataset.state;
      } else if (el.dataset.state !== "gone") el.dataset.state = "off";
    }
    paneTimer.current = setTimeout(finish, 1000);
    return () => { done = true; clearTimeout(paneTimer.current); panes.forEach((el) => el.removeEventListener("transitionend", onEnd)); };
  }, [mode]);
  useLayoutEffect(() => {
    document.body.dataset.mode = mode;
    // 화면을 잠깐 내려 두는 것처럼: 채팅 쪽 상태(카메라·SOS 팝업, 답변 등)는 건드리지 않고 그대로 두었다가 돌아오면 그대로 보임
    // 아바타는 탭마다 따로: 채팅은 작업복 아바타, 번역은 평상복 아바타(처음 번역 탭을 열 때 불러옴). 재생은 window.avatar 로
    stop();
    // 아바타는 하나만 (휴대폰 메모리: 두 개를 띄우면 브라우저가 페이지를 다시 불러옴). 이전 화면이 닫힌 뒤(0.3초) 캔버스를 이 탭 무대로 옮김
    window.avatar = window.__chatAvatar || null;
    clearTimeout(avMove.current);
    avMove.current = setTimeout(() => {
      const av = document.getElementById("av");
      const to = document.querySelector(mode === "translate" ? ".translate .tstage" : "#stage");
      if (av && to && av.parentNode !== to) to.prepend(av);
      if (window.__chatAvatar) to?.classList.add("three");
    }, 300);
    if (mode === "chat") { if (data && data.mode !== "none") loadPlayback(data, items.current); else loadPlayback(null, []); }
    // 다시 보일 때: 숨겨 둔 동안 못 잰 폭(단어 블록 줄 맞추기·안내 문구 크기)만 바로 다시 잼.
    //  팝업 자리는 여기서 재지 않음 (아직 12px 내려간 상태라 그 자리에 붙었다가 끝에 튐) → 다 올라온 뒤 finish 에서
    if (mode === "chat") { fitPlaceholder(qRef.current); balanceRows(olRef.current); }
  }, [mode]);

  async function run() {
    const q = qRef.current.value.trim();
    if (!q) { qRef.current.focus(); return; }
    qRef.current.blur();                        // 질문을 보내면 입력창 커서를 끔 (휴대폰은 키보드도 내려가 결과가 가려지지 않게)
    setBusy(true);
    try {
      const d = await query(q);
      markAsked(q, d.topic);                     // 한 질문(과 같은 주제)은 예시에서 빼기
      renderExamples();
      showResults();
      flushSync(() => setData(d));
    } catch (err) {
      if (navigator.onLine) window.clientLog("query", err);
      console.error("질문 처리 실패", err);   // 화면에는 오류 문구를 띄우지 않음 (지금 화면 그대로, 다시 보내면 됨)
    } finally {
      setBusy(false);
    }
  }

  // 결과가 그려진 뒤: 단어 블록 줄 맞추기, 단어 동작 미리 받기, 재생 (아바타가 아직이면 준비되는 대로)
  useLayoutEffect(() => {
    if (!data) return;
    player.data = data;
    if (data.mode === "none") { player.motion = null; player.items = []; stop(); return; }
    const its = items.current;
    its.forEach((it) => { if (it.cont) it.li = its[it.owner].li; });
    player.motion = data.motion; player.items = its;
    const ol = olRef.current;
    balanceRows(ol); const t1 = setTimeout(() => balanceRows(ol), 400);   // 결과가 다 그려진 뒤 한 번 더
    const t2 = setTimeout(() => fetchWords(its.filter((it) => !it.cont && it.seg && it.seg.has_motion).map((it) => it.seg.gloss || it.gloss)), 300);   // 단어 다시 보기용 동작 미리 받기
    // 결과가 다 올라온 뒤 재생 (아바타가 아직이면 준비되는 대로)
    let t3 = 0;
    const start = () => { t3 = setTimeout(play, 650); };
    if (window.avatar) start(); else addEventListener("avatar-ready", start, { once: true });
    return () => { clearTimeout(t1); clearTimeout(t2); removeEventListener("avatar-ready", start); };
  }, [data]);

  // 처음 한 번: 음성 입력·화면 맞추기·첫 로딩·예전 모듈(아바타·카메라·SOS) 불러오기
  //  (화면에 처음 그려지기 전에: 로딩 화면 제목 위치를 잡은 뒤에 보이게 → 예전처럼 제목이 튀지 않음)
  useLayoutEffect(() => {
    const q = qRef.current;
    // 음성 입력
    voice.current = makeVoice({ q: () => q, form: () => $("form"), mic: () => $("mic"), wave: () => $("wave") });
    const onResize = () => { fitPlaceholder(q); placeBoot(); balanceRows(olRef.current); };
    addEventListener("resize", onResize);
    document.fonts?.ready.then(() => { fitPlaceholder(q); placeBoot(); balanceRows(olRef.current); });   // 글꼴이 늦게 로드되면 폭이 바뀌므로 다시 맞춤
    fitPlaceholder(q);
    // 카메라 수어 팝업이 뜨기 시작하면 듣기를 그 순간 끔. (팝업이 떠 있을 때 마이크를 누르면 팝업 닫기와 듣기가 같은 클릭에서 같이 시작: sign/app.js)
    const onSignOpen = () => { if (voice.current.isListening()) voice.current.endListening(); };
    addEventListener("sign-open", onSignOpen);
    // 듣는 중에 카메라·SOS 버튼을 누르면 그 순간 듣기를 끄고 지금까지 들은 글자는 버림 (입력창 비움). 그다음 팝업이 열림
    const stopVoice = () => { if (voice.current.isListening()) { voice.current.endListening(); q.value = ""; voice.current.updateGo(); } };
    for (const id of ["camBtn", "sosBtn"]) $(id).addEventListener("click", stopVoice, true);

    // ---------- 첫 로딩 ----------
    const boot = bootSteps(setBootProgress);
    const { avatarReady, cameraReady, sosReady } = signals();
    preloadPages();
    const warm = warmServer();
    const examplesReady = fetchExamples();
    const bootAll = Promise.all([
      boot.add("avatar", avatarReady),
      boot.add("server", Promise.race([warm, new Promise((r) => setTimeout(r, 15000))])),   // 서버 준비는 15초까지만 기다림
      boot.add("examples", examplesReady),
      boot.add("fonts", Promise.race([document.fonts ? document.fonts.ready : null, new Promise((r) => setTimeout(r, 3000))])),  // 글꼴은 3초까지만 기다림
      boot.add("answers", Promise.race([answersReady, new Promise((r) => setTimeout(r, 20000))])),   // 예시 질문 답은 20초까지만 기다림
      boot.add("camera", cameraReady),
      boot.add("sos", Promise.race([sosReady, new Promise((r) => setTimeout(r, 8000))])),    // 지도 불러오기, 8초까지만
      // 카메라: 모델 받기·엔진 시작·첫 계산까지 끝까지 기다림 (처음 한 번 약 30MB, 다음부터는 저장해 둔 것) → 사용 중 기다림 없음
    ]);
    // 너무 오래 걸리면(아주 느린 망) 3분 뒤에는 그냥 시작 (남은 준비는 뒤에서 계속)
    Promise.race([bootAll, new Promise((r) => setTimeout(r, 180000))]).then(() => {
      // 오프라인 모드: 나머지 예시 질문 답도 뒤에서 천천히 받아 둠 → 인터넷이 끊겨도 예시 질문은 답이 나옴 (web/sw.js 가 저장)
      examplesReady.then((list) => list.forEach((e, i) => setTimeout(() => prefetchAnswer(e.question).catch(() => {}), 3000 + 800 * i)));
      offlinePrecache();
      window.clientLog("boot", { ...window.bootTimes, total: Math.round(performance.now()) });
      flushSync(() => setBooting(false));          // 바로 사라짐 (페이드 없음)
      window.toTop();
      // 로딩 화면이 사라지면 입력창(과 예시 질문)이 아래에서 올라옴. 제목 '이음'은 제자리
      [$("qrow"), $("examples")].forEach((x, i) =>
        x.animate([{ transform: "translateY(40px)", opacity: 0 }, { transform: "none", opacity: 1 }],
                  { duration: 550, delay: i * 100, easing: "cubic-bezier(.2,.8,.2,1)", fill: "backwards" }));
    });
    placeBoot();   // 예시 질문까지 그려진 첫 화면 기준으로 로딩 제목 위치를 잡고 보이게
    examplesReady.then((list) => {
      if (list.length) { setPool(list); renderExamples(); }
      placeBoot();
    }).catch(() => {}).then(() => {
      // 로딩 화면에서: 지금 보이는 예시 질문의 답을 미리 받아 둠
      Promise.all(currentShown().map((e) => prefetchAnswer(e.question).catch(() => {}))).then(() => { answersDone(); answersDone = null; });
    });
    // 예전 모듈: 아바타 → 카메라 수어 입력 → SOS (화면 요소가 다 그려진 뒤)
    loadExternal($("av"), $("stage"));
    return () => { removeEventListener("resize", onResize); removeEventListener("sign-open", onSignOpen); };
  }, []);

  const pad = Math.max(0, SHOW - examples.length);
  return (
    <>
      <Boot show={booting} progress={bootProgress} />
      <main className="app">
        <ModeSwitch className="mode-switch" aria-label="모드" value={mode} onChange={setMode}
                    options={[{ value: "chat", label: "채팅" }, { value: "translate", label: "번역" }]} />
        <section className="hero" aria-label="검색" data-pane="chat">
          <h1>이음</h1>
          <p className="notice">일부 단어의 수어 동작만 준비되어 있습니다.</p>
          {/* 입력창 + SOS 버튼: 둘을 합친 덩어리가 예전 입력창 폭(640px)이고 가운데 */}
          <div className="qrow" id="qrow">
            <form className="query" id="form" onSubmit={(e) => { e.preventDefault(); if (!sosOpen()) run(); }}>  {/* 키보드 Enter: 늘 보내기 (SOS 팝업 중 제외) */}
              <Input id="q" name="q" ref={qRef} autoComplete="off" spellCheck="false" autoCorrect="off" autoCapitalize="off"
                     placeholder="어떤 도움을 드릴까요?" aria-label="질문 또는 문장 입력" />
              <div className="tools">
                <canvas id="wave" aria-hidden="true" />
                <Button variant="ghost" size="icon" id="go" aria-label="수어로 보기" disabled={busy}
                        onClick={() => { if (sosOpen()) return; if (voice.current?.isListening()) voice.current.endListening(); run(); }}><ArrowIcon /></Button>
                <Button variant="ghost" size="icon" id="mic" aria-label="음성으로 질문하기" hidden={!SR}
                        onClick={() => { if (!sosOpen()) voice.current.listen(); }}><MicIcon /></Button>
                <Button variant="ghost" size="icon" id="camBtn" aria-label="카메라로 수어 입력"><CameraIcon /></Button>
              </div>
            </form>
            <Button variant="sos" size="sos" id="sosBtn" className="sos" aria-label="가장 가까운 응급실 찾기">SOS</Button>
          </div>
          {/* 카메라 수어 입력 팝업 (모양 sign/popup.css, 동작 sign/app.js) */}
          <div className="panel" id="panel" hidden>
            <p className="notice">수어를 표현해 주세요.</p>
            <section className="cam">
              <video id="video" playsInline muted />
              <canvas id="overlay" />
            </section>
            <div id="wordsWrap" hidden>
              <p className="notice">표현하신 단어를 클릭해 주세요.</p>
              <section className="box"><div id="words" /></section>
            </div>
            <div id="suggest" />
          </div>
          {/* SOS 팝업: 지도(위) + 가장 가까운 응급실 정보(아래). 모양은 카메라 팝업과 같음 (sign/popup.css), 동작 sos.js */}
          <div className="panel" id="sosPanel" hidden>
            <section className="map" id="sosMap" aria-label="응급실까지 경로 지도" />
            <div id="sosInfo" aria-live="polite" hidden />   {/* 1순위·2순위 응급실 칸 (누르면 지도 경로가 그 병원으로) */}
          </div>
          <div className="examples" id="examples">
            {examples.map((e) => (
              <Button key={e.question} size="pill" onClick={() => { qRef.current.value = e.question; if (!touch) qRef.current.focus(); }}>{e.question}</Button>   // 입력창에만 넣고, 화살표를 눌러야 넘어감 (휴대폰은 키보드 안 올림)
            ))}
            {/* 보여줄 예시가 모자라도(모두 물어봄) 그 자리는 그대로 비워 둠 → 아래 아바타·결과가 위로 툭 올라가지 않게 */}
            {Array.from({ length: pad }, (_, i) => (
              <Button key={`pad${i}`} size="pill" tabIndex={-1} aria-hidden="true" style={{ visibility: "hidden" }}>{" "}</Button>
            ))}
          </div>
        </section>

        <div className="results" id="results" data-pane="chat"
             onAnimationEnd={(e) => { if (e.target === e.currentTarget && e.animationName === "rise") e.currentTarget.dataset.risen = "1"; }}>
          <section className="stage-wrap" aria-label="수어 재생">
            <div className="stage" id="stage">
              <canvas id="av" aria-label="수어 아바타" />
              <span className="loading" id="loading" />
            </div>
            <Glosses items={shownItems} olRef={olRef} />
            <Controls data={data} />
          </section>
          <div className="info">
            <Answer data={data} />
            <Sources data={data} />
          </div>
        </div>
        {/* 번역 모드 화면 (구성만). 처음엔 닫힌 채로 자리도 비워 둠 → 모드 전환이 열고 닫음 */}
        <TranslatePane data-pane="translate" data-state="gone" />
      </main>
      <footer className="team" ref={teamRef} aria-label="만든 사람">{TEAM.join(" | ")}</footer>
    </>
  );
}
