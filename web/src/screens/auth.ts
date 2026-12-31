// Вход (логин + пароль, CONTRACT.md §12.1) и регистрация студента (группа NN-NN — только здесь). spec п. 1–2.
import { ApiError } from "../api/types.ts";
import type { Me } from "../api/types.ts";
import { btn, field, h, icon } from "../ui/dom.ts";
import { groupField } from "../ui/group-field.ts";
import { homeOf, logo } from "../ui/shell.ts";
import { flag } from "../ui/sheet.ts";
import { creditLine, CUTOUT_CREDITS } from "../ui/poster.ts";
import type { Ctx } from "./ctx.ts";
import { nameHint, passwordRules } from "../ui/policy-ui.ts";
import { nameProblem, normalizeName, passwordMessage } from "../core/policy.ts";
import { captchaBox } from "../ui/captcha.ts";

export function afterLogin(user: Me): void {
  location.hash = homeOf(user);
}

/** Декоративный фон синей панели (aria-hidden, правка 23.12): сетка чертежа/платы с координатами A–L / 01–08. */
function posterBg(): HTMLElement {
  const cols = "ABCDEFGHIJKL".split(""), rows = ["01", "02", "03", "04", "05", "06", "07", "08"];
  return h("div", { class: "lp-bg", "aria-hidden": "true" },
    h("div", { class: "lp-grid-cols" }, ...cols.map((c) => h("span", {}, c))),
    h("div", { class: "lp-grid-rows" }, ...rows.map((r) => h("span", {}, r))));
}

/** Мотив постеров 320-летия СПб: цифры глав 01 · 02 · 03 лесенкой, внахлёст и за край, ч/б вырезка
 *  SSD M.2 между слоями цифр (02 за деталью, 03 перед ней). Декор, aria-hidden. */
function posterDigits320(): HTMLElement {
  return h("div", { class: "deco lp-digits", "aria-hidden": "true" },
    h("span", { class: "lpd d1" }, "01"), h("span", { class: "lpd d2" }, "02"),
    h("img", { class: "lpd-img", src: "public/img/cutout-m2-up.png", alt: "" }),
    h("span", { class: "lpd d3" }, "03"));
}

/** Плакат слева: «Мастерская КСиК» и одна фраза. */
function poster(): HTMLElement {
  return h("section", { class: "login-poster", "aria-label": "О Мастерской" },
    posterBg(), posterDigits320(),
    flag(["МАСТЕРСКАЯ КСиК", "УЧЕБНАЯ ИГРА · 09.02.01"], "lp-flag"),
    h("p", { class: "lp-title", role: "heading", "aria-level": "2" }, "Мастерская", h("br"), "КСиК"),
    h("p", { class: "lp-lead" }, "Задания на настоящих фото плат и кристаллов. Ошибся — попробуй ещё, пока не будет 100 %."),
    h("div", { class: "lp-credit" }, creditLine(CUTOUT_CREDITS.m2)));
}

// поле пароля с глазком — ui/password.ts (общий компонент, раунд C п. 7)
export { passwordInput } from "../ui/password.ts";
import { passwordInput } from "../ui/password.ts";

function errLine(): HTMLElement { return h("p", { class: "form-error", role: "alert", hidden: true }); }
function showErr(el: HTMLElement, e: unknown, fallback: string) {
  el.textContent = e instanceof ApiError ? e.message : fallback;
  el.hidden = false;
}

export async function loginScreen(c: Ctx): Promise<void> {
  const err = errLine();
  const login = h("input", { id: "login", name: "login", autocomplete: "username", required: true, autocapitalize: "none", spellcheck: "false" }) as HTMLInputElement;
  const pw = passwordInput("password", "current-password");
  // §26: невидимая проверка браузера считается в фоне, пока вводят логин и пароль; вопрос по фото — только при подозрении
  const cap = captchaBox(c.api, "login", () => login.value.trim());
  const done = (p: Promise<{ user: Me }>) => {
    err.hidden = true;
    p.then(({ user }) => afterLogin(user), (e) => showErr(err, e, "Не удалось войти. Проверь связь."));
  };
  const submit = async (retry: boolean) => {
    err.hidden = true;
    let proof;
    try { proof = await cap.proof(); } catch (e) { showErr(err, e, "Нет связи с сервером."); return; }
    if (!proof) return;
    try { afterLogin((await c.api.login(login.value.trim(), pw.input.value, proof)).user); }
    catch (e) {
      if (cap.handle(e)) {
        if (e instanceof ApiError && e.code === "captcha_failed" && retry) return submit(false);   // вызов устарел — молча ещё раз
        if (e instanceof ApiError && e.code === "captcha_failed") showErr(err, e, "");
        return;
      }
      showErr(err, e, "Не удалось войти. Проверь связь.");
    }
  };
  const go = btn("Войти", { type: "submit", kind: "primary", iconEnd: "arrow", cls: "wide" });
  const form = h("form", { class: "lf-form", novalidate: true, onsubmit: (ev: Event) => {
    ev.preventDefault();
    if (!login.value.trim() || !pw.input.value) { err.textContent = "Введи логин и пароль."; err.hidden = false; (login.value ? pw.input : login).focus(); return; }
    go.disabled = true;
    void submit(true).finally(() => { go.disabled = false; });
  } },
    field("Логин", login), field("Пароль", pw.wrap), cap.el, err, go);
  // демо: две кнопки входа, пароли на экране не показываем
  const demo = c.api.demoLogin ? h("div", { class: "demo-box" },
    btn("Войти как студент (демо)", { kind: "secondary", cls: "wide", onclick: () => done(c.api.demoLogin!("student")) }),
    btn("Войти как преподаватель (демо)", { kind: "secondary", cls: "wide", onclick: () => done(c.api.demoLogin!("teacher")) })) : null;
  c.root.className = "login-page";
  c.root.append(poster(), h("section", { class: "login-form" },
    h("div", { class: "lf-brand" }, logo()),
    h("h1", {}, "Вход"),
    form,
    h("p", { class: "lf-links" }, "Нет логина? ", h("a", { href: "#/register" }, "Регистрация")),
    h("p", { class: "muted small" }, "Забыли пароль — скажите преподавателю: он выдаст одноразовую ссылку, по ней вы зададите новый."),
    demo));
  requestAnimationFrame(() => login.focus());
}

export async function registerScreen(c: Ctx): Promise<void> {
  const err = errLine();
  const mk = (id: string, ac: string, req = true) => h("input", { id, autocomplete: ac, required: req }) as HTMLInputElement;
  const last = mk("r-last", "family-name"), first = mk("r-first", "given-name"), middle = mk("r-middle", "additional-name", false);
  const grp = groupField({ id: "r-group", describedBy: "r-group-hint" });
  const login = h("input", { id: "r-login", autocomplete: "username", required: true, autocapitalize: "none", spellcheck: "false", pattern: "[a-z0-9._\\-]{3,32}" }) as HTMLInputElement;
  const loginErr = h("p", { class: "field-error", id: "r-login-err", role: "alert", hidden: true });
  const pw1 = passwordInput("r-pw1", "new-password");
  const pw2 = passwordInput("r-pw2", "new-password");
  // §24: ФИО — только буквы, пробел, дефис, апостроф (подсказка сразу при вводе); пароль — список требований с галочками
  const hint = nameHint([last, first, middle]);
  const rules = passwordRules(pw1.input, () => ({ login: login.value.trim().toLowerCase(), names: [last.value, first.value, middle.value] }));
  for (const x of [last, first, middle, login]) x.addEventListener("input", rules.update);
  for (const x of [last, first, middle]) x.addEventListener("blur", () => { if (x.value !== normalizeName(x.value)) x.value = normalizeName(x.value); });
  const invalid = (el: HTMLElement, msg: string) => { el.setAttribute("aria-invalid", "true"); err.textContent = msg; err.hidden = false; el.focus(); return false; };
  const cap = captchaBox(c.api, "register");   // §26
  const form = h("form", { class: "lf-form", novalidate: true, onsubmit: async (ev: Event) => {
    ev.preventDefault();
    err.hidden = true; loginErr.hidden = true;
    form.querySelectorAll("[aria-invalid]").forEach((x) => x.removeAttribute("aria-invalid"));
    const g = grp.value();
    hint.check();
    const lastP = nameProblem(last.value, "Фамилия"), firstP = nameProblem(first.value, "Имя"), midP = nameProblem(middle.value, "Отчество", false);
    const pwP = rules.problems();
    const ok = lastP ? invalid(last, lastP + ".")
      : firstP ? invalid(first, firstP + ".")
      : midP ? invalid(middle, midP + ".")
      : !g ? (grp.focus(), (err.textContent = "Номер группы — 4 цифры, например 52-55."), (err.hidden = false), false)
      : !/^[a-z0-9._-]{3,32}$/.test(login.value.trim().toLowerCase()) ? invalid(login, "Логин: 3–32 символа — латиница, цифры, точка, дефис.")
      : pwP.length ? invalid(pw1.input, passwordMessage(pwP))
      : pw1.input.value !== pw2.input.value ? invalid(pw2.input, "Пароли не совпадают.") : true;
    if (!ok) return;
    const body = { group: g!, last: normalizeName(last.value), first: normalizeName(first.value), middle: normalizeName(middle.value) || null, login: login.value.trim().toLowerCase(), password: pw1.input.value };
    try {
      let user: Me | null = null;
      for (let k = 0; k < 2 && !user; k++) {
        const proof = await cap.proof();
        if (!proof) return;
        try { user = (await c.api.register({ ...body, proof })).user; }
        catch (e2) { if (!cap.handle(e2)) throw e2; if (!(e2 instanceof ApiError && e2.code === "captcha_failed")) return; if (k) throw e2; }
      }
      if (user) afterLogin(user);
    } catch (e) {
      if (e instanceof ApiError && e.code === "conflict" && (e.extra as { field?: string }).field === "login") {
        login.setAttribute("aria-invalid", "true"); login.setAttribute("aria-describedby", "r-login-err");
        loginErr.textContent = "Логин занят — выбери другой."; loginErr.hidden = false; login.focus(); return;
      }
      const f = e instanceof ApiError ? (e.extra as { field?: string }).field : undefined;
      const target = f === "name.last" ? last : f === "name.first" ? first : f === "name.middle" ? middle : f === "password" ? pw1.input : f === "login" ? login : null;
      if (target) target.setAttribute("aria-invalid", "true");
      showErr(err, e, "Не удалось зарегистрироваться. Проверь связь.");
      target?.focus();
    }
  } },
    h("div", { class: "grid3" }, field("Фамилия", last), field("Имя", first), field("Отчество", middle, "необязательно")),
    hint.el,
    h("div", { class: "field" }, h("label", { class: "field-label", id: "r-group-label", for: "r-group" }, "Группа"), grp.el, h("p", { class: "field-hint", id: "r-group-hint" }, "4 цифры, дефис ставится сам.")),
    h("div", { class: "field" }, h("label", { class: "field-label", for: "r-login" }, "Логин"), login, loginErr),
    h("div", { class: "grid2" }, field("Пароль", pw1.wrap), field("Пароль ещё раз", pw2.wrap)),
    rules.el,
    cap.el, err, btn("Зарегистрироваться", { type: "submit", kind: "primary", iconEnd: "arrow", cls: "wide" }));
  c.root.className = "login-page";
  c.root.append(poster(), h("section", { class: "login-form" },
    h("div", { class: "lf-brand" }, logo()),
    h("h1", {}, "Регистрация"), h("p", { class: "muted" }, "Логин и пароль понадобятся для входа."),
    form, h("p", { class: "lf-links" }, "Уже есть логин? ", h("a", { href: "#/login" }, "Войти"))));
  requestAnimationFrame(() => last.focus());
}

/** §22: вход по одноразовой ссылке сброса пароля (#/reset/<token>): новый пароль → сразу вход. Токен в адресе после «#»
 *  на сервер в адресе не уходит (фрагмент не передаётся) — только телом POST; после успеха адрес заменяется. */
export async function resetScreen(c: Ctx): Promise<void> {
  const token = c.params.token ?? "";
  const err = errLine();
  c.root.className = "login-page";
  const panel = h("section", { class: "login-form" }, h("div", { class: "lf-brand" }, logo()), h("h1", {}, "Новый пароль"));
  c.root.append(poster(), panel);
  let info: { login: string; firstName: string; expiresAt: string };
  try { info = await c.api.resetInfo(token); }
  catch (e) {
    panel.append(h("p", { class: "form-error", role: "alert" }, e instanceof ApiError ? e.message : "Не удалось проверить ссылку. Проверь связь."),
      h("p", { class: "lf-links" }, h("a", { href: "#/login" }, "Ко входу")));
    return;
  }
  const pw1 = passwordInput("rs-pw1", "new-password");
  const pw2 = passwordInput("rs-pw2", "new-password");
  const rules = passwordRules(pw1.input, () => ({ login: info.login, names: [info.firstName] }));   // §24 (фамилию проверит сервер)
  const user = h("input", { type: "text", autocomplete: "username", value: info.login, hidden: true, readonly: true, "aria-hidden": "true", tabindex: "-1" });
  const until = new Date(info.expiresAt).toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
  const form = h("form", { class: "lf-form", novalidate: true, onsubmit: async (ev: Event) => {
    ev.preventDefault();
    err.hidden = true;
    const pwP = rules.problems();
    if (pwP.length) { err.textContent = passwordMessage(pwP); err.hidden = false; pw1.input.focus(); return; }
    if (pw1.input.value !== pw2.input.value) { err.textContent = "Пароли не совпадают."; err.hidden = false; pw2.input.focus(); return; }
    try {
      const { user: me } = await c.api.resetPassword(token, pw1.input.value);
      history.replaceState(null, "", location.pathname + location.search);   // ссылка больше не нужна — убрать из истории
      afterLogin(me);
    } catch (e) { showErr(err, e, "Не удалось сменить пароль. Проверь связь."); }
  } },
    user,
    h("p", {}, `${info.firstName}, придумай новый пароль для входа под логином `, h("strong", { class: "mono" }, info.login), "."),
    h("div", { class: "grid2" }, field("Новый пароль", pw1.wrap), field("Пароль ещё раз", pw2.wrap)),
    rules.el,
    err, btn("Сохранить и войти", { type: "submit", kind: "primary", iconEnd: "arrow", cls: "wide" }));
  panel.append(h("p", { class: "muted small" }, icon("clock"), ` Ссылка одноразовая, действует до ${until}. Прежний пароль перестанет работать, открытые входы на других устройствах закроются.`), form);
  requestAnimationFrame(() => pw1.input.focus());
}
