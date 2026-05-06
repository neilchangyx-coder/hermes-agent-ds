const pptxgen = require("pptxgenjs");

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";
pres.author = "DS Agent Team";
pres.title = "DS Agent Architecture: Understand, Retrieve, Remember";

// Colors
const BG_DARK = "0A1628";
const BG_LIGHT = "F8FAFC";
const TEXT_WHITE = "F8FAFC";
const TEXT_BODY = "94A3B8";
const TEXT_DARK = "1E293B";
const ACCENT_SKY = "38BDF8";
const ACCENT_CERULEAN = "0EA5E9";
const ACCENT_TEAL = "14B8A6";
const ACCENT_AMBER = "F59E0B";
const ACCENT_RED = "EF4444";
const CARD_BG = "1E293B";
const DIVIDER = "334155";

// Helper: fresh shadow factory
const cardShadow = () => ({ type: "outer", blur: 8, offset: 2, angle: 135, color: "000000", opacity: 0.25 });

// Helper: add dark slide with bottom accent line
function darkSlide() {
  const s = pres.addSlide();
  s.background = { color: BG_DARK };
  s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 5.45, w: 10, h: 0.175, fill: { color: ACCENT_SKY } });
  return s;
}

// Helper: add light slide with top accent line
function lightSlide() {
  const s = pres.addSlide();
  s.background = { color: BG_LIGHT };
  s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: ACCENT_CERULEAN } });
  return s;
}

// Helper: section divider slide
function sectionSlide(number, title, subtitle) {
  const s = pres.addSlide();
  s.background = { color: BG_DARK };
  s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 5.625, fill: { color: "0F1D32" } });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.8, w: 0.12, h: 2.0, fill: { color: ACCENT_TEAL } });
  s.addText(number, { x: 1.2, y: 1.8, w: 1.5, h: 0.6, fontSize: 14, fontFace: "SF Mono", color: ACCENT_TEAL, bold: true });
  s.addText(title, { x: 1.2, y: 2.3, w: 7.5, h: 0.7, fontSize: 32, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true });
  s.addText(subtitle, { x: 1.2, y: 3.1, w: 7.5, h: 0.6, fontSize: 16, fontFace: "SF Pro Text", color: TEXT_BODY });
  s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 5.45, w: 10, h: 0.175, fill: { color: ACCENT_TEAL } });
  return s;
}

// ============================================================
// SLIDE 01: Cover
// ============================================================
{
  const s = darkSlide();
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 0.12, h: 3.0, fill: { color: ACCENT_SKY } });
  s.addText("Understand, Retrieve, Remember", {
    x: 1.2, y: 1.2, w: 7.5, h: 1.2, fontSize: 40, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });
  s.addText("DS Agent Architecture", {
    x: 1.2, y: 2.5, w: 7.5, h: 0.6, fontSize: 22, fontFace: "SF Pro Text", color: ACCENT_SKY
  });
  s.addText("A safe-by-design analytics agent that refuses before it guesses", {
    x: 1.2, y: 3.2, w: 7.5, h: 0.5, fontSize: 16, fontFace: "SF Pro Text", color: TEXT_BODY
  });
  s.addShape(pres.shapes.RECTANGLE, { x: 1.2, y: 4.2, w: 2.5, h: 0.03, fill: { color: DIVIDER } });
  s.addText("Hermes Agent Platform  |  2026", {
    x: 1.2, y: 4.4, w: 4, h: 0.4, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY
  });
}

// ============================================================
// SLIDE 02: The Problem
// ============================================================
{
  const s = darkSlide();
  s.addText("The Problem: SQL Translation Is Not Understanding", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // Wrong approach card
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.3, w: 4.0, h: 3.2, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.3, w: 4.0, h: 0.06, fill: { color: ACCENT_RED } });
  s.addText("SQL Translator", { x: 1.1, y: 1.5, w: 3.5, h: 0.4, fontSize: 16, fontFace: "SF Pro Display", color: ACCENT_RED, bold: true });
  s.addText([
    { text: '"Why did gross sales drop?"', options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_AMBER } },
    { text: "", options: { breakLine: true, fontSize: 8 } },
    { text: "Searches for column: gross_sales", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Column not found. Fails or guesses.", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "", options: { breakLine: true, fontSize: 8 } },
    { text: "Result: Wrong metric or no answer", options: { fontSize: 13, fontFace: "SF Pro Text", color: ACCENT_RED } },
  ], { x: 1.1, y: 2.0, w: 3.5, h: 2.3 });

  // Right approach card
  s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 1.3, w: 4.0, h: 3.2, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 1.3, w: 4.0, h: 0.06, fill: { color: ACCENT_TEAL } });
  s.addText("DS Agent with BIO", { x: 5.5, y: 1.5, w: 3.5, h: 0.4, fontSize: 16, fontFace: "SF Pro Display", color: ACCENT_TEAL, bold: true });
  s.addText([
    { text: '"Why did gross sales drop?"', options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_AMBER } },
    { text: "", options: { breakLine: true, fontSize: 8 } },
    { text: 'Resolves alias: "gross sales" → GMV', options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Builds structured intent before SQL", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "", options: { breakLine: true, fontSize: 8 } },
    { text: "Result: Correct metric, right table", options: { fontSize: 13, fontFace: "SF Pro Text", color: ACCENT_TEAL } },
  ], { x: 5.5, y: 2.0, w: 3.5, h: 2.3 });

  // Bottom insight
  s.addText("The problem isn't safety — it's correctness. If the agent doesn't understand the question, the answer is wrong even if the SQL runs.", {
    x: 0.8, y: 4.7, w: 8.4, h: 0.5, fontSize: 14, fontFace: "SF Pro Text", color: ACCENT_SKY, italic: true
  });
}

// ============================================================
// SLIDE 03: The Promise
// ============================================================
{
  const s = darkSlide();
  s.addText("The Promise: Three Capabilities", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  const caps = [
    { label: "Understand", desc: "Turns business language into structured intent before any query", color: ACCENT_SKY, icon: "01" },
    { label: "Retrieve", desc: "Warehouse data + dashboards, experiments, and Lark threads — not just metric deltas", color: ACCENT_TEAL, icon: "02" },
    { label: "Remember", desc: "Builds durable knowledge over time so follow-up questions get faster, more accurate answers", color: ACCENT_CERULEAN, icon: "03" },
  ];

  caps.forEach((c, i) => {
    const yBase = 1.3 + i * 1.35;
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 8.4, h: 1.15, fill: { color: CARD_BG }, shadow: cardShadow() });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 0.08, h: 1.15, fill: { color: c.color } });
    s.addText(c.icon, { x: 1.1, y: yBase + 0.15, w: 0.6, h: 0.4, fontSize: 20, fontFace: "SF Mono", color: c.color, bold: true });
    s.addText(c.label, { x: 1.8, y: yBase + 0.15, w: 2.5, h: 0.4, fontSize: 20, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true });
    s.addText(c.desc, { x: 1.8, y: yBase + 0.6, w: 7.0, h: 0.4, fontSize: 14, fontFace: "SF Pro Text", color: TEXT_BODY });
  });
}

// ============================================================
// SLIDE 04: Section Divider - Three Gates
// ============================================================
sectionSlide("SECTION 01", "Three Gates as Design Benefit", "Safety gates are correctness guarantees for DS users");

// ============================================================
// SLIDE 05: Three Gates Overview
// ============================================================
{
  const s = darkSlide();
  s.addText("Three Gates: Understanding Before Access", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  const gates = [
    { num: "Gate 1", name: "Business Intent\nObject", desc: "Must understand before querying", color: ACCENT_SKY },
    { num: "Gate 2", name: "Context\nToken", desc: "Must prove understanding", color: ACCENT_TEAL },
    { num: "Gate 3", name: "Validated Query\nHandle", desc: "Must run validated plans only", color: ACCENT_CERULEAN },
  ];

  gates.forEach((g, i) => {
    const xBase = 0.8 + i * 3.1;
    s.addShape(pres.shapes.RECTANGLE, { x: xBase, y: 1.3, w: 2.8, h: 3.0, fill: { color: CARD_BG }, shadow: cardShadow() });
    s.addShape(pres.shapes.RECTANGLE, { x: xBase, y: 1.3, w: 2.8, h: 0.06, fill: { color: g.color } });
    s.addText(g.num, { x: xBase + 0.3, y: 1.5, w: 2.2, h: 0.4, fontSize: 13, fontFace: "SF Mono", color: g.color, bold: true });
    s.addText(g.name, { x: xBase + 0.3, y: 2.0, w: 2.2, h: 0.8, fontSize: 18, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true });
    s.addText(g.desc, { x: xBase + 0.3, y: 3.0, w: 2.2, h: 0.5, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY });

    // Arrow between gates
    if (i < 2) {
      s.addText("→", { x: xBase + 2.8, y: 2.2, w: 0.3, h: 0.5, fontSize: 20, fontFace: "SF Pro Text", color: DIVIDER, align: "center" });
    }
  });

  s.addText("Each gate means fewer wrong analyses, not just fewer unsafe ones.", {
    x: 0.8, y: 4.6, w: 8.4, h: 0.4, fontSize: 14, fontFace: "SF Pro Text", color: ACCENT_SKY, italic: true
  });
}

// ============================================================
// SLIDE 06: Gate 1 - BIO
// ============================================================
{
  const s = darkSlide();
  s.addText("Gate 1: Business Intent Object", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // BIO fields
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.5, h: 3.5, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addText("BIO Structure", { x: 1.1, y: 1.35, w: 4.0, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_SKY, bold: true });
  s.addText([
    { text: "feature", options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_TEAL } },
    { text: "metric", options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_TEAL } },
    { text: "time_window", options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_TEAL } },
    { text: "intents", options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_TEAL } },
    { text: "unresolved_entities", options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_AMBER } },
    { text: "confidence", options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_SKY } },
    { text: "conflicts", options: { breakLine: true, fontSize: 13, fontFace: "SF Mono", color: ACCENT_AMBER } },
    { text: "source_doc_ids", options: { fontSize: 13, fontFace: "SF Mono", color: ACCENT_SKY } },
  ], { x: 1.1, y: 1.8, w: 4.0, h: 2.7 });

  // Why it exists
  s.addShape(pres.shapes.RECTANGLE, { x: 5.6, y: 1.2, w: 3.6, h: 3.5, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addText("Why It Exists", { x: 5.9, y: 1.35, w: 3.2, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_SKY, bold: true });
  s.addText([
    { text: "Prevents SQL against vague questions", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Single structured object for planning, validation, memory, and synthesis", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Records uncertainty via unresolved_entities and confidence", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "If incomplete: asks for clarification, does not guess", options: { bullet: true, fontSize: 13, fontFace: "SF Pro Text", color: ACCENT_TEAL } },
  ], { x: 5.9, y: 1.85, w: 3.2, h: 2.7 });
}

// ============================================================
// SLIDE 07: BIO in Action - Alias Resolution
// ============================================================
{
  const s = lightSlide();
  s.addText("BIO in Action: Alias Resolution", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_DARK, bold: true
  });

  // Question card
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 8.4, h: 0.8, fill: { color: "E0F2FE" } });
  s.addText([
    { text: "Question: ", options: { bold: true, fontSize: 14, fontFace: "SF Pro Text", color: TEXT_DARK } },
    { text: '"Why did gross sales drop for Bundle Discount last week?"', options: { fontSize: 14, fontFace: "SF Mono", color: "0C4A6E" } },
  ], { x: 1.1, y: 1.3, w: 7.8, h: 0.6 });

  // Resolution flow
  const steps = [
    { label: "feature", value: "bundle_discount", color: ACCENT_TEAL },
    { label: "metric", value: 'gmv (not "gross sales")', color: ACCENT_SKY },
    { label: "time_window", value: "2026-04-20 to 04-26 vs prior", color: ACCENT_CERULEAN },
  ];

  steps.forEach((st, i) => {
    const yBase = 2.3 + i * 0.65;
    s.addShape(pres.shapes.RECTANGLE, { x: 1.2, y: yBase, w: 1.8, h: 0.5, fill: { color: st.color } });
    s.addText(st.label, { x: 1.2, y: yBase, w: 1.8, h: 0.5, fontSize: 13, fontFace: "SF Mono", color: "FFFFFF", bold: true, align: "center", valign: "middle" });
    s.addText(st.value, { x: 3.2, y: yBase, w: 5.5, h: 0.5, fontSize: 14, fontFace: "SF Mono", color: TEXT_DARK, valign: "middle" });
  });

  // Caveat
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 4.3, w: 8.4, h: 0.7, fill: { color: "FEF3C7" } });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 4.3, w: 0.06, h: 0.7, fill: { color: ACCENT_AMBER } });
  s.addText([
    { text: "Caveat: ", options: { bold: true, fontSize: 13, fontFace: "SF Pro Text", color: "92400E" } },
    { text: 'Dashboard uses legacy label "gross sales"; metric registry canonical name is GMV', options: { fontSize: 13, fontFace: "SF Pro Text", color: "92400E" } },
  ], { x: 1.1, y: 4.35, w: 7.8, h: 0.6 });
}

// ============================================================
// SLIDE 08: Gate 2 - Context Token
// ============================================================
{
  const s = darkSlide();
  s.addText("Gate 2: Context Token", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // Left: how it works
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.5, h: 3.0, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addText("How It Works", { x: 1.1, y: 1.35, w: 4.0, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_TEAL, bold: true });
  s.addText([
    { text: "Turn-scoped capability handle", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Minted only if BIO is confident with no unresolved entities", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Bound to session_id + turn_id", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Stale tokens from other turns do not work", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "No token = no warehouse access, period", options: { bullet: true, fontSize: 13, fontFace: "SF Pro Text", color: ACCENT_TEAL } },
  ], { x: 1.1, y: 1.85, w: 4.0, h: 2.2 });

  // Right: refusal example
  s.addShape(pres.shapes.RECTANGLE, { x: 5.6, y: 1.2, w: 3.6, h: 3.0, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 5.6, y: 1.2, w: 3.6, h: 0.06, fill: { color: ACCENT_RED } });
  s.addText("When It Refuses", { x: 5.9, y: 1.35, w: 3.2, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_RED, bold: true });
  s.addText('"Why did it drop?"', { x: 5.9, y: 1.85, w: 3.2, h: 0.4, fontSize: 12, fontFace: "SF Mono", color: ACCENT_AMBER });
  s.addText([
    { text: "Unresolved: feature, metric, time_window", options: { breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: ACCENT_AMBER } },
    { text: "", options: { breakLine: true, fontSize: 8 } },
    { text: "No context token minted. Warehouse access blocked. Agent asks for clarification.", options: { fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY } },
  ], { x: 5.9, y: 2.3, w: 3.2, h: 1.5 });

  // Bottom insight
  s.addText("This is a feature, not a limitation — the agent fails closed rather than running wrong analysis.", {
    x: 0.8, y: 4.5, w: 8.4, h: 0.4, fontSize: 14, fontFace: "SF Pro Text", color: ACCENT_SKY, italic: true
  });
}

// ============================================================
// SLIDE 09: Gate 3 - Validated Query Handle
// ============================================================
{
  const s = darkSlide();
  s.addText("Gate 3: Validated Query Handle", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // Flow: Plan -> Validate -> Handle -> Execute
  const flowItems = [
    { label: "QueryPlan", sub: "Structured\nSQL proposal", color: ACCENT_SKY },
    { label: "Validate", sub: "7 checks\napplied", color: ACCENT_AMBER },
    { label: "Handle", sub: "validated_query_id\nsingle-use", color: ACCENT_TEAL },
    { label: "Execute", sub: "Read-only\nwarehouse", color: ACCENT_CERULEAN },
  ];

  flowItems.forEach((item, i) => {
    const xBase = 0.5 + i * 2.4;
    s.addShape(pres.shapes.RECTANGLE, { x: xBase, y: 1.3, w: 2.0, h: 1.4, fill: { color: CARD_BG }, shadow: cardShadow() });
    s.addShape(pres.shapes.RECTANGLE, { x: xBase, y: 1.3, w: 2.0, h: 0.06, fill: { color: item.color } });
    s.addText(item.label, { x: xBase + 0.15, y: 1.45, w: 1.7, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: item.color, bold: true });
    s.addText(item.sub, { x: xBase + 0.15, y: 1.9, w: 1.7, h: 0.7, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY });
    if (i < 3) {
      s.addText("→", { x: xBase + 2.0, y: 1.6, w: 0.4, h: 0.5, fontSize: 18, fontFace: "SF Pro Text", color: DIVIDER, align: "center" });
    }
  });

  // Validation checks
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 3.0, w: 8.4, h: 2.0, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addText("Validation Checks", { x: 1.1, y: 3.15, w: 4.0, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_SKY, bold: true });
  const checks = [
    "Context token is valid for this session + turn",
    "Time window has required fields",
    "Metric exists in catalog",
    "Table exists in warehouse",
    "Required columns are present",
    "Metric belongs to the requested table",
    "Row limit is capped",
  ];
  s.addText(checks.map(c => ({ text: c, options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY } })).slice(0, -1).concat([{ text: checks[6], options: { bullet: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY } }]), { x: 1.1, y: 3.6, w: 8.0, h: 1.3 });
}

// ============================================================
// SLIDE 10: Section Divider - Full Flow
// ============================================================
sectionSlide("SECTION 02", "The Full Flow", "Question to answer, end to end");

// ============================================================
// SLIDE 11: End-to-End Flow
// ============================================================
{
  const s = darkSlide();
  s.addText("End-to-End: Question to Answer", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.5, fontSize: 22, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  const steps = [
    { num: "1", text: "Lark/Feishu receives question", color: TEXT_BODY },
    { num: "2", text: "Gateway routes to DS mode", color: TEXT_BODY },
    { num: "3", text: "DS KB prefetch: build BIO", color: ACCENT_SKY },
    { num: "4", text: "Context token gate", color: ACCENT_TEAL },
    { num: "5", text: "Memory + recall layer", color: ACCENT_CERULEAN },
    { num: "6", text: "Decompose into sub-questions", color: TEXT_BODY },
    { num: "7", text: "Catalog resolve → SQL validate → Warehouse query", color: ACCENT_SKY },
    { num: "8", text: "Side-channel evidence", color: ACCENT_TEAL },
    { num: "9", text: "Synthesize answer + sources + caveats", color: ACCENT_CERULEAN },
    { num: "10", text: "Redact trace → Durable memory writeback", color: ACCENT_SKY },
  ];

  // Two columns
  steps.forEach((st, i) => {
    const col = i < 5 ? 0 : 1;
    const row = i < 5 ? i : i - 5;
    const xBase = 0.8 + col * 4.6;
    const yBase = 1.0 + row * 0.75;

    s.addShape(pres.shapes.OVAL, { x: xBase, y: yBase + 0.08, w: 0.35, h: 0.35, fill: { color: st.color } });
    s.addText(st.num, { x: xBase, y: yBase + 0.08, w: 0.35, h: 0.35, fontSize: 11, fontFace: "SF Mono", color: BG_DARK, bold: true, align: "center", valign: "middle" });
    s.addText(st.text, { x: xBase + 0.5, y: yBase + 0.08, w: 3.8, h: 0.35, fontSize: 13, fontFace: "SF Pro Text", color: st.color });
  });
}

// ============================================================
// SLIDE 12: Side Channels
// ============================================================
{
  const s = darkSlide();
  s.addText("Retrieving Real Evidence: Side Channels", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // Three channel cards
  const channels = [
    { name: "Dashboards", desc: "What the team is watching", example: "dash-bundle-growth shows returning-user GMV decline", color: ACCENT_SKY },
    { name: "Experiments", desc: "What was changed and when", example: "exp-bundle-floor-17 raised min order value on 04-23", color: ACCENT_TEAL },
    { name: "Lark Threads", desc: "What people are saying", example: "Support reports user confusion about new discount rules", color: ACCENT_CERULEAN },
  ];

  channels.forEach((ch, i) => {
    const xBase = 0.8 + i * 3.1;
    s.addShape(pres.shapes.RECTANGLE, { x: xBase, y: 1.2, w: 2.8, h: 2.8, fill: { color: CARD_BG }, shadow: cardShadow() });
    s.addShape(pres.shapes.RECTANGLE, { x: xBase, y: 1.2, w: 2.8, h: 0.06, fill: { color: ch.color } });
    s.addText(ch.name, { x: xBase + 0.25, y: 1.4, w: 2.3, h: 0.4, fontSize: 17, fontFace: "SF Pro Display", color: ch.color, bold: true });
    s.addText(ch.desc, { x: xBase + 0.25, y: 1.85, w: 2.3, h: 0.4, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY });
    s.addShape(pres.shapes.RECTANGLE, { x: xBase + 0.25, y: 2.4, w: 2.3, h: 0.02, fill: { color: DIVIDER } });
    s.addText(ch.example, { x: xBase + 0.25, y: 2.55, w: 2.3, h: 1.0, fontSize: 12, fontFace: "SF Mono", color: TEXT_BODY });
  });

  s.addText("A metric tells you GMV dropped 15%. Side channels tell you why.", {
    x: 0.8, y: 4.3, w: 8.4, h: 0.4, fontSize: 14, fontFace: "SF Pro Text", color: ACCENT_SKY, italic: true
  });
}

// ============================================================
// SLIDE 13: Section Divider - Memory
// ============================================================
sectionSlide("SECTION 03", "Memory and Self-Improvement", "Building durable knowledge without leaking raw data");

// ============================================================
// SLIDE 14: The Memory Problem
// ============================================================
{
  const s = darkSlide();
  s.addText("The Memory Problem", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  const problems = [
    { q: '"What did we conclude last time?"', a: '"I don\'t have access to that."', label: "No episodic memory" },
    { q: "Every turn starts from zero", a: "Cannot build institutional knowledge", label: "No durable facts" },
    { q: "Raw warehouse rows in memory", a: "Memory becomes a data warehouse", label: "No redaction" },
    { q: "Stale conclusions treated as current", a: "Prior errors infect new analysis", label: "No frozen snapshots" },
  ];

  problems.forEach((p, i) => {
    const yBase = 1.2 + i * 0.9;
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 8.4, h: 0.75, fill: { color: CARD_BG }, shadow: cardShadow() });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 0.06, h: 0.75, fill: { color: ACCENT_RED } });
    s.addText(p.label, { x: 1.1, y: yBase + 0.1, w: 2.2, h: 0.3, fontSize: 13, fontFace: "SF Mono", color: ACCENT_RED, bold: true });
    s.addText(p.q, { x: 3.5, y: yBase + 0.1, w: 2.8, h: 0.3, fontSize: 12, fontFace: "SF Pro Text", color: ACCENT_AMBER });
    s.addText(p.a, { x: 6.5, y: yBase + 0.1, w: 2.5, h: 0.3, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY });
  });

  s.addText("Solution: structured memory architecture with clear boundaries, frozen snapshots, and redaction before persistence.", {
    x: 0.8, y: 4.8, w: 8.4, h: 0.4, fontSize: 14, fontFace: "SF Pro Text", color: ACCENT_TEAL, italic: true
  });
}

// ============================================================
// SLIDE 15: 4-Layer Memory Architecture
// ============================================================
{
  const s = darkSlide();
  s.addText("4-Layer Memory Architecture", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  const layers = [
    { num: "L1", name: "Working Memory", code: "WorkingMemoryEnvelope", desc: "Current-turn state. Discarded after turn.", color: ACCENT_SKY, storage: "In-memory" },
    { num: "L2", name: "Long-Term Memory", code: "BuiltinLongTermMemoryStore", desc: "Compact durable facts in markdown. Frozen at session start.", color: ACCENT_TEAL, storage: "memory.md / user.md" },
    { num: "L3", name: "Episodic History", code: "SessionHistoryStore", desc: "Searchable prior runs. Supports 'what did we conclude last time?'", color: ACCENT_CERULEAN, storage: "SQLite + FTS5" },
    { num: "L4", name: "External Recall", code: "DSKBMemoryProvider", desc: "Retrieved context: KB docs, metrics, Lark threads, dashboards.", color: "A78BFA", storage: "DS KB / Lark API" },
  ];

  layers.forEach((l, i) => {
    const yBase = 1.15 + i * 1.0;
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 8.4, h: 0.85, fill: { color: CARD_BG }, shadow: cardShadow() });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 0.08, h: 0.85, fill: { color: l.color } });
    s.addText(l.num, { x: 1.1, y: yBase + 0.08, w: 0.5, h: 0.35, fontSize: 16, fontFace: "SF Mono", color: l.color, bold: true });
    s.addText(l.name, { x: 1.7, y: yBase + 0.08, w: 2.0, h: 0.35, fontSize: 16, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true });
    s.addText(l.code, { x: 3.8, y: yBase + 0.08, w: 2.8, h: 0.35, fontSize: 11, fontFace: "SF Mono", color: l.color });
    s.addText(l.desc, { x: 1.1, y: yBase + 0.45, w: 5.5, h: 0.3, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY });
    s.addText(l.storage, { x: 7.0, y: yBase + 0.45, w: 2.0, h: 0.3, fontSize: 11, fontFace: "SF Mono", color: TEXT_BODY });
  });

  s.addText("Each layer has different persistence, scoping, and redaction properties.", {
    x: 0.8, y: 5.0, w: 8.4, h: 0.3, fontSize: 12, fontFace: "SF Pro Text", color: ACCENT_SKY, italic: true
  });
}

// ============================================================
// SLIDE 16: Frozen Snapshots + Episodic Recall
// ============================================================
{
  const s = darkSlide();
  s.addText("Frozen Snapshots and Episodic Recall", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // Left: frozen snapshots
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.2, h: 3.5, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.2, h: 0.06, fill: { color: ACCENT_TEAL } });
  s.addText("Frozen Snapshots", { x: 1.1, y: 1.4, w: 3.8, h: 0.4, fontSize: 17, fontFace: "SF Pro Display", color: ACCENT_TEAL, bold: true });
  s.addText([
    { text: "Long-term memory is frozen at session start:", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "", options: { breakLine: true, fontSize: 6 } },
    { text: "start_session()", options: { breakLine: true, fontSize: 12, fontFace: "SF Mono", color: ACCENT_SKY } },
    { text: "  frozen = load_snapshot()", options: { breakLine: true, fontSize: 12, fontFace: "SF Mono", color: ACCENT_SKY } },
    { text: "", options: { breakLine: true, fontSize: 6 } },
    { text: "Current turn cannot mutate its own memory context mid-answer", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Future sessions benefit from new memory", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Mirrors prompt-cache-safe semantics", options: { fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
  ], { x: 1.1, y: 1.9, w: 3.8, h: 2.6 });

  // Right: episodic recall
  s.addShape(pres.shapes.RECTANGLE, { x: 5.3, y: 1.2, w: 4.2, h: 3.5, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 5.3, y: 1.2, w: 4.2, h: 0.06, fill: { color: ACCENT_CERULEAN } });
  s.addText("Episodic Recall", { x: 5.6, y: 1.4, w: 3.8, h: 0.4, fontSize: 17, fontFace: "SF Pro Display", color: ACCENT_CERULEAN, bold: true });
  s.addText([
    { text: "Not every DS run should become a long-term fact, but prior analyses are useful:", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "", options: { breakLine: true, fontSize: 6 } },
    { text: "One episode per DS turn in SQLite", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Optional FTS5 full-text search", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Redacted audit trail", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "", options: { breakLine: true, fontSize: 6 } },
    { text: '"What did we conclude last time about Bundle Discount?"', options: { fontSize: 12, fontFace: "SF Mono", color: ACCENT_SKY } },
  ], { x: 5.6, y: 1.9, w: 3.8, h: 2.6 });
}

// ============================================================
// SLIDE 17: Redaction + Durable Writeback
// ============================================================
{
  const s = darkSlide();
  s.addText("Redaction Before Persistence", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // What gets saved
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.0, h: 2.0, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.0, h: 0.06, fill: { color: ACCENT_TEAL } });
  s.addText("What Gets Saved", { x: 1.1, y: 1.4, w: 3.5, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_TEAL, bold: true });
  s.addText([
    { text: "Direct conclusion", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Key metrics", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Source doc IDs", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Caveats", options: { bullet: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
  ], { x: 1.1, y: 1.85, w: 3.5, h: 1.2 });

  // What does NOT get saved
  s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 1.2, w: 4.0, h: 2.0, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 1.2, w: 4.0, h: 0.06, fill: { color: ACCENT_RED } });
  s.addText("What Does NOT Get Saved", { x: 5.5, y: 1.4, w: 3.5, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_RED, bold: true });
  s.addText([
    { text: "Raw warehouse rows", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Full SQL result sets", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Unredacted trace data", options: { bullet: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
  ], { x: 5.5, y: 1.85, w: 3.5, h: 1.2 });

  // Redaction logic
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 3.5, w: 8.4, h: 1.6, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addText("Redaction Logic", { x: 1.1, y: 3.65, w: 4.0, h: 0.4, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_SKY, bold: true });
  s.addText([
    { text: 'rows: [<redacted: 150 rows>]', options: { breakLine: true, fontSize: 12, fontFace: "SF Mono", color: ACCENT_AMBER } },
    { text: "sanitize_for_memory() recursively redacts:", options: { breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "rows, raw_rows, warehouse_rows, row-like lists and text snippets", options: { fontSize: 12, fontFace: "SF Mono", color: ACCENT_SKY } },
  ], { x: 1.1, y: 4.1, w: 8.0, h: 0.9 });

  s.addText("Memory should not become a raw data warehouse. Re-run analysis through token validation, not cached rows.", {
    x: 0.8, y: 5.05, w: 8.4, h: 0.3, fontSize: 12, fontFace: "SF Pro Text", color: ACCENT_SKY, italic: true
  });
}

// ============================================================
// SLIDE 18: Self-Improvement in Practice
// ============================================================
{
  const s = darkSlide();
  s.addText("Self-Improvement in Practice", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // Scenario 1
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 8.4, h: 1.5, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 0.08, h: 1.5, fill: { color: ACCENT_CERULEAN } });
  s.addText("Scenario 1: Episodic Recall", { x: 1.1, y: 1.3, w: 4.0, h: 0.35, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_CERULEAN, bold: true });
  s.addText([
    { text: '"What did we conclude last time about Bundle Discount?"', options: { breakLine: true, fontSize: 12, fontFace: "SF Mono", color: ACCENT_SKY } },
    { text: "", options: { breakLine: true, fontSize: 6 } },
    { text: "Agent searches episodic history → finds prior DS run → summarizes findings without re-running analysis", options: { fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
  ], { x: 1.1, y: 1.7, w: 7.8, h: 0.9 });

  // Scenario 2
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 2.9, w: 8.4, h: 1.8, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 2.9, w: 0.08, h: 1.8, fill: { color: ACCENT_TEAL } });
  s.addText("Scenario 2: Accumulating Domain Knowledge", { x: 1.1, y: 3.0, w: 5.0, h: 0.35, fontSize: 15, fontFace: "SF Pro Display", color: ACCENT_TEAL, bold: true });
  s.addText([
    { text: "Load frozen long-term memory (durable facts about GMV, Bundle Discount, metric definitions)", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Use episodic recall to avoid repeating work", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Write new findings back to durable memory after redaction", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Each session makes the next one faster and more accurate", options: { bullet: true, fontSize: 12, fontFace: "SF Pro Text", color: ACCENT_TEAL } },
  ], { x: 1.1, y: 3.4, w: 7.8, h: 1.2 });
}

// ============================================================
// SLIDE 19: Section Divider - Architecture and Evolution
// ============================================================
sectionSlide("SECTION 04", "Architecture and Evolution", "Standalone prototype, Hermes orchestration, production path");

// ============================================================
// SLIDE 20: Two Execution Modes
// ============================================================
{
  const s = darkSlide();
  s.addText("Two Execution Modes", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  // Standalone
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.2, h: 3.5, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.2, h: 0.06, fill: { color: ACCENT_SKY } });
  s.addText("Standalone Prototype", { x: 1.1, y: 1.4, w: 3.8, h: 0.4, fontSize: 17, fontFace: "SF Pro Display", color: ACCENT_SKY, bold: true });
  s.addText("DSAgentPrototype", { x: 1.1, y: 1.85, w: 3.8, h: 0.3, fontSize: 12, fontFace: "SF Mono", color: ACCENT_SKY });
  s.addText([
    { text: "Runs full flow in Python", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Fixed decomposition", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Synthetic data", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Deterministic outputs", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "", options: { breakLine: true, fontSize: 6 } },
    { text: "Purpose: validates architecture end-to-end without an LLM", options: { fontSize: 13, fontFace: "SF Pro Text", color: ACCENT_SKY } },
  ], { x: 1.1, y: 2.2, w: 3.8, h: 2.3 });

  // Hermes
  s.addShape(pres.shapes.RECTANGLE, { x: 5.3, y: 1.2, w: 4.2, h: 3.5, fill: { color: CARD_BG }, shadow: cardShadow() });
  s.addShape(pres.shapes.RECTANGLE, { x: 5.3, y: 1.2, w: 4.2, h: 0.06, fill: { color: ACCENT_TEAL } });
  s.addText("Hermes-Integrated Mode", { x: 5.6, y: 1.4, w: 3.8, h: 0.4, fontSize: 17, fontFace: "SF Pro Display", color: ACCENT_TEAL, bold: true });
  s.addText("HermesDSAgent", { x: 5.6, y: 1.85, w: 3.8, h: 0.3, fontSize: 12, fontFace: "SF Mono", color: ACCENT_TEAL });
  s.addText([
    { text: "LLM coordinates via AIAgent loop", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "4 toolsets: ds_analysis, delegation, memory, session_search", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "Real agent orchestration", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "LLM-planned decomposition", options: { bullet: true, breakLine: true, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY } },
    { text: "", options: { breakLine: true, fontSize: 6 } },
    { text: "Purpose: proves the LLM can follow the contract", options: { fontSize: 13, fontFace: "SF Pro Text", color: ACCENT_TEAL } },
  ], { x: 5.6, y: 2.2, w: 3.8, h: 2.3 });

  s.addText("Both modes share the same safety model: BIO, context token, validated query handle.", {
    x: 0.8, y: 4.9, w: 8.4, h: 0.4, fontSize: 14, fontFace: "SF Pro Text", color: ACCENT_SKY, italic: true
  });
}

// ============================================================
// SLIDE 21: Gateway Optimization
// ============================================================
{
  const s = lightSlide();
  s.addText("Gateway Optimization: Already Shipped", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_DARK, bold: true
  });

  // Before/After comparison
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.0, h: 2.4, fill: { color: "FEE2E2" } });
  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 1.2, w: 4.0, h: 0.06, fill: { color: ACCENT_RED } });
  s.addText("Before", { x: 1.1, y: 1.35, w: 3.5, h: 0.4, fontSize: 17, fontFace: "SF Pro Display", color: ACCENT_RED, bold: true });
  s.addText([
    { text: "DS toolsets UNION-ed with ~60 Hermes tools", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_DARK } },
    { text: "Full Hermes system prompt loaded", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_DARK } },
    { text: "Skills discovery tools available", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_DARK } },
    { text: "~12K wasted tokens per turn", options: { bullet: true, fontSize: 12, fontFace: "SF Pro Text", color: ACCENT_RED, bold: true } },
  ], { x: 1.1, y: 1.8, w: 3.5, h: 1.6 });

  s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 1.2, w: 4.0, h: 2.4, fill: { color: "D1FAE5" } });
  s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 1.2, w: 4.0, h: 0.06, fill: { color: ACCENT_TEAL } });
  s.addText("After", { x: 5.5, y: 1.35, w: 3.5, h: 0.4, fontSize: 17, fontFace: "SF Pro Display", color: ACCENT_TEAL, bold: true });
  s.addText([
    { text: "Toolset REPLACEMENT: only 4 DS toolsets", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_DARK } },
    { text: "DS-specific system prompt trimming", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_DARK } },
    { text: "Skills tools excluded from DS mode", options: { bullet: true, breakLine: true, fontSize: 12, fontFace: "SF Pro Text", color: TEXT_DARK } },
    { text: "No accidental general-purpose invocation", options: { bullet: true, fontSize: 12, fontFace: "SF Pro Text", color: ACCENT_TEAL, bold: true } },
  ], { x: 5.5, y: 1.8, w: 3.5, h: 1.6 });

  // Big number
  s.addShape(pres.shapes.RECTANGLE, { x: 3.0, y: 3.9, w: 4.0, h: 1.2, fill: { color: "0A1628" } });
  s.addText("~12K", { x: 3.0, y: 3.9, w: 4.0, h: 0.7, fontSize: 36, fontFace: "SF Pro Display", color: ACCENT_SKY, bold: true, align: "center" });
  s.addText("tokens saved per DS turn on Feishu/Lark", { x: 3.0, y: 4.5, w: 4.0, h: 0.4, fontSize: 14, fontFace: "SF Pro Text", color: TEXT_BODY, align: "center" });
}

// ============================================================
// SLIDE 22: Production Evolution Path
// ============================================================
{
  const s = darkSlide();
  s.addText("Production Evolution Path", {
    x: 0.8, y: 0.3, w: 8.4, h: 0.7, fontSize: 26, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  const evoSteps = [
    { num: "1", text: "Replace DSKBMemoryProvider._retrieve() with real KB/vector/hybrid search", color: ACCENT_SKY },
    { num: "2", text: "Replace synthetic catalog with real metric registry and data catalog", color: ACCENT_TEAL },
    { num: "3", text: "Replace synthetic warehouse with real read-only warehouse backend", color: ACCENT_CERULEAN },
    { num: "4", text: "Keep context-token and validated-query-handle safety model", color: ACCENT_TEAL },
    { num: "5", text: "Replace fixture side channels with real dashboard, experiment, and Lark APIs", color: ACCENT_SKY },
    { num: "6", text: "Preserve redaction boundaries before trace or memory persistence", color: ACCENT_CERULEAN },
    { num: "7", text: "Keep Hermes tool contracts stable", color: ACCENT_TEAL },
  ];

  evoSteps.forEach((step, i) => {
    const yBase = 1.15 + i * 0.55;
    s.addShape(pres.shapes.OVAL, { x: 0.9, y: yBase + 0.06, w: 0.3, h: 0.3, fill: { color: step.color } });
    s.addText(step.num, { x: 0.9, y: yBase + 0.06, w: 0.3, h: 0.3, fontSize: 11, fontFace: "SF Mono", color: BG_DARK, bold: true, align: "center", valign: "middle" });
    s.addText(step.text, { x: 1.4, y: yBase + 0.06, w: 8.0, h: 0.3, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY });
  });

  s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 4.6, w: 8.4, h: 0.7, fill: { color: CARD_BG } });
  s.addText("Key idea: each backend can become real without changing the control flow. Build context → validate plan → execute safely → collect evidence → synthesize → redact → persist.", {
    x: 1.1, y: 4.65, w: 8.0, h: 0.6, fontSize: 13, fontFace: "SF Pro Text", color: ACCENT_SKY
  });
}

// ============================================================
// SLIDE 23: Closing
// ============================================================
{
  const s = darkSlide();
  s.addText("What to Do Monday", {
    x: 0.8, y: 0.5, w: 8.4, h: 0.7, fontSize: 30, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true
  });

  const takeaways = [
    {
      num: "1",
      title: "Three gates are your safety net",
      desc: "BIO ensures understanding, context token proves understanding, validated query handle ensures safe execution.",
      color: ACCENT_SKY,
    },
    {
      num: "2",
      title: "Memory architecture matters as much as analysis",
      desc: "Frozen snapshots prevent self-corruption. Episodic recall enables follow-up. Redaction prevents data leaks.",
      color: ACCENT_TEAL,
    },
    {
      num: "3",
      title: "The evolution path is incremental",
      desc: "Replace synthetic backends one at a time while keeping control flow. No big-bang migration needed.",
      color: ACCENT_CERULEAN,
    },
  ];

  takeaways.forEach((tw, i) => {
    const yBase = 1.5 + i * 1.2;
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 8.4, h: 1.0, fill: { color: CARD_BG }, shadow: cardShadow() });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: yBase, w: 0.08, h: 1.0, fill: { color: tw.color } });
    s.addText(tw.num, { x: 1.1, y: yBase + 0.1, w: 0.4, h: 0.4, fontSize: 20, fontFace: "SF Mono", color: tw.color, bold: true });
    s.addText(tw.title, { x: 1.6, y: yBase + 0.1, w: 7.2, h: 0.35, fontSize: 17, fontFace: "SF Pro Display", color: TEXT_WHITE, bold: true });
    s.addText(tw.desc, { x: 1.6, y: yBase + 0.5, w: 7.2, h: 0.4, fontSize: 13, fontFace: "SF Pro Text", color: TEXT_BODY });
  });
}

// ============================================================
// Write file
// ============================================================
const outPath = process.argv[2] || "/Users/bytedance/cursor/hermes-agent-ds/ds-agent-slides/DS_Agent_Architecture.pptx";
pres.writeFile({ fileName: outPath }).then(() => {
  console.log("Created: " + outPath);
}).catch(err => {
  console.error("Error:", err);
  process.exit(1);
});
