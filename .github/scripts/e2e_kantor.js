#!/usr/bin/env node
// Uji ujung-ke-ujung halaman Kantor Riset (sosial dan sains) di Chromium headless dengan Playwright (alat dev opsional).
//
//   node .github/scripts/e2e_kantor.js [folder-keluaran]
//
// Untuk setiap kantor:
//   - halaman contoh (kantor.py page --demo): tanpa error, kanvas tergambar, sprite Gobyet termuat, semua pegawai tampil,
//     tanpa gulir mendatar di lebar ponsel 390 px;
//   - halaman run selesai (dibuat agen sintetis selftest): kartu hasil, sumber bertaut, status "Selesai";
//   - pembaruan live: database Artifact tiruan mengirim ringkasan run selesai ke halaman contoh; halaman berganti
//     ke hasil tanpa dimuat ulang.
// Screenshot disimpan ke folder keluaran. Kode keluar 1 bila ada pemeriksaan yang gagal.
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");
const { execFileSync } = require("node:child_process");

function loadPlaywright() {
  for (const t of [process.env.PLAYWRIGHT_MODULE, "playwright", "/opt/node22/lib/node_modules/playwright"].filter(Boolean)) {
    try { return require(t); } catch (e) { /* coba berikutnya */ }
  }
  console.error("Playwright tidak ditemukan; set PLAYWRIGHT_MODULE.");
  process.exit(2);
}

const ROOT = path.resolve(__dirname, "..", "..");
const OUT = path.resolve(process.argv[2] || fs.mkdtempSync(path.join(os.tmpdir(), "kantor-e2e-")));
fs.mkdirSync(OUT, { recursive: true });
const results = [];
function check(name, ok, detail) { results.push({ name, ok: !!ok, detail: detail || "" }); }
const EXTERNAL = /^https:\/\/fonts\.(googleapis|gstatic)\.com\//;
function watch(page, errors) {
  page.on("requestfailed", (r) => { if (!EXTERNAL.test(r.url())) errors.push("request gagal: " + r.url()); });
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|ERR_CERT/.test(m.text())) errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));
}
async function canvasInfo(page) {
  return page.evaluate(() => {
    const cv = document.getElementById("cv"), d = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height).data;
    let n = 0; for (let i = 3; i < d.length; i += 16) if (d[i]) n++;
    const imgs = Array.from(document.images);
    return { px: n, w: cv.width, staff: document.querySelectorAll("#staff li").length, over: document.documentElement.scrollWidth > window.innerWidth,
             pill: (document.querySelector("#meta .pill") || {}).textContent, result: !document.getElementById("result").hidden,
             links: document.querySelectorAll("#resSrc a[href^='https://']").length };
  });
}

async function main() {
  const { chromium } = loadPlaywright();
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || "/opt/pw-browsers/chromium" }).catch(() => chromium.launch());
  try {
    for (const id of ["sosial", "sains"]) {
      const skill = path.join(ROOT, ".claude", "skills", "kantor-riset-" + id);
      const kr = path.join(skill, "scripts", "kantor.py");
      const office = JSON.parse(fs.readFileSync(path.join(skill, "office.json"), "utf8"));
      const nStaff = Object.keys(office.staf).length;
      const demo = path.join(OUT, id + "-demo.html");
      execFileSync("python3", [kr, "page", "--demo", "--out", demo], { stdio: "pipe" });
      const runs = path.join(OUT, id + "-runs");
      fs.rmSync(runs, { recursive: true, force: true });
      execFileSync("python3", ["-c", "import sys; sys.argv=['x']; import selftest as T; T.test_laporan(sys.argv[1] if len(sys.argv)>1 else " + JSON.stringify(runs) + ")"],
        { cwd: path.join(skill, "scripts"), stdio: "pipe" });
      const runDir = path.join(runs, "laporan");

      // ---------- halaman contoh: desktop dan ponsel ----------
      for (const [w, scheme] of [[1000, "light"], [390, "dark"]]) {
        const page = await browser.newPage({ viewport: { width: w, height: 1300 }, colorScheme: scheme });
        const errs = []; watch(page, errs);
        await page.goto("file://" + demo);
        await page.waitForTimeout(1200);
        const info = await canvasInfo(page);
        const sprites = await page.evaluate(() => { const D = JSON.parse(document.getElementById("kr-data").textContent); return D.sprites ? Object.keys(D.sprites.chars).length : 0; });
        check(id + " contoh " + w + "px: kanvas tergambar", info.px > 1000, info.px + " piksel sampel");
        check(id + " contoh " + w + "px: semua pegawai", info.staff === nStaff, info.staff + "/" + nStaff);
        check(id + " contoh " + w + "px: sprite Gobyet tersemat", sprites >= nStaff - 1, sprites + " karakter");
        check(id + " contoh " + w + "px: tanpa gulir mendatar", !info.over);
        check(id + " contoh " + w + "px: tanpa error", errs.length === 0, errs.slice(0, 3).join(" | "));
        await page.screenshot({ path: path.join(OUT, id + "-contoh-" + w + ".png"), fullPage: true });
        await page.close();
      }

      // ---------- halaman run selesai ----------
      const page = await browser.newPage({ viewport: { width: 1000, height: 1300 } });
      const errs = []; watch(page, errs);
      await page.goto("file://" + path.join(runDir, "kantor.html"));
      await page.waitForTimeout(1000);
      const info = await canvasInfo(page);
      check(id + " run selesai: kartu hasil", info.result && info.pill === "Selesai", info.pill);
      check(id + " run selesai: sumber bertaut", info.links >= 3, info.links + " tautan");
      check(id + " run selesai: tanpa error", errs.length === 0, errs.slice(0, 3).join(" | "));
      await page.screenshot({ path: path.join(OUT, id + "-selesai.png"), fullPage: true });
      await page.close();

      // ---------- pembaruan live lewat database Artifact tiruan ----------
      const live = JSON.parse(fs.readFileSync(path.join(runDir, "kantor-live.json"), "utf8"));
      const finished = JSON.parse(live.summary);
      const demoSummary = JSON.parse(fs.readFileSync(demo, "utf8").match(/<script id="kr-data" type="application\/json">([\s\S]*?)<\/script>/)[1]).run;
      const p2 = await browser.newPage({ viewport: { width: 1000, height: 1300 } });
      const err2 = []; watch(p2, err2);
      await p2.addInitScript((summary) => {
        window.claude = { use: () => Promise.resolve({ doc: () => ({ onSnapshot: (cb) => {
          setTimeout(() => cb({ exists: true, data: () => ({ summary: summary }) }), 800);
        } }) }) };
      }, JSON.stringify(Object.assign({}, finished, { demo: false })));
      // halaman contoh menolak database (mode contoh); pakai halaman run yang belum selesai sebagai penerima
      const midRun = path.join(OUT, id + "-tengah.html");
      const midData = Object.assign({}, demoSummary, { demo: false, run_id: finished.run_id, kantor: finished.kantor });
      const html = fs.readFileSync(demo, "utf8").replace(/(<script id="kr-data" type="application\/json">)([\s\S]*?)(<\/script>)/, (m, a, body, c) => {
        const D = JSON.parse(body); D.run = midData; return a + JSON.stringify(D).replace(/<\//g, "<\\/") + c;
      });
      fs.writeFileSync(midRun, html);
      await p2.goto("file://" + midRun);
      await p2.waitForTimeout(300);
      const before = await canvasInfo(p2);
      await p2.waitForTimeout(1500);
      const after = await canvasInfo(p2);
      check(id + " live: sebelum pembaruan belum ada hasil", !before.result);
      check(id + " live: hasil muncul tanpa muat ulang", after.result && after.pill === "Selesai", JSON.stringify(after));
      check(id + " live: tanpa error", err2.length === 0, err2.slice(0, 3).join(" | "));
      await p2.screenshot({ path: path.join(OUT, id + "-live.png"), fullPage: true });
      await p2.close();
    }
  } finally {
    await browser.close();
  }
  let bad = 0;
  for (const r of results) { console.log((r.ok ? "LULUS " : "GAGAL ") + r.name + (r.detail ? "  — " + r.detail : "")); if (!r.ok) bad++; }
  console.log(bad ? "E2E GAGAL (" + bad + ")" : "E2E LULUS", "| keluaran:", OUT);
  process.exit(bad ? 1 : 0);
}
main().catch((e) => { console.error(e); process.exit(1); });
