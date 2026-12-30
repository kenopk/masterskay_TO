// «Линия данных» и SPI — режимы движка uartbuild (раунд B, 30.12.2026, ПРОГРАММИСТ-1; CONTRACT.md §21).
// line: дан двоичный код (по тетрадам) или HEX; линия везде 0; клик по клетке поднимает прямоугольный импульс (1),
// повторный клик опускает. spi: то же на MOSI под тактами SCK (CPOL — уровень простоя, CPHA — фронт выборки), CS активен низким.
// Проверка — на сервере (server/checks.py check_dataline), в демо — core/check.ts. SVG и классы, без инлайн-стилей (CSP).
import type { AnswerResult, AttemptView, PayloadUartBuild, Response } from "../api/types.ts";
import { announce, h, s } from "../ui/dom.ts";
import type { Engine, EngineHost } from "./engines.ts";

type LineP = Extract<PayloadUartBuild, { mode: "line" | "spi" }>;
const CW = 40, PAD = 64;     // ширина клетки бита и поле подписей слева

export class DataLineEngine implements Engine {
  private p: LineP;
  private bits: (0 | 1)[];
  private touched = false;
  private verdict: "correct" | "wrong" | null = null;
  private box = h("div", { class: "uart-svgbox dl-box" });
  private toggles: HTMLElement;
  private host: EngineHost;
  constructor(host: EngineHost) {
    this.host = host;
    this.p = host.attempt.payload as LineP;
    this.bits = Array.from({ length: 8 * this.p.n }, () => 0 as const);
    this.toggles = h("div", { class: "dl-toggles", role: "group", "aria-label": "Биты на линии по порядку: нажатие ставит 1 или 0" });
    const spi = this.p.mode === "spi";
    const given = h("div", { class: "dl-given" },
      h("p", {}, spi ? "Передай по MOSI: " : "Код: ", ...this.p.bytes.map((b, i) => [i ? h("span", { class: "muted" }, " · ") : null, h("strong", { class: "mono dl-byte" }, b)]),
        h("span", { class: "muted" }, this.p.show === "hex" ? " — HEX" : " — двоичный код, тетрады по 4 бита")),
      h("p", { class: "small" }, this.p.order === "msb" ? "Первым на линию идёт старший бит (MSB first)." : "Первым на линию идёт младший бит (LSB first)."),
      spi ? h("p", { class: "small" }, `Режим SPI ${this.p.cpol! * 2 + this.p.cpha!}: CPOL = ${this.p.cpol} (SCK в покое — ${this.p.cpol ? "1" : "0"}), CPHA = ${this.p.cpha} — `,
        `ведомый читает MOSI по ${this.p.cpha ? "заднему" : "переднему"} фронту SCK (отмечен ▼).`) : null);
    host.work.append(h("div", { class: "q-body" }, h("div", { class: "answer-box ub dl" }, given,
      h("figure", { class: "uart-box" }, this.box, h("figcaption", { class: "mono small muted" },
        `клетка = 1 бит · клик по клетке ${spi ? "MOSI " : ""}ставит импульс 1, повторный — 0`)), this.toggles)));
    this.box.addEventListener("click", (e) => {
      const r = (e.target as Element).closest("[data-bit]");
      if (r) this.flip(Number(r.getAttribute("data-bit")));
    });
    this.render();
  }
  private name(i: number) {
    const byte = Math.floor(i / 8), k = i % 8, no = this.p.order === "msb" ? 7 - k : k;
    return `${this.p.n > 1 ? `байт ${byte + 1}, ` : ""}бит ${no}`;
  }
  private flip(i: number) {
    if (!(i >= 0 && i < this.bits.length)) return;
    this.bits[i] = this.bits[i] ? 0 : 1;
    this.touched = true; this.verdict = null;
    this.host.log("assign", { data: { cell: i, value: this.bits[i] } });
    announce(`${this.name(i)}: ${this.bits[i]}`);
    this.render();
    this.host.changed();
  }
  /** Путь сигнала по уровням (по полуклеткам): lv[j] ∈ {0,1}, x — от PAD. */
  private wave(lv: number[], y1: number, y0: number, half: number): string {
    let d = `M${PAD} ${lv[0] ? y1 : y0}`;
    lv.forEach((v, j) => { d += ` V${v ? y1 : y0} H${PAD + (j + 1) * half}`; });
    return d;
  }
  private svg(): SVGSVGElement {
    const n = this.bits.length, spi = this.p.mode === "spi";
    const W = PAD + (n + 2) * CW;              // клетка простоя слева и справа
    const tracks: { name: string; top: number }[] = spi ? [{ name: "CS", top: 8 }, { name: "SCK", top: 64 }, { name: "MOSI", top: 120 }] : [{ name: "DATA", top: 26 }];
    const H = spi ? 230 : 140;
    const kids: SVGElement[] = [];
    const data = tracks[tracks.length - 1]!;
    const y1 = data.top + 6, y0 = data.top + 46;
    // клетки и сетка: тетрады — пунктир потолще, байты — сплошная
    for (let i = 0; i < n; i++) {
      const x = PAD + (i + 1) * CW;
      kids.push(s("rect", { class: `u-cell dl-cell${this.bits[i] ? " on" : ""}`, x, y: data.top, width: CW, height: 52, "data-bit": i }));
    }
    for (let i = 0; i <= n; i++) {
      const x = PAD + (i + 1) * CW;
      kids.push(s("line", { class: `u-grid${i % 8 === 0 ? " dl-byte-line" : i % 4 === 0 ? " dl-nib-line" : ""}`, x1: x, x2: x, y1: spi ? 4 : 14, y2: data.top + 58 }));
    }
    // подписи: номер бита в байте, тетрады, байты
    for (let i = 0; i < n; i++) {
      const k = i % 8, no = this.p.order === "msb" ? 7 - k : k;
      kids.push(s("text", { class: "u-lab dl-no", x: PAD + (i + 1.5) * CW, y: data.top + 72, "text-anchor": "middle" }, `D${no}`));
      kids.push(s("text", { class: "u-bit", x: PAD + (i + 1.5) * CW, y: data.top + 32, "text-anchor": "middle" }, String(this.bits[i])));
    }
    for (let b = 0; b < this.p.n; b++)
      kids.push(s("text", { class: "u-lab dl-bl", x: PAD + (1 + 8 * b + 4) * CW, y: H - 6, "text-anchor": "middle" }, this.p.n > 1 ? `байт ${b + 1}: ${this.p.bytes[b]}` : this.p.bytes[b]!));
    // сигналы по полуклеткам
    const half = CW / 2, cells = n + 2;
    const dataLv = [0, 0, ...this.bits.flatMap((v) => [v, v]), 0, 0];
    if (spi) {
      const cpol = this.p.cpol ?? 0, cpha = this.p.cpha ?? 0;
      const act = 1 - cpol;
      const sck = [cpol, cpol, ...this.bits.flatMap(() => (cpha === 0 ? [cpol, act] : [act, cpol])), cpol, cpol];
      const cs = [1, 1, ...this.bits.flatMap(() => [0, 0]), 1, 1];
      for (const [tr, lv] of [[tracks[0]!, cs], [tracks[1]!, sck]] as const)
        kids.push(s("path", { class: `u-wave dl-aux dl-${tr.name.toLowerCase()}`, d: this.wave(lv, tr.top + 6, tr.top + 40, half), fill: "none" }));
      // фронт выборки: середина клетки (CPHA 0 — передний фронт, CPHA 1 — задний)
      for (let i = 0; i < n; i++) {
        const x = PAD + (i + 1.5) * CW;
        kids.push(s("line", { class: "dl-sample", x1: x, x2: x, y1: tracks[1]!.top, y2: data.top + 52 }));
        kids.push(s("path", { class: "dl-tri", d: `M${x - 5} ${tracks[1]!.top - 2} L${x + 5} ${tracks[1]!.top - 2} L${x} ${tracks[1]!.top + 5}Z` }));
      }
    }
    kids.push(s("path", { class: "u-wave dl-wave", d: this.wave(dataLv, y1, y0, half), fill: "none" }));
    for (const tr of tracks) kids.push(s("text", { class: "u-lab dl-tn", x: 6, y: tr.top + 30 }, tr.name));
    kids.push(s("text", { class: "u-lab", x: PAD - 14, y: y1 + 6 }, "1"), s("text", { class: "u-lab", x: PAD - 14, y: y0 + 4 }, "0"));
    void cells;
    return s("svg", { class: "uart uart-edit dl-svg", viewBox: `0 0 ${W} ${H}`, role: "img",
      "aria-label": `${spi ? "MOSI" : "Линия"}: ${this.bits.join("")}` }, ...kids) as SVGSVGElement;
  }
  private render() {
    this.box.replaceChildren(this.svg());
    this.box.classList.toggle("ok", this.verdict === "correct");
    const groups: HTMLElement[] = [];
    for (let b = 0; b < this.p.n; b++) {
      const btns = this.bits.slice(8 * b, 8 * b + 8).map((v, k) => {
        const i = 8 * b + k, no = this.p.order === "msb" ? 7 - k : k;
        return h("button", { type: "button", class: `ub-cell mono${k === 4 ? " nib" : ""}`, "aria-pressed": String(v === 1), "aria-label": `${this.name(i)}: ${v}`,
          onclick: () => { this.flip(i); (this.toggles.querySelector(`[data-t="${i}"]`) as HTMLElement | null)?.focus(); }, "data-t": i },
          h("span", { class: "ub-lab" }, `D${no}`), h("span", { class: "ub-v" }, String(v)));
      });
      groups.push(h("div", { class: "dl-tg", role: "group", "aria-label": this.p.n > 1 ? `Байт ${b + 1}` : "Байт" }, ...btns));
    }
    this.toggles.replaceChildren(...groups);
  }
  instruction(): string {
    return this.p.mode === "spi" ? "Поставь биты на линии MOSI: клик по клетке поднимает импульс (1). SCK и CS рисуются сами."
      : "Поставь биты на линии: клик по клетке поднимает прямоугольный импульс (1), повторный клик опускает (0).";
  }
  response(): Response | null { return this.touched ? { bits: [...this.bits] } : null; }
  draft(): Response | null { return this.response(); }
  restore(resp: Response) {
    const b = (resp as { bits?: number[] }).bits;
    if (Array.isArray(b) && b.length === this.bits.length && b.every((x) => x === 0 || x === 1)) { this.bits = b as (0 | 1)[]; this.touched = true; this.render(); }
  }
  reset() { this.bits = this.bits.map(() => 0 as const); this.touched = false; this.verdict = null; this.render(); this.host.changed(); }
  feedback(res: AnswerResult) { this.verdict = res.result === "correct" ? "correct" : "wrong"; this.render(); }
  newAttempt(a: AttemptView) { this.host.attempt = a; }
  destroy() {}
}
