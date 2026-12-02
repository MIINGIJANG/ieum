// 결과 화면: 수어 아바타 · 단어 블록 · 다시 보기 · 답변 · 출처 (예전 web/index.html 의 render() 를 React 로)
import { useState } from "react";
import { play, playWord } from "./player.js";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardTitle } from "@/components/ui/card";

export const NONE_TEXT = "개인보호구의 사용 및 관리에 관한 기술지원규정에서 관련 내용을 찾지 못했습니다.";

// 'FS:' 지문자 표시, '위험1'·'낙하물0#' 같은 동형어 번호는 화면에서 숨김
const label = (g) => (g.startsWith("FS:") ? g.slice(3) : g).replace(/[_\-]?\d+#?$/, "");

// 단어 블록 목록: 대체 표현의 두 번째 수어부터(안전화 → 보호 + 신발)는 블록을 따로 만들지 않고 앞 블록('안전화는')에 묶음
//  → 블록만 읽어도 문장이 끊기지 않게. 재생 중에는 그 블록이 계속 표시됨. 숫자 + 단위('2미터' → 2 + 미터)도 한 블록으로 묶음
export function buildItems(data) {
  const motion = data.motion;
  const items = [];
  let k = 0;
  (data.sentences || []).forEach((s) => {
    s.gloss.forEach((g, i) => {
      const subOf = s.sub_of && s.sub_of[i];
      const grp = s.group && s.group[i];
      const seg = motion ? motion.segments[k] : null;
      const nms = (s.nms && s.nms[i]) || null;   // 문법 표정·고개 (부정·조건·필요 등)
      if (((subOf && i > 0 && s.sub_of[i - 1] === subOf) || (grp && i > 0 && s.group[i - 1] === grp)) && !(s.words && s.words[i]) && items.length) {
        items.push({ gloss: g, owner: items[items.length - 1].owner ?? items.length - 1, seg, nms, cont: true });
        k++;
        return;
      }
      const it = { gloss: g, seg, nms, text: (s.words && s.words[i]) || label(g) };   // 답변에 쓰인 모양 그대로 (예: '이상이', '깨끗하게')
      if (!(seg && seg.has_motion)) it.className = "nomo";
      else {
        it.className = seg.fingerspell ? "play fs" : "play";
        if (subOf) { it.className += " sub"; it.title = `'${subOf}' 수어가 없어 비슷한 뜻의 수어로 보여줌 (검수 전)`; }
        if (seg.fingerspell) it.title = `수어 동작이 없어 지문자로 표현: ${seg.fs_text}` + (seg.fs_verified ? "" : " (손 모양 검수 전)");
        it.play = true;
      }
      items.push(it);
      k++;
    });
  });
  return items;
}

export function Glosses({ items, olRef, id = "glosses" }) {
  return (
    <ol className="glosses" id={id || undefined} aria-label="수어 순서" ref={olRef}>
      {items.map((it, n) => it.cont ? null : (
        <Badge as="li" variant={it.play ? "play" : "nomo"} key={n} className={it.className} title={it.title} ref={(li) => { it.li = li; }}
            {...(it.play ? {
              tabIndex: 0, role: "button",
              onClick: () => playWord(it),
              onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); playWord(it); } },
            } : {})}>{it.text}</Badge>
      ))}
    </ol>
  );
}

// 출처 제목: 휴대폰에서는 "…관한 / 기술지원규정 23페이지" 처럼 마지막 단어부터 다음 줄로
function SrcTitle({ s }) {
  const words = String(s.title || s.doc).split(" "), last = words.pop();
  return <>{words.length ? <><span className="t1">{words.join(" ")}</span>{" "}</> : null}<span className="t2">{`${last} ${s.page}페이지`}</span></>;
}

// 원문 PDF 표 → HTML 표. 병합된 칸(null)은 위 칸(rowspan) 또는 왼쪽 칸(colspan)으로 합침
function Table({ rows }) {
  const n = Math.max(...rows.map((r) => r.length));
  const own = rows.map(() => Array(n).fill(null)), cells = [];
  rows.forEach((r, i) => {
    for (let j = 0; j < n; j++) {
      const v = r[j];
      if (v !== null && v !== undefined) { const c = { v, i, j, rs: 1, cs: 1 }; cells.push(c); own[i][j] = c; continue; }
      const up = i > 0 ? own[i - 1][j] : null, left = j > 0 ? own[i][j - 1] : null;
      const o = left && left.i === i && !up ? left : (up || left);
      if (!o) continue;
      own[i][j] = o;
      if (o === up) o.rs = Math.max(o.rs, i - o.i + 1); else o.cs = Math.max(o.cs, j - o.j + 1);
    }
  });
  return (
    <div className="tbl"><table><tbody>
      {rows.map((r, i) => (
        <tr key={i}>{cells.filter((c) => c.i === i).map((c) => {
          const Tag = i === 0 ? "th" : "td";
          return <Tag key={c.j} rowSpan={c.rs > 1 ? c.rs : undefined} colSpan={c.cs > 1 ? c.cs : undefined}>{c.v}</Tag>;
        })}</tr>
      ))}
    </tbody></table></div>
  );
}

// 출처: 원본 PDF의 해당 부분을 그대로 잘라 보여줌 (번호·들여쓰기·표 모양 유지). 글은 대체 텍스트로
//  미리 만든 쪽 이미지(web/pages)에서 region 부분만 보이게 자름 (서버에 PDF 라이브러리 불필요). 이미지가 없으면 글로
//  loading="lazy" 를 쓰지 않음: Safari 는 잘려서 안 보이는 위치의 이미지를 끝내 안 불러와 흰 상자가 됨
function Source({ s }) {
  const [failed, setFailed] = useState(false);
  const blocks = s.blocks || s.text.split("\n").map((t) => ({ type: "text", text: t }));
  let img = null;
  if (s.region && !failed) {
    const [x0, y0, x1, y1] = s.region, w = x1 - x0, pw = s.page_width || 595;
    const pct = (v) => (v / w * 100).toFixed(3) + "%";
    img = (
      <div className="pdf" role="img" aria-label={s.text} style={{ aspectRatio: `${w.toFixed(1)} / ${(y1 - y0).toFixed(1)}` }}>
        <img src={`./pages/${encodeURIComponent(s.doc)}/${s.page}.png`} alt="" width="1488" height={Math.round(1488 * (s.page_height || 841) / pw)}
             style={{ width: pct(pw), height: "auto", marginLeft: `-${pct(x0)}`, marginTop: `-${pct(y0)}` }}
             onError={() => setFailed(true)} />
      </div>
    );
  }
  return (
    <li>
      <b><SrcTitle s={s} /></b>{img}
      <div className="srctext" hidden={!!s.region && !failed}>
        {blocks.map((b, i) => b.type === "table" ? <Table key={i} rows={b.rows} /> : <p key={i}>{b.text}</p>)}
      </div>
    </li>
  );
}

export function Answer({ data }) {
  if (!data) return <Card as="section" className="answer" id="answer" aria-live="polite" />;
  return (
    <Card as="section" className="answer" id="answer" aria-live="polite">
      <CardTitle>답변</CardTitle>
      <CardContent as="p" className="text">{data.mode === "none" ? NONE_TEXT : (data.answer_text || NONE_TEXT)}</CardContent>
    </Card>
  );
}

export function Sources({ data }) {
  const src = data && data.mode === "ask" ? [...(data.sources || [])].sort((x, y) => x.page - y.page) : [];
  return (
    <Card as="section" className="answer src" id="sources" aria-label="출처" hidden={!src.length}>
      {src.length ? <><CardTitle>출처</CardTitle><CardContent as="ul">{src.map((s, i) => <Source key={`${s.doc}-${s.page}-${i}`} s={s} />)}</CardContent></> : null}
    </Card>
  );
}

export function Controls({ data }) {
  return (
    <div className="controls" id="controls" hidden={!!data && data.mode === "none"}>
      <Button id="replay" onClick={() => data && play()}>다시 보기</Button>
    </div>
  );
}
