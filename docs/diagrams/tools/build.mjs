// Builds whiteboard-style diagrams from diagrams.mjs:
//   ../<name>.excalidraw  editable on https://excalidraw.com (File > Open)
//   ../<name>.svg         hand-drawn look (rough.js + Kalam font), rendered to PNG by render.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import rough from "roughjs";
import { DIAGRAMS } from "./diagrams.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.resolve(here, "..");
const font = fs
  .readFileSync(path.join(here, "node_modules/@fontsource/kalam/files/kalam-latin-400-normal.woff2"))
  .toString("base64");
const fontBold = fs
  .readFileSync(path.join(here, "node_modules/@fontsource/kalam/files/kalam-latin-700-normal.woff2"))
  .toString("base64");

const COLORS = {
  blue: "#a5d8ff", green: "#b2f2bb", orange: "#ffd8a8", purple: "#d0bfff",
  red: "#ffc9c9", yellow: "#fff3bf", gray: "#e9ecef", teal: "#96f2d7", white: "#ffffff",
};
const INK = "#1e1e1e";
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
let seedCounter = 1;
const seed = () => (seedCounter = (seedCounter * 16807) % 2147483647);

// ------------------------------------------------------------------ geometry helpers
function anchor(n, side) {
  const cx = n.x + n.w / 2, cy = n.y + n.h / 2;
  return { left: [n.x, cy], right: [n.x + n.w, cy], top: [cx, n.y], bottom: [cx, n.y + n.h] }[side];
}
function autoSides(a, b) {
  const dx = b.x + b.w / 2 - (a.x + a.w / 2), dy = b.y + b.h / 2 - (a.y + a.h / 2);
  if (Math.abs(dx) * 0.6 > Math.abs(dy)) return dx > 0 ? ["right", "left"] : ["left", "right"];
  return dy > 0 ? ["bottom", "top"] : ["top", "bottom"];
}
function edgePoints(d, e) {
  const a = d.byId[e.from], b = d.byId[e.to];
  if (!a || !b) throw new Error(`${d.name}: unknown node in edge ${e.from} -> ${e.to}`);
  const [sa, sb] = e.sides || autoSides(a, b);
  return [e.start || anchor(a, sa), ...(e.via || []), e.end || anchor(b, sb)];
}

// ------------------------------------------------------------------ SVG
function svgFor(d) {
  const gen = rough.generator();
  const parts = [];
  const paths = (drawable) =>
    gen.toPaths(drawable).map((p) =>
      `<path d="${p.d}" stroke="${p.stroke}" stroke-width="${p.strokeWidth}" fill="${p.fill || "none"}"/>`
    ).join("");
  const text = (x, y, str, { size = 18, anchor = "middle", bold = false, color = INK } = {}) => {
    const lines = String(str).split("\n");
    const lh = size * 1.25;
    const y0 = y - ((lines.length - 1) * lh) / 2;
    return lines.map((ln, i) =>
      `<text x="${x}" y="${y0 + i * lh}" font-family="${bold ? "KalamB" : "Kalam"}" font-size="${size}" fill="${color}" text-anchor="${anchor}" dominant-baseline="middle">${esc(ln)}</text>`
    ).join("");
  };

  parts.push(`<rect width="${d.width}" height="${d.height}" fill="#fdfdfb"/>`);
  parts.push(text(40, 42, d.title, { size: 34, anchor: "start", bold: true }));
  if (d.subtitle) parts.push(text(40, 82, d.subtitle, { size: 19, anchor: "start", color: "#495057" }));

  for (const n of d.nodes.filter((n) => n.kind === "zone")) {
    parts.push(paths(gen.rectangle(n.x, n.y, n.w, n.h, {
      stroke: n.stroke || "#868e96", strokeWidth: 1.6, strokeLineDash: [10, 8], roughness: 1.2, seed: seed(),
      fill: n.fill ? COLORS[n.fill] : undefined, fillStyle: "solid",
    })).replace(/<path d="([^"]+)" stroke="[^"]+" stroke-width="[^"]+" fill="(?!none)[^"]+"\/>/, (m) => m.replace("/>", ' fill-opacity="0.35"/>')));
    parts.push(text(n.x + 16, n.y + 22, n.label, { size: 21, anchor: "start", bold: true, color: n.stroke || "#495057" }));
  }
  for (const e of d.edges) {
    const pts = edgePoints(d, e);
    const opts = { stroke: e.color || INK, strokeWidth: 1.8, roughness: 1.1, seed: seed(),
      strokeLineDash: e.dashed ? [8, 7] : undefined };
    parts.push(paths(gen.linearPath(pts, opts)));
    const [p1, p2] = pts.slice(-2);
    const ang = Math.atan2(p2[1] - p1[1], p2[0] - p1[0]);
    for (const da of [Math.PI * 0.85, -Math.PI * 0.85]) {
      parts.push(paths(gen.line(p2[0], p2[1], p2[0] + 14 * Math.cos(ang + da), p2[1] + 14 * Math.sin(ang + da),
        { ...opts, strokeLineDash: undefined })));
    }
    if (e.label) {
      const mid = e.labelAt || midpoint(pts);
      const lines = e.label.split("\n");
      const w = Math.max(...lines.map((l) => l.length)) * 8.4 + 14, h = lines.length * 19 + 6;
      parts.push(`<rect x="${mid[0] - w / 2}" y="${mid[1] - h / 2}" width="${w}" height="${h}" fill="#fdfdfb" opacity="0.92" rx="4"/>`);
      parts.push(text(mid[0], mid[1], e.label, { size: 15, color: "#343a40" }));
    }
  }
  for (const n of d.nodes.filter((n) => n.kind !== "zone")) {
    const note = n.kind === "note";
    parts.push(paths(gen.rectangle(n.x, n.y, n.w, n.h, {
      stroke: INK, strokeWidth: note ? 1.2 : 1.8, roughness: note ? 0.8 : 1.3, seed: seed(),
      fill: COLORS[n.fill || (note ? "yellow" : "white")],
      fillStyle: note || n.solid ? "solid" : "hachure", hachureGap: 7, fillWeight: 1.1,
    })));
    if (note) {
      const lines = n.label.split("\n");
      parts.push(text(n.x + 14, n.y + 24, lines[0], { size: 20, anchor: "start", bold: true }));
      lines.slice(1).forEach((ln, i) =>
        parts.push(text(n.x + 14, n.y + 54 + i * 24, ln, { size: 16.5, anchor: "start" })));
    } else {
      const cx = n.x + n.w / 2;
      if (n.sub) {
        const subLines = n.sub.split("\n").length;
        const top = n.y + n.h / 2 - (subLines * 19) / 2 - 2;
        parts.push(text(cx, top - 4, n.label, { size: 19, bold: true }));
        parts.push(text(cx, top + 14 + (subLines * 19) / 2, n.sub, { size: 15.5, color: "#343a40" }));
      } else {
        parts.push(text(cx, n.y + n.h / 2, n.label, { size: 19, bold: true }));
      }
    }
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${d.width}" height="${d.height}" viewBox="0 0 ${d.width} ${d.height}">
<defs><style>
@font-face{font-family:Kalam;src:url(data:font/woff2;base64,${font}) format("woff2")}
@font-face{font-family:KalamB;src:url(data:font/woff2;base64,${fontBold}) format("woff2")}
</style></defs>
${parts.join("\n")}
</svg>`;
}
function midpoint(pts) {
  if (pts.length > 2) return pts[Math.floor(pts.length / 2)];
  return [(pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2];
}

// ------------------------------------------------------------------ Excalidraw
function excalidrawFor(d) {
  const els = [];
  const base = (extra) => ({
    angle: 0, strokeColor: INK, backgroundColor: "transparent", fillStyle: "hachure", strokeWidth: 2,
    strokeStyle: "solid", roughness: 1, opacity: 100, groupIds: [], frameId: null, roundness: null,
    seed: seed(), version: 1, versionNonce: seed(), isDeleted: false, boundElements: [],
    updated: 1766000000000, link: null, locked: false, ...extra,
  });
  const textEl = (id, x, y, w, h, str, size, extra = {}) => base({
    id, type: "text", x, y, width: w, height: h, text: str, originalText: str, fontSize: size,
    fontFamily: 1, textAlign: "center", verticalAlign: "middle", containerId: null, lineHeight: 1.25,
    autoResize: true, ...extra,
  });
  els.push(textEl("title", 40, 20, 900, 44, d.title, 32, { textAlign: "left" }));
  if (d.subtitle) els.push(textEl("subtitle", 40, 68, 1200, 28, d.subtitle, 18, { textAlign: "left", strokeColor: "#495057" }));
  for (const n of d.nodes) {
    const zone = n.kind === "zone", note = n.kind === "note";
    const label = note || zone ? n.label : n.sub ? `${n.label}\n${n.sub}` : n.label;
    const rect = base({
      id: n.id, type: "rectangle", x: n.x, y: n.y, width: n.w, height: n.h,
      backgroundColor: zone ? (n.fill ? COLORS[n.fill] : "transparent") : COLORS[n.fill || (note ? "yellow" : "white")],
      fillStyle: note || n.solid || zone ? "solid" : "hachure",
      strokeStyle: zone ? "dashed" : "solid", strokeColor: zone ? n.stroke || "#868e96" : INK,
      opacity: zone ? 60 : 100, roundness: { type: 3 },
    });
    els.push(rect);
    if (zone || note) {
      els.push(textEl(`${n.id}-t`, n.x + 14, n.y + 10, n.w - 28, (label.split("\n").length) * 22, label, zone ? 20 : 16,
        { textAlign: "left", verticalAlign: "top" }));
    } else {
      rect.boundElements.push({ type: "text", id: `${n.id}-t` });
      els.push(textEl(`${n.id}-t`, n.x + 8, n.y + 8, n.w - 16, n.h - 16, label, 16, { containerId: n.id }));
    }
  }
  d.edges.forEach((e, i) => {
    const pts = edgePoints(d, e);
    const [x0, y0] = pts[0];
    const id = `edge-${i}`;
    const arrow = base({
      id, type: "arrow", x: x0, y: y0,
      width: Math.max(...pts.map((p) => p[0])) - Math.min(...pts.map((p) => p[0])),
      height: Math.max(...pts.map((p) => p[1])) - Math.min(...pts.map((p) => p[1])),
      points: pts.map(([x, y]) => [x - x0, y - y0]), strokeStyle: e.dashed ? "dashed" : "solid",
      strokeColor: e.color || INK, startArrowhead: null, endArrowhead: "arrow", roundness: { type: 2 },
      startBinding: { elementId: e.from, focus: 0, gap: 4 }, endBinding: { elementId: e.to, focus: 0, gap: 4 },
      lastCommittedPoint: null, elbowed: false,
    });
    els.push(arrow);
    const fromRect = els.find((x) => x.id === e.from), toRect = els.find((x) => x.id === e.to);
    fromRect?.boundElements.push({ type: "arrow", id });
    toRect?.boundElements.push({ type: "arrow", id });
    if (e.label) {
      const [mx, my] = e.labelAt || midpoint(pts);
      const lines = e.label.split("\n");
      const w = Math.max(...lines.map((l) => l.length)) * 8.5, h = lines.length * 18;
      els.push(textEl(`${id}-label`, mx - w / 2, my - h / 2, w, h, e.label, 14, { strokeColor: "#343a40" }));
    }
  });
  return {
    type: "excalidraw", version: 2, source: "https://github.com/rahul21chavan/databricks-rag-aws-azure",
    elements: els, appState: { viewBackgroundColor: "#fdfdfb", gridSize: null }, files: {},
  };
}

for (const d of DIAGRAMS) {
  d.byId = Object.fromEntries(d.nodes.map((n) => [n.id, n]));
  fs.writeFileSync(path.join(out, `${d.name}.svg`), svgFor(d));
  fs.writeFileSync(path.join(out, `${d.name}.excalidraw`), JSON.stringify(excalidrawFor(d), null, 1));
  console.log("wrote", d.name);
}
