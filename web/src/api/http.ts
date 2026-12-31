// HttpApi — клиент настоящего сервера колледжа (CONTRACT.md §4). Cookie сессии ставит сервер (HttpOnly).
import { ApiError, scopeQuery } from "./types.ts";
import type { Api, CaptchaProof, Challenge, DeletedStudents, ErrorCode, Grade, Me, RegisterBody, Scope, StudentPatch } from "./types.ts";

type Method = "GET" | "POST" | "PUT" | "PATCH";

export class HttpApi implements Api {
  readonly mode = "college" as const;
  private readonly base: string;

  constructor(base = "/api") {
    this.base = base;
  }

  private async req<T>(method: Method, path: string, body?: unknown): Promise<T> {
    let res: globalThis.Response;
    try {
      res = await fetch(this.base + path, {
        method,
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", Accept: "application/json", "X-KSIK": "1" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
    } catch {
      throw new ApiError(0, "network", "Нет связи с сервером. Ответ не потерян — повтори через минуту.");
    }
    const data = res.status === 204 ? {} : await res.json().catch(() => ({}));
    if (!res.ok) {
      const e = (data as { error?: { code?: ErrorCode; message?: string } }).error ?? {};
      const { code: _c, message: _m, ...extra } = e as Record<string, unknown>;
      throw new ApiError(res.status, e.code ?? "internal", e.message ?? `Ошибка ${res.status}`, extra);
    }
    return data as T;
  }

  private q(params: Record<string, string>): string {
    return "?" + new URLSearchParams(params).toString();
  }

  // 4.1
  login(login: string, password: string, proof?: CaptchaProof): Promise<{ user: Me }>;
  login(group: string | null, login: string, password: string): Promise<{ user: Me }>;
  login(a: string | null, b: string, c?: string | CaptchaProof) {
    const [login, password, proof] = c === undefined || typeof c === "object" ? [a ?? "", b, c] : [b, c, undefined]; // §12.1: группа больше не передаётся
    return this.req<{ user: Me }>("POST", "/auth/login", { login, password, proof });
  }
  /** §26: вызов капчи (доказательство работы + вопрос по фото при подозрении) */
  authChallenge(purpose: "login" | "register", login?: string) {
    return this.req<{ challenge: Challenge }>("POST", "/auth/challenge", { purpose, login });
  }
  register(body: RegisterBody) { return this.req<{ user: Me }>("POST", "/auth/register", body); }
  logout() { return this.req<{ ok: true }>("POST", "/auth/logout"); }
  async me() {
    try {
      return await this.req<{ user: Me }>("GET", "/auth/me");
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return null;
      throw e;
    }
  }
  changePassword(oldPassword: string, newPassword: string) { return this.req<{ ok: true }>("POST", "/auth/change-password", { oldPassword, newPassword }); }
  resetInfo(token: string) { return this.req<Awaited<ReturnType<Api["resetInfo"]>>>("POST", "/auth/reset/info", { token }); }
  resetPassword(token: string, newPassword: string) { return this.req<{ user: Me }>("POST", "/auth/reset", { token, newPassword }); }
  // §12
  myProfile() { return this.req<Awaited<ReturnType<Api["myProfile"]>>>("GET", "/me/profile"); }
  lectures() { return this.req<Awaited<ReturnType<Api["lectures"]>>>("GET", "/lectures"); }
  lecture(id: string) { return this.req<Awaited<ReturnType<Api["lecture"]>>>("GET", `/lectures/${encodeURIComponent(id)}`); }
  // 4.2
  chapters() { return this.req<Awaited<ReturnType<Api["chapters"]>>>("GET", "/chapters"); }
  chapter(id: string) { return this.req<Awaited<ReturnType<Api["chapter"]>>>("GET", `/chapters/${encodeURIComponent(id)}`); }
  startWorkOrder(woId: string) { return this.req<Awaited<ReturnType<Api["startWorkOrder"]>>>("POST", `/work-orders/${encodeURIComponent(woId)}/run`); }
  retakeWorkOrder(woId: string) { return this.req<Awaited<ReturnType<Api["retakeWorkOrder"]>>>("POST", `/work-orders/${encodeURIComponent(woId)}/retake`); }
  startEndless(chapterId: string) { return this.req<Awaited<ReturnType<Api["startEndless"]>>>("POST", `/chapters/${encodeURIComponent(chapterId)}/endless`); }
  run(runId: number) { return this.req<Awaited<ReturnType<Api["run"]>>>("GET", `/runs/${runId}`); }
  next(runId: number) { return this.req<Awaited<ReturnType<Api["next"]>>>("POST", `/runs/${runId}/next`); }
  openTask(runId: number, no: number) { return this.req<Awaited<ReturnType<Api["openTask"]>>>("POST", `/runs/${runId}/open`, { no }); }
  saveDraft(attemptId: number, response: Parameters<Api["saveDraft"]>[1]) { return this.req<Awaited<ReturnType<Api["saveDraft"]>>>("PUT", `/attempts/${attemptId}/draft`, { response }); }
  answer(attemptId: number, response: Parameters<Api["answer"]>[1], actions: Parameters<Api["answer"]>[2]) {
    return this.req<Awaited<ReturnType<Api["answer"]>>>("POST", `/attempts/${attemptId}/answer`, { response, actions });
  }
  inspect(attemptId: number, pointId: string) { return this.req<Awaited<ReturnType<Api["inspect"]>>>("POST", `/attempts/${attemptId}/inspect`, { pointId }); }
  locate(attemptId: number, x: number, y: number) { return this.req<Awaited<ReturnType<Api["locate"]>>>("POST", `/attempts/${attemptId}/locate`, { x, y }); }
  events(runId: number, events: Parameters<Api["events"]>[1]) { return this.req<{ ok: true; stored?: number }>("POST", `/runs/${runId}/events`, { events }); }
  // 4.3
  attestationJoin(chapterId: string) { return this.req<Awaited<ReturnType<Api["attestationJoin"]>>>("POST", "/attestation/join", { chapterId }); }
  attestationFinish(id: number) { return this.req<Awaited<ReturnType<Api["attestationFinish"]>>>("POST", `/attestation/${id}/finish`); }
  attestation(id: number) { return this.req<Awaited<ReturnType<Api["attestation"]>>>("GET", `/attestation/${id}`); }
  act(id: number) { return this.req<Awaited<ReturnType<Api["act"]>>>("GET", `/acts/${id}`); }
  // 4.4
  tGroups() { return this.req<Awaited<ReturnType<Api["tGroups"]>>>("GET", "/t/groups"); }
  tGroupTable(g: number | "all", sc: Scope | string) { return this.req<Awaited<ReturnType<Api["tGroupTable"]>>>("GET", `/t/groups/${g}/table` + this.q(scopeQuery(sc))); }
  tOutline() { return this.req<Awaited<ReturnType<Api["tOutline"]>>>("GET", "/t/outline"); }
  tStudent(u: number, sc: Scope | string) { return this.req<Awaited<ReturnType<Api["tStudent"]>>>("GET", `/t/students/${u}` + this.q(scopeQuery(sc))); }
  tAttempt(a: number) { return this.req<Awaited<ReturnType<Api["tAttempt"]>>>("GET", `/t/attempts/${a}`); }
  tFrequentErrors(g: number | "all", sc: Scope | string) { return this.req<Awaited<ReturnType<Api["tFrequentErrors"]>>>("GET", `/t/groups/${g}/frequent-errors` + this.q(scopeQuery(sc))); }
  tExportUrl(g: number | "all", sc: Scope | string, kind: "grades" | "attempts" | "xlsx", ids?: number[]) {
    if (kind === "xlsx") return `${this.base}/t/groups/${g}/export.xlsx` + (ids?.length ? this.q({ ids: ids.join(",") }) : "");
    return `${this.base}/t/groups/${g}/export.csv` + this.q(ids?.length ? { ...scopeQuery(sc), kind, ids: ids.join(",") } : { ...scopeQuery(sc), kind });
  }
  tDeleteStudents(ids: number[]) { return this.req<{ deleted: number; trash?: boolean; keepDays?: number }>("POST", "/t/students/delete", { ids }); }
  tDeletedStudents(group: number | "all") { return this.req<DeletedStudents>("GET", `/t/groups/${group}/deleted-students`); }
  tRestoreStudents(ids: number[]) { return this.req<{ restored: number }>("POST", "/t/students/restore", { ids }); }
  tPurgeStudents(ids: number[], confirm: string) { return this.req<{ purged: number }>("POST", "/t/students/purge", { ids, confirm }); }
  tBlockStudents(ids: number[], blocked: boolean) { return this.req<{ updated: number; sessionsClosed?: number }>("POST", "/t/students/block", { ids, blocked }); }
  tCreateGroup(name: string) { return this.req<{ group: { id: number; name: string } }>("POST", "/t/groups", { name }); }
  tResetPassword(u: number) { return this.req<Awaited<ReturnType<Api["tResetPassword"]>>>("POST", `/t/students/${u}/reset-password`); }
  tResetLink(u: number) { return this.req<Awaited<ReturnType<Api["tResetLink"]>>>("POST", `/t/students/${u}/reset-link`); }
  tSecurityLog(group: number | "all", days = 7) { return this.req<Awaited<ReturnType<Api["tSecurityLog"]>>>("GET", `/t/security-log${this.q({ group: String(group), days: String(days) })}`); }
  tActCheck(code: string) { return this.req<Awaited<ReturnType<Api["tActCheck"]>>>("GET", `/t/acts/check/${encodeURIComponent(code)}`); }
  tSetOral(u: number, chapterId: string, body: { points: number | null; noAnswer?: boolean; comment?: string }) {
    return this.req<Awaited<ReturnType<Api["tSetOral"]>>>("PUT", `/t/students/${u}/oral`, { chapterId, ...body });
  }
  tResetRun(runId: number) { return this.req<{ ok: true }>("POST", `/t/runs/${runId}/reset`); }
  tReopen(woId: string, target: ({ ids: number[] } | { groupId: number }) & { reason?: string }) { return this.req<Awaited<ReturnType<Api["tReopen"]>>>("POST", `/t/work-orders/${encodeURIComponent(woId)}/reopen`, target); }
  tReopenLog(group: number | "all", chapterId: string) { return this.req<Awaited<ReturnType<Api["tReopenLog"]>>>("GET", `/t/groups/${group}/reopen-log` + this.q({ chapter: chapterId })); }
  tCoincidences(group: number | "all", chapterId: string) { return this.req<Awaited<ReturnType<Api["tCoincidences"]>>>("GET", `/t/groups/${group}/coincidences` + this.q({ chapter: chapterId })); }
  tSetVariant(u: number, chapterId: string, variant: number) { return this.req<{ ok: true }>("PUT", `/t/students/${u}/variant`, { chapterId, variant }); }
  tTimeLimits(group: number | "all", chapterId: string) { return this.req<Awaited<ReturnType<Api["tTimeLimits"]>>>("GET", "/t/time-limits" + this.q({ group: String(group), chapter: chapterId })); }
  tSetTimeLimits(group: number | "all", chapterId: string, limits: Parameters<Api["tSetTimeLimits"]>[2]) { return this.req<Awaited<ReturnType<Api["tSetTimeLimits"]>>>("PUT", "/t/time-limits", { group, chapter: chapterId, limits }); }
  tSchedule(group: number | "all", chapterId: string) { return this.req<Awaited<ReturnType<Api["tSchedule"]>>>("GET", "/t/schedule" + this.q({ group: String(group), chapter: chapterId })); }
  tSetSchedule(group: number | "all", chapterId: string, rows: Parameters<Api["tSetSchedule"]>[2], retakes?: number | null) {
    return this.req<Awaited<ReturnType<Api["tSetSchedule"]>>>("PUT", "/t/schedule", retakes === undefined ? { group, chapter: chapterId, rows } : { group, chapter: chapterId, rows, retakes });
  }
  tUpdateStudent(u: number, patch: StudentPatch) { return this.req<Awaited<ReturnType<Api["tUpdateStudent"]>>>("PATCH", `/t/students/${u}`, patch); }
  tSetPassword(u: number, password: string) { return this.req<Awaited<ReturnType<Api["tSetPassword"]>>>("POST", `/t/students/${u}/password`, { password }); }
  tStudentProfile(u: number) { return this.req<Awaited<ReturnType<Api["tStudentProfile"]>>>("GET", `/t/students/${u}/profile`); }
  tSetGrade(u: number, chapterId: string, grade: Grade | null, comment?: string) {
    return this.req<Awaited<ReturnType<Api["tSetGrade"]>>>("PATCH", `/t/students/${u}/grades`, { chapterId, grade, comment });
  }
  tAddStudents(g: number, students: Parameters<Api["tAddStudents"]>[1]) { return this.req<Awaited<ReturnType<Api["tAddStudents"]>>>("POST", `/t/groups/${g}/students`, { students }); }
}
