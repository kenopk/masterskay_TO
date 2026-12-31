// Капча §26 на экранах входа и регистрации: невидимое доказательство работы считается в фоне, пока человек вводит
// логин и пароль (обычно готово раньше, чем он нажмёт «Войти»); при подозрении сервер добавляет вопрос «Отметь на фото: …»
// по нашим фото — с текстовой альтернативой для экранного диктора (пример словами). Ошибки captcha_* несут новый вызов.
import { ApiError } from "../api/types.ts";
import type { Api, CaptchaProof, Challenge } from "../api/types.ts";
import { solvePow } from "../core/pow.ts";
import { btn, css, h, icon } from "./dom.ts";
import { helpTip, hp } from "./help.ts";

export type CaptchaBox = {
  el: HTMLElement;
  /** Доказательство для отправки; null — нужен ответ на вопрос (фокус уже на вопросе, текст ошибки показан). */
  proof(): Promise<CaptchaProof | null>;
  /** Ошибка входа/регистрации: captcha_* → новый вызов (и вопрос, если есть). true — обработано. */
  handle(e: unknown): boolean;
};

export function captchaBox(api: Api, purpose: "login" | "register", loginOf: () => string = () => ""): CaptchaBox {
  let ch: Challenge | null = null;
  let solving: Promise<string> | null = null;
  let signal = { aborted: false };
  let mark: { x: number; y: number } | null = null;
  const status = h("p", { class: "cap-status muted small", role: "status", "aria-live": "polite" });
  const qBox = h("div", { class: "cap-q", hidden: true });
  const el = h("div", { class: "captcha" }, qBox, status);

  const start = (c: Challenge) => {
    signal.aborted = true;
    signal = { aborted: false };
    ch = c;
    mark = null;
    const sig = signal;
    solving = solvePow(c.id, c.bits, { signal: sig });
    solving.catch(() => undefined);
    drawQuestion();
  };
  const fetchNew = async () => {
    try { start((await api.authChallenge(purpose, loginOf() || undefined)).challenge); }
    catch { ch = null; solving = null; }
  };

  const textIn = h("input", { id: `cap-text-${purpose}`, inputmode: "numeric", autocomplete: "off", class: "cap-text mono", maxlength: 3 }) as HTMLInputElement;
  const qErr = h("p", { class: "field-error", role: "alert", hidden: true });
  function drawQuestion() {
    const q = ch?.question;
    qBox.hidden = !q;
    if (!q) { qBox.replaceChildren(); return; }
    textIn.value = "";
    qErr.hidden = true;
    const dot = h("span", { class: "cap-dot", hidden: true, "aria-hidden": "true" });
    const kids: (Node | null)[] = [];
    if (q.kind === "photo" && q.photo) {
      const img = h("img", { src: q.photo.src, alt: "", width: q.photo.width, height: q.photo.height, class: "cap-img", draggable: "false" }) as HTMLImageElement;
      const frame = h("div", { class: "cap-frame" }, img, dot);
      img.addEventListener("click", (ev: MouseEvent) => {
        const r = img.getBoundingClientRect();
        mark = { x: Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (ev.clientY - r.top) / r.height)) };
        css(dot, { left: `${mark.x * 100}%`, top: `${mark.y * 100}%` });
        dot.hidden = false;
        qErr.hidden = true;
        status.textContent = "Отметка поставлена. Можно отправлять.";
      });
      kids.push(h("p", { class: "cap-ask", id: `cap-ask-${purpose}` }, icon("shield"), " ", q.ask),
        h("p", { class: "muted small", "aria-hidden": "true" }, "Нажми на фото там, где эта деталь."), frame);
    }
    kids.push(h("div", { class: "cap-alt" },
      h("label", { for: textIn.id }, q.kind === "photo" ? "Или ответь текстом (для экранного диктора): " : "", q.alt.ask), textIn));
    qBox.replaceChildren(h("fieldset", { class: "cap-fs" }, h("legend", {}, "Проверка: ты человек?", helpTip("Зачем этот вопрос", [
      hp("С этого адреса или по этой учётке было много неудачных попыток входа — так выглядит подбор пароля программой. Вопрос замедляет такие программы."),
      hp("Честно: нейросеть в браузере ответит на него так же, как ты. Поэтому главное — устный ответ преподавателю."),
      hp("Не видишь фото или пользуешься экранным диктором — ответь на пример текстом.")])),
      h("p", { class: "small" }, "Слишком много неудачных попыток входа — ответь на вопрос, это займёт секунду."), ...kids, qErr,
      btn("Другой вопрос", { kind: "link", cls: "sm", onclick: () => void fetchNew() })));
  }

  void fetchNew();
  return {
    el,
    async proof() {
      if (!ch || !solving) await fetchNew();
      if (!ch || !solving) throw new ApiError(0, "network", "Нет связи с сервером — проверь подключение.");
      const c = ch;
      let nonce: string;
      const slow = setTimeout(() => { status.textContent = "Проверяем браузер… (секунду)"; }, 250);
      try { nonce = await solving; } finally { clearTimeout(slow); }
      if (c !== ch) return this.proof();
      status.textContent = "";
      const out: CaptchaProof = { id: c.id, nonce };
      if (c.question) {
        const t = textIn.value.trim();
        if (t) out.answer = { text: t };
        else if (mark) out.answer = { ...mark };
        else {
          qErr.textContent = c.question.kind === "photo" ? "Отметь деталь на фото или ответь текстом." : "Ответь на вопрос.";
          qErr.hidden = false;
          (qBox.querySelector(".cap-img") as HTMLElement | null ?? textIn).focus?.();
          textIn.focus();
          return null;
        }
      }
      ch = null; solving = null;   // вызов одноразовый — следующий возьмём заново
      void fetchNew();
      return out;
    },
    handle(e) {
      if (!(e instanceof ApiError) || !["captcha_failed", "captcha_required", "captcha_wrong"].includes(e.code)) {
        if (!ch) void fetchNew();
        return false;
      }
      const c = (e.extra as { challenge?: Challenge }).challenge;
      if (c) start(c); else void fetchNew();
      if (e.code !== "captcha_failed") {
        qErr.textContent = e.message;
        qErr.hidden = false;
        requestAnimationFrame(() => textIn.focus());
      }
      return true;
    },
  };
}
