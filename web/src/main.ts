// Клиент «Мастерской КСиК»: роутер по location.hash, оболочка, экраны.
// Экраны работают только через интерфейс Api (CONTRACT.md §3). Текст — только textContent (без innerHTML с данными).
import type { Api, Me } from "./api/types.ts";
import { applyPrefs, homeOf, isStaff, shell } from "./ui/shell.ts";
import type { Ctx, ScreenDef } from "./screens/ctx.ts";
import { errorBox } from "./screens/ctx.ts";
import { h, link } from "./ui/dom.ts";
import { loginScreen, registerScreen, resetScreen } from "./screens/auth.ts";
import { accessibilityScreen, chapterScreen, chaptersScreen, creditsScreen, lectureScreen, profileScreen } from "./screens/student.ts";
import { actScreen, attestationCodeScreen, examScreen, resultScreen, runScreen, startEndlessScreen, startWoScreen } from "./screens/play.ts";
import type * as TeacherScreens from "./screens/teacher.ts";

// §22: код кабинета грузится лениво и только для роли teacher/admin (сервер отдаёт js/screens/teacher*.js лишь по
// сессии преподавателя, студенту — 404): в браузере студента кабинета нет вовсе.
type TeacherKey = "teacherAttestScreen" | "teacherErrorsScreen" | "teacherExportScreen" | "teacherGroupScreen" | "teacherStudentScreen";
let teacherMod: Promise<typeof TeacherScreens> | null = null;
const cab = (name: TeacherKey): ScreenDef["render"] => async (c) => {
  teacherMod ??= import("./screens/teacher.ts");
  let m: typeof TeacherScreens;
  try { m = await teacherMod; } catch (e) { teacherMod = null; throw e; }   // сеть/сессия — при следующем заходе ещё раз
  return m[name](c);
};

const redirect = (to: string): ScreenDef["render"] => () => { location.replace(to); };

const SCREENS: Record<string, ScreenDef> = {
  "login": { title: "Вход", auth: "none", bare: true, render: loginScreen },
  "register": { title: "Регистрация", auth: "none", bare: true, render: registerScreen },
  "reset/:token": { title: "Новый пароль", auth: "none", bare: true, render: resetScreen },   // §22 одноразовая ссылка
  "chapters": { title: "Главы", auth: "any", active: "chapters", render: chaptersScreen },
  // старые адреса — синонимы (spec п. 1, 3, 4, 11)
  "map": { title: "Главы", auth: "any", render: redirect("#/chapters") },
  "welcome": { title: "Главы", auth: "any", render: redirect("#/chapters") },
  "atlas": { title: "Профиль", auth: "any", render: redirect("#/profile") },
  "chapter/:id": { title: "Глава", auth: "any", active: "chapters", render: chapterScreen },
  "chapter/:id/orders": { title: "Глава", auth: "any", active: "chapters", render: chapterScreen },
  "lecture/:id": { title: "Лекция", auth: "any", active: "chapters", render: lectureScreen },
  "work-order/:id": { title: "Работа", auth: "any", active: "chapters", render: startWoScreen },
  "endless/:chapterId": { title: "Тренировка", auth: "any", active: "chapters", render: startEndlessScreen },
  "run/:id": { title: "Задание", auth: "any", active: "chapters", render: runScreen },
  "attestation": { title: "Аттестация", auth: "student", active: "chapters", render: attestationCodeScreen },
  "exam/:id": { title: "Аттестация", auth: "student", active: "chapters", render: examScreen },
  "result/:id": { title: "Итог аттестации", auth: "student", active: "chapters", render: resultScreen },
  "act/:id": { title: "Акт выполненных работ", auth: "any", active: "profile", render: actScreen },
  "profile": { title: "Профиль", auth: "any", active: "profile", render: profileScreen },
  "t": { title: "Кабинет: студенты", auth: "teacher", active: "cab", render: cab("teacherGroupScreen") },
  "t/student/:u": { title: "Кабинет: студент", auth: "teacher", active: "cab", render: cab("teacherStudentScreen") },
  "t/student/:u/a/:a": { title: "Кабинет: разбор попытки", auth: "teacher", active: "cab", render: cab("teacherStudentScreen") },
  "t/attestation": { title: "Кабинет: аттестация", auth: "teacher", active: "cab", render: cab("teacherAttestScreen") },
  "t/errors": { title: "Кабинет: ошибки", auth: "teacher", active: "cab", render: cab("teacherErrorsScreen") },
  "t/export": { title: "Кабинет: выгрузка", auth: "teacher", active: "cab", render: cab("teacherExportScreen") },
  "credits": { title: "Источники фото", auth: "none", render: creditsScreen },
  "accessibility": { title: "Доступность", auth: "none", render: accessibilityScreen },
};

// ---------- роутер ----------
export function matchRoute(hash: string): { key: string; params: Record<string, string>; query: URLSearchParams } | null {
  const raw = hash.replace(/^#\/?/, "");
  const qi = raw.indexOf("?");
  const pathPart = qi >= 0 ? raw.slice(0, qi) : raw;
  const qs = qi >= 0 ? raw.slice(qi + 1) : "";
  const path = pathPart.replace(/\/$/, "");
  const parts = path ? path.split("/") : [];
  for (const key of Object.keys(SCREENS)) {
    const pat = key.split("/");
    if (pat.length !== parts.length) continue;
    const params: Record<string, string> = {};
    if (pat.every((p, i) => (p.startsWith(":") ? ((params[p.slice(1)] = decodeURIComponent(parts[i]!)), true) : p === parts[i]))) {
      return { key, params, query: new URLSearchParams(qs) };
    }
  }
  return null;
}

export async function start(api: Api): Promise<void> {
  applyPrefs();
  let leave: (() => void)[] = [];
  let token = 0;
  let lastView = "";   // B (30.12): плавное появление только при смене экрана, не при перерисовке того же
  const render = async () => {
    const my = ++token;
    leave.forEach((f) => { try { f(); } catch { /* ничего */ } });
    leave = [];
    let me: Me | null = null;
    try { me = (await api.me())?.user ?? null; } catch { me = null; }
    if (my !== token) return;
    const home = homeOf(me);
    if (!location.hash || location.hash === "#" || location.hash === "#/") { location.replace(home); return; }
    const m = matchRoute(location.hash);
    const scr = m ? SCREENS[m.key]! : null;
    if (scr && scr.auth !== "none" && !me) { location.replace("#/login"); return; }
    if (scr && (m!.key === "login" || m!.key === "register") && me) { location.replace(home); return; }
    if (scr?.auth === "teacher" && me && !isStaff(me)) { location.replace(home); return; }
    if (scr?.auth === "student" && isStaff(me)) { location.replace(home); return; }
    const root = shell({ api, me, active: scr?.active, bare: scr?.bare, onReroute: () => void render() });
    if (!scr || !m) {
      document.title = "Нет такой страницы · Мастерская КСиК";
      root.append(h("div", { class: "page narrow" }, h("h1", {}, "Нет такой страницы"), link("На главную", home, { kind: "primary", iconEnd: "arrow" })));
      return;
    }
    document.title = `${scr.title} · Мастерская КСиК`;
    const view = `${m.key}|${JSON.stringify(m.params)}`;
    if (view !== lastView) root.dataset.enter = "1";   // атрибут, а не класс: экраны сами задают root.className
    lastView = view;
    const ctx: Ctx = {
      api, me, params: m.params, query: m.query, root,
      rerender: () => void render(),
      title: (t) => { document.title = `${t} · Мастерская КСиК`; },
      onLeave: (f) => leave.push(f),
    };
    try { await scr.render(ctx); }
    catch (e) { if (my === token) root.append(h("div", { class: "page narrow" }, errorBox(e), link("На главную", home, { kind: "secondary" }))); }
    if (my === token && !root.contains(document.activeElement)) root.focus({ preventScroll: true });
    if (my === token) window.scrollTo({ top: 0 });
  };
  addEventListener("hashchange", () => void render());
  await render();
}
