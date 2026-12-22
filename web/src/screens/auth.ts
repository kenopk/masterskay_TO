// 01 Вход (группа + логин + пароль, §11.1), регистрация студента, 18 знакомство.
import { ApiError } from "../api/types.ts";
import type { Me } from "../api/types.ts";
import { btn, field, h, icon } from "../ui/dom.ts";
import { groupField } from "../ui/group-field.ts";
import { logo, prefControls } from "../ui/shell.ts";
import { marquee } from "../ui/poster.ts";
import type { Ctx } from "./ctx.ts";

const welcomedKey = (login: string) => `ksik-welcomed-${login}`;
export function afterLogin(user: Me): void {
  if (user.role !== "student") { location.hash = "#/t"; return; }
  location.hash = localStorage.getItem(welcomedKey(user.login)) ? "#/map" : "#/welcome";
}

function poster(): HTMLElement {
  return h("section", { class: "login-poster", "aria-label": "О Мастерской" },
    h("div", { class: "lp-ruler mono", "aria-hidden": "true" }, [..."ABCDEFG"].map((c) => h("span", {}, c))),
    h("div", { class: "lp-top mono" }, h("span", {}, "ОТДЕЛЕНИЕ ИНФОРМАЦИОННЫХ ТЕХНОЛОГИЙ"), h("span", {}, "09.02.01 · ПМ.03")),
    h("p", { class: "lp-title", role: "heading", "aria-level": "2" }, "Мастерская", h("br"), "КСиК"),
    h("p", { class: "lp-lead" }, "Сервисный центр ОИТ. Принимай наряды, ищи детали на реальных платах, закрывай их на 100 % и получай допуск к следующей главе."),
    h("ol", { class: "lp-feats", role: "list" },
      h("li", {}, h("span", { class: "mono" }, "01"), h("strong", {}, "Наряды"), h("span", {}, "Заявки клиентов по 5–8 заданий. Наряд закрывается на 100 %.")),
      h("li", {}, h("span", { class: "mono" }, "02"), h("strong", {}, "Реальные платы"), h("span", {}, "Только настоящие фото с автором и лицензией.")),
      h("li", {}, h("span", { class: "mono" }, "03"), h("strong", {}, "Допуск"), h("span", {}, "Аттестация главы на паре. Допуск от 80 %."))),
    marquee("КОМПЬЮТЕРНЫЕ СИСТЕМЫ И КОМПЛЕКСЫ · 09.02.01 · ДИАГНОСТИКА · РЕМОНТ · ОБСЛУЖИВАНИЕ · "),
    h("div", { class: "lp-digits", "aria-hidden": "true" }, "09.02.01"));
}

function formHead(kicker: string, title: string, hint: string): HTMLElement[] {
  return [
    h("div", { class: "lf-brand" }, logo(), h("div", {}, h("strong", {}, "Отделение информационных технологий"), h("span", { class: "mono" }, "технологий · 09.02.01"))),
    h("p", { class: "caps kicker" }, kicker), h("h1", {}, title), h("p", { class: "muted" }, hint),
  ];
}

function passwordInput(id: string, ac: string, placeholder: string): { wrap: HTMLElement; input: HTMLInputElement } {
  const input = h("input", { id, type: "password", autocomplete: ac, required: true, placeholder, minlength: ac === "new-password" ? 8 : null }) as HTMLInputElement;
  const show = h("button", { type: "button", class: "pw-show", "aria-controls": id, "aria-pressed": "false" }, icon("eye"), h("span", {}, "Показать"));
  show.addEventListener("click", () => {
    const vis = input.type === "password";
    input.type = vis ? "text" : "password";
    show.setAttribute("aria-pressed", String(vis));
    show.querySelector("span")!.textContent = vis ? "Скрыть" : "Показать";
  });
  return { wrap: h("div", { class: "pw" }, input, show), input };
}

function errLine(): HTMLElement { return h("p", { class: "form-error", role: "alert", hidden: true }); }
function showErr(el: HTMLElement, e: unknown, fallback: string) {
  el.textContent = e instanceof ApiError ? e.message : fallback;
  el.hidden = false;
}

export async function loginScreen(c: Ctx): Promise<void> {
  const staff = c.query.get("as") === "teacher";
  const err = errLine();
  const grp = groupField({ id: "group", describedBy: "group-hint" });
  const login = h("input", { id: "login", name: "login", autocomplete: "username", required: true, autocapitalize: "none", spellcheck: "false", placeholder: "например smirnov.ka" }) as HTMLInputElement;
  const pw = passwordInput("password", "current-password", "Пароль с листка или свой");
  const submit = async (g: string | null, lg: string, p: string) => {
    err.hidden = true;
    try { const { user } = await c.api.login(g, lg, p); afterLogin(user); }
    catch (e) { showErr(err, e, "Не удалось войти. Проверь связь."); }
  };
  const form = h("form", { class: "lf-form", novalidate: true, onsubmit: (ev: Event) => {
    ev.preventDefault();
    const g = staff ? null : grp.value();
    if (!staff && !g) { err.textContent = "Введи номер группы: 4 цифры, например 52-55."; err.hidden = false; grp.focus(); return; }
    if (!login.value.trim() || !pw.input.value) { err.textContent = "Введи логин и пароль."; err.hidden = false; (login.value ? pw.input : login).focus(); return; }
    void submit(g, login.value, pw.input.value);
  } },
    staff ? h("p", { class: "staff-note" }, icon("user"), "Вход для преподавателя: без номера группы.") :
      h("div", { class: "field" }, h("label", { class: "field-label", id: "group-label", for: "group" }, "Группа"), grp.el,
        h("p", { class: "field-hint", id: "group-hint" }, "4 цифры, дефис ставится сам. Можно вставить «52-55».")),
    field("Логин", login), field("Пароль", pw.wrap), err,
    btn("Войти", { type: "submit", kind: "primary", iconEnd: "arrow", cls: "wide" }));
  const demo = c.api.mode === "demo" ? h("div", { class: "demo-box" },
    h("p", { class: "caps" }, "Демо-учётки"),
    h("p", {}, "Студент: группа ", h("b", { class: "mono" }, "53-55"), ", логин ", h("b", { class: "mono" }, "student"), ", пароль любой."),
    h("p", {}, "Преподаватель: логин ", h("b", { class: "mono" }, "teacher"), ", пароль ", h("b", { class: "mono" }, "ksik-demo"), "."),
    h("div", { class: "row" },
      btn("Войти как студент (демо)", { kind: "secondary", cls: "sm", onclick: () => void submit("53-55", "student", "demo") }),
      btn("Войти как преподаватель (демо)", { kind: "secondary", cls: "sm", icon: "user", onclick: () => void submit(null, "teacher", "ksik-demo") }))) : null;
  c.root.className = "login-page";
  c.root.append(poster(), h("section", { class: "login-form" },
    ...formHead(staff ? "ВХОД ДЛЯ ПРЕПОДАВАТЕЛЯ" : "ВХОД В МАСТЕРСКУЮ", "Вход", staff ? "Логин и пароль выдаёт администратор отделения." : "Группа, логин и пароль. Логин и пароль выдаёт преподаватель на первой паре."),
    form,
    h("p", { class: "lf-links" }, staff ? h("a", { href: "#/login" }, "Я студент — вход с группой") : [h("a", { href: "#/register" }, "Зарегистрироваться"), " · ", h("a", { href: "#/login?as=teacher" }, "Вход для преподавателя")]),
    h("p", { class: "muted small" }, "Забыли пароль? Обратитесь к преподавателю: он сбросит его в кабинете и выдаст новый."),
    demo,
    h("hr"), prefControls(c.rerender),
    h("p", { class: "mono tiny muted" }, "Мастерская КСиК · Глава 1 · 2026")));
  requestAnimationFrame(() => (staff ? login : grp).focus());
}

export async function registerScreen(c: Ctx): Promise<void> {
  const err = errLine();
  const mk = (id: string, ac: string, ph: string, req = true) => h("input", { id, autocomplete: ac, required: req, placeholder: ph }) as HTMLInputElement;
  const last = mk("r-last", "family-name", "Смирнов"), first = mk("r-first", "given-name", "Кирилл"), middle = mk("r-middle", "additional-name", "Андреевич", false);
  const grp = groupField({ id: "r-group", describedBy: "r-group-hint" });
  const login = h("input", { id: "r-login", autocomplete: "username", required: true, autocapitalize: "none", spellcheck: "false", placeholder: "smirnov.ka", pattern: "[a-z0-9._\\-]{3,32}" }) as HTMLInputElement;
  const pw1 = passwordInput("r-pw1", "new-password", "не короче 8 символов");
  const pw2 = passwordInput("r-pw2", "new-password", "ещё раз");
  const invalid = (el: HTMLElement, msg: string) => { el.setAttribute("aria-invalid", "true"); err.textContent = msg; err.hidden = false; el.focus(); return false; };
  const form = h("form", { class: "lf-form", novalidate: true, onsubmit: async (ev: Event) => {
    ev.preventDefault();
    err.hidden = true;
    form.querySelectorAll("[aria-invalid]").forEach((x) => x.removeAttribute("aria-invalid"));
    const g = grp.value();
    const ok = !last.value.trim() ? invalid(last, "Укажи фамилию.")
      : !first.value.trim() ? invalid(first, "Укажи имя.")
      : !g ? (grp.focus(), (err.textContent = "Номер группы — 4 цифры, например 52-55."), (err.hidden = false), false)
      : !/^[a-z0-9._-]{3,32}$/.test(login.value.trim().toLowerCase()) ? invalid(login, "Логин: 3–32 символа — латиница, цифры, точка, дефис.")
      : pw1.input.value.length < 8 ? invalid(pw1.input, "Пароль — не короче 8 символов.")
      : pw1.input.value !== pw2.input.value ? invalid(pw2.input, "Пароли не совпадают.") : true;
    if (!ok) return;
    try {
      const { user } = await c.api.register({ group: g!, last: last.value.trim(), first: first.value.trim(), middle: middle.value.trim() || null, login: login.value.trim().toLowerCase(), password: pw1.input.value });
      afterLogin(user);
    } catch (e) { showErr(err, e, "Не удалось зарегистрироваться. Проверь связь."); }
  } },
    h("div", { class: "grid3" }, field("Фамилия", last), field("Имя", first), field("Отчество", middle, "если есть")),
    h("div", { class: "field" }, h("label", { class: "field-label", id: "r-group-label", for: "r-group" }, "Группа"), grp.el, h("p", { class: "field-hint", id: "r-group-hint" }, "Например 52-55: дефис ставится сам.")),
    field("Логин", login, "Латиница: фамилия и инициалы, например smirnov.ka"),
    h("div", { class: "grid2" }, field("Пароль", pw1.wrap), field("Пароль ещё раз", pw2.wrap)),
    err, btn("Зарегистрироваться", { type: "submit", kind: "primary", iconEnd: "arrow", cls: "wide" }));
  c.root.className = "login-page";
  c.root.append(poster(), h("section", { class: "login-form" },
    ...formHead("НОВЫЙ СТАЖЁР", "Регистрация", "Фамилия, имя, отчество, группа и логин. Логин уникален внутри группы."),
    form, h("p", { class: "lf-links" }, "Уже есть учётная запись? ", h("a", { href: "#/login" }, "Войти")),
    c.api.mode === "demo" ? h("p", { class: "muted small" }, "Демо: учётка хранится только в этом браузере.") : null,
    h("hr"), prefControls(c.rerender)));
  requestAnimationFrame(() => last.focus());
}

export async function welcomeScreen(c: Ctx): Promise<void> {
  const done = () => { localStorage.setItem(welcomedKey(c.me!.login), "1"); location.hash = "#/map"; };
  const card = (n: string, t: string, txt: string, extra: HTMLElement | null, accent = false) =>
    h("article", { class: `wcard ${accent ? "accent" : ""}` }, h("p", { class: "wnum" }, n), h("h2", {}, t), h("p", {}, txt), extra);
  c.root.className = "page welcome";
  c.root.append(
    h("div", { class: "w-left" },
      h("p", { class: "caps mono" }, "ПЕРВЫЙ ВХОД · ЗНАКОМСТВО · 1 МИНУТА"),
      h("h1", { class: "display" }, "Добро пожаловать в сервисный центр ОИТ"),
      h("p", { class: "lead" }, "Ты — стажёр сервисного центра. Клиенты приносят заявки: найти деталь на плате, разметить кристалл, понять, почему модуль молчит. Всё на настоящих фото."),
      h("p", { class: "caps" }, "Как устроено"),
      h("ol", { class: "chain", role: "list" }, ["Глава", "Участок", "Наряд", "Задание"].map((t, i) => h("li", { class: i === 2 ? "on" : "" }, t))),
      h("p", { class: "muted small" }, "Глава = тема курса · наряд = заявка из 5–8 заданий")),
    h("div", { class: "w-cards" },
      card("01", "Наряды", "Наряд закрывается на 100 %. Ошибка не страшна: задание вернётся в другом варианте, пока не решишь верно.", h("span", { class: "badge b-closed" }, icon("check"), "Наряд закрыт")),
      card("02", "Реальные платы", "Только настоящие фото с автором и лицензией. Отвечаешь действием: кликни, обведи, соедини, а не выбери букву.", h("p", { class: "mono small" }, icon("target"), " T01 «Найди на фото» · T03 «Разметь кристалл»")),
      card("03", "Допуск", "Все наряды главы закрыты → аттестация на паре по коду преподавателя. От 80 % — допуск и акт с устной защитой.", h("span", { class: "badge b-admitted" }, icon("check"), "Допуск получен")),
      card("04", "ТАКТ", "", h("div", { class: "takt hint" }, h("div", { class: "takt-h" }, icon("takt"), h("strong", {}, "ТАКТ"), h("span", { class: "mono" }, "знакомство")),
        h("p", { class: "mono" }, "Я ТАКТ. Подскажу в три шага: назову, что ты отметил → покажу зону → дам пункт лекции.")), true)),
    h("div", { class: "w-foot" }, prefControls(c.rerender),
      h("div", { class: "row" }, btn("Пропустить", { onclick: done }), btn("К плану здания", { kind: "primary", iconEnd: "arrow", onclick: done }))));
}

