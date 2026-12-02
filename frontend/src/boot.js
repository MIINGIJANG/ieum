// 첫 로딩: 처음 쓸 때 생기는 지연을 여기서 모두 미리 처리 (예전 web/index.html 의 같은 부분을 그대로 옮김)
// 아바타(내려받기·옷 입히기), 출처 쪽 이미지, 서버(번역 모델·검색), 예시 질문, 글꼴, 카메라 수어 입력, SOS 지도
// 아바타·카메라 수어 입력·SOS 는 예전 파일(web/avatar.js · web/sign/app.js · web/sos.js)을 그대로 불러다 씀

// 오프라인 모드: 받은 화면·답·동작을 저장해 두고 인터넷이 끊기면 그것으로 (web/sw.js, 화면 변화 없음)
//  바로 등록해서 두 번째 방문부터는 저장해 둔 파일로 첫 로딩이 빨라지고, 첫 로딩이 끝나면 나머지 파일도 뒤에서 모두 받아 둠
const offlineReady = "serviceWorker" in navigator && location.protocol.startsWith("http")
  ? navigator.serviceWorker.register("./sw.js").then(() => navigator.serviceWorker.ready).catch(() => null) : Promise.resolve(null);
export function offlinePrecache() {
  offlineReady.then((reg) => reg && reg.active && reg.active.postMessage({ type: "precache" }));
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});   // 저장해 둔 것이 저절로 지워지지 않게 (물어보는 창 없음)
}

// 단계마다 끝나면 로딩 막대를 채움 (onProgress: 0~100)
export function bootSteps(onProgress) {
  const steps = [];
  let done = 0;
  const add = (label, p) => {
    steps.push(label);
    const t0 = performance.now();
    return Promise.resolve(p).catch(() => {}).finally(() => {
      (window.bootTimes ||= {})[label] = Math.round(performance.now() - t0);
      done++;
      onProgress(Math.round(done / steps.length * 100));
    });
  };
  return { add };
}

// 화면 쪽에서 기다릴 신호 (아바타·카메라·SOS 파일이 끝나면 알림). 파일을 불러오기 전에 먼저 듣고 있어야 함
export const signals = () => ({
  avatarReady: new Promise((res) => {
    if (window.avatar) return res();
    addEventListener("avatar-ready", res, { once: true });
    addEventListener("avatar-failed", res, { once: true });
  }),
  // 카메라 수어 입력 모델(인식 모델·관절 점 엔진)도 미리 → 카메라 버튼을 누르면 바로 켜짐 (sign/app.js 가 끝나면 알림)
  cameraReady: new Promise((res) => {
    addEventListener("sign-ready", res, { once: true });
    addEventListener("sign-failed", res, { once: true });
  }),
  // SOS: 카카오 지도 불러오기 (sos.js 가 끝나면 알림). 위치·응급실은 SOS 를 누를 때마다 새로 찾음
  sosReady: new Promise((res) => addEventListener("sos-ready", res, { once: true })),
});

// 예전 web/ 의 모듈을 그대로 불러옴 (빌드에 묶지 않음: 경로는 화면 주소 기준)
const load = (path) => import(/* @vite-ignore */ new URL(path, document.baseURI).href);

// 아바타 불러오기: 기본은 반실사 GLB (web/models/avatar.glb). 두 번 실패하면 예전 VRM 아바타로 (화면이 비지 않게)
// ?avatar=vrm 이면 VRM 만, ?avatar=이름 이면 web/models/이름.glb. 실패 이유는 콘솔과 window.avatarErrors 에 남김
async function loadAvatar(canvas, stage) {
  const { SignAvatar } = await load("./avatar.js");
  const pick = new URLSearchParams(location.search).get("avatar");
  // 채팅 탭도 번역 탭과 같은 평상복 아바타 (avatar_casual.glb). 안 되면 작업복(avatar.glb) → VRM
  const order = pick === "vrm" ? ["./models/avatar.vrm"] : [pick ? `./models/${pick}.glb` : "./models/avatar_casual.glb", "./models/avatar.glb", "./models/avatar.vrm"];
  window.avatarErrors = [];
  outer: for (const url of order) {
    for (let i = 0; i < 2; i++) {
      const av = new SignAvatar(canvas);
      try {
        const a = await av.load(url);
        window.__chatAvatar = a;                                    // 채팅 탭 아바타 (번역 탭은 따로: loadTranslateAvatar)
        if (document.body.dataset.mode !== "translate") window.avatar = a;   // 재생은 window.avatar 로 (번역 탭이면 번역 아바타가 씀)
        console.info("3D 아바타:", url, (a._loadMs / 1000).toFixed(1) + "초");
        stage.classList.add("three");
        window.dispatchEvent(new Event("avatar-ready"));
        break outer;
      } catch (e) {
        console.error("3D 아바타 불러오기 실패", url, i + 1, e);
        window.avatarErrors.push(url + ": " + (e && e.message || e));
        try { av.renderer.dispose(); } catch { /* 이미 정리됨 */ }
        await new Promise((r) => setTimeout(r, 1500 * (i + 1)));
      }
    }
  }
  if (!window.__chatAvatar) window.dispatchEvent(new Event("avatar-failed"));
}

// 번역 탭 아바타: 채팅과 다른 옷(Rocketbox Male_Adult_02, 같은 뼈 구조라 같은 수어 동작). 번역 탭을 처음 열 때 한 번만 불러옴
let tAvatar = null;
export function loadTranslateAvatar(canvas, stage) {
  tAvatar ??= (async () => {
    const { SignAvatar } = await load("./avatar.js");
    const a = await new SignAvatar(canvas).load("./models/avatar_casual.glb");
    stage.classList.add("three");
    return a;
  })().catch((e) => { console.error("번역 탭 아바타 불러오기 실패", e); tAvatar = null; return null; });
  return tAvatar;
}

// 예전 순서 그대로: 아바타 → 카메라 수어 입력(sign/app.js) → SOS(sos.js). 화면(DOM)이 그려진 뒤에 부름
export function loadExternal(canvas, stage) {
  loadAvatar(canvas, stage).catch((e) => {
    window.avatarErrors = [...(window.avatarErrors || []), String(e && e.message || e)];
    window.dispatchEvent(new Event("avatar-failed"));
  });
  load("./sign/app.js").catch((e) => { console.error(e); window.dispatchEvent(new Event("sign-failed")); });
  load("./sos.js").catch((e) => console.error(e));
}
