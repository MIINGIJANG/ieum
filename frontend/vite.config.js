// 이음 웹 화면 빌드: frontend/ (React) → ../web/index.html + ../web/app/*.js
// 서버(api.py)는 web/ 을 그대로 보여주므로, 빌드한 결과를 저장소에 함께 올림 (Hugging Face 에서 따로 빌드하지 않음).
//   cd frontend && npm ci && npm run build
// web/ 의 다른 파일(아바타·카메라 수어 입력·SOS·라이브러리·모델)은 손대지 않고 그대로 불러다 씀.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";   // shadcn 부품 모양 (Tailwind 클래스)

// <head> 에 그대로 넣을 태그 (아이콘·글꼴·카메라 팝업 모양·three.js 경로). Vite 가 손대지 않도록 빌드 마지막에 넣음
const HEAD = readFileSync(new URL("./head.html", import.meta.url), "utf-8");

export default defineConfig({
  base: "./",
  publicDir: false,
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },   // shadcn 경로 (@/components/ui/…)
  plugins: [
    react(),
    tailwindcss(),
    {
      name: "ieum-head",
      transformIndexHtml: {
        order: "post",
        handler: (html) => {
          // 카메라 팝업 모양(popup.css)은 화면 모양(app/*.css)보다 뒤에 (예전과 같은 우선순위)
          const popup = HEAD.match(/<link rel="stylesheet" href="\.\/sign\/popup\.css">[^\n]*/)[0];
          html = html.replace("<!--ieum-head-->", HEAD.replace(popup, "").trim()).replace("</head>", `${popup}\n</head>`);
          // three.js 경로(importmap)는 모든 모듈 스크립트보다 앞에
          const map = html.match(/<script type="importmap">[\s\S]*?<\/script>\n?/)[0];
          const mod = html.indexOf('<script type="module"');
          if (mod >= 0 && mod < html.indexOf(map)) html = html.replace(map, "").replace('<script type="module"', `${map}<script type="module"`);
          return html;
        },
      },
    },
  ],
  build: {
    outDir: "../web",
    emptyOutDir: false,            // web/ 의 다른 파일은 그대로 두고 index.html · app/ 만 바꿈
    assetsDir: "app",
    sourcemap: false,
    target: "es2020",
    modulePreload: false,
  },
});
