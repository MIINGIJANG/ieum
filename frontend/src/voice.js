// 음성 입력: 오른쪽 마이크를 누르면 한국어로 듣고 말한 내용을 입력창에 넣음 (확인 뒤 화살표로 보냄)
// 듣는 동안 마이크는 주황색, 왼쪽에 소리 파형이 오른쪽에서 왼쪽으로 흐름. 브라우저가 음성 인식을 못 하면 마이크 숨김
// (예전 web/index.html 의 같은 부분을 그대로 옮김. 화면 요소는 el() 로 받아 직접 다룸)
export const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
export const touch = matchMedia("(pointer: coarse)").matches;   // 휴대폰·태블릿: 입력창을 직접 누를 때만 키보드

// 안내 문구가 입력창에 다 들어가지 않으면(휴대폰) 들어갈 만큼만 글자를 줄임. 넓은 화면은 그대로
export function fitPlaceholder(q) {
  if (!q) return;
  const cs = getComputedStyle(q);
  const room = q.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
  const g = document.createElement("canvas").getContext("2d");
  g.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
  const need = g.measureText(q.placeholder).width, fs = parseFloat(cs.fontSize);
  if (room > 0 && need > room) q.style.setProperty("--phfs", `${Math.floor(fs * room / need * 10) / 10}px`);
  else q.style.removeProperty("--phfs");
}

// 파형: 마이크 소리 크기(PC) 또는 말소리 감지(휴대폰: 음성 인식과 마이크를 같이 열면 인식이 끊기는 기기가 있음)
function makeWave(cv, isListening) {
  const N = 10, levels = new Array(N).fill(0);
  let raf = 0, last = 0, stream = null, ctx = null, an = null, buf = null, speaking = false;
  function level() {
    if (an) {
      an.getByteTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += ((v - 128) / 128) ** 2;
      const rms = Math.sqrt(sum / buf.length);
      return Math.min(1, Math.max(0, (rms - 0.004) * 25) ** 0.6);   // 작은 말소리도 잘 보이게 (조용한 방 잡음은 빼고, 작은 소리를 키움)
    }
    return speaking ? 0.25 + Math.random() * 0.75 : Math.random() * 0.08;
  }
  function draw(t) {
    raf = requestAnimationFrame(draw);
    if (t - last < 70) return;                   // 70ms마다 한 칸씩 왼쪽으로
    last = t;
    levels.shift(); levels.push(level());
    const dpr = devicePixelRatio || 1, w = cv().clientWidth, h = cv().clientHeight;
    if (cv().width !== w * dpr) { cv().width = w * dpr; cv().height = h * dpr; }
    const g = cv().getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    g.fillStyle = getComputedStyle(cv()).color;
    const step = (w - 2.5) / (N - 1);            // 첫 막대는 왼쪽 끝, 마지막 막대는 오른쪽 끝
    levels.forEach((v, i) => {
      const bh = Math.max(2.5, v * 20);    // 조용하면 점, 소리가 나면 막대 (최대 높이는 아이콘 높이 정도)
      const x = i * step;
      g.globalAlpha = v < 0.1 ? 0.45 : 0.9;
      g.beginPath(); g.roundRect(x, (h - bh) / 2, 2.5, bh, 1.25); g.fill();
    });
  }
  function start() {
    levels.fill(0); speaking = false;
    // 소리 크기 재는 장치는 버튼을 누른 순간 만들어 둠: 나중에(누름 밖에서) 만들면 브라우저가 멈춰 둔 채로 시작해 파형이 안 움직임
    if (!touch && !ctx) { try { ctx = new (window.AudioContext || window.webkitAudioContext)(); ctx.resume?.().catch(() => {}); } catch { ctx = null; } }
    cancelAnimationFrame(raf); raf = requestAnimationFrame(draw);
  }
  // PC: 소리 크기 측정용 마이크는 음성 인식이 마이크를 먼저 잡은 뒤(onaudiostart)에 엶
  //   → 둘이 동시에 마이크를 열다가 인식 시작이 늦어지거나 첫 말이 잘리지 않게
  async function openMic() {
    if (touch || !navigator.mediaDevices || stream) return;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!isListening()) return stop();
      ctx ??= new (window.AudioContext || window.webkitAudioContext)();
      if (ctx.state === "suspended") ctx.resume().catch(() => {});
      an = ctx.createAnalyser(); an.fftSize = 512; buf = new Uint8Array(an.fftSize);
      ctx.createMediaStreamSource(stream).connect(an);
    } catch { an = null; }
  }
  function stop() {
    cancelAnimationFrame(raf); raf = 0;
    if (stream) stream.getTracks().forEach((t) => t.stop());
    if (ctx) ctx.close().catch(() => {});
    stream = ctx = an = null;
  }
  return { start, openMic, stop, speak: (v) => { speaking = v; } };
}

// el: { q, form, mic, wave } 화면 요소를 돌려주는 함수
export function makeVoice(el) {
  let rec = null, listening = false;
  let micOn = false;   // 마이크가 실제로 켜졌는지 (권한 창에서 허용해야 켜짐)
  const PH = el.q().placeholder;
  const wave = makeWave(el.wave, () => listening);
  function updateGo() {
    const on = listening && micOn;                     // 마이크가 실제로 켜진 뒤에만 듣는 중 표시 (권한 창이 떠 있는 동안은 그대로)
    el.form().classList.toggle("listening", on);
    el.mic().setAttribute("aria-label", on ? "듣기 멈추기" : "음성으로 질문하기");
    el.mic().setAttribute("aria-pressed", String(on));
    fitPlaceholder(el.q());   // 듣는 동안은 파형 자리만큼 입력창 안쪽이 좁아짐
  }
  // 듣기 끝내기: 브라우저가 끝을 알릴 때까지 기다리지 않고 바로 (지금까지 들린 글자는 입력창에 그대로)
  function endListening(r = rec) {
    if (r) { r.onresult = r.onend = r.onerror = r.onaudiostart = r.onspeechstart = r.onspeechend = null; try { r.abort(); } catch { /* 이미 끝남 */ } }
    if (r === rec) rec = null;
    listening = false; micOn = false; wave.stop(); updateGo();
  }
  function listen() {
    // 듣는 중이면 멈춤. 단, 아직 마이크가 켜지기 전(권한 창이 떠 있다가 Esc 등으로 그냥 닫힌 경우)이면 앞의 요청을 지우고 새로 물음
    if (listening && micOn) { endListening(); return; }
    if (listening) endListening();
    micOn = false;
    rec = new SR();
    const me = rec;
    rec.lang = "ko-KR"; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
    rec.onresult = (e) => {
      el.q().value = [...e.results].map((r) => r[0].transcript).join("").trim();
      if (e.results.length && e.results[e.results.length - 1].isFinal) endListening(me);   // 확정되면 바로 끝 (조용한 시간 안 기다림)
    };
    rec.onaudiostart = () => { micOn = true; updateGo(); wave.openMic(); };
    rec.onspeechstart = () => wave.speak(true);
    rec.onspeechend = () => wave.speak(false);
    rec.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") { endListening(me); return; }   // 거절: 안내 없이 바로 처음 상태로 (다시 누르면 다시 물음)
      const msg = e.error === "no-speech" ? "말씀이 들리지 않았어요. 다시 눌러 주세요" : "";
      if (!msg) return;                                // 그 밖의 오류(중간에 멈춤 등)는 안내 없이 원래 문구 그대로
      el.q().placeholder = msg; fitPlaceholder(el.q());
      setTimeout(() => { el.q().placeholder = PH; fitPlaceholder(el.q()); }, 3000);
    };
    rec.onend = () => { if (rec === me) endListening(me); };
    try { rec.start(); } catch { return; }
    listening = true;
    el.q().value = "";
    updateGo();
    wave.start();
  }
  return { listen, endListening, updateGo, isListening: () => listening };
}
