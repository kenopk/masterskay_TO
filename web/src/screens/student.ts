// Студент: 02 план «Сервисный центр ОИТ», 03a обложка главы, 03 наряды главы, 12 профиль и атлас, источники фото.
import type { ChapterCard, ChapterDetail, WorkOrderCard } from "../api/types.ts";
import { ApiError } from "../api/types.ts";
import { badge, btn, field, h, icon, link, modal, pad3, segments, toast } from "../ui/dom.ts";
import { rankOf, prefControls } from "../ui/shell.ts";
import { posterDigits, creditLine, CUTOUT_CREDITS } from "../ui/poster.ts";
import { fmtDate, shortName } from "../core/text.ts";
import { crumbs } from "./ctx.ts";
import type { Ctx } from "./ctx.ts";
import { atlas, categoryOf, ATLAS_CATS } from "./atlas-store.ts";

const allWo = (ch: ChapterDetail) => ch.sections.flatMap((s) => s.workOrders);
export function rememberRank(chs: ChapterDetail[]): number {
  const closed = chs.flatMap(allWo).filter((w) => w.status === "closed").length;
  const r = rankOf(closed).rank;
  sessionStorage.setItem("ksik-rank", String(r));
  return r;
}
function nextWo(ch: ChapterDetail): WorkOrderCard | null {
  const ws = allWo(ch).filter((w) => w.taskCount > 0);
  return ws.find((w) => w.status === "in_progress") ?? ws.find((w) => w.status === "not_started") ?? null;
}
function woSegs(ch: ChapterDetail): HTMLElement {
  const ws = allWo(ch);
  return segments(ws.map((w) => (w.status === "closed" ? "done" : w.status === "in_progress" ? "current" : "todo")), `Закрыто нарядов: ${ws.filter((w) => w.status === "closed").length} из ${ws.length}`);
}
const roomCode = (no: number) => `U${no}`;

// ======================= 02 план =======================
export async function mapScreen(c: Ctx): Promise<void> {
  const { chapters } = await c.api.chapters();
  const open = chapters.filter((x) => x.state === "open");
  const details = await Promise.all(open.map((x) => c.api.chapter(x.id).then((r) => r.chapter)));
  const rank = rememberRank(details);
  const closed = details.flatMap(allWo).filter((w) => w.status === "closed").length;
  const rk = rankOf(closed);
  const first = details[0];
  const nw = first ? nextWo(first) : null;
  const me = c.me!;

  const left = h("aside", { class: "map-left" },
    h("p", { class: "caps" }, "Стажёр сервисного центра"), h("h1", { class: "name" }, shortName(me.name)),
    h("p", { class: "mono muted" }, `группа ${me.group?.name ?? "—"}${first?.variant ? ` · вариант ${pad3(first.variant)}` : ""}`),
    h("hr"),
    h("p", { class: "caps" }, "Разряд"),
    h("div", { class: "rank" }, h("span", { class: "rank-n" }, String(rank)), h("div", {}, h("strong", {}, "разряд"), h("span", {}, rk.toNext ? `до ${rank + 1}-го: ${rk.toNext} ${rk.toNext === 1 ? "наряд" : rk.toNext < 5 ? "наряда" : "нарядов"}` : "высший"))),
    h("div", { class: "rank-bars", role: "img", "aria-label": `Разряд ${rank} из 7` }, ["Ста.", "2", "3", "4", "5", "6", "Мас."].map((l, i) => h("span", { class: `rb ${i + 1 < rank ? "done" : i + 1 === rank ? "cur" : ""}` }, h("i", {}), h("small", {}, l)))),
    h("p", { class: "muted small" }, "Игровая аналогия, не квалификация."),
    h("hr"),
    h("p", { class: "caps" }, "Что дальше"),
    nw && first ? h("div", { class: "next-card" },
      h("p", { class: "mono small" }, `${roomCode(first.no)} · НАРЯД ${nw.no} · ЗАДАНИЕ ${Math.min(nw.correct + 1, nw.taskCount)} ИЗ ${nw.taskCount}`),
      h("h2", {}, nw.title), h("p", { class: "muted" }, `Клиент: ${nw.client}`),
      link(nw.status === "in_progress" ? "Продолжить" : "Начать", `#/work-order/${nw.id}`, { kind: "primary", iconEnd: "arrow", cls: "wide" }))
      : first ? h("div", { class: "next-card" }, h("h2", {}, first.attestation.available ? "Все наряды закрыты" : "Наряды готовятся"),
        first.attestation.available ? link("К аттестации", `#/attestation?chapter=${first.id}`, { kind: "primary", iconEnd: "arrow", cls: "wide" }) : null) : null,
    h("hr", { class: "hide-s" }),
    h("div", { class: "legend hide-s" }, h("p", { class: "caps" }, "Обозначения"),
      h("div", { class: "legend-grid" },
        h("div", {}, badge("in_progress"), h("small", {}, "Глава в работе")), h("div", {}, badge("locked"), h("small", {}, "Закрыто: нужен допуск")),
        h("div", {}, badge("admitted"), h("small", {}, "Допуск получен")), h("div", {}, badge("soon"), h("small", {}, "Скоро: ведёт другой")))));

  const byNo = new Map(chapters.map((x) => [x.no, x]));
  const det = new Map(details.map((d) => [d.no, d]));
  const room = (no: number, cls: string) => {
    const ch = byNo.get(no);
    if (!ch) return h("div", { class: `room ${cls} empty` });
    const d = det.get(no);
    const st = ch.completedAt ? "admitted" : ch.state === "open" ? "open" : ch.state;
    const inner = [
      h("p", { class: "mono room-code" }, `${roomCode(no)} · ГЛАВА ${no}`, st === "soon" ? h("span", { class: "tag-soon" }, "СКОРО") : null),
      h("h3", {}, ch.title),
      ch.room ? h("p", { class: "room-sub" }, ch.room) : null,
      d ? h("div", { class: "room-prog" }, h("span", { class: "big-pct" }, `${ch.progressPct} %`),
        h("span", {}, `${allWo(d).filter((w) => w.status === "closed").length} из ${allWo(d).length} нарядов`, h("br"), "закрыто на 100 %"), woSegs(d),
        h("p", { class: "mono small" }, ch.completedAt ? `допуск получен ${fmtDate(ch.completedAt)}` : `аттестация: после ${allWo(d).length} из ${allWo(d).length} · допуск от 80 %`)) : null,
      st === "locked" ? h("p", { class: "room-lock" }, icon("lock"), h("span", { class: "caps" }, "Закрыто"), h("span", {}, ` откроется после допуска по главе ${no - 1}`)) : null,
      st === "soon" && cls.includes("big") ? h("p", { class: "room-lock" }, icon("clock"), "ведёт другой преподаватель") : null,
    ];
    const label = `Глава ${no}. ${ch.title}. ${st === "open" ? `В работе, ${ch.progressPct} %` : st === "admitted" ? "Допуск получен" : st === "locked" ? "Закрыто" : "Скоро"}`;
    return ch.state === "open" ? h("a", { class: `room ${cls} st-${st}`, href: `#/chapter/${ch.id}`, "aria-label": label }, inner)
      : h("div", { class: `room ${cls} st-${st}`, "aria-label": label, role: "group" }, inner);
  };
  const plan = h("section", { class: "plan", "aria-label": "План здания" },
    h("div", { class: "plan-cols mono", "aria-hidden": "true" }, [..."ABCDEFGHIJKL"].map((l) => h("span", {}, l))),
    h("div", { class: "plan-rows mono", "aria-hidden": "true" }, ["01", "02", "03", "04", "05", "06"].map((l) => h("span", {}, l))),
    h("div", { class: "plan-grid" },
      room(1, "r1 big"), room(2, "r2 big"), room(3, "r3 big"), room(4, "r4"), room(5, "r5"),
      h("div", { class: "corridor mono" }, h("span", {}, icon("arrow"), " ВХОД"), h("span", { class: "hide-s" }, "КОРИДОР · ГЛАВЫ 4–11 ВЕДЁТ ДРУГОЙ ПРЕПОДАВАТЕЛЬ")),
      ...[6, 7, 8, 9, 10, 11].map((n) => room(n, `r${n}`))));
  c.root.className = "page map";
  c.root.append(left, h("div", { class: "map-right" },
    h("p", { class: "caps" }, "План здания · главы курса"),
    h("div", { class: "title-row" }, h("h1", {}, "Сервисный центр ОИТ"), h("p", { class: "mono muted" }, "ваши главы 1–3 · главы 4–11 скоро")),
    plan,
    nw ? link(`Продолжить наряд ${nw.no}`, `#/work-order/${nw.id}`, { kind: "primary", iconEnd: "arrow", cls: "wide show-s" }) : null));
}

// ======================= 03a обложка главы =======================
export async function chapterCoverScreen(c: Ctx): Promise<void> {
  const { chapter: ch } = await c.api.chapter(c.params.id!);
  rememberRank([ch]);
  c.title(`Глава ${ch.no}. ${ch.title}`);
  const ws = allWo(ch);
  const nw = nextWo(ch);
  const closed = ws.filter((w) => w.status === "closed").length;
  const desc = `Участки: ${ch.sections.map((s) => s.title).join(", ")}. ${ws.length} ${ws.length === 1 ? "наряд-заявка" : "нарядов-заявок"}, потом аттестация на паре.`;
  c.root.className = "page poster-page cover";
  c.root.append(
    h("div", { class: "cover-text" },
      crumbs([["План", "#/map"], [roomCode(ch.no), null], [`Глава ${ch.no}`, null], [ch.room, null]]),
      h("h1", { class: "cover-title" }, ch.title),
      h("p", { class: "lead" }, desc),
      h("div", { class: "row" },
        nw ? link(`${nw.status === "in_progress" ? "Продолжить" : "Начать"} наряд ${nw.no}`, `#/work-order/${nw.id}`, { kind: "primary", iconEnd: "arrow" }) : null,
        link("Все наряды", `#/chapter/${ch.id}/orders`, { kind: "secondary", icon: "menu" })),
      h("div", { class: "cover-meta mono" },
        h("p", {}, `${ws.length} НАРЯДОВ · ${closed} ИЗ ${ws.length} ЗАКРЫТО`), h("p", {}, "АТТЕСТАЦИЯ ПО КОДУ · ДОПУСК ОТ 80 %"), h("p", {}, `${ch.pk.join(", ")} · ПМ.03`)),
      creditLine(CUTOUT_CREDITS.dimm)),
    posterDigits({ text: String(ch.no).padStart(2, "0"), img: { src: "public/img/cutout-dimm-up.png", alt: "", cls: "cut-dimm" }, label: `Глава ${String(ch.no).padStart(2, "0")}`, cls: "cover-digits" }));
}

// ======================= 03 наряды главы =======================
export async function chapterOrdersScreen(c: Ctx): Promise<void> {
  const { chapter: ch } = await c.api.chapter(c.params.id!);
  rememberRank([ch]);
  c.title(`Наряды главы ${ch.no}`);
  const ws = allWo(ch);
  const closed = ws.filter((w) => w.status === "closed").length;
  const v = ch.variant ? pad3(ch.variant) : "—";
  const att = ch.attestation;
  const attCard = h("aside", { class: "att-card" },
    h("p", { class: "caps" }, "Аттестация главы"),
    ch.completedAt ? [h("strong", {}, `Допуск получен ${fmtDate(ch.completedAt)}`), h("p", { class: "muted small" }, `Результат ${att.scorePct ?? "—"} %.`),
      att.actId ? link("Акт главы", `#/act/${att.actId}`, { kind: "primary", icon: "print", cls: "wide" }) : null]
      : att.available ? [h("strong", {}, "Открыта: все наряды закрыты"), h("p", { class: "muted small" }, "Запуск на паре по коду преподавателя."), link("Ввести код аттестации", `#/attestation?chapter=${ch.id}`, { kind: "primary", iconEnd: "arrow", cls: "wide" })]
      : [h("strong", {}, `Откроется после ${ws.length} из ${ws.length}`), h("p", { class: "muted small" }, "Запуск на паре по коду преподавателя."),
        c.api.mode === "demo" ? link("Демо: попробовать по коду", `#/attestation?chapter=${ch.id}`, { kind: "secondary", icon: "key", cls: "wide" }) : btn("Аттестация закрыта", { icon: "lock", disabled: true, cls: "wide" })]);
  const head = h("header", { class: "ch-head" },
    h("div", {},
      crumbs([["План", "#/map"], [roomCode(ch.no), `#/chapter/${ch.id}`], [`Глава ${ch.no}`, null], [ch.room, null]]),
      h("h1", { class: "display" }, ch.title),
      h("p", { class: "mono" }, `${ch.pk.join(", ")} · ${ws.length} нарядов · аттестация по коду · допуск от 80 %`),
      woSegs(ch)),
    h("div", { class: "ch-digits", "aria-hidden": "true" }, String(ch.no).padStart(2, "0")),
    attCard);
  const cards: HTMLElement[] = [];
  for (const s of ch.sections) {
    if (!s.workOrders.length) {
      cards.push(h("article", { class: "wo st-soon" },
        h("p", { class: "wo-top mono" }, h("span", {}, `НАРЯД ${s.no}`)), h("h2", {}, s.title), h("p", { class: "muted" }, "Участок главы"),
        h("div", { class: "stamp" }, h("span", {}, h("small", {}, "ЗАДАНИЙ"), "—"), h("span", {}, h("small", {}, "ПК"), ch.pk[0]?.replace("ПК ", "") ?? "—"), h("span", {}, h("small", {}, "ВАРИАНТ"), "—")),
        h("div", { class: "wo-foot" }, badge("soon"), h("span", { class: "muted small" }, "наряд готовится"))));
      continue;
    }
    for (const w of s.workOrders) cards.push(woCard(w, ch, v));
  }
  c.root.className = "page orders";
  c.root.append(head,
    h("div", { class: "orders-bar" }, h("p", { class: "caps" }, "Наряды главы · заявки клиентов"),
      h("p", { class: "muted" }, "Наряд закрывается на 100 %. Ошибка не страшна: задание вернётся в другом варианте. ", h("strong", {}, `${closed} из ${ws.length} закрыто · ${ch.progressPct} %`))),
    h("div", { class: "wo-grid" }, cards),
    h("p", { class: "row end" }, link("Бесконечный тест главы", `#/endless/${ch.id}`, { kind: "secondary", icon: "returns" })));
}

function woCard(w: WorkOrderCard, ch: ChapterDetail, v: string): HTMLElement {
  const st = w.status;
  const segs = st === "in_progress" ? segments(Array.from({ length: w.total }, (_, i) => (i < w.correct ? "done" : i < w.correct + w.returns ? "ret" : "todo")), `Верно ${w.correct} из ${w.total}`) : null;
  return h("a", { class: `wo st-${st}`, href: `#/work-order/${w.id}`, "aria-label": `Наряд ${w.no} «${w.title}», ${st === "closed" ? "закрыт" : st === "in_progress" ? "в работе" : "не начат"}` },
    h("p", { class: "wo-top mono" }, h("span", {}, `НАРЯД ${w.no}`), h("span", {}, w.types.join(" · "))),
    h("h2", {}, w.title), h("p", { class: "wo-client" }, w.client), h("p", { class: "wo-req" }, `«${w.request}»`),
    h("div", { class: "stamp" }, h("span", {}, h("small", {}, "ЗАДАНИЙ"), String(w.taskCount)), h("span", {}, h("small", {}, "ПК"), ch.pk[0]?.replace("ПК ", "") ?? "—"), h("span", {}, h("small", {}, "ВАРИАНТ"), v)),
    st === "in_progress" ? h("div", { class: "wo-prog" }, segs, h("p", { class: "mono small row between" }, h("span", {}, `верно ${w.correct} из ${w.total}${w.returns ? ` · вернётся: ${w.returns}` : ""}`), h("strong", {}, "В РАБОТЕ"))) :
      h("div", { class: "wo-foot" }, st === "closed" ? badge("closed") : badge("not_started"),
        h("span", { class: "mono small" }, st === "closed" ? `100 % · с первой ${w.firstTryPct ?? "—"} %${w.closedAt ? ` · ${fmtDate(w.closedAt)}` : ""}` : `0 из ${w.taskCount}`)));
}

// ======================= 12 профиль и атлас =======================
export async function profileScreen(c: Ctx): Promise<void> {
  const me = c.me!;
  const { chapters } = await c.api.chapters();
  const open = chapters.filter((x) => x.state === "open");
  const details = await Promise.all(open.map((x) => c.api.chapter(x.id).then((r) => r.chapter)));
  const rank = rememberRank(details);
  const ws = details.flatMap(allWo);
  const closedWs = ws.filter((w) => w.status === "closed");
  const ft = closedWs.filter((w) => w.firstTryPct != null);
  const ftAvg = ft.length ? Math.round(ft.reduce((s, w) => s + (w.firstTryPct ?? 0), 0) / ft.length) : null;
  const cards = atlas(me.login);
  const rk = rankOf(closedWs.length);
  const left = h("aside", { class: "map-left" },
    h("p", { class: "caps" }, "Паспорт стажёра"), h("h1", { class: "name" }, shortName(me.name)),
    h("p", { class: "mono muted" }, `${me.login} · группа ${me.group?.name ?? "—"}`), h("hr"),
    h("p", { class: "caps" }, "Разряд"),
    h("div", { class: "rank" }, h("span", { class: "rank-n" }, String(rank)), h("div", {}, h("strong", {}, "разряд"), h("span", {}, rk.toNext ? `до ${rank + 1}-го: ${rk.toNext}` : "высший"))),
    h("p", { class: "muted small" }, "Игровая аналогия, не квалификация."), h("hr"),
    h("dl", { class: "stats" },
      h("div", {}, h("dt", {}, "Нарядов закрыто"), h("dd", {}, String(closedWs.length))),
      h("div", {}, h("dt", {}, "С первой попытки"), h("dd", {}, ftAvg == null ? "—" : `${ftAvg} %`)),
      h("div", {}, h("dt", {}, "Атлас"), h("dd", {}, String(cards.length))),
      h("div", {}, h("dt", {}, "Глав пройдено"), h("dd", {}, String(chapters.filter((x) => x.completedAt).length)))),
    h("hr"), h("p", { class: "caps" }, "Настройки"),
    btn("Сменить пароль", { icon: "key", iconEnd: "arrow", cls: "wide row-btn", onclick: () => void changePassword(c) }),
    prefControls(c.rerender));

  const filt = c.query.get("cat") ?? "Все";
  const shown = cards.filter((k) => filt === "Все" || categoryOf(k.photo.caption) === filt);
  const missing = ATLAS_CATS.filter((cat) => !cards.some((k) => categoryOf(k.photo.caption) === cat)).slice(0, Math.max(0, 8 - shown.length));
  const base = c.params.tab === "atlas" ? "#/atlas" : "#/profile";
  const atlasSec = h("section", { class: "atlas", id: "atlas", "aria-labelledby": "atlas-h" },
    h("p", { class: "caps" }, "Атлас · коллекция реальных объектов"),
    h("div", { class: "title-row" }, h("h2", { id: "atlas-h", class: "display-s" }, "Атлас ", h("span", { class: "muted-strong" }, `${cards.length} ${cards.length === 1 ? "карточка" : "карточек"}`)),
      h("div", { class: "filters", role: "group", "aria-label": "Фильтр атласа" }, ["Все", ...ATLAS_CATS].map((cat) => h("a", { href: `${base}?cat=${encodeURIComponent(cat)}`, class: `fchip ${cat === filt ? "on" : ""}`, "aria-current": cat === filt ? "true" : false }, cat)))),
    h("div", { class: "atlas-grid" },
      shown.map((k) => h("article", { class: "acard" }, h("img", { src: k.photo.src, alt: k.photo.caption, loading: "lazy" }),
        h("h3", {}, k.photo.caption), h("p", { class: "muted small" }, `встретился: ${k.context || "задание"}`), h("p", { class: "mono tiny muted" }, `${k.photo.credit.author}, ${k.photo.credit.license}`))),
      missing.map((cat) => h("article", { class: "acard locked" }, h("div", { class: "lock-ph" }, icon("lock"), h("span", { class: "caps" }, cat)), h("p", { class: "muted small" }, "Откроется в нарядах")))),
    cards.length ? null : h("p", { class: "muted" }, "Карточки появляются, когда в задании встречается новое фото."));
  const acts = details.map((d) => ({ d, a: d.attestation }));
  const actSec = h("section", { class: "acts" }, h("p", { class: "caps" }, "История актов"),
    h("table", { class: "tbl acts-tbl" }, h("caption", { class: "sr-only" }, "Акты по главам"),
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Акт"), h("th", { scope: "col" }, "Глава"), h("th", { scope: "col" }, "Результат"), h("th", { scope: "col" }, "Состояние"), h("th", { scope: "col" }, "Дата"))),
      h("tbody", {}, acts.map(({ d, a }) => h("tr", {},
        h("td", { class: "mono" }, a.actId ? h("a", { href: `#/act/${a.actId}` }, "Открыть акт") : "—"),
        h("td", {}, `Глава ${d.no} · ${d.title}`), h("td", { class: "mono" }, a.scorePct != null ? `${a.scorePct} %` : "—"),
        h("td", {}, d.completedAt ? "допуск получен" : a.passed === false ? "нет допуска" : "после аттестации"),
        h("td", { class: "mono" }, fmtDate(d.completedAt)))),
        chapters.filter((x) => x.state !== "open").slice(0, 1).map((x: ChapterCard) => h("tr", {}, h("td", {}, "—"), h("td", {}, `Глава ${x.no} · ${x.title}`), h("td", {}, "—"), h("td", {}, "после аттестации"), h("td", {}, "—"))))));
  c.root.className = "page profile";
  c.root.append(left, h("div", { class: "profile-right" }, atlasSec, actSec));
  if (c.params.tab === "atlas") requestAnimationFrame(() => document.getElementById("atlas")?.scrollIntoView());
}

async function changePassword(c: Ctx) {
  const old = h("input", { type: "password", autocomplete: "current-password" }) as HTMLInputElement;
  const n1 = h("input", { type: "password", autocomplete: "new-password", minlength: 8 }) as HTMLInputElement;
  const n2 = h("input", { type: "password", autocomplete: "new-password", minlength: 8 }) as HTMLInputElement;
  const v = await modal({ title: "Сменить пароль", body: h("div", { class: "form-stack" }, field("Старый пароль", old), field("Новый пароль", n1, "не короче 8 символов"), field("Новый пароль ещё раз", n2)),
    actions: [{ label: "Отмена", value: "cancel" }, { label: "Сменить", value: "ok", kind: "primary" }] });
  if (v !== "ok") return;
  if (n1.value.length < 8 || n1.value !== n2.value) { toast("Новый пароль: не короче 8 символов и оба раза одинаково.", "error"); return; }
  try { await c.api.changePassword(old.value, n1.value); toast("Пароль сменён."); }
  catch (e) { toast(e instanceof ApiError ? e.message : "Не удалось сменить пароль", "error"); }
}

// ======================= источники фото, доступность =======================
export async function creditsScreen(c: Ctx): Promise<void> {
  const items = new Map<string, { caption: string; credit: { title: string; author: string; license: string; licenseUrl: string; sourceUrl: string } }>();
  const bank = (c.api as { bank?: () => Promise<{ photos: Record<string, { caption: string; credit: { title: string; author: string; license: string; licenseUrl: string; sourceUrl: string } }> }> }).bank;
  if (bank) for (const [id, p] of Object.entries((await bank.call(c.api)).photos)) items.set(id, p);
  if (c.me) for (const k of atlas(c.me.login)) items.set(k.photo.id, { caption: k.photo.caption, credit: k.photo.credit });
  items.set("cut-dimm", { caption: "Вырезка для обложки главы (декор)", credit: CUTOUT_CREDITS.dimm });
  items.set("cut-m2", { caption: "Вырезка для итога аттестации (декор)", credit: CUTOUT_CREDITS.m2 });
  c.root.className = "page narrow";
  c.root.append(h("h1", {}, "Источники фото"),
    h("p", { class: "lead" }, "В заданиях — только настоящие фото со свободными лицензиями (CC0, CC BY, CC BY-SA). Цветокоррекции и фильтров на фото заданий нет."),
    h("table", { class: "tbl" }, h("caption", { class: "sr-only" }, "Фото и лицензии"),
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Что на фото"), h("th", { scope: "col" }, "Автор"), h("th", { scope: "col" }, "Лицензия"), h("th", { scope: "col" }, "Источник"))),
      h("tbody", {}, [...items.values()].map((p) => h("tr", {}, h("td", {}, p.caption), h("td", {}, p.credit.author),
        h("td", {}, h("a", { href: p.credit.licenseUrl, rel: "license noopener", target: "_blank" }, p.credit.license)),
        h("td", {}, h("a", { href: p.credit.sourceUrl, rel: "noopener", target: "_blank" }, "Wikimedia Commons")))))),
    h("p", { class: "muted small" }, "Логотип — СПб ГБПОУ «Петровский колледж». Шрифты: Golos Text и JetBrains Mono (SIL OFL 1.1), Evolventa (LPPL 1.3c / GPLv2)."));
}

export function accessibilityScreen(c: Ctx): void {
  c.root.className = "page narrow";
  c.root.append(h("h1", {}, "Доступность"),
    h("ul", { class: "prose" },
      h("li", {}, "Всё управляется с клавиатуры: Tab — по элементам, на фото — стрелки двигают прицел, Enter или пробел ставит отметку, плюс и минус меняют масштаб, 0 — вписать."),
      h("li", {}, "«Крупный текст» увеличивает шрифт на 25 %, «Анимация: выкл» останавливает движение (учитывается и системная настройка «уменьшить движение»)."),
      h("li", {}, "Бегущая строка останавливается кнопкой «Пауза»."),
      h("li", {}, "Состояния показаны цветом, формой и словом — не только цветом. Контраст текста — не ниже 4,5:1 (WCAG 2.2 AA)."),
      h("li", {}, "Нужно больше времени на аттестации по медицинским причинам — скажи преподавателю до начала.")),
    prefControls(c.rerender));
}
