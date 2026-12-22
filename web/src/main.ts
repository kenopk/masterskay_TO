// Клиент «Мастерской КСиК»: роутер по location.hash, оболочка, экраны.
// Экраны работают только через интерфейс Api (CONTRACT.md §3). Текст — только textContent (без innerHTML с данными).
import type { Api, Me } from "./api/types.ts";
import { applyPrefs, shell } from "./ui/shell.ts";
import type { Ctx, ScreenDef } from "./screens/ctx.ts";
import { errorBox } from "./screens/ctx.ts";
import { h, link } from "./ui/dom.ts";
import { loginScreen, registerScreen, welcomeScreen } from "./screens/auth.ts";
import { accessibilityScreen, chapterCoverScreen, chapterOrdersScreen, creditsScreen, mapScreen, profileScreen } from "./screens/student.ts";
import { actScreen, attestationCodeScreen, examScreen, resultScreen, runScreen, startEndlessScreen, startWoScreen } from "./screens/play.ts";
import { teacherAttestScreen, teacherErrorsScreen, teacherExportScreen, teacherGroupScreen, teacherStudentScreen } from "./screens/teacher.ts";
import { setAtlasUser } from "./screens/atlas-store.ts";

const SCREENS: Record<string, ScreenDef> = {
  "login": { title: "Вход", auth: "none", bare: true, render: loginScreen },
  "register": { title: "Регистрация", auth: "none", bare: true, render: registerScreen },
  "welcome": { title: "Знакомство", auth: "student", active: "map", render: welcomeScreen },
  "map": { title: "План здания", auth: "student", active: "map", render: mapScreen },
  "chapter/:id": { title: "Глава", auth: "student", active: "map", render: chapterCoverScreen },
  "chapter/:id/orders": { title: "Наряды главы", auth: "student", active: "map", render: chapterOrdersScreen },
  "work-order/:id": { title: "Наряд", auth: "student", active: "map", render: startWoScreen },
  "endless/:chapterId": { title: "Бесконечный тест", auth: "student", active: "map", render: startEndlessScreen },
  "run/:id": { title: "Задание", auth: "student", active: "map", render: runScreen },
  "attestation": { title: "Аттестация: вход по коду", auth: "student", active: "map", render: attestationCodeScreen },
  "exam/:id": { title: "Аттестация", auth: "student", active: "map", render: examScreen },
  "result/:id": { title: "Итог аттестации", auth: "student", active: "map", render: resultScreen },
  "act/:id": { title: "Акт выполненных работ", auth: "any", active: "profile", render: actScreen },
  "profile": { title: "Профиль", auth: "student", active: "profile", render: profileScreen },
  "atlas": { title: "Атлас", auth: "student", active: "atlas", render: (c) => profileScreen({ ...c, params: { tab: "atlas" } }) },
  "t": { title: "Кабинет: таблица", auth: "teacher", active: "cab", render: teacherGroupScreen },
  "t/student/:u": { title: "Кабинет: разбор студента", auth: "teacher", active: "cab", render: teacherStudentScreen },
  "t/student/:u/a/:a": { title: "Кабинет: разбор попытки", auth: "teacher", active: "cab", render: teacherStudentScreen },
  "t/attestation": { title: "Кабинет: аттестация", auth: "teacher", active: "cab", render: teacherAttestScreen },
  "t/errors": { title: "Кабинет: частые ошибки", auth: "teacher", active: "cab", render: teacherErrorsScreen },
  "t/export": { title: "Кабинет: выгрузка", auth: "teacher", active: "cab", render: teacherExportScreen },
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
  const render = async () => {
    const my = ++token;
    leave.forEach((f) => { try { f(); } catch { /* ничего */ } });
    leave = [];
    let me: Me | null = null;
    try { me = (await api.me())?.user ?? null; } catch { me = null; }
    if (my !== token) return;
    const home = !me ? "#/login" : me.role === "student" ? "#/map" : "#/t";
    if (!location.hash || location.hash === "#" || location.hash === "#/") { location.replace(home); return; }
    const m = matchRoute(location.hash);
    const scr = m ? SCREENS[m.key]! : null;
    if (scr && scr.auth !== "none" && !me) { location.replace("#/login"); return; }
    if (scr && (m!.key === "login" || m!.key === "register") && me) { location.replace(home); return; }
    if (scr?.auth === "teacher" && me?.role === "student") { location.replace("#/map"); return; }
    if (scr?.auth === "student" && me && me.role !== "student") { location.replace("#/t"); return; }
    if (me) setAtlasUser(me.login);
    const rank = me?.role === "student" ? Number(sessionStorage.getItem("ksik-rank") ?? 0) || null : null;
    const root = shell({ api, me, active: scr?.active, bare: scr?.bare, rank, onReroute: () => void render() });
    if (!scr || !m) {
      document.title = "Нет такой страницы · Мастерская КСиК";
      root.append(h("div", { class: "page narrow" }, h("h1", {}, "Нет такой страницы"), link("На главную", home, { kind: "primary", iconEnd: "arrow" })));
      return;
    }
    document.title = `${scr.title} · Мастерская КСиК`;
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
