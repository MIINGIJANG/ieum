// 이음 화면 시작점. 예시 질문 섞기(무작위)를 React 보다 먼저 해서 예전 화면과 같은 순서가 되게 examples.js 를 맨 앞에 불러옴
import "./examples.js";
import "./styles.css";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";

createRoot(document.getElementById("root")).render(<App />);
