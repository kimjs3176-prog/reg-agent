#!/usr/bin/env node
// 내규 자동완성 시험 — index.html 에서 자동완성 함수만 꺼내 실제 내규 목록으로 확인한다(브라우저·네트워크 불필요).
//   1. 띄어쓰기 무시: '감사규정시행세칙' → 감사규정 시행세칙, 강조도 띄어쓰기와 무관
//   2. 떨어진 낱말·순서 무관: '감사 세칙', '성희롱 예방', '괴롭힘 지침'
//   3. 조문 제안: '여비규정 5조'('제' 생략은 이름이 정확할 때만), 표기 '제5조의2'
//   5. 별표 카드 표 그리기: 서버가 보낸 원문 표(Markdown) → HTML 표
//   4. 별표·별지 제안: '여비규정 별표'·'계약사무규칙 별지' → 그 규정의 별표·서식 번호(번호를 적으면 그 번호부터), 근거 조문 줄임
//   6. 검색 카드 매칭 조문: 본문이 인용한 '…법 부칙<법률 …>'은 부칙 머리 아님, 조문은 규정 전체에서 골라 제목 일치 먼저
//   7. 검색 카드 조문 조각: 부칙 개정문은 '부칙' 이름표(본문 조문 번호로 옮기지 않음)·머리글(제목·연혁) 빼기·
//      서식에서만 찾으면 '별지 제N호 서식' 이름표·규정명 일치 카드는 앞 조문 미리보기
//   8. 가지 조문 표기: 없는 조문 안내·근거 조문 바로가기도 '제32조의2'(예전 '제32의2조')
//   9. 별표·별지 번호 표기: '별지 제6호의2'·'1의1'='1-1'·'서식1', 번호 없는 별표, '서식 보기' 검색어 꼴
//  10. 휴대폰 화면 위치: 검색 결과·새 창이 첫 화면 밖이면 굴려 보이기, 창 안 이동은 창 본문만, 목차 이름(번호+제목),
//      긴 카드 조문 접기, 1열 화면의 교차 결과 바로가기
//  13. 통합 검토 2차: 크게 보기를 닫으면 페이지 위치 그대로, 오류 점검의 자기 규정 인용('이 규정 제N조')·
//      같은 법령의 이어진 인용·목록 번호 인용('위 1)')
//  12. 통합 검토 고침(화면): 같은 말 검색의 카드 조문(검색어 조문 먼저)·서식 조각 번호(서버와 같은 머리 읽기)·'생 략'·서식 이름·
//      칩의 가지 조문·부칙 조각 자리·'관련 내규' 카드, 가짜 DOM 으로 결과·창 굴리기·창 안 이동·조문 접기 단추·목록으로·좁은 창
//  14. 전문 창 별표·별지: '〔 별표 2〕'·'［별지 제5호 서식］'·'【별표 1】'·'❲별표❳'·'(별표 2)' 인용 링크, 가지 번호 키('별지6의2'·'별지9서식2'),
//      표 안 '별표1의 제1호 가목'·부칙 개정문은 머리 아님, 태그 속성은 건드리지 않음·새 값 이스케이프(실제 123개 규정 대조: test_api_safety 47)
//  28. 화면 결함 고침: 개정 비교 diff(공통 낱말 유지·200 토큰 넘는 글), escHtml(0), 막힌 저장소(_lsGet/_lsSet/_lsDel·initDark),
//      법령 전문 메모·북마크 키(조문 번호 기준·예전 키 옮기기·인쇄와 같은 키)
// 사용: node scripts/test_autocomplete.mjs   (실패 시 종료 코드 1)
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const html = readFileSync(join(ROOT, "index.html"), "utf8");

// `function 이름(` 부터 짝이 맞는 닫는 중괄호까지 꺼낸다(문자열·정규식 안 중괄호는 이 함수들에 없음).
function extract(name) {
  const start = html.indexOf(`function ${name}(`);
  if (start < 0) throw new Error(`index.html 에 ${name} 함수가 없습니다`);
  let i = html.indexOf("{", start), depth = 0;
  for (; i < html.length; i++) {
    if (html[i] === "{") depth++;
    else if (html[i] === "}" && --depth === 0) return html.slice(start, i + 1);
  }
  throw new Error(`${name} 함수 끝을 찾지 못했습니다`);
}
const rnorm = html.match(/const _rnorm=.*?;\n/);
if (!rnorm) throw new Error("index.html 에 _rnorm 이 없습니다");
const src = [rnorm[0], ...["escHtml", "_acTokens", "_acMark", "_acParseArt", "_acInternalHits", "_acArtLabel", "_acParseAnnex", "_acAnnexPick", "_acBasisShort", "_annexMdHtml"].map(extract)].join("\n");

const titles = JSON.parse(readFileSync(join(ROOT, "regulations_manifest.json"), "utf8")).map(m => m.title);
const ctx = { _regNameOrig: new Map(), _regNames: new Set() };
vm.createContext(ctx);
vm.runInContext(src + "\nfor (const t of TITLES) { _regNameOrig.set(_rnorm(t), t); _regNames.add(_rnorm(t)); }",
  Object.assign(ctx, { TITLES: titles }));
const run = code => vm.runInContext(code, ctx);

const fails = [];
function check(cond, msg) {
  console.log((cond ? "  ✓ " : "  ✗ ") + msg);
  if (!cond) fails.push(msg);
}
const hits = (v, n = 6) => run(`_acInternalHits(${JSON.stringify(v)}, ${n})`);
const mark = (name, v) => run(`_acMark(${JSON.stringify(name)}, ${JSON.stringify(v)})`);
const art = v => run(`JSON.stringify(_acParseArt(${JSON.stringify(v)}))`);

console.log("1) 띄어쓰기 무시");
check(hits("감사규정시행세칙")[0] === "감사규정 시행세칙", "'감사규정시행세칙' → 감사규정 시행세칙");
check(hits("인사 규정 시행 세칙")[0] === "인사규정 시행세칙", "'인사 규정 시행 세칙' → 인사규정 시행세칙");
check(mark("감사규정 시행세칙", "감사규정시행세칙") === "<b>감사규정 시행세칙</b>", "강조는 띄어쓰기와 무관하게 이어서");
check(mark("여비업무 처리지침", "여비 업무") === "<b>여비업무</b> 처리지침", "'여비 업무' → 여비업무 강조");

console.log("2) 떨어진 낱말·순서 무관");
check(hits("감사 세칙").includes("감사규정 시행세칙"), "'감사 세칙' → 감사규정 시행세칙");
check(hits("시행세칙 감사").includes("감사규정 시행세칙"), "'시행세칙 감사'(순서 바꿈)");
check(hits("성희롱 예방").some(t => t.startsWith("성희롱")), "'성희롱 예방' → 성희롱·…예방 및 처리지침");
check(mark("감사규정 시행세칙", "감사 세칙") === "<b>감사</b>규정 시행<b>세칙</b>", "낱말마다 강조");
const h = hits("감사");
check(h[0] === "감사규정" && h.indexOf("감사규정") < h.indexOf("감사규정 시행세칙"), "이어서 일치하는 이름이 먼저, 짧은 이름 먼저");
check(hits("여비 5조").includes("여비규정"), "조문 번호 낱말은 이름 비교에서 뺌('여비 5조' → 여비규정)");
check(hits("5조").length === 0 && hits("zzqx 없음").length === 0, "조문 번호만·없는 말은 제안 없음");

console.log("3) 조문 제안");
check(art("여비규정 5조") === JSON.stringify({ name: "여비규정", art: "5" }), "'여비규정 5조' → 여비규정 제5조");
check(art("여비규정5조의2") === JSON.stringify({ name: "여비규정", art: "5의2" }), "'여비규정5조의2' → 제5조의2");
check(art("여비 5조") === "null" && art("직원 2조") === "null", "'제' 없이 줄인 이름·일반 낱말은 조문으로 보지 않음");
check(art("여비 제5조") === JSON.stringify({ name: "여비", art: "5" }), "'제'가 있으면 그대로(이름 확인은 화면이 함)");
check(run(`_acArtLabel("5의2")`) === "제5조의2" && run(`_acArtLabel("15")`) === "제15조", "조문 표기 제5조의2·제15조");

console.log("4) 별표 제안");
const anx = v => run(`JSON.stringify(_acParseAnnex(${JSON.stringify(v)}))`);
check(anx("여비규정 별표") === JSON.stringify({ name: "여비규정", no: "", kind: "별표" }), "'여비규정 별표' → 여비규정의 별표 목록");
check(anx("여비규정 별표2") === JSON.stringify({ name: "여비규정", no: "2", kind: "별표" }) && anx("여비규정 [별표 2") === JSON.stringify({ name: "여비규정", no: "2", kind: "별표" }),
      "'여비규정 별표2'·'여비규정 [별표 2' → 별표 2");
check(anx("여비 규정의 별표1") === JSON.stringify({ name: "여비 규정", no: "1", kind: "별표" }), "띄어쓰기·'의'를 붙여도 됨");
check(anx("계약사무규칙 별지") === JSON.stringify({ name: "계약사무규칙", no: "", kind: "별지" })
      && anx("계약사무규칙 별지 제5호") === JSON.stringify({ name: "계약사무규칙", no: "5", kind: "별지" })
      && anx("감사규정 시행세칙 별지1-1") === JSON.stringify({ name: "감사규정 시행세칙", no: "1-1", kind: "별지" }),
      "'계약사무규칙 별지'·'별지 제5호'·'별지1-1' → 별지 서식");
check(anx("계약사무규칙 별") === JSON.stringify({ name: "계약사무규칙", no: "", kind: "" }), "'별'까지만 적으면 별표·별지 둘 다 제안");
check(hits("계약 별지").includes("계약사무규칙") && hits("계약 별지제5호").includes("계약사무규칙"), "줄인 이름 + 별지 → 규정명 제안은 그대로");
check(anx("여비 별표") === "null" && anx("여비규정") === "null", "줄인 이름·별표 없는 말은 별표 제안 아님");
check(hits("여비 별표").includes("여비규정"), "'여비 별표' → 규정명 제안은 그대로(별표 낱말은 이름 비교에서 뺌)");
const L = JSON.stringify([1, 2, 3, 10, 11, 12].map(n => ({ no: String(n) })));
const pick = no => run(`_acAnnexPick(${L}, ${JSON.stringify(no)}).map(x=>x.no).join(",")`);
check(pick("") === "1,2,3,10,11,12" && pick("1") === "1,10,11,12" && pick("2") === "2", "번호를 적으면 그 번호가 먼저, 이어서 그 번호로 시작하는 것");
const L2 = JSON.stringify(["10", "9-1", "9", "1-1", "1"].map(n => ({ no: n })));
check(run(`_acAnnexPick(${L2}, "").map(x=>x.no).join(",")`) === "1,1-1,9,9-1,10", "'1-1'·'9-1' 같은 번호도 차례대로");
check(run(`_acBasisShort("제10조부터 제13조까지 및 제15조제1항 관련")`) === "제10조 관련…" && run(`_acBasisShort("제3조 관련")`) === "제3조 관련",
      "근거 조문은 휴대폰 한 줄로 줄임");

console.log("5) 별표 카드 표 그리기");
const md = "국내여비지급표\n(단위 : 원)\n| 구분 | 숙박비<br>(1야당) |\n|---|---|\n| 제2호 | 실비<br>(상한액: 서울특별시 100,000) |\n\n비고 : <b>1.</b> 실비";
const out = run(`_annexMdHtml(${JSON.stringify(md)}, "국내여비지급표")`);
check(out.includes("<th>구분</th>") && out.includes("<th>숙박비<br>(1야당)</th>") && /<td( class="sc")?>제2호<\/td>/.test(out), "머리 줄은 th, 나머지는 td, 칸 안 줄바꿈(<br>) 유지");
check(!out.includes("---") && out.includes('annex-ln">(단위 : 원)') && !out.includes('annex-ln">국내여비지급표'), "구분 줄은 빼고, 표 이름(머리와 같은 줄)은 되풀이하지 않음");
check(out.includes("&lt;b&gt;1.&lt;/b&gt;") && !out.includes("<b>1.</b>"), "원문 글은 이스케이프(<br> 만 줄바꿈으로)");

// 검색 카드 조문 고르기(6·7 절 공용): extractRuleArticles 와 그 도우미들
const ART_CONSTS = ["_ADDENDA_RE", "_AMEND_LINE_RE"].map(n => {
  const m = html.match(new RegExp(`const ${n}=.*;\\n`));
  if (!m) throw new Error(`index.html 에 ${n} 가 없습니다`);
  return m[0];
});
const ART_FNS = ["_wantsAddenda", "_cutAddenda", "_isRevNoteOnly", "_dedupeArts", "_artSegs", "_isRegHeadLine", "_stripRegHead",
  "_apxHead", "_apxStart", "_bodyArts", "_addendaArts", "_apxName", "_attLabel", "_apxArts", "extractRuleArticles",
  "_artTitleHit", "_gapHit", "_artExtra", "_artsPack", "_artsByTerms", "_artsLead", "_artsForKw"];

console.log("6) 검색 카드 매칭 조문");
{
  const src6 = [...ART_CONSTS, ...ART_FNS.map(extract)].join("\n");
  const c6 = {};
  vm.createContext(c6);
  vm.runInContext(src6, c6);
  const r6 = code => vm.runInContext(code, c6);
  const addOk = t => r6(`_ADDENDA_RE.test(${JSON.stringify(t)})`);
  check(!addOk(" ③ 제1항을 적용함에 있어 농촌진흥법 부칙<법률 제9957호, 2010. 1. 25>제2조에 따라"),
    "'농촌진흥법 부칙<법률 제9957호…>'(인용)은 부칙 머리 아님 — 인사규정이 제52조 뒤에서 잘리던 문제");
  check(!addOk("같은 영 부칙<대통령령 제123호>에 따라") && !addOk("시행규칙 부칙<농림축산식품부령 제1호>"), "…령 부칙<…령 제N호> 인용도 아님");
  check(!addOk("농촌진흥법 부칙< 법률 제9957호>") && !addOk("농촌진흥법 부칙 ＜ 법률 제9957호 ＞") && !addOk("같은 법 시행령 부칙( 대통령령 제123호)"),
    "꺾쇠 안에 공백이 있어도 법령 부칙 인용은 부칙 머리 아님");
  check(addOk("시행한다. 부칙 ＜ 개정 2022.02.24.＞"), "'부칙 ＜ 개정 …＞'(전각 꺾쇠·공백)은 부칙 머리");
  check(addOk("\n 부 칙 <2021. 10. 28.>\n 제1조") && addOk("시행한다. 부 칙 <제정 2009. 09. 11.>") && addOk("폐지한다.\n\n부칙〈개정 : 운영정보실"),
    "진짜 부칙 머리(줄 머리·줄바꿈 없이 이어진 '부 칙 <날짜>'·'부칙〈개정')는 그대로 인식");
  // 인사규정 모양: 제20조에 법령 부칙 인용, 제53조 직위해제·제72조 징계의 종류, 끝에 부칙
  const arts = [];
  for (let n = 1; n <= 80; n++) {
    const t = { 4: "정의", 20: "임기제 직원의 임용", 34: "승진소요 최저 근무연수", 53: "직위해제", 54: "휴직", 72: "징계의 종류" }[n] || `조문${n}`;
    let b = `제${n}조(${t}) 이 조는 ${t}에 관한 것이다.`;
    if (n === 4 || n === 34) b += " 직위해제 기간은 제외한다.";
    if (n === 20) b += " ③ 제1항을 적용함에 있어 농촌진흥법 부칙<법률 제9957호, 2010. 1. 25>제2조에 따라 육아휴직 대체인력을 둔다.";
    if (n === 54) b += " 육아휴직을 원하면 휴직할 수 있다.";
    if (n === 72) b += " 징계는 파면·해임·감봉·견책으로 한다.";
    arts.push(b);
  }
  const body = "인사규정\n제정 2009. 08. 27.\n" + arts.join("\n") + "\n 부 칙 <2021. 10. 28.>\n제1조(시행일) 이 규정은 공포한 날부터 시행한다.";
  const nos = (fn, ...a) => JSON.parse(r6(`JSON.stringify(Object.assign({}, {list:${fn}(${a.map(x => JSON.stringify(x)).join(",")}).map(x=>x.조문번호), total:${fn}(${a.map(x => JSON.stringify(x)).join(",")}).total}))`));
  check(r6(`_cutAddenda(${JSON.stringify(body)}, '').includes('제72조(징계의 종류)')`) && !r6(`_cutAddenda(${JSON.stringify(body)}, '').includes('공포한 날부터')`),
    "부칙 자르기: 본문 중간 인용에서 자르지 않고 진짜 부칙 머리에서");
  const dj = nos("_artsForKw", body, "직위해제");
  check(dj.list[0] === "53" && dj.list.includes("4") && dj.total === 3, `'직위해제': 제목이 맞는 제53조 먼저, 나머지는 문서 순서(${dj.list}·${dj.total}개)`);
  const yh = nos("_artsForKw", body, "육아휴직");
  check(yh.list[0] === "54" && yh.list.includes("20"), `'육아휴직': 검색어에 제목('휴직')이 든 제54조 먼저(${yh.list})`);
  const gm = nos("_artsByTerms", body, ["감봉", "징계"]);
  check(gm.list[0] === "72" && gm.total === 1, `같은 말 카드: 9번째 조문 뒤의 낱말도 찾음 — 제72조(${gm.list})`);
  const none = nos("_artsByTerms", body, ["복지점수"]);
  check(none.list.length === 0 && none.total === 0, "낱말이 든 조문이 없으면 빈 목록(제1조·연혁 줄을 '매칭'으로 보여 주지 않음)");
  const one = nos("_artsByTerms", "제72조(징계의 종류) 징계는 파면·해임·감봉·견책으로 한다.", []);
  check(one.list[0] === "72" && one.total === 1, "조문 지정('인사규정 제72조 휴직')은 낱말로 거르지 않고 그 조문(빈 낱말 목록)");
  check(r6(`_artsForKw(${JSON.stringify(body)}, "징계").nos.has("72")`), "키워드 일치 조문 번호 집합(nos) — 의미 검색 병합 때 다시 세지 않게");
  const manual = "여비업무 처리 지침\n" + Array.from({ length: 40 }, (_, k) => `- 출장 사례 ${k + 1}: 출장여비는 정산한다.`).join("\n");
  const mm = nos("_artsForKw", manual, "출장");
  check(mm.list.length === 8 && mm.total === 8, `조문 머리 없는 매뉴얼형은 줄 조각 수(40)를 조문 수로 부풀리지 않음(${mm.total})`);
  const dt = "인사규정\n| 제정 2009. 8.24. | 개정 2017.10.24. | 개정 2022. 7.20. |\n| --- | --- | --- |\n| 개정 2010.12.28. |  |  |\n제1조(목적) 인사규정의 목적이다.\n제2조(적용범위) 이에 의한다.\n제 2 장 인 사\n제3조(채용) 채용한다.";
  check(r6(`_stripRegHead(${JSON.stringify(dt.split("제1조")[0])}, "인사규정")`) === "", "제·개정 날짜만 늘어놓은 표는 머리말로 보이지 않음");
  check(r6(`_stripRegHead("우리는 청렴을 다짐한다.\\n개정 2010.1.1.", "윤리헌장")`).includes("청렴"), "글이 있는 머리말은 그대로");
  check(r6(`_bodyArts(${JSON.stringify(dt)}, "", "인사규정").arts.find(x=>x.조문번호==="2").조문내용`) === "제2조(적용범위) 이에 의한다.", "조문 끝에 붙은 다음 장 제목은 뗌");
  const many = nos("_artsForKw", body, "조");
  check(many.list.length === 8 && many.total > 8, `매칭이 많으면 8개만 싣고 total 은 전체 수(${many.total})`);
}

console.log("7) 검색 카드 조문 조각 — 부칙 개정문·머리글·서식 조각");
{
  // 카드 그리기(buildRegCards)까지 꺼내 확인한다 — 강조·본문 꾸미기·개정 메타는 단순한 대역으로
  const c7 = { _REG_ART_TOP: 3 };
  vm.createContext(c7);
  vm.runInContext([...ART_CONSTS, ...[...ART_FNS, "escHtml", "escAttr", "jsStr", "argAttr", "artNoLabel", "_dedupeLines", "_lawGoUrl", "_lawKindOf", "buildRegCards"].map(extract)].join("\n") +
    "\nfunction highlightKwsSafe(h){ return h; } function _kwList(k){ return k?[k]:[]; } function artBodyFrom(a,c){ return escHtml(c); }" +
    "\nfunction _encArg(v){ return encodeURIComponent(v); } function _buildRevMeta(){ return ''; } function guessOrg(){ return ''; }", c7);
  const r7 = code => vm.runInContext(code, c7);
  const J = v => JSON.stringify(v);
  // 실제 '보수규정 시행세칙' 모양: 제목·제정/개정 연혁 → 본문 → 부칙(다른 내규 개정문) → 별표·별지
  const NAME = "보수규정 시행세칙";
  const S = ["보수규정 시행세칙", "", "제정 | 2021. 12. 28. | 내규 | 제646호", "(타)개정 | 2022. 02. 24. | 내규 | 제4-03호", "개정 | 2023. 07. 04. | 내규 | 제4-19호", "",
    "제1장 총 칙",
    "제1조(목적) 이 세칙은 「보수규정」에서 위임한 사항을 정한다.",
    "제10조(신규채용자의 표준가산급 계산방법) 표준가산급은 경력에 따라 계산한다.",
    "제32조 삭제 <2023. 07. 04.>",
    "제33조(시간외근무수당의 종류) 시간외근무수당의 종류는 연장근무수당과 야간근무수당으로 한다.",
    "제35조(연장근무수당) 연장근무수당은 시간외근무명령에 따라 지급한다.",
    "부 칙 <2021. 12. 28.>",
    "제1조(시행일) 이 세칙은 2022년 1월 1일부터 시행한다.",
    "제5조(다른 내규의 개정) ① 내부성과평가규칙 일부를 다음과 같이 개정한다.",
    "제10조제6항 중 “보수규정 제17조의3”을 “보수규정 제19조”로 한다.",
    "② 청원경찰 보수 등에 관한 지침 일부를 다음과 같이 개정한다.",
    "〔별표 2〕기본급 외 수당 지급기준 중 초과근무수당 일부를 아래와 같이 한다. <별표생략>",
    "③ 직원채용지침 일부를 다음과 같이 개정한다.",
    "〔별지 제8호 서식〕을 아래와 같이 신설한다. <별지생략>",
    "부 칙 <2023. 07. 04.>",
    "제1조(시행일) 이 세칙은 2023년 7월 6일부터 시행한다.",
    "〔별표1〕〈제6조제3항 관련〉",
    "차등인상률 산정방법",
    "구분 | S등급 | A등급",
    "[ 별지 제18호 서식 ] 〈제38조 관련〉 <개정 2026.06.11.>",
    "근로계약서",
    "② 사용자는 근로자에게 필요에 의하여 연장, 야간 및 휴일근무를 명할 수 있다."].join("\n");
  const arts = (fn, ...a) => r7(`(()=>{ const r=${fn}(${a.map(J).join(",")}); return JSON.stringify({total:r.total, list:r}); })()`);
  const P = (fn, ...a) => JSON.parse(arts(fn, ...a));
  const card = (items, kw) => r7(`buildRegCards(${J(items)}, ${J(kw)}, 'internal')`);
  const head = h => (h.match(/<div class="reg-art-h">[\s\S]*?<\/div>/) || [""])[0].replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();

  // search-5: 부칙 개정문만 걸린 조각
  check(["제10조제6항 중 “가”를 “나”로 한다.", "제2조를 다음과 같이 한다.", "제41조 다음에 제42조를 신설한다.", "제38조의2를 다음과 같이 신설한다.", "제2조부터 제4조까지 (생략)"]
    .every(t => r7(`_AMEND_LINE_RE.test(${J(t)})`)) && !["제5조(다른 내규의 개정) ① …", "제32조 삭제 <2023. 07. 04.>", "제1조 [계약의 목적]"].some(t => r7(`_AMEND_LINE_RE.test(${J(t)})`)),
    "개정문 지시 줄('제10조제6항 중 …', '제2조를 다음과 같이')은 조문 머리가 아님");
  const ot = P("_artsForKw", S, "초과근무", NAME);
  const o0 = ot.list[0] || {};
  check(ot.list.length === 1 && o0.조문번호 === "" && o0._add === "부칙 <2021. 12. 28.>" && o0._addNo === "제5조" && o0.조문제목 === "다른 내규의 개정" && ot.total === 0,
    `'초과근무'(부칙 개정문에만): 번호 없이 '부칙 <2021. 12. 28.>' 제5조(다른 내규의 개정) 조각, 조문 수 0 (${J(o0).slice(0, 90)})`);
  check(!ot.list.some(a => a.조문번호 === "10") && o0.조문내용.includes("청원경찰 보수 등에 관한 지침") && o0.조문내용.includes("초과근무수당") && o0.조문내용.includes("…"),
    "개정문 '제10조제6항 중 …'을 본문 제10조로 오인하지 않고, 긴 개정문은 어느 내규를 고치는지와 검색어 줄만(…)");
  const syn = P("_artsByTerms", S, ["초과근무", "시간외근무"], NAME);
  check(J(syn.list.map(a => a.조문번호)) === '["33","35"]' && syn.total === 2, `같은 말까지 넣으면 본문의 시간외근무 조문(제33조·제35조)을 고름(${syn.list.map(a => a.조문번호)})`);
  const h5 = card([{ name: NAME, matched_articles: ot.list, matched_count: ot.total }], "초과근무");
  check(h5.includes('art-no art-no-tag">부칙</span>') && h5.includes("_addendaGo(this,'2021. 12. 28.','제5조')") && !h5.includes("previewArticle(this,'10')")
    && head(h5).includes("2021. 12. 28. · 제5조 다른 내규의 개정") && h5.includes(">부칙에만 있음<") && !h5.includes("0개 조문 매칭"),
    `카드: '부칙' 이름표·본문 조문 번호 없이 그 부칙(<2021. 12. 28.> 제5조)의 검색어 위치로·배지 '부칙에만 있음' (${head(h5)})`);
  const h32 = card([{ name: NAME, matched_articles: [{ 조문번호: "32", 조문제목: "", 조문내용: "제32조 삭제 <2023. 07. 04.>" }], matched_count: 1 }], "삭제");
  check((head(h32).match(/제32조/g) || []).length === 1 && head(h32).includes("삭제"), `제목 없는 조문은 번호를 두 번 쓰지 않고 첫 글자를 보여 줌(${head(h32)})`);

  // search-11: 머리글(제목·연혁)·서식 조각
  const all = P("extractRuleArticles", S, "", Infinity, NAME);
  check(all.list[0].조문번호 === "1" && !all.list.some(a => /제646호|제정 \|/.test(a.조문내용)), "규정 전체 조문: 제목·제정/개정 연혁 머리글은 조문이 아님 — 제1조부터");
  const bs = P("_artsForKw", S, "보수규정", NAME);
  check(bs.list.length >= 1 && bs.list.every(a => a.조문번호) && bs.list[0].조문번호 === "1", `검색어가 규정명에 들어 있어도 머리글을 '매칭 조문'으로 세지 않음(${bs.list.map(a => a.조문번호 || '머리글')})`);
  const fm = P("_artsForKw", S, "휴일근무", NAME);
  const f0 = fm.list[0] || {};
  check(fm.list.length === 1 && f0.조문번호 === "" && f0._form && f0._form.label === "별지 제18호 서식" && f0._form.no === "18" && f0.조문제목 === "근로계약서" && fm.total === 0 && f0.조문내용.includes("휴일근무"),
    `서식에만 있으면 머리글 대신 '별지 제18호 서식 근로계약서' 조각(조문 수 0) (${J(f0).slice(0, 90)})`);
  const bt = P("_artsForKw", S, "차등인상률", NAME).list[0] || {};
  check(bt._form && bt._form.label === "별표 1" && bt.조문제목 === "차등인상률 산정방법", `별표에만 있으면 '별표 1 차등인상률 산정방법'(${bt._form && bt._form.label} ${bt.조문제목})`);
  const hf = card([{ name: NAME, matched_articles: fm.list, matched_count: fm.total }], "휴일근무");
  check(hf.includes("_annexGo('보수규정 시행세칙','18','별지')") && hf.includes("서식 보기 →") && hf.includes(">서식에만 있음<") && head(hf).includes("별지 제18호 서식 근로계약서"),
    "카드: 서식 조각은 '별지 제18호 서식' 이름표, 누르면 그 서식 바로 보기, 배지 '서식에만 있음'");
  const ah = v => J(r7(`_apxHead(${J(v)})`));
  check(ah("〔별지 제8호 서식〕을 아래와 같이 신설한다. <별지생략>") === "null" && ah("〔 별표1 〕 위임전결사항을 다음과 같이 한다.") === "null"
    && JSON.parse(ah("[ 별지 제18호 서식 ] 〈제38조 관련〉")).no === "18" && JSON.parse(ah("[별표] <제6조관련> <개정 2025.12.16.>")).kind === "별표"
    && JSON.parse(ah("【 별표 4-1 】 인건비 세부 산정기준")).no === "4-1",
    "별표·별지 머리: 부칙 개정문('…을 아래와 같이 신설한다'·'…다음과 같이 한다')은 아님, 번호 없는 '[별표] <제6조관련>'·'별표 4-1'은 머리");
  const M = "제정 | 2017. 08. 31. | 운영정보실 | 제001호\n개정 | 2026. 06. 23. | 운영지원실 | 제041호\n\n여비업무 처리지침(매뉴얼)\n\n2026. 06. 23.\n\n여비업무 처리 지침(매뉴얼)\n\n- 이 지침은 여비 규정에 따라 여비를 지급한다.\n- 출장 여비는 정산한다.";
  const mm = P("_artsForKw", M, "여비", "여비업무 처리지침");
  check(mm.list.length === 2 && mm.list[0].조문내용.startsWith("- 이 지침은"), `조문 머리 없는 매뉴얼형도 제목·연혁 줄은 빼고(${mm.list.map(a => a.조문내용.slice(0, 8))})`);
  const E = "윤리헌장 및 윤리강령\n제정\n2010. 12. 27.\n내규\n제060호\n윤리헌장\n· 우리는 고객만족 경영을 실천한다.\n윤리강령\n제1장 총 칙\n제1조(목적) 이 강령은 임직원의 윤리를 정한다.";
  const e1 = P("_artsForKw", E, "고객만족", "윤리헌장 및 윤리강령").list[0] || {};
  check(e1.조문제목 === "머리말" && e1.조문내용 === "· 우리는 고객만족 경영을 실천한다." && P("_artsForKw", E, "윤리헌장", "윤리헌장 및 윤리강령").list.length === 0,
    "첫 조문 앞의 진짜 머리말(윤리헌장)은 '머리말'로 남기고, 제목에만 걸리면 빼기");

  // mobile-2: 규정명 일치 카드의 첫 조각이 제목·연혁 덩어리
  const I = "인사규정\n인 사 규 정\n제정 | 2009. 08. 27. | 내규 | 제0006호\n전부개정 | 2021. 10. 28. | 내규 | 제0635호\n\n제1장 총 칙\n" +
    "제1조(목적) 이 규정은 직원의 인사에 관한 기준을 정한다.\n제2조(적용범위) 직원의 인사에 관하여 이 규정에서 정하지 않은 사항은 법령을 따른다.\n제3조(정의) 용어의 뜻은 다음과 같다.\n" +
    "부 칙 <2021. 10. 28.>\n제1조(시행일) 이 규정은 공포한 날부터 시행한다.";
  const ik = P("_artsForKw", I, "인사규정", "인사규정");
  check(ik.list.length === 0 && ik.total === 0, "'인사규정'(규정명에만 있음): 제목·연혁 머리글을 매칭 조문으로 싣지 않음");
  const ld = P("_artsLead", I, "인사규정");
  check(J(ld.list.map(a => a.조문번호)) === '["1","2"]' && ld.list.every(a => a._lead) && ld.total === 0, `규정명 일치 카드는 앞 조문(제1조 목적·제2조) 미리보기, 조문 수 0 (${ld.list.map(a => a.조문번호)})`);
  const hl = card([{ name: "인사규정", _exact: true, matched_articles: ld.list, matched_count: 0 }], "인사규정");
  check(hl.includes('class="reg-lead-note"') && hl.includes(">앞 조문 미리보기<") && head(hl).startsWith("제1조") && !hl.includes("제0006호"),
    "카드: '앞 조문을 보여 줍니다' 안내·배지 '앞 조문 미리보기'·첫 조각은 제1조(제정·개정 연혁 없음)");
}

console.log("8) 가지 조문 표기 — 없는 조문 안내·근거 조문 바로가기");
{
  const c8 = { jumps: [], opened: [] };
  vm.createContext(c8);
  vm.runInContext([..."_acArtLabel artNoLabel _askOpen _wsJumpToArt".split(" ").map(extract),
    "function wsOpen(n,t){ opened.push(n); }",
    "function _wsJumpAfterOpen(n,t,a){ jumps.push(a); }",
    "function _wsFlash(){}", "function _scrollInBox(){ return true; }"].join("\n"), c8);
  const r8 = code => vm.runInContext(code, c8);
  check(r8(`_acArtLabel("32의9")`) === "제32조의9" && r8(`_acArtLabel("7")`) === "제7조", "조문 표기: '32의9' → 제32조의9(예전 '제32의9조')");
  check(r8(`artNoLabel({조문번호:"32의2"})`) === "제32조의2" && r8(`artNoLabel({조문번호:"5",조문가지번호:"2"})`) === "제5조의2"
    && r8(`artNoLabel({조문번호:"5"})`) === "제5조", "검색 카드 조문 머리: 내규 조각 '32의2' → 제32조의2(예전 '제32의2조'), 법령 가지번호 그대로");
  const cardSrc = html.slice(html.indexOf("let no=artNoLabel(a);"), html.indexOf("let no=artNoLabel(a);") + 2000);
  const an = cardSrc.match(/const _an=(no\.match\([^;]*?\)),\s*_artNo=([^;]*?);/);
  check(an && ["제32조의2", "제32의2조", "제5조"].map(no => vm.runInContext(`(()=>{const _an=${an[1]}; return ${an[2]};})()`, Object.assign(c8, { no })))
    .join(",") === "32의2,32의2,5", "카드 조문을 누르면 가지 조문('32의2')으로 이동(예전엔 제32조로)");
  r8(`_askOpen("인사규정", "32의2"); _askOpen("여비규정", "15")`);
  check(JSON.stringify(c8.jumps) === JSON.stringify(["제32조의2", "제15조"]), `근거 조문 바로가기가 찾는 머리 ${JSON.stringify(c8.jumps)}`);
  // 전문 창의 조문 머리('제32조의2(승진…)')를 찾는지 — 예전 '제32의2조'로는 못 찾았다
  const pane = (heads) => ({ querySelectorAll: sel => sel === ".rf-art"
    ? heads.map(h => ({ querySelector: () => ({ textContent: h }), scrollIntoView() {} })) : [] });
  c8.P = pane(["제32조(승진)", "제32조의2(승진심의대상자에 대한 음주운전 전력 여부 점검)", "제33조(승진임용)"]);
  check(r8(`_wsJumpToArt(P, _acArtLabel("32의2"))`) === true && r8(`_wsJumpToArt(P, "제32의2조")`) === false,
    "전문 창에서 '제32조의2' 머리를 찾음(예전 표기로는 못 찾음)");
  const miss = html.slice(html.indexOf("if(d.article_missing && !hasStruct)"), html.indexOf("if(d.article_missing && !hasStruct)") + 600);
  check(miss.includes("_acArtLabel(am.no)") && !miss.includes("제${escHtml(String(am.no))}조"), "없는 조문 안내('「인사규정」에 제32조의9가 없습니다')도 같은 표기 함수");
}

console.log("9) 별표·별지 번호 표기 — 가지 번호('6의2'·'1-1'·'서식1')·번호 없는 별표·검색어 꼴");
{
  const c9 = { _regNameOrig: new Map(), _regNames: new Set() };
  vm.createContext(c9);
  const src9 = [rnorm[0], ...["escHtml", "_acTokens", "_acInternalHits", "_acParseAnnex", "_acAnnexPick", "_attLabel", "_attShort", "_attQuery"].map(extract)].join("\n");
  vm.runInContext(src9 + "\nfor (const t of TITLES) { _regNameOrig.set(_rnorm(t), t); _regNames.add(_rnorm(t)); }", Object.assign(c9, { TITLES: titles }));
  const r9 = code => vm.runInContext(code, c9);
  const pa = v => JSON.parse(r9(`JSON.stringify(_acParseAnnex(${JSON.stringify(v)}))`));
  const p1 = pa("기술평가규정 별지 제6호의2"), p2 = pa("감사규정 시행세칙 별지 제17호 서식1"), p3 = pa("복리후생규칙 별표2의2"), p4 = pa("기술평가규정 별지 제6호의");
  check(p1 && p1.no === "6의2" && p1.kind === "별지", `'별지 제6호의2'(호 뒤 가지 번호) → 6의2 (${JSON.stringify(p1)})`);
  check(p2 && p2.no === "17서식1" && p3 && p3.no === "2의2" && p4 && p4.no === "6의", "'별지 제17호 서식1' → 17서식1, '별표2의2' → 2의2, 치는 중 '제6호의' → 6의");
  const list = [{ no: "1" }, { no: "1-1" }, { no: "2" }, { no: "무번호1" }, { no: "10" }];
  const pk = (no) => JSON.parse(r9(`JSON.stringify(_acAnnexPick(${JSON.stringify(list)}, ${JSON.stringify(no)}, 8).map(x=>x.no))`));
  check(pk("1의1")[0] === "1-1" && pk("1-1")[0] === "1-1", `'1의1'과 '1-1'은 같은 번호로 제안 (${pk("1의1")})`);
  check(pk("").join(",") === "1,1-1,2,10,무번호1", `번호 없이 → 번호 순, 번호 없는 별표는 뒤 (${pk("")})`);
  const lab = (k, n) => r9(`_attLabel(${JSON.stringify(k)}, ${JSON.stringify(n)})`);
  check(lab("별지", "6의2") === "별지 제6호의2 서식" && lab("별지", "17서식1") === "별지 제17호 서식1" && lab("별지", "1-1") === "별지 제1-1호 서식"
    && lab("별표", "2의2") === "별표 2의2" && lab("별표", "무번호1") === "별표" && lab("별지", "5") === "별지 제5호 서식",
    "번호 표기: 별지 제6호의2 서식 · 별지 제17호 서식1 · 별표 2의2 · 번호 없는 별표는 '별표'('제6의2호'·'별표 무번호1' 아님)");
  const qq = (t, k, ref) => r9(`_attQuery(${JSON.stringify(t)}, ${JSON.stringify(k)}, ${JSON.stringify(ref)})`);
  check(qq("여비규정", "별표", "2") === "여비규정 별표2" && qq("재무회계규정 시행세칙", "별표", "일상경비의 범위") === "재무회계규정 시행세칙 별표 일상경비의 범위"
    && qq("기술평가규정", "별지", "6의2") === "기술평가규정 별지6의2" && qq("여비규정", "별표", "") === "여비규정 별표",
    "'서식 보기'·칩·자동완성 검색어: 번호는 붙여서, 번호 없는 별표는 표 이름(서버 _att_query 와 같은 꼴 — test_api_safety 38)");
  check(r9(`_attShort('별표', {no:'무번호5', name:'일상경비의 범위'})`) === "별표 · 일상경비의 범위" && r9(`_attShort('별지', {no:'9서식1'})`) === "별지 9 서식1",
    "칩 이름: 번호 없는 별표는 '별표 · 표 이름'");
  const hh = JSON.parse(r9(`JSON.stringify(_acInternalHits("기술평가규정 별지 제6호의2 서식", 3))`));
  check(hh[0] === "기술평가규정", `'기술평가규정 별지 제6호의2 서식'도 규정명 제안이 그대로(번호 낱말은 이름 비교에서 뺌) (${hh})`);
}

console.log("10) 휴대폰 화면 위치 — 결과·새 창으로 굴리기, 창 안에서만 이동, 목차 이름, 카드 조문 접기, 교차 결과 바로가기");
{
  const c10 = {};
  vm.createContext(c10);
  vm.runInContext(["escHtml", "_revealDelta", "_boxScrollTop", "_artFoldPlan", "_tocLabel", "_crossJumpSync"].map(extract).join("\n"), c10);
  const r10 = code => vm.runInContext(code, c10);
  // 390×844 휴대폰: 상단바는 함께 올라가고(0) 하단 탭 60px. 결과 머리(#status)가 y=927(첫 화면 밖)
  check(r10("_revealDelta(927, 3000, 844, 0, 60, {frac:0.5})") === 919, "mobile-1: 첫 화면 밖 결과 머리 → 화면 위끝(8px 아래)으로 굴림");
  check(r10("_revealDelta(8, 3000, 844, 0, 60, {frac:0.5, up:false})") === 0, "이미 보이면 그대로(결과가 다 그려진 뒤 다시 불러도 흔들리지 않음)");
  check(r10("_revealDelta(-900, 3000, 844, 0, 60, {up:false})") === 0 && r10("_revealDelta(-900, 3000, 844, 0, 60)") === -908,
    "읽다 내려간 자리에서 위로 되돌리지 않음(up:false) · 기본은 위로도 맞춤");
  check(r10("_revealDelta(1147, 768, 844, 0, 60, {frac:1})") === 1139, "mobile-1: 자동완성·랭킹·목록으로 연 새 창(y=1147) → 창 머리가 화면 위끝으로");
  // PC 1366×900: 상단바 109px 가 화면에 붙어 있음
  check(r10("_revealDelta(80, 690, 900, 109, 0, {frac:1})") === -37, "reader-4: 창 머리가 상단바(109px) 밑에 가리면 끌어내림");
  check(r10("_revealDelta(743, 690, 900, 109, 0, {frac:1})") === 626, "reader-4: 체계도·Ctrl+K 로 연 창이 화면 아래(743)에 머리만 보이면 창 전체가 보이게");
  check(r10("_revealDelta(180, 690, 900, 109, 0, {frac:1})") === 0, "창 전체가 이미 보이면(나란히 연 두 번째 창 등) 페이지를 굴리지 않음");
  check(r10("_boxScrollTop(0, 5000, 20, 636, 'center')") === 4692 && r10("_boxScrollTop(1200, 300, 40, 684, 'start')") === 1492
    && r10("_boxScrollTop(100, 50, 40, 684, 'nearest')") === 100, "창 본문 안 스크롤 위치 계산(가운데·위끝·이미 보이면 그대로)");
  check(!/scrollIntoView/.test(extract("_wsHighlight")) && !/scrollIntoView/.test(extract("_wsJumpToArt")) && !/scrollIntoView/.test(extract("_wsToc"))
    && !/scrollIntoView/.test(extract("wsJumpArt")) && !/scrollIntoView/.test(extract("_wsScrollToArtInternal")),
    "reader-4: 강조·조문 이동·목차는 창 본문만 굴림(scrollIntoView 로 페이지까지 굴리지 않음)");
  check(/_wsReveal\(document\.getElementById\('wspane_'\+id\)\)/.test(extract("wsOpen")) && /_revealResults\(\)/.test(extract("doSearch"))
    && /_revealResults\(\{up:false\}\)/.test(extract("doSearch")), "wsOpen 은 새 창을, doSearch 는 결과 머리를 보이게");
  check(/max-width:1023px/.test(extract("_revealResults")), "검색 결과로 굴리기는 좁은 화면(≤1023px)만 — PC 는 그대로");
  // reader-1: 목차 이름에 조문 제목
  check(r10("_tocLabel('제5조(여행일수의 계산)')") === "제5조 여행일수의 계산" && r10("_tocLabel('제 15 조의 2 ( 일비 )')") === "제15조의2 일비"
    && r10("_tocLabel('제7조')") === "제7조" && r10("_tocLabel('제1장 총 칙')") === "", "reader-1: 목차 항목 '제5조 여행일수의 계산'(번호+제목)");
  check(r10("_tocLabel('제5조의2(특례)').split(' ')[0]") !== "제5조", "mobile-3: ⤢ 이어 보기는 번호까지 같은 조문(제5조 ≠ 제5조의2)");
  const tocSrc = extract("_wsToc");
  check(/toc\.style\.top=/.test(tocSrc) && /_wsCurHead\(/.test(tocSrc) && /aria-current/.test(tocSrc), "목차를 창 머리 바로 아래에 띄우고 지금 보는 조문 표시");
  check(/return wsZoom\(id\)/.test(extract("wsExpand")),
    "mobile-3: 내규 ⤢ 는 같은 창을 크게 펼침(다른 패널로 옮기지 않아 읽던 조문 위치 그대로)");
  // search-8: 긴 조문 접기
  const plan = (h, hit, o) => JSON.stringify(r10(`_artFoldPlan(${JSON.stringify(h)}, ${JSON.stringify(hit)}${o ? "," + JSON.stringify(o) : ""})`));
  check(plan([105, 53, 131, 53, 79, 105, 105, 53, 79, 53], [0, 0, 0, 0, 0, 1, 0, 0, 0, 0]) === "[0,5]", "search-8: 첫 문단 + 검색어 문단만(260px 안), 나머지는 접음");
  check(plan([105, 53, 131, 53, 79, 105, 105, 53, 79, 53], [0, 0, 0, 0, 1, 0, 0, 0, 0, 0], {budget: 400}) === "[0,3,4,5]", "검색어 문단 앞뒤 한 문단씩(자리가 있으면)");
  check(plan([105, 15, 300, 40, 200], [0, 0, 1, 0, 0]) === "[0,2]", "첫 검색어 문단은 길어도 보임");
  check(plan([26, 131, 79, 79, 26, 200], [0, 0, 0, 0, 0, 0]) === "[0,1,2]", "검색어가 제목에만 있으면 앞에서부터");
  check(plan([131], [1]) === "null" && plan([79, 105, 131], [1, 1, 0]) === "null" && plan([300, 50, 50], [0, 0, 0]) === "null",
    "짧은 조문·접어도 120px 미만 줄어드는 조문은 접지 않음");
  check(/max-width:720px/.test(extract("_artFoldAll")) && /stopPropagation/.test(extract("_artFoldAll")), "접기는 휴대폰 폭만 · '조문 전체 보기'는 카드의 전문 열기와 겹치지 않음");
  // law-8: 1열에서 교차 결과 바로가기
  const mkDoc = (wide, wsOpen, hasCard) => {
    const j = { hidden: true, innerHTML: "" };
    const card = { querySelector: s => (s === ".int-badge" ? { textContent: "법령 검색" } : s === ".int-cnt-badge" ? { textContent: "3개 법령" } : null) };
    c10.document = { getElementById: id => ({ crossJump: j, internalResults: { querySelector: () => (hasCard ? card : null) }, resSplit: { style: { display: wsOpen ? "none" : "" } } })[id] };
    c10.matchMedia = () => ({ matches: wide });
    r10("_crossJumpSync()");
    return j;
  };
  const jm = mkDoc(false, false, true);
  check(!jm.hidden && jm.innerHTML.includes("법령 검색") && jm.innerHTML.includes("3개 법령") && jm.innerHTML.includes("아래에서 보기"),
    "law-8: 휴대폰(1열)에서 '법령 검색 3개 법령 · 아래에서 보기 ↓' 바로가기");
  check(mkDoc(true, false, true).hidden && mkDoc(false, true, true).hidden && mkDoc(false, false, false).hidden,
    "넓은 화면(2열)·작업공간을 연 동안·교차 카드가 없으면 숨김");
}

console.log("11) 고장 난 버튼 — 최근 개정일순 정렬·내규 오류 점검·⤢ 크게 보기");
{
  const c11 = { _regMeta: new Map() };
  vm.createContext(c11);
  vm.runInContext([rnorm[0], ...["escHtml", "escAttr", "_revParseYmd", "_revSortKey", "_revYmdLabel", "_extractRevInfo",
    "_sortRegItems", "_ruleCheckAnalyze", "_wsZoomFace", "wsPaneHtml"].map(extract)].join("\n"), c11);
  const r11 = code => vm.runInContext(code, c11);
  // critic-6: '2026년도 10월 개정'이 글자 순으로 '6월'보다 뒤로 밀리던 문제
  const meta = { "보수규정": "2026년도 10월 개정", "인사규정": "2026년도 6월 2일 개정", "위임전결규칙": "2026년도 6월 11일 개정",
    "복리후생규칙": "2026년도 4월 27일 개정", "그린바이오 벤처캠퍼스 운영규정": "2025년도 12월 15일 제정", "정관": "2025년도 1월 일부개정",
    "청원경찰 보수등에 관한 지침": "2026년도 10월 개정", "보수규정 시행세칙": "2026년도 10월 개정" };
  for (const [k, v] of Object.entries(meta)) r11(`_regMeta.set(_rnorm(${JSON.stringify(k)}), {revision:${JSON.stringify(v)}, history:[]})`);
  const names = ["인사규정", "정관", "복리후생규칙", "위임전결규칙", "보수규정 시행세칙", "그린바이오 벤처캠퍼스 운영규정", "청원경찰 보수등에 관한 지침", "보수규정", "개정표기만 있는 규칙"];
  const items = JSON.stringify(names.map(n => n === "개정표기만 있는 규칙"
    ? { name: n, matched_articles: [{ "조문내용": "제3조(보수) 보수는 … <개정 2026.07.30.>" }] } : { name: n }));
  const sorted = JSON.parse(r11(`JSON.stringify(_sortRegItems(${items}, 'internal', 'rev', '보수').map(x=>x.name))`));
  check(sorted.slice(0, 3).join(",") === "보수규정,보수규정 시행세칙,청원경찰 보수등에 관한 지침",
    `최근 개정일순: 2026년도 10월이 맨 위, 같은 날짜끼리는 관련도 순서(이름에 검색어) 유지(${sorted.slice(0, 3)})`);
  check(sorted.indexOf("개정표기만 있는 규칙") === 3 && sorted.indexOf("위임전결규칙") < sorted.indexOf("인사규정")
        && sorted.indexOf("그린바이오 벤처캠퍼스 운영규정") < sorted.indexOf("정관") && sorted.at(-1) === "정관",
    `조문 개정 표기(2026.07.30)도 날짜로, 6월 11일 > 6월 2일, 2025년도 12월 > 1월(${sorted})`);
  check(r11(`_revYmdLabel("2026년도 10월 개정")`) === "2026.10" && r11(`_revYmdLabel("2026년도 6월 2일 개정")`) === "2026.06.02"
        && r11(`_revYmdLabel("2026.7.30")`) === "2026.07.30" && r11(`_revYmdLabel("")`) === "",
    "CSV '개정일' 열: YYYY.MM(.DD) 형식(엑셀에서 다시 정렬 가능)");

  // critic-4: 정상 규정에 '오류'가 뜨던 문제 — 부칙의 제1조, ｢ ｣ 인용, '1)' 목록, 별표 표 안의 '제N조'
  const rc = t => JSON.parse(r11(`JSON.stringify(_ruleCheckAnalyze(${JSON.stringify(t)}))`));
  const sev = (f, s) => f.filter(x => x.sev === s);
  const normal = ["복무규정", "제정 2009. 08. 27.", "제1장 총칙",
    "제1조(목적) 이 규정은 직원의 복무에 관하여 필요한 사항을 정한다.",
    "제2조(근무시간) ① 근무시간은 ｢ 근로기준법 ｣ 제50조에 따른다. ② 「근로기준법」 제60조 및 제61조, 같은 법 시행령 제33조를 준용한다.",
    "제3조(휴가) 다음 1)부터 3)까지의 어느 하나에 해당하면 휴가를 줄 수 있다(제2조에 따른 근무시간은 제외한다).",
    " 1) 본인의 결혼", " 2) 자녀의 결혼", " 가) 그 밖의 경우", " 예) 배우자 출산",
    "제4조(위임) 인사규정 제52조 및 제53조(명예퇴직)에 따라 원장이 정한다. 정관 제16조 내지 제24조를 준용한다.",
    "제4조의2(특례) 공공기관의 운영에 관한 법률(이하 \"공운법\"이라 한다) 제46조를 준용한다. 개정할 때에는 “ 제0조의2 ”로 표시한다.",
    "제5조(서식) 신청은 별표 1과 별지 제1호 서식에 따른다.",
    "부 칙 <2021. 07. 22.>", "제1조(시행일) 이 규정은 2021년 8월 1일부터 시행한다.",
    "제2조(다른 내규의 개정) 「여비규정」 제3조제5호 중 \"제8조\"를 \"제14조\"로 한다.",
    "부 칙 2022. 02. 24. (직제규정)", "①(시행일) 이 규정은 2022년 3월 1일부터 시행한다.",
    "부 칙 <2025. 02. 27.>", "제1조(시행일) 이 규정은 2025년 3월 1일부터 시행한다.", "제2조(적용례) 제34조는 이 규정 시행 전 출산한 경우에도 적용한다.",
    "[ 별표1 ] 〈 제27조제1항 및 제30조 관련 〉", "구분 | 일수", "1) 결혼 | 5", "[별지 제1호 서식]", "신청서 (",
  ].join("\n");
  const nf = rc(normal);
  check(sev(nf, "error").length === 0 && sev(nf, "warn").length === 0,
    `정상 규정 모양: 부칙 제1조·｢ ｣ 인용·'1)' 목록·별표 표 → 오류·주의 없음(${JSON.stringify([...sev(nf, "error"), ...sev(nf, "warn")].map(x => x.msg))})`);
  const dup = rc(normal.replace("제5조(서식)", "제4조(서식)"));
  check(sev(dup, "error").some(x => x.cat === "조문 중복" && x.msg.includes("제4조")), "본칙 안의 진짜 번호 중복은 그대로 '오류'");
  const ref = rc(normal.replace("휴가를 줄 수 있다(", "휴가를 줄 수 있다. 제9조에 따른다("));
  check(sev(ref, "warn").some(x => x.cat === "끊긴 참조" && x.msg.includes("제9조")), "이 규정에 없는 조문을 가리키면 '주의'(끊긴 참조)");
  const par = rc(normal.replace("근무시간은 제외한다).", "근무시간은 제외한다."));
  check(sev(par, "warn").some(x => x.cat === "괄호 짝" && x.msg.includes("제2조에 따른")), "닫히지 않은 괄호는 '주의'로, 짝이 안 맞는 자리를 보여 줌");
  const noHead = rc(normal.replace("부 칙 <2021. 07. 22.>\n", ""));
  check(sev(noHead, "error").length === 0 && noHead.some(x => x.cat === "부칙" && x.msg.includes("부 칙")),
    "부칙 머리 없이 '제1조(시행일)'이 오면 부칙으로 보고(중복·역순 아님) 머리 빠짐만 알림");
  check(rc(normal.replace("제4조의2(특례)", "제4조2(특례)")).some(x => x.cat === "조문 표기" && x.msg.includes("제4조2")),
    "'제4조2(…)'는 가지조문으로 읽고(중복 아님) 표기만 알림");

  // reader-6: 내규 창의 ⤢ 는 같은 창 '크게 보기'(기능 유지), 법령 창 ⤢ 는 전체화면(개정이력·비교·인쇄)
  Object.assign(c11, { _wsMode: "tile", _wsDir: "row", _revIsWatched: () => false, _icon: () => "", wsBodyHtml: () => "" });
  const pane = (docType, zoom) => r11(`wsPaneHtml(${JSON.stringify({ id: 7, name: "여비규정", docType, zoom })}, '', {first:true,last:true})`);
  const pi = pane("internal", false), pz = pane("internal", true), pl = pane("law", false);
  check(pi.includes('onclick="wsZoom(7)"') && !pi.includes("wsExpand(") && pi.includes("크게 보기") && !/AI·메모/.test(pi + pl),
    "내규 창 ⤢ = 크게 보기(전문 패널로 옮기지 않음), 툴팁에 없앤 'AI' 기능 없음");
  check(pi.includes('onclick="_wsOrig(7)"') && pi.includes('onclick="_wsToc(7)"') && pi.includes('onclick="wsRuleCheck(7)"'),
    "내규 창 머리에 목차·오류 점검·원본 보기(예전엔 ⤢ 전문 패널에만 있던 원본 보기)");
  check(pz.includes("ws-pane ws-zoom") && pz.includes("원래") && pz.includes('aria-pressed="true"'), "크게 본 상태: ws-zoom·원래·눌림 표시(다시 그려도 유지)");
  check(pl.includes('onclick="wsExpand(7)"') && pl.includes("개정이력·비교·인쇄"), "법령 창 ⤢ 는 전체화면(개정이력·비교·인쇄)");
}

console.log("13) 통합 검토 2차 고침 — 크게 보기를 닫으면 페이지 위치 그대로, 오류 점검의 자기 규정 인용·이어진 법령 인용·목록 번호 인용");
{
  // buttons-1: 크게 본 창은 position:fixed 라 페이지가 짧아져 스크롤이 잘림(휴대폰 709 → 130) → 닫을 때(⤡·Esc·최소화) 되돌림
  const cls = new Set(), paneCls = { 1: new Set(), 2: new Set() };
  const win = { scrollX: 0, scrollY: 709, scrollTo(x, y) { this.scrollY = y; } };
  const clamp = () => { if ([...Object.values(paneCls)].some(s => s.has("ws-zoom"))) win.scrollY = Math.min(win.scrollY, 130); };
  const el = id => ({ id: "wspane_" + id, classList: { toggle: (k, on) => { on ? paneCls[id].add(k) : paneCls[id].delete(k); clamp(); } } });
  const document = {
    body: { classList: { contains: k => cls.has(k), toggle: (k, on) => { on ? cls.add(k) : cls.delete(k); } } },
    querySelectorAll: () => [el(1), el(2)],
    getElementById: id => /^wspane_/.test(id) ? el(+id.slice(7))
      : { setAttribute() {}, focus() {}, set textContent(v) {}, set innerHTML(v) {}, set title(v) {} },
  };
  const c13 = { document, window: win, _wsPanes: [{ id: 1, zoom: false }, { id: 2, zoom: false }] };
  vm.createContext(c13);
  c13._icon = () => "";
  const zy = html.match(/let _wsZoomY=null;\n/);
  check(!!zy, "index.html 에 _wsZoomY(크게 보기 직전 페이지 위치)");
  vm.runInContext([zy ? zy[0] : "", ...["_wsZoomFace", "wsZoom", "_wsZoomOff", "_wsSyncZoom"].map(extract)].join("\n"), c13);
  const r13 = code => vm.runInContext(code, c13);
  r13("wsZoom(2)");
  const during = win.scrollY;
  r13("wsZoom(2)");
  check(during === 130 && win.scrollY === 709 && !cls.has("ws-zoomed"), `⤡: 크게 보는 동안 잘린 스크롤(${during})을 켜기 전 위치로 되돌림(${win.scrollY})`);
  r13("wsZoom(1)"); r13("_wsZoomOff()");
  check(win.scrollY === 709, `Esc(_wsZoomOff)도 같은 위치로(${win.scrollY})`);
  win.scrollY = 1491; r13("wsZoom(2)"); r13("_wsPanes[1].zoom=false; _wsPanes[1].minimized=true; _wsSyncZoom()");
  check(win.scrollY === 1491, `크게 본 창을 최소화(다시 그리기)해도 위치를 되돌림(${win.scrollY})`);
  r13("_wsPanes[1].minimized=false"); win.scrollY = 500; r13("_wsSyncZoom()");
  check(win.scrollY === 500, "크게 보기가 아니었으면 페이지를 건드리지 않음");

  // buttons-3·6: 오류 점검 — 자기 규정 인용은 이 규정 조문으로, 같은 법령의 이어진 인용·목록 번호 인용은 오탐 아님
  const c13r = {};
  vm.createContext(c13r);
  vm.runInContext(extract("_ruleCheckAnalyze"), c13r);
  const rc = (t, n) => JSON.parse(vm.runInContext(`JSON.stringify(_ruleCheckAnalyze(${JSON.stringify(t)}, ${JSON.stringify(n || "")}))`, c13r));
  const doc = (x, self = "이 규정은") => `제1조(목적) ${self} 신청 절차를 정함을 목적으로 한다.\n제2조(신청) ① 신청 절차는 ${x}에 따른다.\n② 신청서는 담당 부서에 낸다.\n제3조(처리) 담당 부서는 신청을 처리한다.\n부 칙\n이 규정은 2024년 1월 1일부터 시행한다.`;
  const broken = f => f.some(x => x.cat === "끊긴 참조" && x.msg.includes("제9조"));
  check(["이 규정 제9조", "본 규정 제9조", "이 규정 제3조 및 제9조", "「여비규정」 제3조 및 이 규정 제9조"].every(x => broken(rc(doc(x)))),
    "'이 규정 제9조'·'본 규정 제9조'(자기 규정 인용)가 없는 조문을 가리키면 '끊긴 참조'(예전엔 다른 규정 인용으로 빼서 놓침)");
  check(broken(rc(doc("이 규칙 제9조", "이 규칙은"), "안전보건관리규칙")) && broken(rc(doc("이 세칙 제9조", "이 세칙은"), "인사규정 시행세칙"))
        && broken(rc(doc("이 지침 제9조"), "성희롱·성폭력·괴롭힘·스토킹 예방 및 처리지침")),
    "자기를 부르는 말은 이름 끝말·제1조 '이 ○○은'으로(이 규칙·이 세칙·이 지침)");
  check(!broken(rc(doc("본 세칙 제9조", "이 지침은"), "임금피크제 운영지침")) && !broken(rc(doc("동 규정 제9조")))
        && !broken(rc(doc("같은 규정 제9조"))) && !broken(rc(doc("직원이 규정 제9조"))) && !broken(rc(doc("여비규정 제9조")))
        && rc(doc("이 규정 제3조")).every(x => x.cat !== "끊긴 참조"),
    "끝말이 다른 '본 세칙'(지침 안)·'동 규정'·'같은 규정'·조사 '이' 뒤 '규정'(모규정)·다른 규정 인용·있는 조문은 그대로");
  const chain = "제1조(목적) 이 규정은 이사회 운영을 정한다.\n제2조(구성) 위원은 다음 각 호와 같다.\n2. 「근로자참여 및 협력증진에 관한 법률」제6조제2항의 근로자위원 또는 제26조에 따른 고충처리위원\n제3조(회의) 회의는 제2조에 따른다.\n부 칙\n이 규정은 2024년 1월 1일부터 시행한다.";
  check(rc(chain, "이사회 운영규정").every(x => x.cat !== "끊긴 참조"),
    "「○○법」 제6조제2항의 근로자위원 또는 제26조 → 제26조도 그 법의 조문(이어진 인용)");
  const list = "제1조(목적) 이 지침은 여비 업무를 정한다.\n제2조(운임)\n1) 국내 운임과 숙박비\n◈ 법인개별카드의 사용에 관하여는 위 1)국내 운임과 숙박비에서 정한 사항을 따른다.\n【참고】공무원여비업무 처리기준 Ⅱ-3-다, Ⅳ-2-라-2)\n【참고】공무원여비업무 처리기준 Ⅳ-2-라-2)-나)\n제3조(기타) 숙박비(위 1)는 실비로 한다. 주소는 씨앗길 232(상정리 645-1)이다.\n부 칙\n이 지침은 2024년 1월 1일부터 시행한다.";
  const par13 = f => f.filter(x => x.cat === "괄호 짝");
  check(par13(rc(list, "여비업무 처리지침")).length === 0,
    `'위 1)국내 운임…'·다른 문서 목차 번호 'Ⅳ-2-라-2)-나)'는 괄호 짝으로 세지 않음(${JSON.stringify(par13(rc(list, "여비업무 처리지침")).map(x => x.msg))})`);
  check(par13(rc(list.replace("실비로 한다.", "실비 (서울특별시 : 10만원, 그 밖의 지역은 7만원으로 한다."), "여비업무 처리지침")).length === 1,
    "진짜 닫히지 않은 괄호(여비업무 처리지침 표의 '실비 (서울특별시 …')는 그대로 '주의'");
}

console.log("12) 통합 검토 고침(화면) — 카드 조문 고르기·서식 조각 번호·부칙 조각·칩·좁은 창·목록으로·조문 접기");
{
  // 카드 조문 고르기·조각·카드 그리기(7 절과 같은 대역) + 공용 _cardArts·_addendaAt
  const c12 = { _REG_ART_TOP: 3 };
  vm.createContext(c12);
  vm.runInContext([rnorm[0], ...ART_CONSTS, ...[...ART_FNS, "escHtml", "escAttr", "jsStr", "argAttr", "_acArtLabel", "artNoLabel", "_dedupeLines", "_lawGoUrl", "_lawKindOf", "buildRegCards", "_cardArts", "_addendaAt"].map(extract)].join("\n") +
    "\nfunction highlightKwsSafe(h){ return h; } function _kwList(k){ return k?[k]:[]; } function artBodyFrom(a,c){ return escHtml(c); }" +
    "\nfunction _encArg(v){ return encodeURIComponent(v); } function _buildRevMeta(){ return ''; } function guessOrg(){ return ''; }", c12);
  const r12 = code => vm.runInContext(code, c12);
  const J = v => JSON.stringify(v);
  const pick = (d, it, q, name, content) => JSON.parse(r12(`(()=>{ const a=_cardArts(${J(d)}, ${J(it)}, ${J(q)}, ${J(name)}, ${J(content)});
    return JSON.stringify({nos:a.map(x=>x.조문번호), total:a.total, add:a.map(x=>x._add||''), form:a.map(x=>x._form?x._form.label:''), lead:a.map(x=>!!x._lead)}); })()`));

  // cards-1: 같은 말로 넓힌 검색에서 검색어로 바로 찾은 카드 — 검색어가 든 조문(제목 일치 먼저), 배지 수도 검색어 기준
  const BOSU = ["보수규정", "제1조(목적) 이 규정은 직원에게 지급하는 급여의 기준을 정한다.",
    "제3조(공무직 중 청원경찰의 보수) 청원경찰의 보수는 따로 정한다.",
    "제4조(정의) ① 이 규정에서 \"보수\"란 기본급과 수당을 말한다. ② \"임금\"·\"급여\"·\"봉급\"은 보수와 같다.",
    "제5조(보수 지급방법) 보수는 계좌로 지급한다.",
    "제34조(퇴직금) 퇴직금은 평균임금과 급여를 기준으로 계산한다.",
    "제37조(임금피크제 운영) 임금피크제 대상자의 보수는 임금과 급여를 줄여 정한다."].join("\n");
  const dSyn = { expand_terms: ["보수", "급여", "임금", "봉급"] };
  const b1 = pick(dSyn, {}, "보수", "보수규정", BOSU);
  check(J(b1.nos) === '["3","5","4","37"]' && b1.total === 4,
    `cards-1 '보수': 제목에 검색어가 든 제3조·제5조 먼저, 검색어 없는 제34조 퇴직금(임금·급여만)은 빠지고 배지는 검색어 조문 수 4 (${b1.nos}·${b1.total})`);
  const EDU = ["인사규정", "제5조(인사운영의 기본원칙) 교육훈련 결과를 인사에 반영한다.",
    "제34조(승진소요 최저 근무연수) 승진에 필요한 최저 근무연수는 다음과 같다.",
    "제54조(휴직) 국외 연수 기간은 휴직으로 본다.",
    "제65조(교육훈련) 원장은 직원의 교육훈련 계획을 세운다."].join("\n");
  const e1 = pick({ expand_terms: ["교육훈련", "직무교육", "연수"] }, {}, "교육훈련", "인사규정", EDU);
  check(e1.nos[0] === "65" && !e1.nos.includes("34") && !e1.nos.includes("54") && e1.total === 2,
    `cards-1 '교육훈련': 제65조 교육훈련이 첫째, '근무연수' 속 '연수'로만 걸린 제34조·제54조는 고르지 않음 (${e1.nos}·${e1.total})`);
  const OT = ["보수규정 시행세칙", "제32조(시간외근무수당의 종류) 시간외근무수당은 연장근무수당으로 한다.", "제33조(지급) 수당은 매월 지급한다.",
    "부 칙 <2021. 12. 28.>", "제5조(다른 내규의 개정) 초과근무수당을 시간외근무수당으로 한다."].join("\n");
  const o1 = pick({ expand_terms: ["초과근무", "시간외근무"] }, {}, "초과근무", "보수규정 시행세칙", OT);
  check(J(o1.nos) === '["32"]' && o1.total === 1, `검색어가 부칙에만 있을 때만 같은 말(시간외근무)로 본문 조문 — '초과근무' → 제32조 (${o1.nos})`);
  const o2 = pick({}, {}, "초과근무", "보수규정 시행세칙", OT);
  check(o2.nos.length === 1 && o2.add[0] === "부칙 <2021. 12. 28.>" && o2.total === 0, "같은 말이 없는 검색이면 부칙 조각(이름표)");
  // cards-7: 같은 말로 찾은 규정(via)인데 그 말이 본문 조문에 없으면 그 말로 부칙·서식 조각 — '0개 조문 매칭'·빈 미리보기 대신
  const VIA = ["내규관리규칙", "제1조(목적) 이 규칙은 내규 관리에 관한 사항을 정한다.", "부 칙 <2020. 03. 20.>", "제2조(다른 내규의 개정) 시간외근무 지침을 폐지한다."].join("\n");
  const v1 = pick({ expand_terms: ["초과근무", "시간외근무"] }, { via: "시간외근무" }, "초과근무", "내규관리규칙", VIA);
  check(v1.nos.length === 1 && v1.add[0] === "부칙 <2020. 03. 20.>", `cards-7: 같은 말 카드가 본문에 그 말이 없으면 부칙 조각 (${J(v1.add)})`);
  const v2 = pick({ expand_terms: ["초과근무", "시간외근무"] }, { via: "시간외근무" }, "초과근무", "보수규정 시행세칙", OT);
  check(J(v2.nos) === '["32"]', "같은 말 카드는 같은 말이 든 본문 조문");
  check(/_cardArts\(d, it, q, nm, content\)/.test(extract("renderCrossPanel")) && /_cardArts\(d, it, q, name, content\)/.test(extract("renderInternalResults")),
    "cards-7: 법령 검색의 '관련 내규' 카드도 내규 결과와 같은 조문 고르기(_cardArts — 같은 말·앞 조문 미리보기)");
  const ld = pick({}, {}, "인사규정", "인사규정", "인사규정\n제정 | 2009. 08. 27. | 내규 | 제0006호\n\n제1장 총 칙\n제1조(목적) 직원의 인사 기준을 정한다.\n제2조(적용범위) 직원에게 적용한다.");
  check(ld.lead.length === 2 && ld.lead.every(Boolean) && J(ld.nos) === '["1","2"]', `규정명 일치 카드는 앞 조문 미리보기(그대로) (${J(ld)})`);

  // cards-2·annex-2: 서식 머리 번호를 서버(reg_attach)와 같이 — 호 뒤 가지 번호·서식N·❲❳·긴 근거·붙여 쓴 머리
  const ah = v => JSON.parse(J(r12(`_apxHead(${J(v)})`)));
  const heads = [["〔 별지 제6호의2 서식 〕< 제40조제4항 관련> <개정 2023.12.14.>", "별지", "6의2"], ["[별지 제9호 서식2] <제29조 관련>", "별지", "9서식2"],
    ["[별지 제17호 서식1] <제45조제1항 관련>", "별지", "17서식1"], ["❲별지 제12호 서식❳〈제55조제2항 관련〉<개정 2020.03.20.>", "별지", "12"],
    ["〔 별표 2 〕〈 제10조부터 제13조까지 및 제15조제1항 관련 〉 <개정 2015.01.30., 2023.05.15.>", "별표", "2"],
    ["[별표 5]종자피해 유형 및 보상 기준<제12장제67, 68조 관련>", "별표", "5"], ["【 별표 4-1 】 인건비 세부 산정기준", "별표", "4-1"], ["[별표] <제6조관련>", "별표", ""]];
  const hb = heads.filter(([l, k, n]) => { const h = ah(l); return !h || h.kind !== k || h.no !== n; });
  check(!hb.length, `cards-2·annex-2: 별표·별지 머리 번호가 서버와 같음 — 6의2·9서식2·❲12❳·긴 '〈…관련〉'·'[별표 5]종자피해…' (${J(hb.map(x => x[0].slice(0, 16)))})`);
  check(ah("[ 별표1 ] 에서 정한 전문 자격 소지자") === null && ah("〔별지 제8호 서식〕을 아래와 같이 신설한다. <별지생략>") === null
    && ah("[별표 3] 전문직위표를 [별지 1]과 같이 하고, 시행일 이전에 행한 사항은 2024년 2월 1일부터 적용한 것으로 본다.") === null,
    "본문 속 인용('[ 별표1 ] 에서 정한')·부칙 개정문은 머리가 아님");
  const del = ah("[별지 제5호 서식] <제12조제2항 관련> 삭제 <2020.12.18>");
  check(del && del.deleted && ah("[ 별표 1 ] 삭제 <2020.03.20.>").deleted && !ah("[별지 제3호 서식] 개인정보 삭제 요청서").deleted,
    "삭제 표기는 근거 뒤에 있어도 삭제('<제12조제2항 관련> 삭제 <2020.12.18>'), 이름 속 '삭제'는 아님");
  const TECH = ["기술평가규정", "제1조(목적) 기술평가에 관한 사항을 정한다.", "〔 별지 제6호 서식 〕< 제40조제2항 관련>", "농식품 기술평가 수행기관 선정평가표", "평가항목 | 배점",
    "〔 별지 제6호의2 서식 〕< 제40조제4항 관련> <개정 2023.12.14.>", "농식품 기술평가 수행기관 최종평가표", "매출원가율 | 10"].join("\n");
  const t6 = JSON.parse(r12(`JSON.stringify(_artsForKw(${J(TECH)}, "매출원가율", "기술평가규정")[0]||null)`));
  const h6 = r12(`buildRegCards([{name:"기술평가규정", matched_articles:_artsForKw(${J(TECH)}, "매출원가율", "기술평가규정"), matched_count:0}], "매출원가율", "internal")`);
  check(t6 && t6._form.no === "6의2" && t6._form.label === "별지 제6호의2 서식" && t6.조문제목 === "농식품 기술평가 수행기관 최종평가표"
    && h6.includes("_annexGo('기술평가규정','6의2','별지')") && !h6.includes("'6','별지'"),
    `'매출원가율' 조각: '별지 제6호의2 서식 최종평가표', 누르면 6의2(예전 '별지 제6호 서식 · 의2 서식 〕'·별지6) (${t6 && t6._form.label} ${t6 && t6.조문제목})`);

  // cards-3: 부칙 개정문의 '[별지1] 생 략'은 서식 머리가 아님 — 뒤의 부칙이 '별지 제N호 서식 · 생 략' 조각이 되던 것
  check(ah("[별지1] 생 략") === null && ah("[별표] 생 략") === null && ah("[별지2] <별지생략>") === null, "cards-3: '[별지1] 생 략'·'[별표] 생 략'은 서식 머리가 아님");
  const JJ = ["직제규정 시행세칙", "제1조(목적) 직제에 관한 사항을 정한다.", "부 칙 <2024. 03. 13.>", "제1조(시행일) 공포한 날부터 시행한다.",
    "[별표 3] 전문직위표를 [별지 1]과 같이 한다.", "[별지1] 생 략", "부 칙 <2025. 12. 18.>",
    "제2조(한시 적용 직무의 적용유예 및 특례) 공무직에게는 별도의 노사합의 전까지는 적용하지 아니한다.",
    "[별표1] <제3조 관련>", "조직체계", "원장 | 본부"].join("\n");
  const jj = JSON.parse(r12(`JSON.stringify(_artsForKw(${J(JJ)}, "노사합의", "직제규정 시행세칙"))`));
  check(jj.length === 1 && jj[0]._add === "부칙 <2025. 12. 18.>" && jj[0]._addNo === "제2조" && !jj[0]._form,
    `cards-3: '노사합의' → '부칙 <2025. 12. 18.> · 제2조' 조각(예전 '별지 제1호 서식 · 생 략') (${J(jj.map(a => a._add || (a._form && a._form.label)))})`);

  // cards-4: 서식 이름표 — 개정 날짜·전각 괄호·칸 머리 대신 서버와 같은 이름
  const nm = (head, lines, arts) => r12(`_apxName(_apxHead(${J(head)}), ${J(lines)}, no=>(${J(arts || {})})[no]||'')`);
  check(nm("[ 별지 제6호 서식 ] 제16조제2항 관련 개정 2021.04.30., 2022.02.24.", ["", "소송위임계약서"]) === "소송위임계약서"
    && nm("［ 별표1 ］ <제2조 및 제3조제1항 관련> <개정 2023.10.05.>", ["시험분석 등의 수수료"]) === "시험분석 등의 수수료"
    && nm("[별표] <제6조관련> <개정 2025.12.16.>", ["구분", "업무내용"], { 6: "전결사항" }) === "전결사항"
    && nm("[별지 제9호 서식2] <제29조 관련>", ["일련번호 |  | 감사자 | 직○○○ | 공 개( )", "변 상 명 령"]) === "변상명령"
    && nm("[별지 제6호 서식] <제7조 관련>", ["접수번호:", "신 청 서"]) === "신청서"
    && nm("[별표 1] <개정 2018.11.26.>", ["경력인정기준표(제15조제1항 관련)", "구 분"]) === "경력인정기준표"
    && nm("[별표 2]", ["국외여비 지급표", "(제16조제1항관련)", "구 분 일비"]) === "국외여비 지급표"
    && nm("[별표 1] <개정 2010.12.28.,", ["2018.2.8.,", "2026.1.2.>", "공단의 기구(제6조와 관련)"]) === "공단의 기구"
    && nm("[별지 제11호서식]", ["[별지제5호서식에서이동<2018.7.20.>]", "외부강의등신고서"]) === "외부강의등신고서",
    "cards-4: 이름은 근거·괄호 없는 개정 날짜를 떼고(소송위임계약서), 전각 ］ 머리(시험분석 등의 수수료), 칸 머리 '구분'이면 근거 조문 제목(전결사항), 적는 칸('접수번호:')·칸 여럿인 표 줄은 뒤로");

  // cards-5: '매칭 조문' 칩의 가지 조문은 조각처럼 '32의2'로
  const chipArts = [["31", "제31조(승진) 승진한다."], ["32", "제32조(승진) 승진한다."], ["32의2", "제32조의2(승진) 승진한다."], ["33", "제33조(승진) 승진한다."]]
    .map(([n, c]) => ({ 조문번호: n, 조문제목: "승진", 조문내용: c }));
  const hc = r12(`buildRegCards([{name:"인사규정", matched_articles:${J(chipArts)}, matched_count:4}], "승진", "internal")`);
  const chips = [...hc.matchAll(/class="reg-artidx-chip" onclick="previewArticle\(this,'([^']*)'\)"/g)].map(m => m[1]);
  check(J(chips) === '["31","32","32의2","33"]', `cards-5: 칩 '제32조의2' → previewArticle('32의2')(예전 '32'로 제32조) (${chips})`);

  // cards-6: 부칙 조각은 그 부칙(<날짜>·부칙 조문)의 자리로 — 같은 카드의 둘째·셋째 부칙 조각이 첫 검색어로 가던 것
  const ADD = "제1조(목적) …\n부 칙 <2022. 03. 29.>\n제1조(시행일) …\n제2조(경과조치) 경과조치 A\n부 칙 <2023. 10. 27.>\n경과조치 B\n부 칙 <2026. 8. 28.>\n제1조(시행일) …\n제2조(경과조치) 경과조치 C";
  const at = (d, n) => r12(`_addendaAt(${J(ADD)}, ${J(d)}, ${J(n)})`);
  check(at("2026. 08. 28.", "") === ADD.indexOf("부 칙 <2026") && at("2023. 10. 27.", "") === ADD.indexOf("부 칙 <2023")
    && at("2026. 08. 28.", "제2조") === ADD.lastIndexOf("제2조(경과조치)") && at("2022. 03. 29.", "제2조") === ADD.indexOf("제2조(경과조치)") && at("2030. 01. 01.", "") === -1,
    "cards-6: 부칙 조각 → 그 부칙 머리('2026. 8. 28.'도 '2026. 08. 28.'과 같음)·그 부칙의 제2조 자리, 없으면 -1");
  const ha = r12(`buildRegCards([{name:"계약직원 운영규칙", matched_articles:[{조문번호:'',조문제목:'경과조치',조문내용:'제2조(경과조치) 경과조치 C',_add:'부칙 <2026. 08. 28.>',_addNo:'제2조'}], matched_count:0}], "경과조치", "internal")`);
  check(ha.includes("_addendaGo(this,'2026. 08. 28.','제2조')") && !ha.includes("previewArticle(this,'')"), "카드: 부칙 조각은 _addendaGo(그 부칙 날짜·조문)로 연다");
  check(/_wsGoAddenda\(body, date, addNo\)/.test(extract("_addendaGo")) && /compareDocumentPosition/.test(extract("_wsGoAddenda")) && /_scrollInBox\(/.test(extract("_wsGoAddenda")),
    "이미 연 창에서도 그 부칙 머리 뒤의 첫 강조로 창 본문만 굴림");
}
{
  // 화면 위치·접기 — 가짜 DOM 으로 실제로 굴리고(scrollBy·scrollTo) 접는지(함수를 끄면 실패해야 한다: mobile-6)
  const calls = [];
  class El {
    constructor(tag, cls) { this.tagName = tag; this.children = []; this.attrs = {}; this.cls = new Set((cls || "").split(" ").filter(Boolean)); this.dataset = {}; this.on = {}; this.parentNode = null; this.h = 0; this.mark = false; this.id = ""; this.style = {}; this.textContent = ""; }
    get classList() { const s = this.cls; return { add: c => s.add(c), remove: c => s.delete(c), contains: c => s.has(c), toggle: (c, f) => { const v = f === undefined ? !s.has(c) : !!f; v ? s.add(c) : s.delete(c); return v; } }; }
    set className(v) { this.cls = new Set(String(v).split(" ").filter(Boolean)); }
    get className() { return [...this.cls].join(" "); }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
    addEventListener(t, f) { (this.on[t] = this.on[t] || []).push(f); }
    fire(t) { (this.on[t] || []).forEach(f => f({ stopPropagation() {} })); }
    getBoundingClientRect() { return this.rect || { top: 0, height: this.h, bottom: this.h }; }
    querySelector(s) { return s === "mark" && this.mark ? {} : null; }
    querySelectorAll(s) {
      const all = []; const walk = e => e.children.forEach(c => { all.push(c); walk(c); }); walk(this);
      const want = s.replace(/^.*\s/, ""); return all.filter(e => want.split(".").filter(Boolean).every(c => e.cls.has(c)));
    }
    insertBefore(n, ref) { n.parentNode = this; const i = ref ? this.children.indexOf(ref) : -1; i < 0 ? this.children.push(n) : this.children.splice(i, 0, n); }
    appendChild(n) { this.insertBefore(n, null); }
    get nextSibling() { const p = this.parentNode; return p ? p.children[p.children.indexOf(this) + 1] || null : null; }
    get parentElement() { return this.parentNode; }
    closest(sel) { const c = sel.replace(/^\./, ""); for (let e = this; e; e = e.parentNode) if (e.cls && e.cls.has(c)) return e; return null; }
  }
  const c12b = { calls, El, matchMedia: () => ({ matches: true }), INS: { top: 0, bottom: 60 } };
  vm.createContext(c12b);
  vm.runInContext(["_revealDelta", "_reveal", "_revealResults", "_wsReveal", "_artFoldPlan", "_artFoldAll", "_boxScrollTop", "_scrollBoxOf", "_scrollInBox", "wsShow", "wsBackToList", "_wsNarrowSet", "_wsNarrowSync"].map(extract).join("\n") +
    "\nvar _artFoldSeq=0, _wsListY=null; " + html.match(/const _WS_NARROW=[^;]+;/)[0].replace("const","var") + " var _wsNarrowRO=null;" +
    "\nfunction _stickyInsets(){ return INS; } function _scrollBehavior(){ return 'auto'; } function wsUpdateFloat(){} function _crossJumpSync(){} function _wsZoomOff(){} function _histWsPush(){} function _histWsClear(){}" +
    "\nvar window={ innerHeight:844, scrollY:0, scrollBy(o){ calls.push(['scrollBy', o.top]); }, scrollTo(o){ calls.push(['scrollTo', o.top]); } };" +
    "\nvar DOC={}; var document={ getElementById:id=>DOC[id]||null, createElement:t=>new El(t), activeElement:null, body:{}, documentElement:{} };" +
    "\nfunction getComputedStyle(e){ return e.cs||{overflowY:'visible'}; }", c12b);
  const r = code => vm.runInContext(code, c12b);
  const J = v => JSON.stringify(v);
  // mobile-1(reader-4): 첫 화면 밖(y=1147)에 생긴 창 → 창 머리가 화면 위로 굴림 / 이미 다 보이면 그대로
  r("DOC={}; var P=new El('section','ws-pane'); P.rect={top:1147,height:768,bottom:1915}; P.offsetHeight=768;");
  calls.length = 0; r("_wsReveal(P)");
  check(calls.length === 1 && calls[0][0] === "scrollBy" && calls[0][1] === 1139, `mobile-6: _wsReveal 이 실제로 페이지를 굴림(1139) (${J(calls)})`);
  calls.length = 0; r("P.rect={top:20,height:700,bottom:720}; P.offsetHeight=700; _wsReveal(P)");
  check(calls.length === 0, "창이 이미 다 보이면 굴리지 않음");
  // _revealResults: 좁은 화면은 결과 머리(#status)로, 넓은 화면(PC)은 그대로
  r("DOC={status:new El('div'), resSplit:new El('div'), workspace:new El('div')}; DOC.status.rect={top:927,height:20,bottom:947}; DOC.resSplit.rect={top:947,height:2000,bottom:2947}; DOC.workspace.style.display='none';");
  calls.length = 0; r("_revealResults()");
  check(calls.length === 1 && calls[0][1] === 919, `mobile-6: _revealResults 가 결과 머리로 굴림(919) (${J(calls)})`);
  calls.length = 0; c12b.matchMedia = () => ({ matches: false }); r("_revealResults()"); c12b.matchMedia = () => ({ matches: true });
  check(calls.length === 0, "넓은 화면에서는 결과로 굴리지 않음");
  // _scrollInBox: 창 본문(굴러가는 상자)만 굴리고 페이지(scrollIntoView)는 건드리지 않음
  r("var BOX=new El('div'); BOX.cs={overflowY:'auto'}; BOX.scrollHeight=5000; BOX.clientHeight=600; BOX.clientTop=0; BOX.scrollTop=0; BOX.rect={top:100,height:600,bottom:700};" +
    "BOX.scrollTo=o=>calls.push(['box', o.top]); var EL=new El('mark'); EL.rect={top:2100,height:20,bottom:2120}; EL.scrollIntoView=()=>calls.push(['page']); BOX.appendChild(EL);");
  calls.length = 0; r("_scrollInBox(EL,'start')");
  check(calls.length === 1 && calls[0][0] === "box" && calls[0][1] === 1992, `mobile-6: _scrollInBox 는 창 본문만 굴림(페이지 scrollIntoView 아님) (${J(calls)})`);
  // mobile-3·4·search-8: 긴 조문 접기 — 단추는 조문(role=button) 밖·누른 뒤에도 남고 aria-expanded 로 펼침/접기
  const mk = () => r(`(()=>{ const arts=new El('div','reg-arts'), art=new El('div','reg-art art-click'), nxt=new El('div','reg-art'), b=new El('div','reg-art-b'), box=new El('div','art-lines');
    arts.appendChild(art); arts.appendChild(nxt); art.appendChild(b); b.appendChild(box);
    [105,53,131,53,79,105,105,53,79,53].forEach((h,i)=>{ const row=new El('div'); row.h=h; row.mark=(i===5); box.appendChild(row); });
    globalThis.ROOT=new El('div'); ROOT.querySelectorAll=s=>s==='.reg-art-b > .art-lines'?[box]:[]; globalThis.BX=box; globalThis.ARTS=arts; globalThis.ART=art; return true; })()`);
  const st = () => JSON.parse(r(`JSON.stringify((()=>{ const btn=ARTS.children.find(e=>e.cls.has('art-unfold')); return { folded:BX.children.filter(e=>e.cls.has('art-l-fold')).length,
    btnAfterArt: !!btn && ARTS.children.indexOf(btn)===ARTS.children.indexOf(ART)+1, inArt: !!btn && !!btn.closest('.reg-art'), aria: btn?btn.getAttribute('aria-expanded'):null,
    ctl: !!btn && btn.getAttribute('aria-controls')===BX.id && !!BX.id, open: BX.cls.has('art-open'), text: btn?btn.textContent:'' }; })())`));
  mk(); r("_artFoldAll(ROOT)");
  const s0 = st();
  check(s0.folded === 8 && s0.btnAfterArt && !s0.inArt && s0.aria === "false" && s0.ctl && !s0.open,
    `mobile-3: 접은 문단 8개, '조문 전체 보기'는 조문(role=button) 바로 뒤·밖, aria-expanded=false·aria-controls (${J(s0)})`);
  r("ARTS.children.find(e=>e.cls.has('art-unfold')).fire('click')");
  const s1 = st();
  check(s1.open && s1.aria === "true" && s1.text === "조문 접기" && s1.btnAfterArt, `누르면 펼치고 단추는 남아 '조문 접기'(초점이 <body>로 떨어지지 않음) (${J(s1)})`);
  r("ARTS.children.find(e=>e.cls.has('art-unfold')).fire('click')");
  const s2 = st();
  check(!s2.open && s2.aria === "false", "다시 누르면 접기");
  mk(); c12b.matchMedia = () => ({ matches: false }); r("_artFoldAll(ROOT)"); c12b.matchMedia = () => ({ matches: true });
  const s3 = st();
  check(s3.folded === 0 && s3.aria === null, "넓은 화면(720px 초과)에서는 접지 않음");
  // mobile-2: '목록·검색으로'는 창을 열기 전 목록 자리로(창을 열며 Y=493 으로 굴린 자리에 머물러 검색창이 숨던 것)
  r("DOC={workspace:new El('div'), resSplit:new El('div'), pagination:new El('div'), fbar:new El('div')}; DOC.workspace.style.display='none'; window.scrollY=0; wsShow(); window.scrollY=493;");
  calls.length = 0; r("wsBackToList({restore:true})");
  check(J(calls) === '[["scrollTo",0]]' && r("DOC.workspace.style.display") === "none", `mobile-2: 목록·검색으로 → 창을 열기 전 자리(Y=0)로 (${J(calls)})`);
  r("DOC.workspace.style.display='none'; window.scrollY=0; wsShow(); window.scrollY=493;");
  calls.length = 0; r("wsBackToList()");
  check(calls.length === 0, "새 검색(clearResults)의 목록 전환은 굴리지 않음(결과로 굴리기가 따로 맡음)");
  check(/wsBackToList\(\{restore:true\}\)/.test(extract("wsClose")) && /wsBackToList\(\{restore:true\}\)/.test(extract("wsCloseAll")) && html.includes('onclick="wsBackToList({restore:true})">목록·검색으로'),
    "'목록·검색으로'·마지막 창 닫기·전체 닫기도 목록 자리로");
  // mobile-1: 좁은 창(480px 미만) → .ws-narrow(머리 두 줄)
  r("var G=new El('div'); var p1=new El('section','ws-pane'), p2=new El('section','ws-pane'); p1.offsetWidth=394; p2.offsetWidth=760; var p3=new El('section','ws-pane'); p3.offsetWidth=610; G.appendChild(p1); G.appendChild(p2); G.querySelectorAll=()=>[p1,p2,p3]; _wsNarrowSync(G);");
  check(r("p1.cls.has('ws-narrow') && p1.cls.has('ws-tight') && !p2.cls.has('ws-narrow') && !p2.cls.has('ws-tight') && p3.cls.has('ws-narrow') && !p3.cls.has('ws-tight')"),
    "mobile-1: 394px 은 두 줄+글자 아래(.ws-tight), 610px(나란히 두 창)은 두 줄, 760px 은 한 줄");
  check(/_wsNarrowSync\(grid\)/.test(extract("wsRenderShell")), "창을 그릴 때마다(창 수·배치가 바뀔 때) 좁은 창을 다시 판단");
}

console.log("14) 전문 창 별표·별지 — 〔별표 N〕 참조 링크·표 안 '별표1의 제1호' 줄은 머리 아님");
{
  // 화면 함수 그대로(법령 참조·용어 풀이는 이 시험과 무관해 그대로 돌려준다)
  const c14 = {};
  vm.createContext(c14);
  vm.runInContext(["escHtml", "escAttr", "jsStr", "argAttr", "_dedupeLines", "_splitBullets", "_attLabel", "_apxHead", "_apxName", "_apxRefKey", "_apxLinkHtml", "_apxBest", "_annexPick", "formatRuleText"].map(extract).join("\n") +
    "\nfunction applyXref(h){ return h; } function applyTermTooltip(h){ return h; } var _intAbbrevMap={}, _intLawAbbrevMap={}, _intDocName=''; var _apxSeq=0;", c14);
  const r = code => vm.runInContext(code, c14);
  const J = v => JSON.stringify(v);
  const link = (h, m) => r(`_apxLinkHtml(${J(h)}, ${J(m)})`);
  const refs = h => [...h.matchAll(/<span class="apx-ref"[^>]*onclick="openAnnexOriginal\('([^']*)','([^']*)'\)">([^<]*)<\/span>/g)].map(m => [m[1], m[3]]);
  const M = { "별표1": { id: "apx-0", go: "별표1" }, "별표2": { id: "apx-1", go: "별표2" }, "별표4": { id: "apx-3", go: "별표4" }, "별지5": { id: "apx-5", go: "별지5" } };
  // reader-5 (1): 대괄호 아닌 괄호 꼴 — 여비규정 제15조 '〔 별표 2〕', '〔 별표 4 〕'
  const h1 = link("① 국내여행자는 〔 별표 2〕, 국외여행자는 〔 별표 4 〕에서 정하는 바에 따라 지급한다. ［별지 제5호 서식］·【별표 1】·❲별표 2❳·(별표 4 참조)·（별표 1）·[별표 2]", M);
  check(J(refs(h1)) === J([["별표2", "〔 별표 2〕"], ["별표4", "〔 별표 4 〕"], ["별지5", "［별지 제5호 서식］"], ["별표1", "【별표 1】"], ["별표2", "❲별표 2❳"], ["별표4", "(별표 4 참조)"], ["별표1", "（별표 1）"], ["별표2", "[별표 2]"]]),
    `괄호 꼴별 링크: 〔 〕·［ ］·【 】·❲ ❳·( )·（ ）·[ ] (${J(refs(h1))})`);
  check(refs(link("〔별표 2] · (별표 2〕 · [별표 9] · 「공무원 여비 규정」 〔별표 1〕 · 「여비규정」[별표 2]", M)).length === 0,
    "괄호 짝이 안 맞거나 문서에 없는 번호, 「다른 규정」 뒤의 별표는 링크하지 않음");
  // 가지 번호 키 = 머리 읽기(_apxHead → kind+no) 꼴
  const keys = ["별표 2의2", "별표 2 의 2", "별 지 제6호의2 서식", "별지 제9호 서식2", "별지 제1-1호 서식", "별지 제17호 서식 1", "별표", "별지 서식", "별표 1의 제1호 가목"].map(x => r(`_apxRefKey(${J(x)})`));
  check(J(keys) === J(["별표2의2", "별표2의2", "별지6의2", "별지9서식2", "별지1-1", "별지17서식1", "별표", "별지", "별표1"]), `가지 번호 키 ${J(keys)}`);
  const heads = ["〔 별표 2의2 〕〈제3조 관련〉", "[별지 제6호의2 서식] <제7조 관련>", "[별지 제9호 서식2]", "❲별지 제12호 서식❳", "［별표 3］ 수수료"];
  const same = heads.map(x => { const h = r(`JSON.stringify(_apxHead(${J(x)}))`); const o = JSON.parse(h); const inner = x.match(/^[\[〔【［(（<＜❲]\s*([^\]〕】］)）>＞❳]*)/)[1]; return o && o.kind + o.no === r(`_apxRefKey(${J(inner)})`); });
  check(same.every(Boolean), `머리 블록 키(_apxHead)와 인용 키(_apxRefKey)가 같은 꼴 ${J(same)}`);
  check(refs(link("[별지 제6호 서식]", { "별지6의2": { id: "a", go: "별지6의2" } })).length === 0 && refs(link("〔별지 제6호의2 서식〕", { "별지6": { id: "a", go: "별지6" } })).length === 0,
    "'별지 제6호'와 '별지 제6호의2'는 다른 키(서로 링크하지 않음)");
  // 번호 없는 별표: 그런 블록이 하나일 때(map 에 있을 때)만, 뒤에 글이 붙은 '(별표 참조)'는 아님
  const MN = { "별표": { id: "apx-9", go: "별표@제6조관련" } };
  check(J(refs(link("[별표]와 같다. (별표 참조)", MN))) === J([["별표@제6조관련", "[별표]"]]), "번호 없는 '[별표]'는 근거 조문 라벨로 링크, '(별표 참조)'는 아님");
  // 머리 아님: 표 안 행 머리·본문 속 인용·부칙 개정문(전문 창은 withSkip 으로 경계만)
  const hd = (x, s) => r(`JSON.stringify(_apxHead(${J(x)}${s ? ",true" : ""}))`);
  check(hd(" 별표1의 제1호 가목 ") === "null" && hd("별표1의 제2호") === "null" && hd("[별표 1]과 같이 정한다.") === "null" && hd("〔별지 제1호 서식〕에 의한다") === "null",
    "표 안 '별표1의 제1호 가목'·본문 속 '[별표 1]과 같이'·'〔별지 제1호 서식〕에 의한다'는 머리 아님");
  const sk = JSON.parse(hd("〔별지 제8호 서식〕을 아래와 같이 신설한다. <별지생략>", true)), it = JSON.parse(hd("[별표1]을 다음과 같이 신설한다.", true));
  check(hd("〔별지 제8호 서식〕을 아래와 같이 신설한다. <별지생략>") === "null" && sk && sk.skip && it && it.intro && it.no === "1" && JSON.parse(hd("〔 별표 4 〕〈 제15조제1항 관련 〉", true)).skip === false,
    "부칙 개정문: 검색 카드 읽기는 그대로 null, 전문 창(withSkip)은 skip(경계)·'[별표1]을 다음과 같이 신설한다'는 intro");
  // formatRuleText: 여비규정 꼴 — 별표4 안의 '별표1의 제1호 가목' 줄이 별표4를 자르지 않고, 목록 키는 별표1·별표4
  const doc = ["제3조(여비의 지급구분) 여비는 〔 별표 1 〕 여비지급구분표에 의하여 지급한다.",
    "제15조(일비 · 숙박비 · 식비의 지급) ① 국내여행자의 일비 · 숙박비 및 식비는 〔 별표 2〕, 국외여행자의 경우는 〔 별표 4 〕 에서 정하는 바에 따라 지급한다.",
    "② 숙박비 상한은 〔별표 2〕에 따른다<img src=x onerror=alert(1)>",
    "부 칙 <2023. 05. 15.>", "① (시행일) 이 규정은 2023년 5월 15일부터 시행한다.", "② (다른 내규의 개정) 이사회 운영규정 중 일부를 다음과 같이 개정한다.",
    "[별표1]을 다음과 같이 신설한다.", "[별표1]〈제7조의2제3항 관련〉", "비상임이사･감사 자격요건", "직 위", "자격요건",
    "〔 별표 1 〕〈 제3조 관련 〉 <개정 2010.02.26.>", "여비지급구분표", "구 분", "제1호", "제2호",
    "〔 별표 4 〕〈 제15조제1항 관련 〉 <개정 2012.02.28.>", "국외여비정액표", "(단위 : 미 달러화($))", "별표1의 제1호 가목", "구분", "일비", "숙박비",
    "별표1의 제1호 나목", "구분", "일비", "별표1의 제2호", "구분", "일비",
    "〔 별지 제7호 서식 〕< 제9조 관련>", "기술평가 표준계약서", "제1조 (목적) 이 계약은 …"].join("\n");
  const out = r(`_apxSeq=0; formatRuleText(${J(doc)})`);
  const blocks = [...out.matchAll(/<div class="rf-appendix" id="(apx-\d+)" data-apx="([^"]*)" data-apx-rank="(\d+)"(?: data-apx-go="[^"]*")?(?: data-apx-name="([^"]*)")?/g)].map(m => [m[2], m[4] || ""]);
  check(J(blocks) === J([["별표1", "여비지급구분표"], ["별표4", "국외여비정액표"], ["별지7", "기술평가 표준계약서"]]),
    `블록 키·이름(서버와 같은 셈법): 별표1·별표4·별지7 — '별표1의 제1호 가목' 칩 없음, 개정문 별표는 목록 밖 ${J(blocks)}`);
  // r5v-1: 원본 찾기 라벨 = 키@근거(화면이 고른 블록의 근거) — 원본에 같은 번호 머리가 여럿이어도 그 머리로
  const gos = [...out.matchAll(/data-apx="([^"]*)" data-apx-rank="\d+"(?: data-apx-go="([^"]*)")?/g)].map(m => m[2] || m[1]);
  check(J(gos) === J(["별표1@제3조 관련", "별표4@제15조제1항 관련", "별지7@제9조 관련"]) && out.includes(`openAnnexOriginal('별표4@제15조제1항 관련','apx-`),
    `블록·칩·링크의 원본 찾기 라벨은 키@근거 ${J(gos)}`);
  check(out.includes('class="rf-appendix rf-apx-amend"') && /rf-apx-amend[^>]*>(?:(?!data-apx=)[\s\S])*?비상임이사･감사 자격요건/.test(out),
    "'[별표1]을 다음과 같이 신설한다' 바로 뒤 [별표1]은 접어 두되 data-apx 없음(본문 〔 별표 1 〕 링크는 이 규정의 별표1로)");
  const b4 = out.slice(out.indexOf('data-apx="별표4"'), out.indexOf('data-apx="별지7"'));
  check((b4.match(/별표1의 제1호/g) || []).length === 2 && b4.includes("별표1의 제2호"), "'별표1의 제1호 가목'·'나목'·'제2호' 줄은 별표4 표 안에 그대로");
  check(/<div class="rf-art"><span class="rf-art-no">제1조 \(목적\)<\/span>/.test(out) && out.indexOf('data-apx="별지7"') < out.indexOf("제1조 (목적)"),
    "뒤 줄이 적은 별지(계약서 — 바로 조문)도 목록·링크용 블록, 뒤 조문은 본문으로");
  const hang = (out.match(/<div class="rf-hang">① 국내여행자의[\s\S]*?<\/div>/) || [""])[0];
  check(J(refs(link(hang, M))) === J([["별표2", "〔 별표 2〕"], ["별표4", "〔 별표 4 〕"]]), "제15조 본문의 〔 별표 2〕·〔 별표 4 〕가 링크됨");
  // HTML 속성 안은 건드리지 않음 · 악성 글자 이스케이프
  const attr = `<span class="law-term" onmouseenter="showTooltip(event,'[별표 1]','〔별표 2〕 설명')" title="[별표 1]">용어</span> [별표 1]`;
  const la = link(attr, M);
  check(la.startsWith(`<span class="law-term" onmouseenter="showTooltip(event,'[별표 1]','〔별표 2〕 설명')" title="[별표 1]">용어</span> `) && refs(la).length === 1,
    "태그 속성(onmouseenter·title) 안의 '[별표 1]'·'〔별표 2〕'는 그대로, 태그 사이 글만 링크");
  const evil = link("〔별표 1〕 &lt;img src=x onerror=alert(1)&gt;", { "별표1": { id: "x');alert(1);//", go: `별표1"><img src=x onerror=alert(1)>` } });
  check(!/<img/i.test(evil) && evil.includes("x\\&#39;);alert(1);//") && evil.includes("별표1&quot;&gt;\\x3Cimg") && evil.includes("&lt;img src=x onerror=alert(1)&gt;"),
    `새로 넣는 값(id·라벨)은 argAttr — 따옴표가 JS 문자열·속성을 빠져나가지 못하고 '<img' 가 생기지 않음 (${evil.slice(0, 160)})`);
  const tail = (out.match(/<div class="rf-hang">② 숙박비 상한은[\s\S]*?<\/div>/) || [""])[0];
  check(tail && !/<img/i.test(tail) && !/<img/i.test(link(tail, M)) && refs(link(tail, M)).length === 1, "원문의 '<img …>'는 이스케이프된 글로 남고 링크만 붙음");
  const strip = s => s.replace(/<[^>]*>/g, "");
  check(strip(link(hang, M)) === strip(hang) && strip(la) === strip(attr), "링크는 글을 바꾸지 않고 span 만 더함");
  // 같은 번호가 또 나오면(표 안 '별지 제1호' 칸 줄) 서버처럼 근거('…관련')가 있고 글이 많은 쪽
  const E = (k, rank) => ({ a: { "data-apx": k, "data-apx-rank": String(rank) }, getAttribute(n) { return this.a[n]; } });
  c14.ELS = [E("별지1", 30), E("별지2", 12), E("별지1", 1e7 + 400), E("별표", 5), E("별표", 9), E("서식", 3)];
  check(r("_apxBest(ELS).map(e=>e.a['data-apx']+':'+e.a['data-apx-rank']).join(',')") === "별지2:12,별지1:10000400,별표:5,별표:9,서식:3",
    "_apxBest: 번호마다 하나(근거·글 많은 쪽), 번호 없는 별표·붙임은 모두, 문서 순서 그대로");
  check(/_apxBest\(\[\.\.\.container\.querySelectorAll\('\.rf-appendix\[data-apx\]'\)\]\)/.test(extract("buildApxIndex")) && /_apxLinkHtml\(node\.innerHTML, map\)/.test(extract("linkifyApxRefs"))
    && /if\(nonum\[k\]>1\) delete map\[k\]/.test(extract("linkifyApxRefs")), "목록(buildApxIndex)·링크(linkifyApxRefs)가 같은 블록 고르기·순수 함수를 씀, 번호 없는 별표가 여럿이면 링크 안 함");

  // r5v-1·r5v-2: 원본 HTML 에서 별표·별지 머리 고르기(_annexPick) — 서버 attachments 와 같은 머리 규칙.
  // 단위: 문단 {t} · 표 칸 {t, cell:true, first: 첫 행이 한 칸뿐인 표의 그 칸}
  const U = a => a.map(x => typeof x === "string" ? { t: x, cell: false, first: false } : x);
  const C = (t, first) => ({ t, cell: true, first: !!first });
  const pk = (u, l) => r(`_annexPick(${J(u)}, ${J(l)})`);
  // 보수규정 시행세칙: 부칙 개정문 '〔별표 2〕… 일부를 아래와 같이 한다'·'〔별표4〕를 아래와 같이 신설한다'가 진짜 머리보다 앞
  const u1 = U(["제7조(기본연봉의 상·하한액) ① … 기준표는 〔별표2〕와 같다.", "② 청원경찰 보수 등에 관한 지침 일부를 다음과 같이 개정한다.",
    "〔별표 2〕기본급 외 수당 지급기준 중 초과근무수당 일부를 아래와 같이 한다. <별표생략>", "〔별표4〕를 아래와 같이 신설한다. <별표생략>",
    "〔별표1〕〈제6조제3항 관련〉", C("차등인상률 산정방법", 1), C("구분"), "〔별표2〕〈제7조 관련〉＜개정 2022.02.24.＞", C("직급별 기본연봉 기준표", 1), C("1급"),
    "〔별표4〕〈제20조 관련〉", C("수당")]);
  check(pk(u1, "별표2") === 7 && pk(u1, "별표2@제7조 관련") === 7 && pk(u1, "별표4") === 10 && pk(u1, "별표1@제6조제3항 관련") === 4,
    `부칙 개정문 줄(아래와 같이 한다·신설한다)은 머리 아님 — 〔별표 2〕는 '〔별표2〕〈제7조 관련〉'로 (${[pk(u1, "별표2"), pk(u1, "별표4")]})`);
  // 임원추천위원회 운영규정: '[별표1]을 다음과 같이 신설한다' 바로 뒤 [별표1]은 다른 내규에 넣는 별표
  const u2 = U(["② 이사회 운영규정 중 일부를 다음과 같이 개정한다.", "[별표1]을 다음과 같이 신설한다.", "[별표1]〈제7조의2제3항 관련〉", C("비상임이사･감사 자격요건", 1),
    "[별표 1] <제5조 관련>", "위원회 구성"]);
  check(pk(u2, "별표1") === 4 && pk(u2, "별표1@제5조 관련") === 4, `'[별표1]을 다음과 같이 신설한다' 바로 뒤 같은 번호는 건너뜀 (${pk(u2, "별표1")})`);
  // 복리후생규칙: 다른 표 칸의 '[별지 제1호 서식] 지급신청서 1부'가 아니라 머리 '[별지 제1호 서식] <제11조의2제2항 관련>'
  const u3 = U(["[별표 2의2] <제11조의2제1항 관련>", C("구비서류", 1), C("[별지 제1호 서식] 지급신청서 1부"), "[별지 제1호 서식] <제11조의2제2항 관련>", "지급신청서"]);
  check(pk(u3, "별지1") === 3 && pk(u3, "별지1@제11조의2제2항 관련") === 3 && pk(u3, "별표2의2") === 0, `표 칸(첫 행 한 칸이 아닌)의 인용은 머리 아님 (${pk(u3, "별지1")})`);
  // 재무회계규정 시행세칙·직제규정: 개정 표기로 80자를 넘는 번호 없는 별표 머리도 근거로 찾음
  const longHead = "〔별표〈〔별표 1〕관련〉 <개정 2020.03.20., 2021.04.30., 2022.02.24., 2022.06.29., 2023.10.30.>";
  const u4 = U(["[별표] <제5조 관련> 일상경비의 범위", "일상경비", longHead, "분임 지출원인행위담당이 지출원인행위를 할 수 있는 범위"]);
  check(longHead.length > 80 && pk(u4, "별표@〔별표 1〕관련") === 2 && pk(u4, "별표@제5조 관련") === 0 && pk(u4, "별표@제9조 관련") === -1 && pk(u4, "별표@") === -1,
    `번호 없는 별표: 근거로(길이 제한 없음), 근거로 못 정하고 여럿이면 -1 (${[pk(u4, "별표@〔별표 1〕관련"), pk(u4, "별표@제9조 관련")]})`);
  const u5 = U(["제8조(직원의 정원) 직원의 정원은 [별표]와 같다.", "[별표] <제8조제1항 관련> <개정 2022.12.15., 2023.03.27., 2023.06.26., 2024.01.01., 2025.01.01.>", "직원 정원표"]);
  check(pk(u5, "별표@제8조제1항 관련") === 1 && pk(u5, "별표@") === 1, "직제규정 [별표](85자 머리) — 하나뿐이면 근거가 달라도 그 머리로");
  // 같은 번호가 둘이면 근거가 있고 글이 많은 쪽(서버와 같음), 근거 라벨이 있으면 그 근거
  const u6 = U(["[별지 제1호 서식]", "짧음", "[별지 제1호 서식] <제3조 관련>", "신청서 신청서 신청서 신청서", "[별지 제1호 서식] <제9조 관련>", "확인서"]);
  check(pk(u6, "별지1") === 2 && pk(u6, "별지1@제9조 관련") === 4, "같은 번호 여럿: 근거·글 많은 쪽, 근거 라벨이면 그 근거");
  // 검색 카드 라벨('별지제6의2호'·'별지제9서식2호')·가지 번호·'4-1'
  const u7 = U(["[별지 제6호 서식] <제7조 관련>", "a", "[별지 제6호의2 서식] <제7조 관련>", "b", "[별지 제9호 서식2]", "c", "[별표 4-1] 인건비 세부 산정기준", "d"]);
  check(pk(u7, "별지제6호") === 0 && pk(u7, "별지제6의2호") === 2 && pk(u7, "별지6의2") === 2 && pk(u7, "별지제9서식2호") === 4 && pk(u7, "별표4-1") === 6 && pk(u7, "별지9") === -1,
    "검색 카드 라벨·가지 번호: '별지 제6호' ≠ '제6호의2', '별지제9서식2호', '별표4-1'");
  // 머리가 여러 칸 표 첫 줄에 있는 서식(서버도 못 읽음) — 표 칸까지 / 삭제된 머리는 그것뿐일 때만
  check(pk(U([C("[별지 제3호 서식]"), C("(앞쪽)"), "신청서"]), "별지3") === 0, "머리가 여러 칸 표 첫 줄이면 표 칸에서");
  check(pk(U(["[별지 제10호 서식] 삭제 <2020.03.20.>", "〈 붙임 ＃ 〉"]), "별지10") === 0 && pk(U(["[별지 제3호 서식] 삭제 <2018.06.14.>", "[별지 제3호 서식] <제4조 관련>"]), "별지3") === 1,
    "삭제된 머리는 그것뿐일 때만");
  const sf = extract("scrollFrameToAnnex");
  check(/_annexPick\(units, label\)/.test(sf) && /_frameUnits\(doc\)/.test(sf) && !/t\.length<=80/.test(sf) && /amend\(t\)/.test(extract("_annexLoose")),
    "scrollFrameToAnnex 는 _frameUnits·_annexPick(80자 제한 없음), 못 찾을 때의 느슨한 찾기도 부칙 개정문 줄은 건너뜀");

  // r5v-3: 서식 뒤의 '⌜참고자료Ⅱ⌟' 절은 블록의 끝 — 여비업무 처리지침 '(별지서식)' 항공마일리지 신고서가 문서 끝까지 늘지 않게
  const doc2 = ["부 칙 <2026. 06. 23.>", "①(시행일) 이 지침은 2026. 7. 1.부터 시행한다.", "(별지서식)", "항공마일리지 신고서", "소 속 |  | 직 급 (직위) |  | 성 명 | ",
    "항공사 | 잔여 마일리지 | 신규 획득 마일리지 | 총 마일리지", "※ 총 마일리지는 잔여 마일리지와 금번 출장으로 신규 획득한 마일리지를 합산한 것임",
    "⌜참고자료Ⅰ⌟", "타기관 근무지내 출장여비 기준", "기관 | 근무지내 출장거리 | 일비 | 비고", "공무원여비규정 | 동일 시군 및 왕복 12km | 10,000 | 20,000",
    "⌜참고자료Ⅱ⌟ 공무국외출장 국외여비 정액표", "국외여비 할인정액 지급 기준", "구 분 | 등 급 | 일 비", "별표1의 제1호 가목 | 가 나 다 라 | 50 50 50 50"].join("\n");
  const o2 = r(`_apxSeq=0; formatRuleText(${J(doc2)})`);
  const blk2 = (o2.match(/<div class="rf-appendix" id="apx-0"[\s\S]*?<\/details><\/div>/) || [""])[0];
  check(blk2.includes("항공마일리지 신고서") && blk2.includes("총 마일리지는") && !blk2.includes("참고자료") && !blk2.includes("국외여비 할인정액") && !blk2.includes("타기관 근무지내"),
    `'(별지서식)' 블록은 '⌜참고자료Ⅰ⌟' 앞에서 끝남 (${blk2.length})`);
  check(/<div class="rf-form-h">⌜참고자료Ⅱ⌟ 공무국외출장 국외여비 정액표<\/div>/.test(o2) && /<div class="rf-p">국외여비 할인정액 지급 기준<\/div>/.test(o2)
    && /<div class="rf-tablewrap">[\s\S]*?별표1의 제1호 가목/.test(o2.slice(o2.indexOf("참고자료Ⅱ"))) && (o2.match(/data-apx=/g) || []).length === 1,
    "참고 자료 절 제목·표는 본문(보이는 글), 블록은 '(별지서식)' 하나");
  const o2b = r(`_apxSeq=0; formatRuleText(${J(["[별지 제1호 서식]", "사적이해관계자 신고서", "신고인 | ", "참고자료", "「공직자의 이해충돌 방지법」제5조에 따라 위와 같이 신고합니다.", "년 월 일"].join("\n"))})`);
  check((o2b.match(/<div class="rf-appendix" id="apx-0"[\s\S]*?<\/details><\/div>/) || [""])[0].includes("위와 같이 신고합니다"),
    "번호 없는 '참고자료'(신고서 안의 적는 칸)는 블록을 끊지 않음 — 이해충돌방지제도 운영지침 별지");

  // r5-reg-3: 삭제된 별지 머리 뒤 〈붙임＃〉 일람표(내규관리규칙)·'별표 및 별지 서식' 절 제목 뒤 별첨 목차(농업실용화기술R&D) — 접되 목록·링크 밖
  const doc3 = ["[ 별지 제9호 서식 ] 개정 2020.03.20.", "부패영향평가 결과 통보서", "내규명 | 입안부서", "검토결과 | ",
    "[ 별지 제10호 서식 ] 삭제 <2020.03.20.>", "〈 붙임 ＃ 〉", "내부규정 제명 개정 일람표", "《 경영관리 범주 》", "구분", "규정/규칙", "○○○ ∼ 을", "→ ○○○ ∼ 으로",
    "[ 별지 제11호 서식 ] 삭제 <2020.03.20.>", "[ 별지 제12호 서식 ]", "확인서", "성명", "소속"].join("\n");
  const o3 = r(`_apxSeq=0; formatRuleText(${J(doc3)})`);
  const loose3 = (o3.match(/<div class="rf-appendix rf-apx-loose"[\s\S]*?<\/details><\/div>/) || [""])[0];
  check(loose3 && !/data-apx=/.test(loose3) && /<details class="rf-apx-fallback">[\s\S]*내부규정 제명 개정 일람표[\s\S]*∼ 으로/.test(loose3)
    && loose3.includes("별지 제10호 서식") && loose3.includes(`openAnnexOriginal('별지10','apx-`) && !/<div class="rf-p">구분<\/div>/.test(o3),
    `삭제된 '[별지 제10호 서식]' 뒤 셋 이상의 줄은 접은 블록(data-apx 없음 — 목록·링크 밖), 본문에 표 조각이 쏟아지지 않음 (${loose3.slice(0, 120)})`);
  const keys3 = [...o3.matchAll(/data-apx="([^"]*)"/g)].map(m => m[1]);
  check(J(keys3) === J(["별지9", "별지12"]) && /<div class="rf-form-h">\[ 별지 제11호 서식 \] 삭제 &lt;2020\.03\.20\.&gt;<\/div>/.test(o3),
    `목록은 그대로(별지9·별지12), 뒤 줄이 없는 삭제 머리는 제목 줄 ${J(keys3)}`);
  const doc4 = ["① ( 시행일) 이 규정은 2023. 2. 1.부터 시행한다.", "농업실용화기술 R&D 지원 관리지침 별첨", "별표 및 별지 서식", "Ⅰ. 별표 서식 1", "Ⅱ. 별표 서식 42", "목차",
    "④", "정부납부 기술료 통지서", "〃", "45", "Ⅰ", "별표서식", "농업실용화기술 R&D 지원사업", "관리지침 별첨",
    "【별표 1】 <제26조제2항 관련>", "제재사유별 제재처분 기준", "구분 | 기준", "가 | 나"].join("\n");
  const o4 = r(`_apxSeq=0; formatRuleText(${J(doc4)})`);
  const loose4 = (o4.match(/<div class="rf-appendix rf-apx-loose"[\s\S]*?<\/details><\/div>/) || [""])[0];
  check(loose4 && !/data-apx=/.test(loose4) && loose4.includes('<span class="rf-apx-tag">별표 및 별지 서식</span>') && /<details[\s\S]*정부납부 기술료 통지서/.test(loose4)
    && !loose4.includes("농업실용화기술 R&amp;D 지원사업") && /<div class="rf-form-h">별표서식<\/div><div class="rf-p">농업실용화기술 R&amp;D 지원사업<\/div>/.test(o4)
    && J([...o4.matchAll(/data-apx="([^"]*)"/g)].map(m => m[1])) === J(["별표1"]),
    "'별표 및 별지 서식' 뒤 목차 조각은 접은 블록(목록 밖), 뒤 줄이 적은 '별표서식'은 제목 줄, 목록은 별표1 하나");
}

console.log("15) 뒤로가기 — 검색마다 주소(?q=)를 남기고, 같은 검색은 칸을 늘리지 않음");
{
  const c15 = { calls: [], location: { pathname: "/", search: "" }, mode: "internal", _histRestoring: false, URLSearchParams };
  c15.history = { state: null, pushState(st, t, u) { c15.calls.push(["push", u]); this.state = st; c15.location.search = u.replace(/^[^?]*/, ""); },
    replaceState(st, t, u) { c15.calls.push(["replace", u]); this.state = st; c15.location.search = u.replace(/^[^?]*/, ""); } };
  c15.window = { history: c15.history };
  vm.createContext(c15);
  vm.runInContext(["_orgStrip", "_locPath", "_histUrl", "_histSame", "_histPush", "_histWsPush", "_histWsClear", "_histDoc"].map(extract).join("\n"), c15);
  const r15 = code => vm.runInContext(code, c15);
  check(r15(`_histUrl("여비규정 제5조","internal")`) === "/?q=" + encodeURIComponent("여비규정 제5조").replace(/%20/g, "+")
    && r15(`_histUrl("근로기준법","law")`).includes("mode=law") && r15(`_histUrl("","internal")`) === "/", "주소: ?q=검색어(내규 모드는 mode 생략, 법령은 mode=law), 검색어 없으면 첫 화면");
  r15(`_histPush("여비"); _histPush("여비"); _histPush("징계")`);
  check(JSON.stringify(c15.calls.map(x => x[0])) === '["push","push"]', `같은 검색 다시는 칸을 늘리지 않음 ${JSON.stringify(c15.calls)}`);
  r15(`_histWsPush(); _histWsPush()`);
  check(c15.calls.length === 3 && c15.history.state.ws === 1 && c15.history.state.q === "징계", "창을 열면 한 칸(같은 검색어, ws 표시) — 뒤로가기가 창 닫기");
  r15(`_histWsClear()`);
  check(c15.history.state.ws === 0 && c15.calls[3][0] === "replace", "화면에서 창을 닫으면 ws 표시만 지움(칸은 그대로)");
  c15._histRestoring = true; const n = c15.calls.length; r15(`_histPush("휴가")`);
  check(c15.calls.length === n, "뒤로가기로 되살리는 검색은 기록을 남기지 않음");
  check(/addEventListener\('popstate'/.test(html) && /wsBackToList\(\{restore:true\}\); return;/.test(html), "popstate: 창이 열려 있으면 닫고, 아니면 그 검색어로(없으면 첫 화면)");
}

console.log("16) 조문 링크 복사 — '?q=규정명 제N조' 주소(열면 그 조문 바로 보기)");
{
  const c16 = { location: { origin: "https://koat-law.vercel.app", pathname: "/" } };
  vm.createContext(c16);
  vm.runInContext(extract("_artLinkUrl"), c16);
  const u = vm.runInContext(`_artLinkUrl("여비규정", "제 5 조")`, c16);
  check(u === "https://koat-law.vercel.app/?q=" + encodeURIComponent("여비규정 제5조"), `조문 링크: ${u}`);
  check(decodeURIComponent(vm.runInContext(`_artLinkUrl("농업실용화기술R＆D지원 관리지침", "제16조의2")`, c16).split("q=")[1]) === "농업실용화기술R＆D지원 관리지침 제16조의2",
    "가지 조문·특수문자 규정명도 그대로(주소 인코딩)");
  check(/lkBtn\.className='art-link'/.test(html) && /grp\.appendChild\(lkBtn\)/.test(html) && /\.art-link\{display:none!important;\}|,\.art-link\{display:none!important;\}/.test(html),
    "전문 창 조문 도구에 링크 복사 단추(인쇄에서는 숨김)");
}

console.log("17) 전문 창 첫머리 — 되풀이한 제목 한 번, 긴 연혁 표는 접기");
{
  const c17 = {};
  vm.createContext(c17);
  vm.runInContext(["escHtml", "escAttr", "jsStr", "argAttr", "_dedupeLines", "_splitBullets", "_attLabel", "_apxHead", "_apxName", "_apxRefKey", "_apxLinkHtml", "_apxBest", "_annexPick", "formatRuleText"].map(extract).join("\n")
    + "\nfunction applyXref(h){ return h; } function applyTermTooltip(h){ return h; } var _intAbbrevMap={}, _intLawAbbrevMap={}, _intDocName=''; var _apxSeq=0;", c17);
  const hist = ["제정", "2009. 09. 11.", "내규", "제009호", "개정", "2012. 02. 28.", "내규", "제103호", "개정", "2015. 01. 30.", "내규", "제243호",
                "개정", "2018. 01. 25.", "내규", "제380호", "개정", "2023. 05. 15.", "내규", "제2-29호"];
  const doc = ["인사규정 인사규정", "인사규정", ...hist, "제1장 총 칙", "제1조(목적) 이 규정은 직원의 인사에 관한 기준을 정한다."].join("\n");
  const out = vm.runInContext(`formatRuleText(${JSON.stringify(doc)})`, c17);
  const plain = out.replace(/<[^>]+>/g, "\n").split("\n").map(x => x.trim()).filter(Boolean);
  check(plain.filter(x => x.replace(/\s+/g, "") === "인사규정").length === 1, `제목 되풀이('인사규정 인사규정' / '인사규정')는 한 번만 (${plain.slice(0, 3)})`);
  check(/<details class="rf-appendix rf-hist">/.test(out) && /제·개정 이력 5건 · (?:<span class="rf-hist-last">)?최근 개정 2023\. 05\. 15\./.test(out) && !/<details class="rf-appendix rf-hist" open/.test(out),
    "연혁 4건 이상은 접어 두고 건수·최근 개정만(펼치기로 표)");
  const short = vm.runInContext(`formatRuleText(${JSON.stringify(["감사규정", ...hist.slice(0, 8), "제1조(목적) 감사."].join("\n"))})`, c17);
  check(!/rf-hist/.test(short) && /제·개정 이력/.test(short), "짧은 연혁(2~3건)은 그대로 표로");
  // 날짜가 한 줄에 한 조각씩('2014.' / '2.' / '17.') 세로로 흩어진 원문도 연혁 표로
  const frag = ["당직근무규정", "제정", "2011", "12.", "개정", "2014.", "2.", "17.", "개정", "2015.", "3.", "31.", "개정", "2016.", "4.", "18.",
                "개정", "2020.", "1.", "2.", "제1조(목적) 이 규정은 당직에 관한 사항을 정한다."].join("\n");
  const fo = vm.runInContext(`formatRuleText(${JSON.stringify(frag)})`, c17);
  check(/제·개정 이력 5건/.test(fo) && /2014\. 02\. 17\./.test(fo) && /2011\. 12\./.test(fo) && !/<p[^>]*>\s*17\.\s*<\/p>/.test(fo),
    "세로로 흩어진 날짜 조각을 이어 연혁 표로");
}

console.log("18) 전문 창 머리 도구 — 아이콘 뜻을 글자로(휴대폰은 툴팁이 안 보임)");
{
  const c18 = { _regMeta: new Map(), _icon: n => `<svg data-i="${n}"></svg>`, _revIsWatched: () => false, _wsPanes: [], _wsMode: "tile", _wsDir: "row", wsBodyHtml: () => "" };
  vm.createContext(c18);
  vm.runInContext([rnorm[0], ...["escHtml", "escAttr", "_wsZoomFace", "wsPaneHtml"].map(extract)].join("\n"), c18);
  let hi = "", hl = "";
  try { hi = vm.runInContext("wsPaneHtml({id:3,name:'여비규정',docType:'internal',zoom:false}, '', {first:true,last:true})", c18); } catch (e) { hi = String(e); }
  try { hl = vm.runInContext("wsPaneHtml({id:4,name:'민법',docType:'law',zoom:false}, '', {first:true,last:true})", c18); } catch (e) { hl = String(e); }
  const head = h => (h.match(/<header class="ws-pane-head"[\s\S]*?<\/header>/) || [""])[0];
  const hiH = head(hi), hlH = head(hl);
  for (const w of ["알림", "목차", "점검", "원본", "최소화", "크게"]) check(hiH.includes(`<span class="ws-ic-l">${w}</span>`), `내규 창 머리에 '${w}' 글자`);
  check(hlH.includes('<span class="ws-ic-l">알림</span>') && hlH.includes('<span class="ws-ic-l">전체</span>') && hlH.includes('<span class="ws-ic-l">최소화</span>'), "법령 창 머리: 알림·최소화·전체 글자");
  check(/aria-label="닫기"[^>]*>✕</.test(hiH), "✕ 는 글자 없이 aria-label '닫기'");
  const btns = hiH.match(/<button[^>]*>[\s\S]*?<\/button>/g) || [];
  check(btns.length >= 7 && btns.every(b => /aria-label="|class="ws-ic-l"/.test(b)), "머리 단추마다 읽히는 이름(글자 또는 aria-label)");
  check(vm.runInContext("_wsZoomFace(true)", c18).includes("원래") && vm.runInContext("_wsZoomFace(true)", c18).includes('data-i="unmax"'), "크게 본 상태: 원래 아이콘·글자");
  check(/b\.innerHTML=_wsZoomFace\(z\)/.test(extract("wsZoom")), "크게 보기 켜고 끌 때 글자도 함께 바뀜(textContent 로 지우지 않음)");
  check(html.includes(".ws-pane.ws-tight .ws-icon.ws-lbl{flex-direction:column;") && /@media\(max-width:640px\)\{\s*\.ws-pane-head \.ws-icon\.ws-lbl\{flex-direction:column;/.test(html),
    "좁은 창(480px 미만)·휴대폰: 글자를 아이콘 아래로(한 줄에 다 듦)");
}

console.log("19) 조문 읽기 — 줄 간격·조문 사이 여백 줄이기, 넓은 창은 도구를 왼쪽 여백으로");
{
  check(html.includes(".rulefmt>div{line-height:1.75;}") && !/line-height:1\.95/.test(html), "본문 줄 간격 1.95 → 1.75(남은 1.95 없음)");
  check(/\.rf-art\{[^}]*margin:14px 0 4px;/.test(html), "조문 사이 위 여백 20px → 14px");
  check(html.includes(".rulefmt{font-size:14px;color:var(--tx);max-width:86ch;"), "넓은 창 한 줄 74ch → 86ch");
  check(html.includes(".ws-pane-body{container-type:inline-size;}") && /@container \(min-width:880px\)\{\s*\.rulefmt \.rf-art>\.rf-art-tools\{position:absolute;right:100%;/.test(html),
    "본문 칸이 880px 이상이면 조문 도구(☆·책갈피·메모·링크)를 왼쪽 여백으로 — 조문 제목이 줄 맨 앞");
  check(html.includes(".ws-dock[hidden]{display:none;}"), "내린 창이 없을 때 빈 책갈피 띠를 그리지 않음");
}

console.log("20) 조문 항·호·목 내어쓰기 — 둘째 줄을 번호 뒤 글자에 맞추고 호는 항 글자 아래에서");
{
  const rule = c => (html.match(new RegExp("\\n\\." + c + "\\{[^}]*\\}")) || [""])[0];
  const h = rule("rf-hang"), n = rule("rf-num"), o = rule("rf-ho");
  check(/padding-left:calc\(14px \+ 1\.12em\);text-indent:-1\.12em;/.test(h) && !/font-weight/.test(h), "항(①): 내어쓰기 1.12em, 본문과 같은 굵기(예전 500)");
  check(/padding-left:calc\(14px \+ 2\.04em\);text-indent:-\.92em;/.test(n), "호(1.): 번호가 항 글자 위치(14px+1.12em)에서 시작, 내어쓰기 .92em");
  check(/padding-left:calc\(14px \+ 3\.34em\);text-indent:-1\.3em;/.test(o), "목(가.): 번호가 호 글자 위치(14px+2.04em)에서 시작");
}

console.log("21) 휴대폰 전문 창 첫머리 — 별표·별지 목록 접어서 시작, 창 제목과 같은 첫 줄 숨김");
{
  const bai = extract("buildApxIndex");
  check(/items\.length>3 && !!\(window\.matchMedia && window\.matchMedia\('\(max-width:640px\)'\)\.matches\)/.test(bai), "휴대폰(≤640px)·4건 이상이면 접어서 시작(PC·3건 이하는 펼침)");
  check(/<button type="button" class="apx-idx-h" aria-expanded=/.test(bai) && /hidden/.test(bai), "목록 머리는 키보드로 누를 수 있는 단추(aria-expanded), 접힌 칩은 hidden");
  const c21 = {};
  vm.createContext(c21);
  vm.runInContext(["_apxIdxToggle", "_wsHideDupTitle"].map(extract).join("\n"), c21);
  const attrs = {}; const btn = { nextElementSibling: { hidden: true }, setAttribute: (k, v) => { attrs[k] = v; } };
  c21.btn = btn; vm.runInContext("_apxIdxToggle(btn)", c21);
  check(btn.nextElementSibling.hidden === false && attrs["aria-expanded"] === "true", "누르면 펼치고 aria-expanded=true");
  vm.runInContext("_apxIdxToggle(btn)", c21);
  check(btn.nextElementSibling.hidden === true && attrs["aria-expanded"] === "false", "다시 누르면 접음");
  const mk = (txt, prev) => { const cls = new Set(); return { textContent: txt, previousElementSibling: prev || null, classList: { add: k => cls.add(k) }, cls }; };
  const f1 = mk("여비 규정"); c21.h1 = { querySelector: () => f1 }; vm.runInContext("_wsHideDupTitle(h1, '여비규정')", c21);
  const f2 = mk("제1장 총칙"); c21.h2 = { querySelector: () => f2 }; vm.runInContext("_wsHideDupTitle(h2, '여비규정')", c21);
  check(f1.cls.has("rf-dup-title") && !f2.cls.has("rf-dup-title"), "첫 줄이 창 제목과 같을 때만(띄어쓰기 무시) 숨김");
  check(html.includes(".rulefmt>.rf-p.rf-dup-title{display:none;}") && html.includes(".apx-idx-b[hidden]{display:none;}"), "숨김 CSS");
}

console.log("22) 휴대폰·터치 조문 도구 누르는 영역 — 28×28(WCAG 2.2 최소 24px), 첫 줄 높이는 그대로");
{
  const m = html.match(/@media \(max-width:640px\), \(pointer:coarse\)\{([\s\S]*?)\n\}/);
  const blk = m ? m[1] : "";
  check(/\.rf-art-tools>button\{[^}]*min-width:28px;height:28px;margin:-7px 0;/.test(blk), "단추 28×28, 위아래 음수 여백(-7px)으로 줄 높이 유지");
  check(/\.rf-art-tools>\.art-fav\{font-size:16px;\}/.test(blk) && /opacity\(\.65\)/.test(blk), "아이콘 조금 키우고 더 진하게(☆ 16px, 나머지 .5 → .65)");
}

console.log("23) 검색 결과를 보는 동안 즐겨찾기·자주 찾는 법령·최근 검색 줄 접기(PC 약 80px) — 단추로 다시 펼침");
{
  for (const id of ["#internalExamples", "#qlabelDefault", "#chips", "#recentRow"])
    check(html.includes(`body.is-searching:not(.show-quick) ${id}`), `검색 중에는 ${id} 접음`);
  check(html.includes('id="quickToggle" aria-expanded="false"') && html.includes("body.is-searching .rec-quick-btn{display:inline-flex;"), "'즐겨찾기·최근 검색' 단추는 검색 결과를 볼 때만");
  const cls = new Set(); const attrs = {};
  const c23 = { document: { body: { classList: { contains: k => cls.has(k), toggle: (k, on) => { on ? cls.add(k) : cls.delete(k); } } }, getElementById: () => ({ setAttribute: (k, v) => { attrs[k] = v; } }) } };
  vm.createContext(c23); vm.runInContext(extract("_quickToggle"), c23);
  vm.runInContext("_quickToggle()", c23);
  check(cls.has("show-quick") && attrs["aria-expanded"] === "true", "누르면 펼침(aria-expanded=true)");
  vm.runInContext("_quickToggle()", c23);
  check(!cls.has("show-quick") && attrs["aria-expanded"] === "false", "다시 누르면 접음");
}

console.log("24) 휴대폰 검색 결과 요약 상자 한 줄 — 분류 막대·최상위 관련 숨기고 검색어·규정 수·조문 수만");
{
  const m = html.match(/@media\(max-width:640px\)\{\n  \.res-summary\{[\s\S]*?\n\}/);
  const blk = m ? m[0] : "";
  check(/\.res-summary \.rs-dist,\.res-summary \.rs-top\{display:none;\}/.test(blk), "분류 막대·범례(위 '분류' 칩과 중복)·최상위 관련(첫 카드와 중복) 숨김");
  check(/\.res-summary\{[^}]*flex-wrap:nowrap;/.test(blk) && /\.rs-metric\{flex-direction:row;/.test(blk), "한 줄: 숫자와 이름을 가로로");
  check(/\.rs-q b\{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;\}/.test(blk), "긴 검색어는 말줄임(가로 넘침 없음)");
  check(/rs-top-chip/.test(extract("buildRegSummary")), "PC 요약(최상위 관련 단추)은 그대로 만든다");
}

console.log("25) 넓은 표 옆으로 밀기 안내 — 오른쪽 끝 흐림 + '옆으로 밀어서 보기 →', 끝까지 밀면 흐림 뗌");
{
  class W { constructor(sw, cw){ this.scrollWidth=sw; this.clientWidth=cw; this.scrollLeft=0; this.isConnected=true; this.cls=new Set(["rf-tablewrap"]); this.previousElementSibling=null;
      const self=this; this.classList={ toggle:(k,on)=>{ on?self.cls.add(k):self.cls.delete(k); }, contains:k=>self.cls.has(k) };
      this.parentNode={ insertBefore:(h)=>{ self.previousElementSibling=h; h.remove=()=>{ self.previousElementSibling=null; }; } }; } }
  const c25 = { document: { createElement: () => { const c=new Set(); return { set className(v){ c.add(v); }, classList:{ contains:k=>c.has(k) }, textContent:"" }; } } };
  vm.createContext(c25); vm.runInContext(extract("_tblCue"), c25);
  const w = new W(476, 315); c25.w = w; vm.runInContext("_tblCue(w)", c25);
  check(w.cls.has("tbl-more") && w.previousElementSibling && /옆으로 밀어서 보기/.test(w.previousElementSibling.textContent), "넓은 표: 흐림 + 안내 한 줄");
  w.scrollLeft = 161; vm.runInContext("_tblCue(w)", c25);
  check(!w.cls.has("tbl-more") && w.previousElementSibling, "끝까지 밀면 흐림만 뗌(안내는 그대로)");
  const n = new W(318, 318); c25.n = n; vm.runInContext("_tblCue(n)", c25);
  check(!n.cls.has("tbl-more") && !n.previousElementSibling, "다 보이는 표엔 아무것도 붙이지 않음");
  check(html.includes(".rf-tablewrap.tbl-more{-webkit-mask-image:linear-gradient(to right,#000 calc(100% - 40px),transparent);") && /new MutationObserver\(later\)/.test(html), "흐림 CSS, 그린 뒤 다시 판단(MutationObserver·resize·스크롤)");
}

console.log("26) 좁은 창 찾기 칸 안내 글자 — '조문·키워드'가 잘리던 것 → '찾기'");
{
  const c26 = {}; vm.createContext(c26);
  vm.runInContext(html.match(/const _WS_NARROW=[^;]+;/)[0].replace("const","var") + "\n" + extract("_wsNarrowSet"), c26);
  const mk = () => { const cls = new Set(); const f = { placeholder: "조문·키워드" }; return { f, classList: { toggle: (k, on) => { on ? cls.add(k) : cls.delete(k); } }, querySelector: () => f }; };
  const a = mk(), b = mk(); c26.a = a; c26.b = b;
  vm.runInContext("_wsNarrowSet(a, 366); _wsNarrowSet(b, 1326);", c26);
  check(a.f.placeholder === "찾기" && b.f.placeholder === "조문·키워드", "480px 미만 창은 '찾기', 넓은 창은 '조문·키워드'");
  check(html.includes('aria-label="이 문서 안에서 찾기"'), "이름(aria-label)은 그대로");
}

console.log("27) 연혁 접기 줄 — 좁은 창에서 '연혁' 배지·'펼치기'가 꺾이지 않고 날짜도 한 덩어리");
{
  check(html.includes(".rf-hist > summary .rf-apx-tag,.rf-hist-more{white-space:nowrap;flex-shrink:0;}") && html.includes(".rf-hist-last{white-space:nowrap;}"), "배지·펼치기·최근 날짜는 한 줄 고정");
  check(/<span class="rf-hist-last">최근 \$\{seg\(lastTxt\)\}<\/span>/.test(html), "'최근 개정 2023. 05. 15.'를 한 덩어리로 감쌈");
}

console.log("28) 화면 결함 고침 — 개정 비교 diff·escHtml(0)·막힌 저장소·법령 전문 메모 키");
{
  const c28 = {}; vm.createContext(c28);
  const cap = html.match(/const _LCS_CAP=[^;]+;/);
  vm.runInContext((cap ? cap[0].replace("const", "var") : "") + "\n" + ["escHtml", "_lcsDP", "computeLCS", "renderDiff"].map(extract).join("\n"), c28);
  const r = code => vm.runInContext(code, c28);
  const diff = (o, n, side) => r(`renderDiff(${JSON.stringify(o)}, ${JSON.stringify(n)}, ${JSON.stringify(side)})`);
  const plain = h => h.replace(/<[^>]+>/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&");
  check(diff("A B C D", "A C D E", "new") === 'A C D<span class="diff-add"> </span><span class="diff-add">E</span>',
    "'A B C D'→'A C D E' 새 쪽: 공통 'C D'는 그대로, 'E'만 추가(예전엔 'C D'까지 추가·공백 사라짐)");
  check(diff("A B C D", "A C D E", "old") === 'A <span class="diff-del">B</span><span class="diff-del"> </span>C D', "옛 쪽: 'B'만 삭제");
  const w150 = Array.from({ length: 150 }, (_, k) => "w" + k).join(" ");
  check(!diff(w150, w150, "new").includes("diff-add") && !diff(w150, w150, "old").includes("diff-del"), "같은 150 낱말 글: 바뀐 표시 없음(예전엔 앞 200 토큰 뒤를 모두 추가로)");
  const w150b = w150.replace("w120", "X120");
  check((diff(w150, w150b, "new").match(/diff-add/g) || []).length === 1 && diff(w150, w150b, "new").includes('<span class="diff-add">X120</span>'),
    "150 낱말 중 뒤쪽 한 낱말만 바뀌면 그 낱말만 추가로");
  const big = Array.from({ length: 3000 }, (_, k) => "l" + k + (k % 10 === 9 ? "\n" : " ")).join("");
  const big2 = big.replace("l150 ", "CHANGED ").replace("l2900 ", "l2900 extra ");   // 멀리 떨어진 두 곳 → 가운데가 커서 줄 단위로
  const t0 = Date.now(), bn = diff(big, big2, "new"), bo = diff(big, big2, "old"), ms = Date.now() - t0;
  check(plain(bn) === big2 && plain(bo) === big && (bn.match(/diff-add/g) || []).length <= 25 && bn.includes('<span class="diff-add">CHANGED</span>') && bn.includes('<span class="diff-add">extra</span>') && ms < 3000,
    `3000 낱말(DP 한도 초과 → 줄 단위): 글자는 그대로, 바뀐 줄만 표시(${(bn.match(/diff-add/g) || []).length}곳·${ms}ms)`);
  check(plain(diff("<b>가</b> 나", "<b>가</b> 다", "new")) === "<b>가</b> 다" && !diff("<b>가</b> 나", "<b>가</b> 다", "new").includes("<b>"), "diff 낱말은 이스케이프");
  const pairs = JSON.parse(r(`JSON.stringify(computeLCS("x a b y".split(/(\\s+)/), "a b z".split(/(\\s+)/)))`));
  check(pairs.every((p, k) => k === 0 || (p[0] > pairs[k - 1][0] && p[1] > pairs[k - 1][1])), "LCS 짝은 양쪽 번호가 함께 늘어남");

  check(r("escHtml(0)") === "0" && r("escHtml(12)") === "12" && r("escHtml(null)") === "" && r("escHtml(undefined)") === "" && r("escHtml('<a>')") === "&lt;a&gt;",
    "escHtml: 숫자 0·숫자 조문 번호도 보임(예전엔 문자열이 아니면 ''), null·undefined 는 ''");

  // 저장소가 막힌 브라우저(SecurityError)
  const toasts = [];
  const blocked = { _toast: m => toasts.push(m), Date };
  Object.defineProperty(blocked, "localStorage", { get() { throw new Error("SecurityError: denied"); } });
  vm.createContext(blocked);
  vm.runInContext([html.match(/let _lsWarnAt=0;/)[0].replace("let", "var"), ...["_lsSet", "_lsGet", "_lsDel"].map(extract)].join("\n"), blocked);
  const rb = code => vm.runInContext(code, blocked);
  let threw = false, got;
  try { got = [rb("_lsGet('darkMode')"), rb("_lsGet('x','기본')"), rb("_lsSet('darkMode','1',{quiet:true})"), rb("_lsDel('k')")]; } catch (e) { threw = true; }
  check(!threw && JSON.stringify(got) === JSON.stringify([null, "기본", false, false]) && toasts.length === 0,
    "막힌 저장소: _lsGet 은 기본값, _lsSet·_lsDel 은 false — 던지지 않음, quiet 면 안내 없음");
  rb("_lsSet('memo__1__x','메모')");
  check(toasts.length === 1, "메모처럼 중요한 저장 실패는 한 번 안내");
  // initDark: 저장소가 막혀도 던지지 않음(예전엔 SecurityError 로 초기화 전체가 멈춤)
  blocked.document = { body: { classList: { add() {} } }, getElementById: () => null };
  vm.runInContext(extract("initDark"), blocked);
  threw = false; try { rb("initDark()"); } catch (e) { threw = String(e); }
  check(threw === false, "막힌 저장소에서 initDark() 가 던지지 않음");
  check(["initDark", "toggleDark", "saveMemo", "deleteMemo", "toggleBookmark", "renderFpArts", "fpPrint", "saveCollections", "saveAgencies", "saveKeywords", "resetKeywords", "_migrateCollections"].every(f => extract(f).split("\n").filter(l => /localStorage\./.test(l)).every(l => /try\{/.test(l))),
    "initDark·메모·북마크·renderFpArts·fpPrint·saveCollections 등에 try 없는 localStorage 호출 없음(도우미로)");
  const up = readFileSync(join(ROOT, "upload.html"), "utf8");
  check(up.split("\n").filter(l => /localStorage\./.test(l)).every(l => /try\{/.test(l)) && /_lsGet\('darkMode'\)/.test(up) && /_lsGet\('dark'\)/.test(up),
    "업로드 화면: 저장소는 _ls* 도우미로만, 다크 모드 키는 'darkMode'(예전 'dark' 는 한 번 읽어 옮김)");

  // 법령 전문 메모·북마크 키: 조문 번호 기준 + 예전(배열 번호) 키 한 번 옮기기
  const store = new Map();
  const c28m = { localStorage: { getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k) }, _toast() {}, Date };
  vm.createContext(c28m);
  vm.runInContext([html.match(/let _lsWarnAt=0;/)[0].replace("let", "var"),
    ...["_lsSet", "_lsGet", "_lsDel", "_acArtLabel", "artNoLabel", "_artKeyNo", "_fpArtKey", "_fpMemoKey", "_fpBmKey", "_fpMigrateKeys"].map(extract)].join("\n"), c28m);
  const L = encodeURIComponent("가법");
  store.set(`memo__1__${L}`, "제1조 메모"); store.set(`memo__2__${L}`, "제2조의2 메모"); store.set(`bm__${L}__2`, "{}");
  const arts = [{ type: "header", 조문제목: "총칙" }, { 조문번호: "1" }, { 조문번호: "2", 조문가지번호: "2" }];
  c28m.ARTS = arts; vm.runInContext("_fpMigrateKeys('가법', ARTS)", c28m);
  check(store.get(`memo__100__${L}`) === "제1조 메모" && store.get(`memo__202__${L}`) === "제2조의2 메모" && store.has(`bm__${L}__202`)
    && !store.has(`memo__1__${L}`) && !store.has(`memo__2__${L}`) && !store.has(`bm__${L}__2`), "예전 배열 번호 키 → 조문 번호 키(제1조→100, 제2조의2→202)");
  store.set(`memo__1__${L}`, "새로 생긴 다른 키"); vm.runInContext("_fpMigrateKeys('가법', ARTS)", c28m);
  check(store.get(`memo__1__${L}`) === "새로 생긴 다른 키" && store.get(`memo__100__${L}`) === "제1조 메모", "옮기기는 법령마다 한 번만");
  const inserted = [arts[0], arts[1], { 조문번호: "1", 조문가지번호: "2" }, arts[2]];
  c28m.INS = inserted;
  check(vm.runInContext("_fpMemoKey('가법', INS[3], 3)", c28m) === `memo__202__${L}` && vm.runInContext("_fpMemoKey('가법', INS[2], 2)", c28m) === `memo__102__${L}`,
    "조문이 끼어들어도(제1조의2) 제2조의2 메모 키는 그대로");
  check(/_lsGet\(_fpMemoKey\(title, a, i\)\)/.test(extract("fpPrint")) && /_fpMemoKey\(lawName, a, i\)/.test(extract("renderFpArts")), "인쇄와 화면이 같은 메모 키를 읽음");
}

if (fails.length) {
  console.error(`\n실패 ${fails.length}건`);
  process.exit(1);
}
console.log("\n모두 통과");
