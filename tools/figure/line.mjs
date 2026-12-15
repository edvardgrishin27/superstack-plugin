// SUPERSTACK, проверочная линия. Фигура в стиле Anatomy (скилл Anatomy, MIT).
//
// Собирает три вещи из одной геометрии:
//   node tools/figure/line.mjs [--light] [--lang ru|en|zh|es]   страница-фигура
//   node tools/figure/line.mjs --panel plugins/superstack/data   фигура и позы для панели хода
// Кадры GIF для витрины снимаются со страницы-фигуры (параметр ?t=секунды).
// Нужен Node 20+ и скилл Anatomy; путь к нему в ANATOMY_KIT.
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const KIT = process.env.ANATOMY_KIT || (process.env.HOME + "/.claude/skills/anatomy");
const k = await import(KIT + "/kit/iso-kit.mjs");
const G = await import(KIT + "/kit/lathe.mjs");
const { kitScript } = await import(KIT + "/scripts/inline-kit.mjs");
const HERE = dirname(fileURLToPath(import.meta.url));
const theme = process.argv.includes("--light") ? "light" : "dark";
const li = process.argv.indexOf("--lang");
const lang = li > 0 ? process.argv[li + 1] : "ru";
const T = (await import("./text.mjs")).TEXT[lang];

const WIDTH = 960, HEIGHT = 520;
// ---------- мир
const PLATE = { x: -296, y: -88, w: 612, d: 176, r: 9 };
const PLATE_H = 12, FOOT_H = 5;
const BELT = { x: -244, y: -22, w: 488, d: 44, r: 3 };
const BELT_Z = 16, BELT_TOP = 20;
const BEAM_H0 = 13, BEAM_TOP = 21;
const BOX = { w: 28, d: 26, h: 18 };
const BOX_Z = BELT_TOP;
const BOX_TOP = BOX_Z + BOX.h;
const STAMP_X = -150, GAUGE_X = 4, GATE_X = 50, BOOTH = { x: 82, y: -40, w: 58, d: 80 };
const BOOTH_H = 64;
const TRAY = { x: 256, y: -24, w: 50, d: 48, r: 3 };
const TRAY_Z = 4;
const START_X = -214, BUILD_X = -74, TRAY_X = 280;
const ARM_REST = 58;
const GANTRY_TOP = 86;
const STAMP_REST = 64;     // низ подушки штампа в покое
const DIAL = [GAUGE_X, -4];
const DIAL_R = 15, DIAL_Z = 88, DIAL_H = 8, DIAL_TOP = DIAL_Z + DIAL_H;
const PROBE_REST = 50;     // кончик щупа в покое
const GATE_DOWN = BELT_TOP + 0.4, GATE_UP = BOX_TOP + 30;

const P = k.fitProjection(
  [...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0), [STAMP_X, -40, GANTRY_TOP + 8], [GAUGE_X, -58, DIAL_TOP + 4], [BOOTH.x, BOOTH.y, BOOTH_H + 14]],
  WIDTH, HEIGHT, { pad: 18, azimuth: 56 });
const at = (p) => k.iso(p, P);
const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (pts, style) => k.dotsSvg(pts, style);
const byDepth = (pts) => [...pts].sort((a, b) => k.depthOf([a[0], a[1], 0], P) - k.depthOf([b[0], b[1], 0], P));
const post = (x, y, r, z0, z1, tone = "mid") => S(k.cylinder(x, y, r, z0, z1 - z0, P, 24), { tone, crease: "none" });

// ---------- основание
function base() {
  const out = [`<path class="iso-halo" d="${k.haloOf(PLATE, -PLATE_H - FOOT_H, PLATE_H, P)}"/>`];
  for (const [x, y] of byDepth(k.corners(PLATE, 24))) {
    out.push(S(k.cylinder(x, y, 8, -PLATE_H - FOOT_H, 1.6, P, 28), { tone: "lo" }));
    out.push(S(k.cylinder(x, y, 6, -PLATE_H - FOOT_H + 1.6, FOOT_H - 1.6, P, 28), { tone: "mid" }));
  }
  out.push(S(k.slabOf(PLATE, -PLATE_H, PLATE_H, P, 8, 1.6), { tone: "mid", inner: L(k.sideSeam(PLATE, -6, P, 8), { tone: "faint" }) }));
  out.push(L(k.planOutline(k.insetPlan(PLATE, 5), 0, P), { tone: "lo" }));
  const screws = k.corners(PLATE, 11);
  out.push(L(screws.map(([x, y]) => k.ring(x, y, 2.4, 0, P, 16)).join(""), { tone: "lo" }));
  out.push(D(screws.map(([x, y]) => at([x, y, 0])), { size: 0.5 }));
  // линейка вдоль переднего края
  const strip = { x: -230, y: PLATE.y + PLATE.d - 15, w: 460, d: 7, r: 1 };
  out.push(S(k.slabOf(strip, 0, 0.6, P, 3), { tone: "lo", crease: "none" }));
  const t = k.topTicks(strip.x + 4, strip.x + strip.w - 4, 4, 5, strip.y + 0.8, 0.6, [2, 3.6], P);
  out.push(L(t.minor, { tone: "lo" }), L(t.major, { tone: "mid" }));
  out.push(D([at([strip.x + 2, strip.y + 3.5, 0.6]), at([strip.x + strip.w - 2, strip.y + 3.5, 0.6])], { size: 0.45 }));
  return out.join("");
}

// ---------- карточка просьбы (начало линии)
function cardRack() {
  const out = [];
  const foot = { x: -286, y: 26, w: 40, d: 30, r: 2.5 };
  out.push(S(k.slabOf(foot, 0, 6, P, 4, 0.6), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(foot, 2.5), 6, P), { tone: "faint" }));
  out.push(D(k.corners(foot, 4).map(([x, y]) => at([x, y, 6])), { size: 0.45 }));
  const slot = { x: -282, y: 34, w: 32, d: 7, r: 1 };
  out.push(S(k.slabOf(slot, 6, 6, P, 3, 0.4), { tone: "mid" }));
  const card = { x: -280, y: 36.2, w: 28, d: 2.6, r: 0.4 };
  out.push(S(k.slabOf(card, 12, 36, P, 2), { tone: "hi" }));
  const fy = card.y + card.d;
  out.push(L([[42, 22], [37, 17], [32, 21], [27, 12]].map(([z, len]) => k.segment([card.x + 3, fy, z], [card.x + 3 + len, fy, z], P)).join(""), { tone: "lo", free: true }));
  return out.join("");
}

// ---------- лента
function beltBack() {
  const out = [];
  for (const [x, y] of byDepth([[-216, -24], [216, -24]])) out.push(post(x, y, 3.4, 0, BEAM_H0), S(k.cylinder(x, y, 5, 0, 1.4, P, 20), { tone: "lo" }));
  out.push(S(k.slabOf({ x: BELT.x - 2, y: -27, w: BELT.w + 4, d: 5, r: 1 }, BEAM_H0, BEAM_TOP - BEAM_H0, P, 3, 0.5), { tone: "mid" }));
  out.push(D([-236, -120, 0, 120, 236].map((x) => at([x, -24.5, BEAM_TOP])), { size: 0.4 }));
  return out.join("");
}
function belt() {
  const out = [];
  for (const x of [-240, 240]) {
    const F = G.frameAlong([x, -22, 15], [0, 1, 0]);
    out.push(S(G.disc(0, 44, 5.4, F, P), { tone: "mid" }));
  }
  out.push(S(k.slabOf(BELT, BELT_Z, BELT_TOP - BELT_Z, P, 3, 0.4), { tone: "lo", crease: "faint" }));
  const ribs = [];
  for (let x = BELT.x + 8; x < BELT.x + BELT.w - 4; x += 12) ribs.push(k.lineOnTop([x, BELT.y], [x, BELT.y + BELT.d], BELT_TOP, P));
  out.push(L(ribs.join(""), { tone: "faint" }));
  return out.join("");
}
function beltFront() {
  const out = [];
  for (const [x, y] of byDepth([[-216, 24], [216, 24]])) out.push(post(x, y, 3.4, 0, BEAM_H0), S(k.cylinder(x, y, 5, 0, 1.4, P, 20), { tone: "lo" }));
  out.push(S(k.slabOf({ x: BELT.x - 2, y: 22, w: BELT.w + 4, d: 5, r: 1 }, BEAM_H0, BEAM_TOP - BEAM_H0, P, 3, 0.5), { tone: "mid" }));
  out.push(D([-236, -120, 0, 120, 236].map((x) => at([x, 24.5, BEAM_TOP])), { size: 0.4 }));
  const st = { x: -120, y: 26.5, w: 240, d: 0.1, r: 0 };
  out.push(L(k.sideTicks ? k.sideTicks(-200, 200, 6, 5, 27, BEAM_TOP, [1.6, 3], P, "x").minor : "", { tone: "lo" }));
  return out.join("");
}

// ---------- лоток готового
function tray() {
  const out = [];
  out.push(S(k.slabOf(TRAY, 0, TRAY_Z, P, 4, 0.6), { tone: "mid" }));
  out.push(S(k.slabOf({ x: TRAY.x, y: TRAY.y, w: TRAY.w, d: 3, r: 1 }, TRAY_Z, 6, P, 3, 0.4), { tone: "mid" }));
  out.push(S(k.slabOf({ x: TRAY.x + TRAY.w - 3, y: TRAY.y, w: 3, d: TRAY.d, r: 1 }, TRAY_Z, 6, P, 3, 0.4), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(TRAY, 6), TRAY_Z, P), { tone: "faint" }));
  // флажок «готово» на стойке
  out.push(post(TRAY.x + TRAY.w - 6, TRAY.y + 6, 1.6, TRAY_Z + 6, 58));
  out.push(S(k.slabOf({ x: TRAY.x + TRAY.w - 7, y: TRAY.y + 7, w: 1.6, d: 16, r: 0.4 }, 46, 11, P, 2), { tone: "hi" }));
  out.push(L(k.segment([TRAY.x + TRAY.w - 5.4, TRAY.y + 10, 52], [TRAY.x + TRAY.w - 5.4, TRAY.y + 19, 52], P), { tone: "lo", free: true }));
  return out.join("");
}
function trayFront() {
  const out = [];
  out.push(S(k.slabOf({ x: TRAY.x, y: TRAY.y + TRAY.d - 3, w: TRAY.w, d: 3, r: 1 }, TRAY_Z, 6, P, 3, 0.4), { tone: "mid" }));
  out.push(D([at([TRAY.x + 6, TRAY.y + TRAY.d - 1.5, TRAY_Z + 6]), at([TRAY.x + TRAY.w - 6, TRAY.y + TRAY.d - 1.5, TRAY_Z + 6])], { size: 0.4 }));
  return out.join("");
}

// ---------- станция 1: штамп требований
function gantryBack() {
  const out = [];
  const y = -40;
  out.push(S(k.slabOf({ x: STAMP_X - 9, y: y - 7, w: 18, d: 14, r: 2 }, 0, 5, P, 4, 0.5), { tone: "mid" }));
  out.push(post(STAMP_X, y, 3.4, 5, GANTRY_TOP));
  out.push(L(k.sideArc(STAMP_X, y, 3.4, 40, P, 16), { tone: "faint" }));
  return out.join("");
}
function gantryFront() {
  const out = [];
  const y = 40;
  out.push(S(k.slabOf({ x: STAMP_X - 9, y: y - 7, w: 18, d: 14, r: 2 }, 0, 5, P, 4, 0.5), { tone: "mid" }));
  out.push(post(STAMP_X, y, 3.4, 5, GANTRY_TOP));
  out.push(L(k.sideArc(STAMP_X, y, 3.4, 40, P, 16), { tone: "faint" }));
  out.push(S(k.slabOf({ x: STAMP_X - 6, y: -46, w: 12, d: 92, r: 2 }, GANTRY_TOP, 7, P, 4, 0.6), { tone: "mid" }));
  out.push(D([-38, 38].map((yy) => at([STAMP_X, yy, GANTRY_TOP + 7])), { size: 0.5 }));
  // корпус пресса
  out.push(S(k.slabOf({ x: STAMP_X - 9, y: -10, w: 18, d: 20, r: 2.5 }, GANTRY_TOP - 14, 14, P, 4, 0.6), { tone: "mid" }));
  out.push(S(k.cylinder(STAMP_X + 9.6, 0, 2.6, GANTRY_TOP - 9, 4, P, 18), { tone: "mid" }));
  return out.join("");
}
function stampParts() {
  // строится в покое; двигается вниз целиком
  const out = [];
  out.push(post(STAMP_X, 0, 2, STAMP_REST + 4, GANTRY_TOP - 14 + 2, "hi"));
  out.push(S(k.slabOf({ x: STAMP_X - 8, y: -8, w: 16, d: 16, r: 2 }, STAMP_REST, 4, P, 4, 0.5), { tone: "hi", crease: "lo" }));
  out.push(L(k.planOutline({ x: STAMP_X - 6, y: -6, w: 12, d: 12, r: 1.5 }, STAMP_REST + 4, P, 3), { tone: "faint" }));
  return out.join("");
}

// ---------- станция сборки: исполнитель с инструментом
function builder() {
  const out = [];
  const px = BUILD_X, py = -50;
  out.push(S(k.slabOf({ x: px - 12, y: py - 11, w: 24, d: 22, r: 2.5 }, 0, 10, P, 4, 0.6), { tone: "mid" }));
  out.push(L(k.planOutline({ x: px - 9, y: py - 8, w: 18, d: 16, r: 1.5 }, 10, P), { tone: "faint" }));
  out.push(D(k.corners({ x: px - 12, y: py - 11, w: 24, d: 22, r: 2.5 }, 3.5).map(([x, y]) => at([x, y, 10])), { size: 0.45 }));
  out.push(S(k.cylinder(px, py, 7, 10, 6, P, 32, 0.5), { tone: "mid" }));
  out.push(post(px, py, 3.6, 16, 80));
  out.push(L([34, 52].map((z) => k.sideArc(px, py, 3.6, z, P, 16)).join(""), { tone: "faint" }));
  out.push(S(k.slabOf({ x: px - 7, y: py - 7, w: 14, d: 14, r: 2.5 }, 72, 12, P, 4, 0.6), { tone: "mid" }));
  out.push(S(k.slabOf({ x: px - 3.5, y: py + 7, w: 7, d: 40, r: 2 }, 76, 5, P, 3, 0.4), { tone: "mid" }));
  out.push(S(k.slabOf({ x: px - 7, y: -10, w: 14, d: 14, r: 2.5 }, 70, 12, P, 4, 0.6), { tone: "mid" }));
  out.push(S(k.cylinder(px + 7.6, -3, 2.4, 74, 4, P, 18), { tone: "mid" }));
  out.push(L(k.knurl(px + 7.6, -3, 2.4, 74, 78, 14, P), { tone: "lo" }));
  out.push(D([at([px, py + 12, 81]), at([px, py + 36, 81])], { size: 0.45 }));
  return out.join("");
}
function spindle() {
  const out = [];
  out.push(post(BUILD_X, -3, 2.2, ARM_REST + 4, 70, "hi"));
  out.push(S(k.cylinder(BUILD_X, -3, 4, ARM_REST + 2, 3, P, 24), { tone: "hi", crease: "lo" }));
  out.push(L(k.knurl(BUILD_X, -3, 4, ARM_REST + 2, ARM_REST + 5, 22, P), { tone: "lo" }));
  out.push(S(k.cylinder(BUILD_X, -3, 1, ARM_REST - 3, 5, P, 12), { tone: "hi", crease: "none" }));
  return out.join("");
}

// ---------- станция 2: стенд проверки с циферблатом
function gauge() {
  const out = [];
  const px = GAUGE_X, py = -50;
  out.push(S(k.slabOf({ x: px - 11, y: py - 10, w: 22, d: 20, r: 2 }, 0, 9, P, 4, 0.6), { tone: "mid" }));
  out.push(L(k.planOutline({ x: px - 8, y: py - 7, w: 16, d: 14, r: 1.5 }, 9, P), { tone: "faint" }));
  out.push(post(px, py, 3.2, 9, DIAL_Z + 10));
  out.push(L(k.sideArc(px, py, 3.2, 50, P, 16), { tone: "faint" }));
  const arm = { x: px - 3, y: py + 4, w: 6, d: 46 - 4 - 4, r: 2 };
  out.push(S(k.slabOf({ x: px - 6, y: py - 6, w: 12, d: 12, r: 2 }, DIAL_Z - 6, 10, P, 4, 0.5), { tone: "mid" }));
  out.push(S(k.slabOf(arm, DIAL_Z - 4, 4, P, 3, 0.4), { tone: "mid" }));
  out.push(D([at([px, py + 12, DIAL_Z]), at([px, py + 30, DIAL_Z])], { size: 0.45 }));
  return out.join("");
}
function dial() {
  const out = [];
  const [x, y] = DIAL;
  out.push(S(k.cylinder(x, y, 2.6, PROBE_REST + 12, DIAL_Z - PROBE_REST - 12, P, 18), { tone: "mid", crease: "none" }));
  out.push(S(k.cylinder(x, y, DIAL_R, DIAL_Z, DIAL_H, P, 64, 0.8), { tone: "hi", crease: "lo" }));
  out.push(L(k.knurl(x, y, DIAL_R, DIAL_TOP - 3, DIAL_TOP, 72, P, 0.3), { tone: "lo" }));
  out.push(L(k.sideArc(x, y, DIAL_R, DIAL_TOP - 3, P, 40), { tone: "faint" }));
  out.push(L(k.ring(x, y, DIAL_R - 2, DIAL_TOP, P, 64), { tone: "lo" }));
  const t = k.radialTicks(x, y, DIAL_R - 2.6, 40, 5, DIAL_TOP, [1.1, 2.4], P);
  out.push(L(t.minor, { tone: "lo" }), L(t.major, { tone: "mid" }));
  out.push(L(k.ring(x, y, 1.4, DIAL_TOP, P, 16), { tone: "mid" }));
  out.push(k.faceTextSvg(k.topMatrix([x, y + 7, 0], DIAL_TOP, P, "x"), "0", { size: 2.6, tone: "hi", anchor: "middle" }));
  return out.join("");
}
function probe() {
  const out = [];
  out.push(S(k.cylinder(GAUGE_X, -4, 2.4, PROBE_REST, 1.6, P, 18), { tone: "hi", lit: true }));
  out.push(S(k.cylinder(GAUGE_X, -4, 1.2, PROBE_REST + 1.6, 14, P, 14), { tone: "hi", crease: "none", lit: true }));
  return out.join("");
}

// ---------- ворота
function gateFrame(side) {
  const out = [];
  const y = side < 0 ? -32 : 32;
  out.push(S(k.slabOf({ x: GATE_X - 5, y: y - 4, w: 10, d: 8, r: 1.5 }, 0, 4, P, 3, 0.4), { tone: "mid" }));
  out.push(S(k.slabOf({ x: GATE_X - 3, y: y - 2.5, w: 6, d: 5, r: 1 }, 4, GATE_UP + 30 - 4, P, 3, 0.4), { tone: "mid" }));
  out.push(D([at([GATE_X, y, GATE_UP + 30])], { size: 0.45 }));
  if (side > 0) out.push(S(k.slabOf({ x: GATE_X - 3.5, y: -36, w: 7, d: 72, r: 1.5 }, GATE_UP + 30, 5, P, 3, 0.5), { tone: "mid" }));
  return out.join("");
}
function gatePlate() {
  const plan = { x: GATE_X - 1.6, y: -29, w: 3.2, d: 58, r: 0.6 };
  const out = [S(k.slabOf(plan, GATE_DOWN, 26, P, 2, 0.3), { tone: "hi", crease: "lo" })];
  out.push(L([-20, -10, 0, 10, 20].map((yy) => k.segment([GATE_X + 1.6, yy, GATE_DOWN], [GATE_X + 1.6, yy, GATE_DOWN + 26], P)).join(""), { tone: "lo" }));
  return out.join("");
}

// ---------- будка приемки вслепую
function boothBack() {
  return S(k.slabOf({ x: BOOTH.x, y: BOOTH.y, w: BOOTH.w, d: 6, r: 1.5 }, 0, BOOTH_H, P, 3, 0.6), { tone: "mid" });
}
function boothFront() {
  const out = [];
  const wall = { x: BOOTH.x, y: BOOTH.y + BOOTH.d - 6, w: BOOTH.w, d: 6, r: 1.5 };
  out.push(S(k.slabOf(wall, 0, BOOTH_H, P, 3, 0.6), { tone: "mid", inner: L(k.sideSeam(wall, 22, P, 3), { tone: "faint" }) }));
  // окошко с жалюзи: глухо
  const fy = wall.y + wall.d;
  const slats = [];
  for (let z = 32; z <= 52; z += 4) slats.push(k.segment([BOOTH.x + 14, fy, z], [BOOTH.x + BOOTH.w - 14, fy, z], P));
  out.push(L(k.segment([BOOTH.x + 14, fy, 30], [BOOTH.x + 14, fy, 54], P) + k.segment([BOOTH.x + BOOTH.w - 14, fy, 30], [BOOTH.x + BOOTH.w - 14, fy, 54], P) + k.segment([BOOTH.x + 14, fy, 30], [BOOTH.x + BOOTH.w - 14, fy, 30], P) + k.segment([BOOTH.x + 14, fy, 54], [BOOTH.x + BOOTH.w - 14, fy, 54], P), { tone: "lo" }));
  out.push(L(slats.join(""), { tone: "faint" }));
  out.push(D([[BOOTH.x + 4, 6], [BOOTH.x + BOOTH.w - 4, 6], [BOOTH.x + 4, BOOTH_H - 6], [BOOTH.x + BOOTH.w - 4, BOOTH_H - 6]].map(([x, z]) => at([x, fy, z])), { size: 0.45 }));
  // крыша
  const roof = { x: BOOTH.x - 3, y: BOOTH.y - 3, w: BOOTH.w + 6, d: BOOTH.d + 6, r: 3 };
  out.push(S(k.slabOf(roof, BOOTH_H, 5, P, 4, 0.8), { tone: "mid" }));
  // щель приема: торчит только бланк просьбы
  const slot = { x: BOOTH.x + 18, y: -12, w: 6, d: 24, r: 1 };
  out.push(S(k.slabOf(slot, BOOTH_H + 5, 3, P, 3, 0.4), { tone: "mid" }));
  out.push(S(k.slabOf({ x: BOOTH.x + 20, y: -10, w: 2, d: 20, r: 0.4 }, BOOTH_H + 8, 14, P, 2), { tone: "hi" }));
  const face = BOOTH.x + 22;
  out.push(L([[19, 13], [15, 10], [11, 14]].map(([z, len]) => k.segment([face, -7, BOOTH_H + 8 + z - 8], [face, -7 + len, BOOTH_H + 8 + z - 8], P)).join(""), { tone: "lo", free: true }));
  // лампа «совпало»
  out.push(S(k.cylinder(BOOTH.x + 42, 18, 4.6, BOOTH_H + 5, 2, P, 24), { tone: "mid" }));
  out.push(`<g data-part="lamp">${S(k.cylinder(BOOTH.x + 42, 18, 3.4, BOOTH_H + 7, 3.4, P, 24), { tone: "lo" })}</g>`);
  return out.join("");
}

// ---------- тормоз (стоп) и катушка снимков (верни как было)
function brake() {
  const out = [];
  const b = { x: 226, y: -80, w: 22, d: 26, r: 2 };
  out.push(S(k.slabOf(b, 0, 8, P, 4, 0.6), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(b, 2.5), 8, P), { tone: "faint" }));
  out.push(S(k.slabOf({ x: 234, y: -71, w: 6, d: 8, r: 1 }, 8, 6, P, 3, 0.4), { tone: "mid" }));
  const F = G.frameAlong([237, -67, 12], [0.34, 0, 0.94]);
  out.push(S(G.disc(0, 34, 1.6, F, P), { tone: "mid" }));
  out.push(S(G.sphereOf(G.pointOf(F, 36, 0, 0), 4.2, P), { tone: "hi" }));
  return out.join("");
}
function reel() {
  const out = [];
  const [x, y] = [-262, -52];
  out.push(S(k.cylinder(x, y, 14, 0, 2, P, 48), { tone: "lo" }));
  out.push(S(k.cylinder(x, y, 9, 2, 10, P, 40), { tone: "hi", crease: "lo" }));
  out.push(L([4, 6, 8].map((z) => k.sideArc(x, y, 9, z, P, 32)).join(""), { tone: "faint" }));
  out.push(S(k.cylinder(x, y, 14, 12, 2, P, 48, 0.5), { tone: "mid" }));
  out.push(L(k.ring(x, y, 4, 14, P, 24), { tone: "lo" }));
  out.push(D([0, 1, 2, 3, 4, 5].map((i) => at([x + Math.cos(i * Math.PI / 3) * 9, y + Math.sin(i * Math.PI / 3) * 9, 14])), { size: 0.5 }));
  return out.join("");
}

// ---------- номерные таблички этапов на верстаке
const STEPS = [[-266, 70], [STAMP_X, 58], [BUILD_X, 58], [GAUGE_X, 58], [BOOTH.x + BOOTH.w / 2, 58], [TRAY.x + TRAY.w / 2, 58]];
function plates() {
  return STEPS.map(([x, y], i) => {
    const plan = { x: x - 9, y: y - 8, w: 18, d: 16, r: 2.5 };
    return S(k.slabOf(plan, 0, 1.8, P, 4, 0.5), { tone: "mid" })
      + L(k.planOutline(k.insetPlan(plan, 1.6), 1.8, P, 4), { tone: "faint" })
      + k.faceTextSvg(k.topMatrix([x, y + 4.2], 1.8, P, "x"), String(i + 1), { size: 11, tone: "hi", anchor: "middle" });
  }).join("");
}

// ---------- заказ (короб) — единственная яркая часть
function parcel() {
  const plan = { x: -BOX.w / 2, y: -BOX.d / 2, w: BOX.w, d: BOX.d, r: 1.6 };
  const out = [`<path class="iso-halo" d="${k.haloOf(k.insetPlan(plan, 2), BOX_Z, 0.1, P)}" style="filter:blur(3px)"/>`];
  out.push(S(k.slabOf(plan, BOX_Z, BOX.h, P, 3, 0.8), { tone: "hi", lit: true, className: "acc", inner: L(k.sideSeam(plan, BOX_Z + 9, P, 3), { tone: "faint" }) }));
  out.push(L(k.lineOnTop([0, plan.y], [0, plan.y + plan.d], BOX_TOP, P), { tone: "lo" }));
  // ярлык с номерами требований: появляется после штампа
  out.push(`<g data-part="label" opacity="0">${S(k.slabOf({ x: 3, y: -9, w: 9, d: 12, r: 0.8 }, BOX_TOP, 0.5, P, 2), { tone: "mid" })}${L([0, 3, 6].map((d) => k.lineOnTop([5, -7 + d], [10, -7 + d], BOX_TOP + 0.5, P)).join(""), { tone: "lo", free: true })}</g>`);
  return out.join("");
}

const needleAt = (turn) => {
  const a = turn * Math.PI * 2;
  const [x, y] = DIAL;
  return k.lineOnTop([x - Math.sin(a) * 3, y + Math.cos(a) * 3], [x + Math.sin(a) * (DIAL_R - 4), y - Math.cos(a) * (DIAL_R - 4)], DIAL_TOP + 0.2, P);
};

const svg = k.figureSvg({
  width: WIDTH, height: HEIGHT, label: T.label,
  body: [
    base(), reel(), brake(), builder(), gauge(), gantryBack(), boothBack(), gateFrame(-1),
    beltBack(), belt(), tray(),
    `<g data-part="parcelA" transform="${k.translateAlong(P, [START_X, 0, 0])}">${parcel()}</g>`,
    `<g data-part="gate" transform="${k.translateAlong(P, [0, 0, 0])}">${gatePlate()}</g>`,
    `<g data-part="parcelB" style="display:none" transform="${k.translateAlong(P, [START_X, 0, 0])}">${parcel()}</g>`,
    `<g data-part="probe">${probe()}</g>`,
    dial(),
    `<path data-part="needle" class="iso-line" data-tone="lit" data-free="start" d="${needleAt(0)}" style="stroke-width:1.1"/>`,
    `<g data-part="stamp">${stampParts()}</g>`,
    `<g data-part="spindle">${spindle()}</g>`,
    beltFront(), gantryFront(), gateFrame(1), boothFront(), trayFront(), plates(), cardRack(),
  ],
});

const live = `
const P = ${JSON.stringify(P)};
const DIAL = ${JSON.stringify(DIAL)}, DIAL_R = ${DIAL_R}, DIAL_TOP = ${DIAL_TOP};
const X = { start: ${START_X}, stamp: ${STAMP_X}, build: ${BUILD_X}, gauge: ${GAUGE_X}, gate: ${GATE_X}, booth: ${BOOTH.x + BOOTH.w / 2}, tray: ${TRAY_X} };
const SAY = ${JSON.stringify(T.say)};
const ARM_DROP = ${ARM_REST - 3 - BOX_TOP}, STAMP_DROP = ${STAMP_REST - BOX_TOP}, PROBE_DROP = ${PROBE_REST - BOX_TOP}, GATE_RISE = ${GATE_UP - GATE_DOWN};
const stage = document.querySelector(".iso-stage");
const svg = stage.querySelector("svg");
const $ = (n) => svg.querySelector('[data-part="' + n + '"]');
const spindle = $("spindle"), A = $("parcelA"), B = $("parcelB"), gate = $("gate"), stamp = $("stamp"), probe = $("probe"), needle = $("needle"), lamp = $("lamp");
const labels = svg.querySelectorAll('[data-part="label"]');
const readout = document.querySelector("[data-readout]");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const needleAt = ${needleAt.toString().replace("k.lineOnTop", "lineOnTop")};
// сценарий: [длительность, что происходит]
const ease = (t) => t < 0 ? 0 : t > 1 ? 1 : t * t * (3 - 2 * t);
const lerp = (a, b, t) => a + (b - a) * ease(t);
const PLAN = [
  [1.6, "idle"], [1.8, "toStamp"], [1.4, "stamp"], [1.4, "toBuild"], [2.2, "build"], [1.4, "toGauge"], [2.2, "red"],
  [1.4, "back"], [1.8, "build2"], [1.4, "toGauge2"], [2.0, "green"], [1.2, "gateUp"], [2.0, "toBooth"], [2.0, "accept"],
  [2.2, "toTray"], [2.4, "done"],
];
const TOTAL = PLAN.reduce((s, p) => s + p[0], 0);
function pose(t) {
  let acc = 0, i = 0;
  while (i < PLAN.length - 1 && t > acc + PLAN[i][0]) { acc += PLAN[i][0]; i++; }
  const step = PLAN[i][1], u = (t - acc) / PLAN[i][0];
  const s = { arm: 0, x: X.start, stamp: 0, probe: 0, needle: 0, gate: 0, lamp: false, label: false, say: SAY.idle };
  const after = (name) => PLAN.findIndex((p) => p[1] === name) < i;
  if (after("stamp")) s.label = true;
  if (after("gateUp")) s.gate = 1;
  if (after("accept")) s.lamp = true;
  switch (step) {
    case "idle": s.say = SAY.idle; break;
    case "toStamp": s.x = lerp(X.start, X.stamp, u); s.say = SAY.toStamp; break;
    case "stamp": s.x = X.stamp; s.stamp = Math.sin(Math.PI * Math.min(1, u * 1.2)); s.label = u > 0.45; s.say = SAY.stamp; break;
    case "toBuild": s.x = lerp(X.stamp, X.build, u); s.say = SAY.toBuild; break;
    case "build": case "build2": s.x = X.build; s.arm = Math.sin(Math.PI * Math.min(1, u * 1.1)) * (0.75 + 0.25 * Math.sin(u * 40)); s.say = step === "build" ? SAY.build : SAY.rework; break;
    case "toGauge": s.x = lerp(X.build, X.gauge, u); s.say = SAY.toGauge; break;
    case "red": s.x = X.gauge; s.probe = ease(u * 3); s.needle = 0.3 * ease((u - 0.2) * 2.5); s.say = SAY.red; break;
    case "back": s.x = lerp(X.gauge, X.build, u); s.probe = 1 - ease(u * 4); s.needle = 0.3 * (1 - ease(u * 2)); s.say = SAY.back; break;
    case "toGauge2": s.x = lerp(X.build, X.gauge, u); s.say = SAY.toGauge; break;
    case "green": s.x = X.gauge; s.probe = ease(u * 3); s.needle = 0; s.say = SAY.green; break;
    case "gateUp": s.x = X.gauge; s.probe = 1 - ease(u * 2); s.gate = ease(u); s.say = SAY.green; break;
    case "toBooth": s.x = lerp(X.gauge, X.booth, u); s.say = SAY.toBooth; break;
    case "accept": s.x = X.booth; s.lamp = u > 0.5; s.say = SAY.accept; break;
    case "toTray": s.x = lerp(X.booth, X.tray, u); s.say = SAY.toTray; break;
    case "done": s.x = X.tray; s.say = SAY.done; break;
  }
  if (s.x > 236) s.z = -Math.min(1, (s.x - 236) / 20) * ${BOX_Z - TRAY_Z}; else s.z = 0;
  return s;
}
let clock = 0, last = 0, frame = 0, touring = true, visible = false, idle = 0;
function draw(s) {
  const past = s.x > X.gate + 4;
  A.style.display = past ? "none" : ""; B.style.display = past ? "" : "none";
  const tr = translateAlong(P, [s.x, 0, s.z || 0]);
  A.setAttribute("transform", tr); B.setAttribute("transform", tr);
  labels.forEach((l) => l.setAttribute("opacity", s.label ? "1" : "0"));
  spindle.setAttribute("transform", translateAlong(P, [0, 0, -ARM_DROP * s.arm]));
  stamp.setAttribute("transform", translateAlong(P, [0, 0, -STAMP_DROP * s.stamp]));
  probe.setAttribute("transform", translateAlong(P, [0, 0, -PROBE_DROP * s.probe]));
  gate.setAttribute("transform", translateAlong(P, [0, 0, GATE_RISE * s.gate]));
  needle.setAttribute("d", needleAt(s.needle));
  lamp.firstElementChild.setAttribute("data-tone", s.lamp ? "lit" : "lo");
  lamp.querySelectorAll("path").forEach((p) => p.style.fill = s.lamp ? "var(--anatomy-lit)" : "");
  if (readout.textContent !== s.say) readout.textContent = s.say;
}
function tick(now) {
  const dt = last ? Math.min((now - last) / 1000, 1 / 30) : 1 / 60;
  last = now;
  if (touring) clock = (clock + dt) % TOTAL;
  draw(pose(clock));
  frame = visible && touring ? requestAnimationFrame(tick) : 0;
}
const run = () => { if (!frame && visible) { last = 0; frame = requestAnimationFrame(tick); } };
new IntersectionObserver((e) => { visible = e[e.length - 1].isIntersecting; if (visible) run(); }, { rootMargin: "120px 0px" }).observe(stage);
const params = new URLSearchParams(location.search);
if (params.has("t")) { touring = false; clock = +params.get("t"); }
if (still.matches) { touring = false; clock = 22.5; }
stage.addEventListener("pointermove", (ev) => {
  const box = svg.getBoundingClientRect();
  const share = Math.min(1, Math.max(0, (ev.clientX - box.left) / box.width));
  touring = false; clock = share * (TOTAL - 0.01); draw(pose(clock));
  clearTimeout(idle); idle = setTimeout(() => { touring = !still.matches; run(); }, 3200);
});
draw(pose(clock));
`;
const body = k.plateHtml({
  fig: "Fig 1", title: T.title, hint: T.hint, readout: T.say.idle,
  keys: T.keys, caption: T.caption,
  body: `<style>.acc>.iso-fill{fill:#C9643F}.acc>.iso-top{fill:#EA9271}.acc>.iso-shade[data-shade="0"]{fill:#D9785A}.acc>.iso-shade[data-shade="1"]{fill:#C2603F}.acc>.iso-shade[data-shade="2"]{fill:#AE5334}.acc>.iso-shade[data-shade="3"]{fill:#97462B}.acc>.iso-edge{stroke:#F6C9B4}[data-theme="light"] .acc>.iso-edge{stroke:#6E2E18}</style><div class="iso-stage" tabindex="0" aria-label="${T.title}">${svg}</div>`,
});
const name = `line-${lang}${theme === "light" ? "-light" : ""}.html`;
writeFileSync(join(HERE, name), k.pageHtml({ title: T.title, theme, body, script: kitScript() + live, width: 960 }));
console.log("wrote", name);

// ---------- выгрузка для панели хода: фигура без карточки и позы по этапам
if (process.argv.includes("--panel")) {
  const { readFileSync, mkdirSync } = await import("node:fs");
  const OUT = process.argv[process.argv.indexOf("--panel") + 1];
  mkdirSync(OUT, { recursive: true });
  const o = k.iso([0, 0, 0], P), ax = k.iso([1, 0, 0], P), az = k.iso([0, 0, 1], P);
  const AX = [ax[0] - o[0], ax[1] - o[1]], AZ = [az[0] - o[0], az[1] - o[1]];
  const pose = (x, extra = {}) => ({ x, z: 0, stamp: 0, arm: 0, probe: 0, gate: 0, lamp: 0, label: 0, ...extra });
  const POSES = {
    "Записали просьбу": pose(START_X),
    "Разобрали задачу": pose(START_X + 22),
    "Описали, что строим": pose(STAMP_X, { stamp: 1, label: 1 }),
    "Дизайн-система": pose(STAMP_X, { label: 1 }),
    "Дизайн экранов": pose(STAMP_X + 30, { label: 1 }),
    "План работ": pose(BUILD_X - 24, { label: 1 }),
    "Пишем код": pose(BUILD_X, { label: 1, arm: 1 }),
    "Проверяем": pose(GAUGE_X, { label: 1, probe: 1 }),
    // Короб у будки, а не внутри: внутри его закрыла бы стенка, а это как
    // раз момент, когда ход у человека и смотреть надо на короб.
    "Посмотрели": pose(GAUGE_X + 10, { label: 1, gate: 1 }),
    "Приёмка": pose(GATE_X - 24, { label: 1, gate: 1 }),
    "Отчёт": pose(TRAY_X, { label: 1, gate: 1, lamp: 1, z: -(BOX_Z - TRAY_Z) }),
  };
  const STATION = {
    "Записали просьбу": "request", "Разобрали задачу": "request", "Описали, что строим": "stamp",
    "Дизайн-система": "stamp", "Дизайн экранов": "stamp", "План работ": "stamp", "Пишем код": "builder",
    "Проверяем": "gauge", "Посмотрели": "gate", "Приёмка": "booth", "Отчёт": "tray",
  };
  const meta = { AX, AZ, gateX: GATE_X + 4, drop: { stamp: STAMP_REST - BOX_TOP, arm: ARM_REST - 3 - BOX_TOP, probe: PROBE_REST - BOX_TOP, gate: GATE_UP - GATE_DOWN }, poses: POSES, station: STATION };
  writeFileSync(join(OUT, "panel-line.svg"), svg);
  writeFileSync(join(OUT, "panel-line.json"), JSON.stringify(meta));
  writeFileSync(join(OUT, "panel-iso.css"), readFileSync(KIT + "/kit/iso.css", "utf-8"));
  console.log("panel assets ->", OUT);
}
