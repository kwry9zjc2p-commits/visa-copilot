"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { CreateDossierFromRun } from "../../../components/CreateDossierFromRun";
import { Loader } from "../../../components/Loader";
import { RunResult } from "../../../components/RunResult";
import { ErrorState, Icon, StatusBadge } from "../../../components/ui";
import { useLocale } from "../../../context/LocaleContext";
import { useToast } from "../../../context/ToastContext";
import {
  api,
  post,
  questionVisible,
  type Answers,
  type AutomationDetail,
  type Catalog,
  type DocumentSummary,
  type Frequency,
  type Question,
  type Run,
  type Trigger,
  type TriggerMode,
} from "../../../lib/automations";
import { errorKeyForResult } from "../../../lib/errors";
import { sampleFor } from "../../../lib/samples";

type Translate = (key: string, vars?: Record<string, string | number>) => string;

function Section({ id, title, intro, children, muted }: { id: string; title: string; intro?: string; children: React.ReactNode; muted?: boolean }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className={`card space-y-4 ${muted ? "bg-slate-50" : ""}`}>
      <div className="space-y-1">
        <h2 id={`${id}-title`} className="text-lg font-semibold text-slate-950">{title}</h2>
        {intro && <p className="text-sm leading-relaxed text-slate-600">{intro}</p>}
      </div>
      {children}
    </section>
  );
}

/** Makes a test (preview only) and a real run impossible to confuse; text, icon and colour all differ. */
function RunKindBadge({ kind }: { kind: "test" | "live" }) {
  const { t } = useLocale();
  return kind === "test" ? (
    <span className="badge bg-sky-100 text-sky-900"><Icon name="info" className="h-3.5 w-3.5" />{t("history.kind.test")}</span>
  ) : (
    <span className="badge bg-indigo-100 text-indigo-900"><Icon name="play" className="h-3.5 w-3.5" />{t("history.kind.live")}</span>
  );
}

/* ------------------------------------------------------------------ Questions */
function QuestionField({ question, answers, setAnswer, error, documents, disabled, t }: {
  question: Question;
  answers: Answers;
  setAnswer: (id: string, value: string | string[]) => void;
  error?: string;
  documents: DocumentSummary[];
  disabled: boolean;
  t: Translate;
}) {
  const id = `q-${question.id}`;
  const hintId = question.hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  const value = answers[question.id];
  const optional = !question.required && <span className="font-normal text-slate-500"> ({t("common.optional")})</span>;

  if (question.type === "choice" || question.type === "multi") {
    const multi = question.type === "multi";
    const selected = multi ? (Array.isArray(value) ? value : []) : value;
    return (
      <fieldset aria-describedby={describedBy} aria-invalid={Boolean(error)} className="space-y-2">
        <legend className="field-label">{question.label}{optional}</legend>
        {question.hint && <p id={hintId} className="field-hint">{question.hint}</p>}
        <div className="grid gap-2 sm:grid-cols-2">
          {question.options?.map((option) => {
            const checked = multi ? (selected as string[]).includes(option.value) : selected === option.value;
            return (
              <label key={option.value} className={`flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border px-3 py-2.5 text-sm ${checked ? "border-blue-700 bg-blue-50" : "border-slate-300 bg-white"} ${disabled ? "cursor-not-allowed opacity-70" : ""}`}>
                <input
                  type={multi ? "checkbox" : "radio"}
                  name={id}
                  value={option.value}
                  checked={checked}
                  disabled={disabled}
                  onChange={() => {
                    if (multi) {
                      const list = selected as string[];
                      setAnswer(question.id, checked ? list.filter((v) => v !== option.value) : [...list, option.value]);
                    } else setAnswer(question.id, option.value);
                  }}
                  className="mt-0.5 h-4 w-4 accent-blue-700"
                />
                <span className="text-slate-900">{option.label}</span>
              </label>
            );
          })}
        </div>
        {error && <p id={errorId} className="field-error">{error}</p>}
      </fieldset>
    );
  }

  if (question.type === "document") {
    return (
      <div className="space-y-1.5">
        <label htmlFor={id} className="field-label">{question.label}{optional}</label>
        {question.hint && <p id={hintId} className="field-hint">{question.hint}</p>}
        {documents.length === 0 ? (
          <p className="alert-warning text-sm">{t("questions.document.none")} <Link href="/documents" className="link">{t("nav.documents")}</Link></p>
        ) : (
          <select id={id} className="input" value={typeof value === "string" ? value : ""} disabled={disabled} aria-invalid={Boolean(error)} aria-describedby={describedBy} onChange={(e) => setAnswer(question.id, e.target.value)}>
            <option value="">{t("questions.document.placeholder")}</option>
            {documents.map((doc) => <option key={doc.id} value={doc.id}>{doc.filename}</option>)}
          </select>
        )}
        {error && <p id={errorId} className="field-error">{error}</p>}
      </div>
    );
  }

  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="field-label">{question.label}{optional}</label>
      {question.hint && <p id={hintId} className="field-hint">{question.hint}</p>}
      <textarea id={id} rows={3} className="input" dir="auto" maxLength={question.max_length} value={typeof value === "string" ? value : ""} disabled={disabled} aria-invalid={Boolean(error)} aria-describedby={describedBy} onChange={(e) => setAnswer(question.id, e.target.value)} />
      {error && <p id={errorId} className="field-error">{error}</p>}
    </div>
  );
}

function QuestionsForm({ automation, onSaved, t, locale }: { automation: AutomationDetail; onSaved: (a: AutomationDetail) => void; t: Translate; locale: "fr" | "en" | "ar" }) {
  const { showToast } = useToast();
  const [answers, setAnswers] = useState<Answers>(automation.answers);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const locked = automation.status === "active";
  const needsDocs = automation.questions.some((q) => q.type === "document");

  useEffect(() => {
    if (!needsDocs) return;
    api<DocumentSummary[]>("/api/documents/").then((r) => { if (r.ok) setDocuments(r.data); });
  }, [needsDocs]);

  function setAnswer(id: string, value: string | string[]) {
    setAnswers((current) => ({ ...current, [id]: value }));
    setErrors((current) => { const next = { ...current }; delete next[id]; return next; });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const visible = automation.questions.filter((q) => questionVisible(q, answers));
    const nextErrors: Record<string, string> = {};
    for (const q of visible) {
      const v = answers[q.id];
      const empty = v === undefined || v === "" || (Array.isArray(v) && v.length === 0);
      if (q.required && empty) nextErrors[q.id] = t("questions.error.required");
    }
    setErrors(nextErrors);
    setFormError("");
    const firstInvalid = Object.keys(nextErrors)[0];
    if (firstInvalid) {
      document.querySelector<HTMLElement>(`[name="q-${firstInvalid}"], #q-${firstInvalid}`)?.focus();
      return;
    }
    const payload: Answers = {};
    for (const q of visible) if (answers[q.id] !== undefined) payload[q.id] = answers[q.id];
    setSaving(true);
    const result = await api<AutomationDetail>(`/api/automations/${automation.id}/answers`, post({ answers: payload }), locale);
    setSaving(false);
    if (!result.ok) {
      if (result.code === "invalid_answer" && result.field && automation.questions.some((q) => q.id === result.field)) {
        const key = result.reason === "required" ? "questions.error.required" : result.reason === "too_long" ? "questions.error.too_long" : "questions.error.invalid";
        setErrors({ [result.field]: t(key) });
      } else setFormError(t(errorKeyForResult(result)));
      return;
    }
    showToast(t("questions.saved"), "success");
    onSaved(result.data);
  }

  return (
    <Section id="rules" title={t("questions.title")} intro={t("questions.intro")}>
      {locked && <p className="alert-warning flex items-center gap-2 text-sm"><Icon name="lock" />{t("questions.locked")}</p>}
      <form onSubmit={submit} noValidate className="space-y-5">
        <p className="text-sm text-slate-600">{t("common.requiredHint")}</p>
        {automation.questions.filter((q) => questionVisible(q, answers)).map((q) => (
          <QuestionField key={q.id} question={q} answers={answers} setAnswer={setAnswer} error={errors[q.id]} documents={documents} disabled={locked} t={t} />
        ))}
        {formError && <p role="alert" className="alert-error text-sm">{formError}</p>}
        <button type="submit" disabled={saving || locked} aria-busy={saving} className="btn-primary">{saving ? t("questions.saving") : t("questions.save")}</button>
      </form>
    </Section>
  );
}

/* ------------------------------------------------------------------ Proposal */
const KIND_TONE = { input: "bg-slate-100 text-slate-800", auto: "bg-sky-100 text-sky-900", approval: "bg-indigo-100 text-indigo-900" } as const;

function ProposalView({ automation, t }: { automation: AutomationDetail; t: Translate }) {
  const proposal = automation.proposal;
  if (!proposal) {
    return <Section id="proposal" title={t("proposal.title")} muted><p className="text-sm text-slate-600">{t("proposal.pending")}</p></Section>;
  }
  return (
    <Section id="proposal" title={t("proposal.title")} intro={t("proposal.intro")}>
      <ol className="space-y-2">
        {proposal.steps.map((step, index) => (
          <li key={step.id} className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-slate-900 text-sm font-semibold text-white" aria-hidden="true">{index + 1}</span>
            <div className="flex min-w-0 flex-1 flex-wrap items-center justify-between gap-2">
              <span className="text-slate-900">{step.label}</span>
              <span className={`badge ${KIND_TONE[step.kind]}`}>{t(`proposal.kind.${step.kind}`)}</span>
            </div>
          </li>
        ))}
      </ol>

      <div className="space-y-2">
        <h3 className="font-semibold text-slate-900">{t("proposal.connections")}</h3>
        <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200">
          {proposal.connections.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm">
              <span className="font-medium text-slate-900">{c.label}</span>
              <span className={`badge ${c.status === "available" ? "badge-ok" : "badge-review"}`}>{t(`proposal.connection.${c.status}`)}</span>
            </li>
          ))}
        </ul>
        {proposal.connections.some((c) => c.status !== "available") && <p className="text-sm text-slate-600">{t("proposal.connections.note")}</p>}
      </div>

      <div className="grid gap-3 md:grid-cols-3">
        {([
          ["permissions", proposal.permissions, "check", "text-emerald-700"],
          ["approvals", proposal.approvals, "lock", "text-indigo-700"],
          ["forbidden", proposal.forbidden, "alert", "text-red-700"],
        ] as const).map(([key, items, icon, tone]) => (
          <div key={key} className="rounded-xl border border-slate-200 p-4">
            <h3 className="mb-2 text-sm font-semibold text-slate-900">{t(`proposal.${key}`)}</h3>
            <ul className="space-y-1.5 text-sm text-slate-700">
              {items.map((item) => <li key={item} className="flex items-start gap-2"><Icon name={icon} className={`mt-0.5 h-4 w-4 ${tone}`} />{item}</li>)}
            </ul>
          </div>
        ))}
      </div>
    </Section>
  );
}

/* ------------------------------------------------------------------ Test */
function TestPanel({ automation, limit, onTested, t, locale }: { automation: AutomationDetail; limit: number; onTested: () => void; t: Translate; locale: "fr" | "en" | "ar" }) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);
  const [run, setRun] = useState<Run | null>(automation.last_test);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!text.trim()) { setError(t("test.error.required")); document.getElementById("test-input")?.focus(); return; }
    if (text.length > limit) { setError(t("test.error.tooLong", { max: limit })); return; }
    setError("");
    setRunning(true);
    const result = await api<Run>(`/api/automations/${automation.id}/test`, post({ input_text: text }), locale);
    setRunning(false);
    if (!result.ok) { setError(t(errorKeyForResult(result))); return; }
    setRun(result.data);
    onTested();
  }

  if (!automation.answers_saved) {
    return <Section id="test" title={t("test.title")} muted><p className="text-sm text-slate-600">{t("test.needsRules")}</p></Section>;
  }

  return (
    <Section id="test" title={t("test.title")} intro={t("test.intro")}>
      {automation.last_test && !automation.test_is_current && <p className="alert-warning text-sm">{t("test.outdated")}</p>}
      <form onSubmit={submit} noValidate className="space-y-3">
        <div className="space-y-1.5">
          <label htmlFor="test-input" className="field-label">{t("test.input.label")}</label>
          <p id="test-hint" className="field-hint">{t("test.input.hint")}</p>
          <textarea id="test-input" rows={6} className="input font-mono text-sm" dir="auto" value={text} onChange={(e) => { setText(e.target.value); if (error) setError(""); }} aria-invalid={Boolean(error)} aria-describedby={`test-hint${error ? " test-error" : ""}`} />
          {error && <p id="test-error" role="alert" className="field-error">{error}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="submit" disabled={running} aria-busy={running} className="btn-primary">{running ? t("test.running") : t("test.run")}</button>
          <button type="button" className="btn-secondary" onClick={() => { setText(sampleFor(automation.template.id, locale)); setError(""); }}>{t("test.sample")}</button>
        </div>
      </form>
      {run && (
        <div className="space-y-3 border-t border-slate-200 pt-4" aria-live="polite">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="flex flex-wrap items-center gap-2 font-semibold text-slate-950">{t("test.result")}<RunKindBadge kind="test" /></h3>
            <span className="text-sm text-slate-600">{t("test.preview")}</span>
          </div>
          <RunResult output={run.output} headingLevel={4} correctionHint />
          <CreateDossierFromRun runId={run.id} />
        </div>
      )}
    </Section>
  );
}

/* ------------------------------------------------------------------ Approval & trigger */
function TriggerForm({ automation, onSaved, t, locale }: { automation: AutomationDetail; onSaved: (a: AutomationDetail) => void; t: Translate; locale: "fr" | "en" | "ar" }) {
  const { showToast } = useToast();
  const initial: Trigger = automation.trigger ?? { mode: "on_demand" };
  const [mode, setMode] = useState<TriggerMode>(initial.mode);
  const [frequency, setFrequency] = useState<Frequency>(initial.schedule?.frequency ?? "weekdays");
  const [time, setTime] = useState(initial.schedule?.time ?? "08:00");
  const [weekday, setWeekday] = useState(initial.schedule?.weekday ?? 0);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const locked = automation.status === "active";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mode === "scheduled" && !/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) { setError(t("trigger.error.time")); return; }
    setError("");
    const body: Trigger = { mode };
    if (mode === "scheduled") body.schedule = { frequency, time, ...(frequency === "weekly" ? { weekday } : {}) };
    if (mode === "event") body.event = "new_email";
    setSaving(true);
    const result = await api<AutomationDetail>(`/api/automations/${automation.id}/trigger`, post(body), locale);
    setSaving(false);
    if (!result.ok) { setError(t(errorKeyForResult(result))); return; }
    showToast(t("trigger.saved"), "success");
    onSaved(result.data);
  }

  const savedMode = automation.trigger?.mode;
  return (
    <form onSubmit={submit} noValidate className="space-y-4">
      <fieldset className="space-y-2">
        <legend className="field-label">{t("trigger.legend")}</legend>
        {(["on_demand", "scheduled", "event"] as TriggerMode[]).map((m) => (
          <label key={m} className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 ${mode === m ? "border-blue-700 bg-blue-50" : "border-slate-300 bg-white"} ${locked ? "cursor-not-allowed opacity-70" : ""}`}>
            <input type="radio" name="trigger-mode" value={m} checked={mode === m} disabled={locked} onChange={() => setMode(m)} className="mt-1 h-4 w-4 accent-blue-700" />
            <span>
              <span className="block font-semibold text-slate-900">{t(`mode.${m}`)}</span>
              <span className="block text-sm text-slate-600">{t(`mode.${m}.desc`)}</span>
            </span>
          </label>
        ))}
      </fieldset>

      {mode === "scheduled" && (
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1.5">
            <label htmlFor="trigger-frequency" className="field-label">{t("trigger.frequency")}</label>
            <select id="trigger-frequency" className="input" value={frequency} disabled={locked} onChange={(e) => setFrequency(e.target.value as Frequency)}>
              {(["daily", "weekdays", "weekly"] as Frequency[]).map((f) => <option key={f} value={f}>{t(`trigger.frequency.${f}`)}</option>)}
            </select>
          </div>
          <div className="space-y-1.5">
            <label htmlFor="trigger-time" className="field-label">{t("trigger.time")}</label>
            <input id="trigger-time" type="time" className="input" value={time} disabled={locked} onChange={(e) => setTime(e.target.value)} dir="ltr" />
          </div>
          {frequency === "weekly" && (
            <div className="space-y-1.5">
              <label htmlFor="trigger-weekday" className="field-label">{t("trigger.weekday")}</label>
              <select id="trigger-weekday" className="input" value={weekday} disabled={locked} onChange={(e) => setWeekday(Number(e.target.value))}>
                {[0, 1, 2, 3, 4, 5, 6].map((d) => <option key={d} value={d}>{t(`weekday.${d}`)}</option>)}
              </select>
            </div>
          )}
        </div>
      )}
      {mode === "event" && <p className="text-sm text-slate-700"><span className="font-semibold">{t("trigger.event")}</span> — {t("trigger.event.new_email")}</p>}

      {mode !== "on_demand" && (
        <p className="alert-warning flex items-start gap-2 text-sm" role="note">
          <Icon name="alert" className="mt-0.5 h-4 w-4" />
          {t("trigger.integration", { list: savedMode === mode && automation.missing_integrations.length ? automation.missing_integrations.map((i) => i.label).join(", ") : t("trigger.integration.email") })}
        </p>
      )}
      {error && <p role="alert" className="field-error">{error}</p>}
      <button type="submit" disabled={saving || locked} aria-busy={saving} className="btn-secondary">{saving ? t("trigger.saving") : t("trigger.save")}</button>
    </form>
  );
}

function ApprovalPanel({ automation, onChange, t, locale }: { automation: AutomationDetail; onChange: (a: AutomationDetail) => void; t: Translate; locale: "fr" | "en" | "ar" }) {
  const { showToast } = useToast();
  const { formatDateTime } = useLocale();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const approved = ["approved", "active", "paused"].includes(automation.status) && automation.approved_at;

  async function approve() {
    setBusy(true);
    setError("");
    const result = await api<AutomationDetail>(`/api/automations/${automation.id}/approve`, post(), locale);
    setBusy(false);
    if (!result.ok) { setError(t(errorKeyForResult(result))); return; }
    showToast(t("approve.success"), "success");
    onChange(result.data);
  }

  return (
    <Section id="approve" title={t("approve.title")} intro={t("approve.intro")}>
      {approved ? (
        <p className="alert-success flex items-center gap-2 text-sm"><Icon name="check" />{t("approve.done", { date: formatDateTime(automation.approved_at as string) })}</p>
      ) : (
        <div className="space-y-2">
          {!automation.test_is_current && <p className="text-sm text-slate-600">{t("approve.needTest")}</p>}
          <button type="button" onClick={approve} disabled={busy || !automation.test_is_current} aria-busy={busy} className="btn-primary">{busy ? t("approve.approving") : t("approve.button")}</button>
          {error && <p role="alert" className="field-error">{error}</p>}
        </div>
      )}
      <div className="border-t border-slate-200 pt-4">
        <TriggerForm key={`${automation.id}-${automation.trigger?.mode ?? "none"}`} automation={automation} onSaved={onChange} t={t} locale={locale} />
      </div>
    </Section>
  );
}

/* ------------------------------------------------------------------ Controls & runs */
function ControlPanel({ automation, limit, onChange, t, locale }: { automation: AutomationDetail; limit: number; onChange: (a: AutomationDetail) => void; t: Translate; locale: "fr" | "en" | "ar" }) {
  const { showToast } = useToast();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [text, setText] = useState("");
  const [runError, setRunError] = useState("");
  const [running, setRunning] = useState(false);
  const [lastRun, setLastRun] = useState<Run | null>(null);
  const active = automation.status === "active";
  const paused = automation.status === "paused";

  async function toggle() {
    setBusy(true);
    setError("");
    const result = await api<AutomationDetail>(`/api/automations/${automation.id}/${active ? "pause" : "activate"}`, post(), locale);
    setBusy(false);
    if (!result.ok) { setError(t(errorKeyForResult(result))); return; }
    showToast(t(active ? "control.paused" : "control.activated"), "success");
    onChange(result.data);
  }

  async function runNow(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!text.trim()) { setRunError(t("test.error.required")); document.getElementById("run-input")?.focus(); return; }
    if (text.length > limit) { setRunError(t("test.error.tooLong", { max: limit })); return; }
    setRunError("");
    setRunning(true);
    const result = await api<Run>(`/api/automations/${automation.id}/runs`, post({ input_text: text }), locale);
    setRunning(false);
    if (!result.ok) { setRunError(t(errorKeyForResult(result))); return; }
    setLastRun(result.data);
    setText("");
    onChange({ ...automation, pending_actions: automation.pending_actions + result.data.output.proposed_actions.length });
  }

  const blockers = automation.activation_blockers;
  return (
    <Section id="run" title={t("run.title")} intro={active ? t("run.intro") : undefined}>
      <div className="flex flex-wrap items-center gap-3">
        <StatusBadge status={automation.status} />
        {active ? (
          <button type="button" onClick={toggle} disabled={busy} aria-busy={busy} className="btn-secondary inline-flex items-center gap-2"><Icon name="pause" />{t("control.pause")}</button>
        ) : (
          <button type="button" onClick={toggle} disabled={busy || blockers.length > 0} aria-busy={busy} className="btn-primary inline-flex items-center gap-2"><Icon name="play" />{t(paused ? "control.resume" : "control.activate")}</button>
        )}
      </div>
      {!active && blockers.length > 0 && (
        <div className="text-sm text-slate-700">
          <p className="font-semibold">{t("control.blockers")}</p>
          <ul className="mt-1 list-disc space-y-0.5 ps-5">{blockers.map((b) => <li key={b}>{t(`blocker.${b}`)}</li>)}</ul>
        </div>
      )}
      {error && <p role="alert" className="field-error">{error}</p>}

      {active && automation.trigger?.mode === "on_demand" ? (
        <form onSubmit={runNow} noValidate className="space-y-3 border-t border-slate-200 pt-4">
          <div className="space-y-1.5">
            <label htmlFor="run-input" className="field-label">{t("run.input.label")}</label>
            <textarea id="run-input" rows={6} className="input text-sm" dir="auto" value={text} onChange={(e) => { setText(e.target.value); if (runError) setRunError(""); }} aria-invalid={Boolean(runError)} aria-describedby={runError ? "run-error" : undefined} />
            {runError && <p id="run-error" role="alert" className="field-error">{runError}</p>}
          </div>
          <button type="submit" disabled={running} aria-busy={running} className="btn-primary">{running ? t("run.running") : t("run.button")}</button>
        </form>
      ) : (
        !active && <p className="text-sm text-slate-600">{t("run.inactive")}</p>
      )}

      {lastRun && (
        <div className="space-y-3 border-t border-slate-200 pt-4" aria-live="polite">
          <p className="alert-success flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            {t("run.done", { count: lastRun.output.proposed_actions.length })}
            {lastRun.output.proposed_actions.length > 0 && <Link href="/approvals" className="link">{t("run.goApprovals")}</Link>}
          </p>
          <h3 className="flex flex-wrap items-center gap-2 font-semibold text-slate-950">{t("run.result")}<RunKindBadge kind="live" /></h3>
          <RunResult output={lastRun.output} headingLevel={4} correctionHint />
          <CreateDossierFromRun runId={lastRun.id} />
        </div>
      )}
    </Section>
  );
}

function RunsHistory({ automationId, refreshKey, t }: { automationId: number; refreshKey: number; t: Translate }) {
  const { formatDateTime } = useLocale();
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    setRuns(null);
    const result = await api<Run[]>(`/api/automations/${automationId}/runs`);
    // A failed load is an error, not an empty history.
    if (!result.ok) { setFailed(true); return; }
    setRuns(result.data);
  }, [automationId]);
  useEffect(() => { void load(); }, [load, refreshKey]);
  return (
    <Section id="history" title={t("history.title")}>
      {failed ? <ErrorState message={t("history.error")} onRetry={load} /> : runs === null ? <Loader /> : runs.length === 0 ? <p className="text-sm text-slate-600">{t("history.empty")}</p> : (
        <ul className="divide-y divide-slate-200 text-sm">
          {runs.slice(0, 10).map((run) => (
            <li key={run.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
              <span className="flex flex-wrap items-center gap-2 font-medium text-slate-900"><RunKindBadge kind={run.kind} />{run.created_at && <span className="font-normal text-slate-600"> · {formatDateTime(run.created_at)}</span>}</span>
              <span className={`badge ${run.status === "completed" ? "badge-ok" : "badge-review"}`}>{t(`history.status.${run.status}`)}</span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

function DeleteZone({ automation, t }: { automation: AutomationDetail; t: Translate }) {
  const router = useRouter();
  const { showToast } = useToast();
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  async function remove() {
    setBusy(true);
    const result = await api(`/api/automations/${automation.id}`, { method: "DELETE" });
    setBusy(false);
    if (!result.ok) { showToast(t(errorKeyForResult(result)), "error"); return; }
    showToast(t("delete.done"), "success");
    router.push("/");
  }
  return confirm ? (
    <div role="alertdialog" aria-labelledby="delete-confirm" className="space-y-3 rounded-2xl border border-red-200 bg-red-50 p-4">
      <p id="delete-confirm" className="text-sm font-medium text-red-950">{t("delete.confirm", { name: automation.name })}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={remove} disabled={busy} aria-busy={busy} className="btn-danger">{busy ? t("delete.deleting") : t("delete.yes")}</button>
        <button type="button" onClick={() => setConfirm(false)} className="btn-secondary">{t("common.cancel")}</button>
      </div>
    </div>
  ) : (
    <button type="button" onClick={() => setConfirm(true)} className="btn-ghost-danger inline-flex items-center gap-2"><Icon name="trash" />{t("delete.button")}</button>
  );
}

/* ------------------------------------------------------------------ Page */
export default function AutomationPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params?.id);
  const { t, locale } = useLocale();
  const [automation, setAutomation] = useState<AutomationDetail | null>(null);
  const [limit, setLimit] = useState(8000);
  const [error, setError] = useState("");
  const [runsKey, setRunsKey] = useState(0);

  const load = useCallback(async () => {
    setError("");
    if (!Number.isInteger(id) || id <= 0) { setError(t("errors.notFound")); return; }
    const [result, catalog] = await Promise.all([api<AutomationDetail>(`/api/automations/${id}`, {}, locale), api<Catalog>("/api/catalog", {}, locale)]);
    if (!result.ok) { setError(result.status === 404 ? t("errors.notFound") : result.status === 0 || result.status >= 500 ? t("detail.error") : t(errorKeyForResult(result))); return; }
    if (catalog.ok) setLimit(catalog.data.limits.input);
    setAutomation(result.data);
  }, [id, locale, t]);

  useEffect(() => { load(); }, [load]);

  const update = (next: AutomationDetail) => { setAutomation(next); setRunsKey((k) => k + 1); };

  if (error) return <div className="space-y-4"><Link href="/" className="link inline-flex min-h-11 items-center">{t("detail.back")}</Link><ErrorState message={error} onRetry={load} /></div>;
  if (!automation) return <Loader />;

  const approved = Boolean(automation.approved_at) && ["approved", "active", "paused"].includes(automation.status);
  const steps = [
    { key: "rules", done: automation.answers_saved },
    { key: "proposal", done: automation.proposal !== null },
    { key: "test", done: automation.test_is_current },
    { key: "approve", done: approved },
  ];
  const currentIndex = steps.findIndex((s) => !s.done);

  return (
    <div className="space-y-6">
      <Link href="/" className="link inline-flex min-h-11 items-center gap-1 text-sm"><Icon name="arrow" className="h-4 w-4 rotate-180 rtl:rotate-0" />{t("detail.back")}</Link>
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl" dir="auto">{automation.name}</h1>
          <StatusBadge status={automation.status} />
        </div>
        <p className="text-slate-600">{automation.template.title}{automation.trigger && <> · {t(`mode.${automation.trigger.mode}`)}</>}</p>
        <p className="max-w-3xl rounded-xl bg-slate-100 px-4 py-3 text-sm text-slate-800" dir="auto">{automation.description}</p>
      </header>

      <nav aria-label={t("detail.progress")}>
        <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {steps.map((step, index) => (
            <li key={step.key}>
              <a href={`#${step.key}`} aria-current={index === currentIndex ? "step" : undefined} className={`flex min-h-11 items-center gap-2 rounded-xl border px-3 py-2 text-sm font-medium ${step.done ? "border-emerald-300 bg-emerald-50 text-emerald-950" : index === currentIndex ? "border-blue-700 bg-blue-50 text-blue-950" : "border-slate-200 bg-white text-slate-600"}`}>
                <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs ${step.done ? "bg-emerald-700 text-white" : index === currentIndex ? "bg-blue-700 text-white" : "bg-slate-200 text-slate-700"}`} aria-hidden="true">
                  {step.done ? <Icon name="check" className="h-3.5 w-3.5" /> : index + 1}
                </span>
                {t(`detail.step.${step.key}`)}
                {step.done && <span className="sr-only">({t("detail.step.done")})</span>}
              </a>
            </li>
          ))}
        </ol>
      </nav>

      <div className="grid gap-6 xl:grid-cols-2">
        <QuestionsForm key={`q-${automation.id}-${locale}-${automation.status === "active"}`} automation={automation} onSaved={update} t={t} locale={locale} />
        <ProposalView automation={automation} t={t} />
      </div>
      <TestPanel key={`t-${automation.id}-${locale}`} automation={automation} limit={limit} onTested={load} t={t} locale={locale} />
      <ApprovalPanel automation={automation} onChange={update} t={t} locale={locale} />
      <ControlPanel automation={automation} limit={limit} onChange={update} t={t} locale={locale} />
      <RunsHistory automationId={automation.id} refreshKey={runsKey} t={t} />
      <DeleteZone automation={automation} t={t} />
    </div>
  );
}
