// Общее для движков работы 1.2 (CONTRACT.md §20): плашка итога, перетаскивание (Pointer Events), подписи.
import type { AnswerResult, Info12View } from "../api/types.ts";
import { css, h, icon } from "../ui/dom.ts";

/** Плашка итога под элементами управления: «Верно N из M» / «Неверно …» (классы распиновки — тот же вид). */
export function outcome(box: HTMLElement, res: AnswerResult, head: string, extra: string | null = null): void {
  const ok = res.result === "correct";
  box.className = `pin-outcome ${ok ? "out-start" : res.result === "partial" ? "out-nothing" : "out-short"}`;
  box.replaceChildren(h("p", { class: "out-h" }, icon(ok ? "check" : "cross"), h("strong", {}, head)),
    ...(extra ? [h("p", { class: "small" }, extra)] : []));
  box.hidden = false;
  requestAnimationFrame(() => box.scrollIntoView({ block: "nearest" }));
}

export function countHead(res: AnswerResult, unit: string): string {
  const i: Info12View = res.feedback.info ?? {};
  if (i.total == null) return res.result === "correct" ? "Верно" : "Неверно";
  return res.result === "correct" ? `Верно ${i.right ?? i.found ?? i.total} из ${i.total} ${unit}` : `Верно ${i.right ?? i.found ?? 0} из ${i.total} ${unit}`;
}

/**
 * Перетаскивание элемента (мышь, перо, палец). drop(x, y) — отпустили над точкой экрана; tap() — короткое нажатие без движения.
 * hover(x, y) — над чем сейчас (для подсветки), (-1, -1) — конец.
 */
export function bindDrag(el: HTMLElement, label: string, on: { drop(x: number, y: number): void; tap(): void; hover?(x: number, y: number): void }): () => void {
  let start: { x: number; y: number } | null = null, dragging = false, ghost: HTMLElement | null = null;
  el.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    start = { x: e.clientX, y: e.clientY }; dragging = false;
    el.setPointerCapture(e.pointerId);
  });
  el.addEventListener("pointermove", (e) => {
    if (!start) return;
    if (!dragging && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 6) {
      dragging = true;
      ghost = h("div", { class: "pin-ghost", "aria-hidden": "true" }, label);
      document.body.append(ghost);
    }
    if (dragging && ghost) { css(ghost, { transform: `translate(${e.clientX + 10}px, ${e.clientY + 10}px)` }); on.hover?.(e.clientX, e.clientY); }
  });
  const end = (e: PointerEvent) => {
    if (!start) return;
    const was = dragging; start = null; dragging = false;
    ghost?.remove(); ghost = null; on.hover?.(-1, -1);
    if (e.type === "pointercancel") return;
    if (was) on.drop(e.clientX, e.clientY); else on.tap();
  };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); on.tap(); } });
  el.addEventListener("click", (e) => e.preventDefault());
  return () => { ghost?.remove(); };
}

/** Детерминированный шум для осциллограмм (одинаковая картинка при каждом открытии). */
export function noise(seed: string): () => number {
  let a = 0x811c9dc5;
  for (let i = 0; i < seed.length; i++) { a ^= seed.charCodeAt(i); a = Math.imul(a, 0x01000193) >>> 0; }
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return (((t ^ (t >>> 14)) >>> 0) / 4294967296) * 2 - 1;
  };
}
