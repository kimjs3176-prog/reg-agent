// MCP 도구가 쓰는 화면 엔진 작업 — 웹 화면의 엔진(assets/reg_agent.js)과 같은 전역에서 돈다.
// Node(vm, mcp_server/engine.mjs)와 QuickJS(파이썬 안, mcp_server/engine.py)가 이 파일을 똑같이 읽어 쓴다.
// 서버 API 는 상대 주소(/api/...)로 부른다. 어디로 보낼지는 바깥 실행기가 정한다(외부 주소는 막는다).
// 입력: __engineRun({op:'agent'|'amend', ...})  출력: 결과 객체(실행기가 JSON 으로 바꾼다)
(function () {
  const plain = s => String(s == null ? '' : s).replace(/<br\s*\/?>/g, '\n').replace(/<[^>]+>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
  const oneLine = s => plain(s).replace(/\s+/g, ' ').trim();
  const getJ = async url => (await fetch(url)).json();
  const postJ = async (url, body) => (await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();

  async function init() {
    const cfg = await getJ('/api/regagent/config');
    RA_ORG = Object.assign(cfg.org, { _count: cfg.reg_count, _law: cfg.law !== false });
    return RA;
  }

  // 개정 결과: 개정문·신구조문대비표(글)·개정문 검증
  function amendResult() {
    const rows = raCmpRows().map(r => ({ current: r[2], amended: r[3] }));
    const rt = raRoundTrip();
    return {
      regulation: RA.amend.title,
      amendment_text: raDocLaw(raDocCtx('amend')),
      comparison_table: rows,
      verification: RA.amend.repeal ? { ok: true, repeal: true } : rt ? { ok: !!rt.ok, articles: rt.n, appendices: rt.nx, diffs: (rt.diffs || []).slice(0, 5), errors: (rt.errors || []).slice(0, 5) } : null,
    };
  }

  const lv = { error: '오류', warn: '주의', info: '표기 제안' };
  const checkOf = (iss, keep) => {
    const is = (iss || []).filter(keep || (() => true));
    return { errors: is.filter(i => i.level === 'error').length, warnings: is.filter(i => i.level === 'warn').length, suggestions: is.filter(i => i.level === 'info').length,
      items: is.slice(0, 15).map(i => `${lv[i.level] || i.level}: ${i.msg}`) };
  };
  const reviewOf = rv => rv && rv.success ? {
    ok: rv.rows.filter(r => r.status === 'ok').length, check: rv.rows.filter(r => r.status === 'check').length, warn: rv.rows.filter(r => r.status === 'warn').length,
    criteria: rv.rows.map(r => ({ criterion: r.t, basis: r.ref || '', status: ({ ok: '적합', check: '확인 필요', warn: '보완 필요' })[r.status] || r.status,
      notes: (r.items || []).filter(i => i.status !== 'ok' || /알리오|다른 공공기관/.test(i.msg)).slice(0, 3).map(i => i.msg) })) } : null;
  const refsOut = mode => raAlioRefList(mode).map(r => ({ agency: r.org, regulation: r.reg, article: r.no ? raLbl(r.no) : '', title: r.title || '' }));
  const refsIn = (list, prefix) => Object.fromEntries((list || []).filter(r => r && r.org && r.reg).slice(0, 12)
    .map((r, i) => [`alio|${prefix}|${i}`, { org: String(r.org), reg: String(r.reg), no: String(r.no || ''), title: String(r.title || ''), body: String(r.body || ''), src: 'alio' }]));
  const alioId = h => [h.orgId, h.idx, h.category || '', h.table || 'COMM_RULE', h.idxName || 'RULE_NO', String(h.mod || '').slice(0, 40)].join('|');

  // 문서 세트(심의안건서·개정문·대비표·이유서 등)의 내용. 한글·Word 파일은 바깥 실행기가 서버 API(/api/regagent/hwpx|docx)로 만든다
  // MCP 로는 채울 수 없어 빈 서식으로만 나오는 문서는 세트에서 뺀다(심의안건서의 ‘붙임’ 목록도 함께 맞춘다)
  //  · 의견수렴 결과: 제출 의견을 받는 입력이 MCP 에 없다 → 의견이 없으면 ‘○○(해당 여부 확인)·제출된 의견 없음’뿐
  //  · 심의 사전검토 의견서: 검토 항목이 하나도 없으면(예: 다른 기관 원문 — 우리 기관 심의기준과 대조하지 않음) 제목과 ‘끝.’뿐
  const hasOpinion = mode => raArr(raSub_(mode).opinions).some(o => o && ['who', 'what', 'why'].some(k => String(o[k] || '').trim()));
  const hasReviewItems = B => /\n\s*1\.\s/.test(String(B.review || ''));
  function docPayload(mode) {
    const S = RA[mode], names = Object.fromEntries(RA_DOCS[mode]);
    const picks = raPicks(mode).filter(k => k !== 'review' || S.review);
    let B = raDocsBuild(mode);
    const empty = picks.filter(k => (k === 'opinion' && !hasOpinion(mode)) || (k === 'review' && !hasReviewItems(B)));
    const keep = picks.filter(k => !empty.includes(k));
    if (empty.length) { S.picks = keep; S.picksV2 = 1; B = raDocsBuild(mode); }      // 붙임 목록을 남은 문서로 다시 만든다
    return { filename: `${B.c.title}_${B.c.word}안`, blocks: raDocBlocks(B, keep), documents: keep.map(k => names[k] || k),
      omitted: empty.map(k => names[k] || k) };
  }

  async function opAgent(inp, RA) {
    RA.agent.req = String(inp.request || '').slice(0, 500); RA.tab = 'agent';
    const t0 = Date.now(); await raAgentRun();
    const G = RA.agent, mode = G.plan && G.plan.mode;
    const out = {
      mode, seconds: (Date.now() - t0) / 1000,
      conclusion: G.done ? { title: oneLine(G.done.title), detail: oneLine(G.done.sub) } : null,
      steps: (G.steps || []).map(s => ({ step: s.t, status: s.st, detail: oneLine(s.d).slice(0, 400) })),
    };
    const changed = mode === 'amend' && (raEffChanges().length + raEffAppx().length > 0 || !!RA.amend.repeal);
    if (changed) Object.assign(out, amendResult());
    if (mode === 'enact' && RA.enact.draft) out.draft = { title: RA.enact.title, text: RA.enact.draft.text, addenda: RA.enact.draft.addenda || '' };
    if (mode === 'bulk' && RA.bulk.res) out.bulk = { old: RA.bulk.res.old, new: RA.bulk.res.new, regulations: RA.bulk.res.reg_count, places: RA.bulk.res.total,
      amendments: (RA.bulk.res.regs || []).map(r => ({ regulation: r.title, amendment_text: r.amend_text })) };
    if (mode === 'advise' && RA.advise.res) out.advice = { answer: RA.advise.res.answer, conclusion: RA.advise.res.conclusion, basis: (RA.advise.res.basis || []).slice(0, 5) };
    if (mode === 'upper' && RA.upper.res) out.upper = RA.upper.res;
    if (mode === 'compare' && G.pendingAlio) {                  // “다른 기관은 재택근무를 어떻게 규정했어?” — 알리오에서 찾은 규정과 관련 조문
      const P = G.pendingAlio;
      out.compare = { keyword: P.q, agencies_searched: P.R.orgs,
        found: (P.R.hits || []).slice(0, 20).map(h => ({ id: alioId(h), agency: h.org, regulation: alioBase(h.title), enforced: h.enf || '' })),
        opened: (P.R.opened || []).map(({ h, d }) => ({ id: alioId(h), agency: h.org, regulation: alioBase(h.title), url: d.url || '', article_count: d.count,
          articles: (d.articles || []).filter(a => a.rel !== undefined ? a.rel : a.score > 0).slice(0, 3).map(a => ({ article: raLbl(a.no), title: a.title, body: a.body })) })) };
    }
    if ((mode === 'amend' || mode === 'enact') && refsOut(mode).length) out.references = refsOut(mode);
    if (changed || (mode === 'enact' && RA.enact.draft)) out.doc_ready = true;
    if (inp.docs && out.doc_ready) out.doc = docPayload(mode);
    return out;
  }

  // get_annex 가 준 Markdown 표를 고쳐 보낸 별표 본문 → 현행과 같은 꼴(“칸 | 칸” 또는 칸마다 한 줄). 그대로 두면 개정문 별지에 “<br>”·“|---|”가
  // 실리고 대비표가 표 전체를 바뀐 것으로 본다. 바뀌지 않은 줄은 현행 글을 그대로 쓰고, 고친 행은 고친 칸만 바꾼다.
  function mdBody(md, ox, warn) {
    let src = String(md || '').replace(/\r/g, '');
    const cut = src.search(/\n…\(길어서 앞부분만/);                      // 길어서 앞부분만 준 별표 — 받지 못한 뒷부분은 현행 그대로 둔다
    if (cut >= 0) src = src.slice(0, cut).replace(/\n[^\n]*$/, '');
    const isRow = l => /^\s*\|.*\|\s*$/.test(l), isSep = l => /^\s*\|(?:\s*:?-{2,}:?\s*\|)+\s*$/.test(l);
    if (!src.split('\n').some(isSep)) return src;
    const key = s => String(s || '').replace(/<br\s*\/?>/gi, '').replace(/｜/g, '|').replace(/[․ㆍ･‧∙]/g, '·').replace(/[｢⸢⌜]/g, '「').replace(/[｣⸥⌟]/g, '」').replace(/[\s\u3000]+/g, '');
    const cellsOf = l => l.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim().replace(/｜/g, '|'));
    const M = [];
    src.split('\n').forEach(l => {
      if (!l.trim() || isSep(l) || /^\s*※ (?:개정 표기:|표는 원본의 칸)/.test(l)) return;
      if (isRow(l)) { const c = cellsOf(l); M.push({ c, k: key(c.join('')) }); } else M.push({ k: key(l), t: l.trim().replace(/[․ㆍ･‧]/g, '·') });
    });
    const T = ox && raXTable({ id: ox.id, body: ox.body, layout: ox.layout });
    const inRow = !T || raArr(ox.layout).some(s => s.row);
    const line = c => { const v = c.map(x => x.replace(/\s*<br\s*\/?>\s*/gi, inRow ? ' ' : '\n').replace(/[․ㆍ･‧]/g, '·')); return inRow ? v.join(' | ') : v.filter(Boolean).join('\n'); };
    if (!T) return M.map(m => m.c ? line(m.c.filter(Boolean)) : m.t).join('\n');
    const C = [], raw = String(ox.body || '').split('\n').filter(l => l.trim()); let at = 0;
    T.forEach(s => {
      if (s.lines) return s.lines.forEach(t => { C.push({ k: key(t), out: t }); at++; });
      const n = s.table.length, G = s.table.map(() => []), I = s.table.map(() => []);
      s.table.forEach((r, i) => { let c = 0; r.forEach((x, j) => { while (G[i][c] !== undefined) c++;
        for (let a = 0; a < x.rs && i + a < n; a++) for (let b = 0; b < x.cs; b++) { G[i + a][c + b] = b ? '' : x.t; I[i + a][c + b] = a || b ? -1 : j; } c += x.cs; }); });
      const w = Math.max(...G.map(r => r.length)), keep = [...Array(w).keys()].filter(c => G.some(r => String(r[c] || '').trim()));      // 빈 열은 Markdown 에서 빠진다
      s.table.forEach((r, i) => C.push({ k: key(keep.map(c => G[i][c] || '').join('')), out: inRow ? raw[at++] : r.map(x => x.t).filter(Boolean).join('\n'),
        r, g: keep.map(c => G[i][c] || ''), ix: keep.map(c => I[i][c] === undefined ? -1 : I[i][c]) }));
    });
    // 앞뒤로 같은 줄은 그대로 두고, 남은 가운데만 최장 공통 줄로 맞춘다 — 그 사이 구간끼리만 짝을 짓는다
    const head = [], tail = [], pull = (from, to, add) => { while (C.length && (!C[from()].k || (M.length && C[from()].k === M[to()].k))) { if (C[from()].k) M.splice(to(), 1); add(C.splice(from(), 1)[0].out); } };
    C.reverse(); M.reverse(); pull(() => C.length - 1, () => M.length - 1, t => head.push(t));
    C.reverse(); M.reverse(); pull(() => C.length - 1, () => M.length - 1, t => tail.unshift(t));
    const a = C.length, b = M.length, L = Array.from({ length: a + 1 }, () => new Int32Array(b + 1));
    for (let i = a - 1; i >= 0; i--) for (let j = b - 1; j >= 0; j--) L[i][j] = C[i].k === M[j].k ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    const out = [];
    const up = new Set();
    const fix = (o, m) => {                                          // 고친 행: 칸 자리가 같으면 바뀐 칸만
      const r = o.r.map(x => x.t); m.c.forEach((v, j) => { if (key(v) === key(o.g[j])) return;
        if (o.ix[j] >= 0) { r[o.ix[j]] = line([v]); up.add(j + '|' + key(v)); }
        else if (key(v) && !up.has(j + '|' + key(v)) && warn) warn.push(`${ox.id}: “${v.replace(/<br\s*\/?>/gi, ' ').slice(0, 40)}”은 위 행과 합친 칸이라 반영하지 않았습니다. 합친 칸의 첫 행에서 고치세요.`); });
      return inRow ? r.join(' | ') : r.filter(Boolean).join('\n'); };
    const gap = (cs, ms) => {
      let from = 0;
      ms.forEach(m => {
        if (!m.c) {                                                  // 줄 전체를 차지하는 칸은 Markdown 에서 표 밖의 글이 된다
          out.push(m.t); return; }
        let best = -1, bs = 0;
        for (let i = from; i < cs.length; i++) { const o = cs[i]; if (!o.r || o.g.length !== m.c.length) continue;
          const same = m.c.filter((v, j) => key(v) && key(v) === key(o.g[j])).length, all = m.c.filter(v => key(v)).length || 1, sc = same / all + (cs.length === ms.length && i === ms.indexOf(m) ? 0.5 : 0);
          if (sc > bs) { bs = sc; best = i; } }
        if (best >= 0 && bs >= 0.34) { out.push(fix(cs[best], m)); from = best + 1; } else out.push(line(m.c));
      });
    };
    let i = 0, j = 0, cs = [], ms = [];
    while (i < a || j < b) {
      if (i < a && !C[i].k) { if (ms.length || cs.length) { gap(cs, ms); cs = []; ms = []; } out.push(C[i++].out); continue; }      // 빈 행은 Markdown 에 없다 — 그대로 둔다
      if (i < a && j < b && C[i].k === M[j].k) { gap(cs, ms); cs = []; ms = []; out.push(C[i].out); i++; j++; }
      else if (j < b && (i >= a || L[i][j + 1] >= L[i + 1][j])) ms.push(M[j++]);
      else cs.push(C[i++]);
    }
    if (cut >= 0) { gap(cs.slice(0, ms.length), ms); out.push(...cs.slice(ms.length).map(o => o.out)); } else gap(cs, ms);
    return head.concat(out, tail).join('\n');
  }

  async function opAmend(inp, RA) {
    let d;
    const src = String(inp.source_text || '').replace(/\r/g, '');
    if (src.trim()) {
      // 등록 내규가 아닌 규정(다른 기관 원문·알리오 공시본): 화면의 “원문 붙여넣기”와 같은 읽기
      const p = await postJ('/api/regagent/parse', { text: src });
      if (!p.success || !(p.articles || []).length) return { error: '현행 원문(source_text)에서 “제1조(목적) …” 형식의 조문을 찾지 못했습니다.' };
      d = { success: true, slug: '', title: String(inp.title || '').trim() || '붙여넣은 규정', revision: '붙여넣은 원문', articles: p.articles, appendix: [], pasted: true };
    } else {
      d = await getJ('/api/regagent/articles?' + (inp.slug ? 'slug=' + encodeURIComponent(inp.slug) : 'title=' + encodeURIComponent(inp.regulation || '')));
      if (!d.success) return { error: d.error || '내규를 찾을 수 없습니다.' };
    }
    _raArts = d;
    const norm = x => String(x || '').replace(/^제\s*/, '').replace(/\s*조$/, '').replace(/\s+/g, '');
    const changes = [], errors = [];
    for (const c of inp.changes || []) {
      const no = norm(c.article), type = c.type || (c.delete ? 'delete' : 'modify');
      const old = raOld(no);
      if (type !== 'insert' && !old) { errors.push(`제${no}조가 「${d.title}」에 없습니다.`); continue; }
      if (type === 'delete') { changes.push({ type, no, title: old.title, body: '' }); continue; }
      if (!String(c.body || '').trim()) { errors.push(`제${no}조의 새 본문(body)이 비었습니다.`); continue; }
      const tt = c.title != null && String(c.title).trim() ? String(c.title) : (old ? old.title : '');      // 비우면 현행 제목
      changes.push({ type, no, title: tt, body: String(c.body).replace(/\r/g, '') });
    }
    changes.sort((x, y) => raCmp(x.no, y.no));                            // 화면처럼 조 번호 순 — 개정문·대비표가 준 순서(제11조의2 → 제10조)를 따르지 않게
    const appx = [];
    for (const x of inp.appendix_changes || []) {
      const key = String(x.id || '').replace(/\s+/g, '');                  // “별표2”·“별표 2” 모두
      const ox = raArr(_raArts && _raArts.appendix).find(y => String(y.id || '').replace(/\s+/g, '') === key);
      if (!ox) { errors.push(d.pasted ? `${x.id}: 원문으로 받은 규정은 별표·서식 개정을 아직 지원하지 않습니다(조문만).` : `${x.id}가 「${d.title}」에 없습니다.`); continue; }
      appx.push({ type: 'modify', id: ox.id, head: x.head != null ? String(x.head) : ox.head, body: mdBody(x.body, ox, errors) });
    }
    if (errors.length && !changes.length && !appx.length && !inp.repeal) return { error: errors.join(' ') };
    Object.assign(RA.amend, { src: d.pasted ? 'paste' : 'reg', pasted: !!d.pasted, pasteText: d.pasted ? src : '', pasteLoaded: d.pasted ? src : '',
      slug: d.slug, title: d.title, lawStyle: 'fine', fullRev: false, abbr: true, sel: {}, selx: {}, mv: {},
      changes, appx, addenda: String(inp.addenda || ''), purpose: String(inp.reason || ''), main: [], effective: String(inp.effective || ''), intent: String(inp.reason || ''),
      repeal: !!inp.repeal, repealRefs: [], alioRefs: refsIn(inp.references, 'amend') });
    if (inp.repeal) {                                                    // 폐지: 폐지안·이유서·심의안건서 + 이 규정을 인용하는 다른 내규
      const refs = await raRepealFind(), r = Object.assign({ warnings: errors }, amendResult(), { repeal: true, doc_ready: true });
      if (!RA.amend.purpose) { RA.amend.purpose = `「${raPlainTitle(d.title)}」${raEul(raPlainTitle(d.title))} 폐지하려는 것임.`; r.warnings.push('폐지 이유(reason)를 주지 않아 이유서에 이유를 적지 못했습니다. 이유를 확인해 다시 부르세요.'); }
      if (refs.length) r.citation_impact = { summary: `이 규정을 인용하는 다른 규정 ${refs.length}개 — 함께 정비해야 합니다`, other_regulations: refs.slice(0, 20).map(raRepealRefLine) };
      if (refsOut('amend').length) r.references = refsOut('amend');
      if (inp.docs) { await raResearch('amend'); r.doc = docPayload('amend'); }
      return r;
    }
    const out = Object.assign({ warnings: errors }, amendResult());
    // 화면의 “조문 점검”과 같은 입력(문서에 실리는 부칙 포함). 오류는 어느 조든 보여 주고, 주의·표기 제안은 고친 조만
    const full = raAmendFullText();
    if (full) {
      const lint = await postJ('/api/regagent/lint', { text: full.text, addenda: raDocCtx('amend').addenda, title: d.title, base_slug: d.slug });
      if (lint.success) {
        const mine = new Set(changes.map(c => c.no));
        RA.amend.lint = lint.issues;
        out.check = checkOf(lint.issues, i => i.level === 'error' || !i.no || mine.has(i.no));
      }
      // 심의 사전검토(기관 심의기준) — 다른 기관 참고 조문을 주면 ‘다른 공공기관 운영 사례’로 들어간다
      const rv = await postJ('/api/regagent/review', Object.assign(raReviewPayload('amend'), { ans: RA.proc.ans || {}, ai: false }));
      if (rv.success) { RA.amend.review = rv; out.review = reviewOf(rv); }
    }
    if (refsOut('amend').length) out.references = refsOut('amend');
    const nos = changes.filter(c => c.type !== 'insert').map(c => c.no);
    if (nos.length) {
      const im = await postJ('/api/regagent/impact', d.pasted ? { text: src, reg: d.title, nos, moves: {} } : { slug: d.slug, nos, moves: {} });
      if (im.success) out.citation_impact = { summary: im.summary,
        same_regulation: (im.inner || []).slice(0, 10).map(h => `제${h.no}조(${h.title})에서 “${h.text}” 인용${h.suggest ? ' — 제안: ' + h.suggest : ''}`),
        other_regulations: (im.outer || []).slice(0, 10).map(h => `「${h.reg || h.title || ''}」 제${h.no}조에서 “${h.text}” 인용`),
        appendices: (im.appendix || []).slice(0, 10).map(h => typeof h === 'string' ? h : (h.id || h.label || JSON.stringify(h))) };
    }
    out.doc_ready = (raEffChanges().length + raEffAppx().length) > 0;      // 현행과 같은 “수정안”이면 문서를 만들지 않는다(화면과 같음)
    if (!out.doc_ready) out.warnings.push('바뀐 조문·별표가 없습니다(현행과 같음). 고친 본문을 주세요.');
    if (inp.docs && out.doc_ready) { await raResearch('amend'); out.doc = docPayload('amend'); }
    return out;
  }

  // 제정: AI 가 쓴(다른 기관 사례를 참고한) 내규안 → 조문 점검·심의 사전검토·제정 문서 세트
  async function opEnact(inp, RA) {
    const E = RA.enact, text = String(inp.text || '').replace(/\r/g, ''), title = String(inp.title || '').trim().slice(0, 80);
    if (!title) return { error: 'title(만들 내규명)을 주세요.' };
    const p = raParse(text);
    if (!p.articles.length) return { error: 'text 에 “제1조(목적) …” 형식의 조문이 없습니다.' };
    Object.assign(E, { step: 2, title, purpose: String(inp.purpose || ''), background: '', contents: '', dels: [], sim: null, lint: null, review: null, nota: null,
      effective: String(inp.effective || ''), refs: refsIn(inp.references, 'enact') });
    E.category = raCatOf(title) || E.category || '규칙';
    E.draft = { text, addenda: String(inp.addenda || ''), purpose: String(inp.purpose || ''), main: '', notes: [], model: '', template: false, notice: '', ai: '', orig: text, sources: [] };
    const steps = [], step = t => { const s = { t, st: 'run', d: '' }; steps.push(s); return s; }, fin = (s, d, st) => { s.d = d; s.st = st || 'ok'; };
    await raAgCheck('enact', step, fin);
    const out = { title, category: E.category, article_count: p.articles.length, check: checkOf(E.lint), review: reviewOf(E.review) };
    if (refsOut('enact').length) out.references = refsOut('enact');
    out.doc_ready = true;
    if (inp.docs) { await raResearch('enact'); out.doc = docPayload('enact'); }
    return out;
  }

  globalThis.__engineRun = async function (inp) {
    try {
      const RA = await init();
      if (inp.op === 'agent') return await opAgent(inp, RA);
      if (inp.op === 'amend') return await opAmend(inp, RA);
      if (inp.op === 'enact') return await opEnact(inp, RA);
      return { error: `모르는 작업: ${inp.op}` };
    } catch (e) {
      return { error: `엔진 오류: ${(e && e.message) || e}` };
    }
  };
})();
