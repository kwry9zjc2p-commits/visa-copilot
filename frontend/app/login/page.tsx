"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { authenticate, verifyMfaCode } from "../../lib/auth";
import { errorKeyForStatus } from "../../lib/errors";
import { useLocale } from "../../context/LocaleContext";
import { EMAIL_PATTERN, meetsPasswordPolicy } from "../../lib/validation";
import { SECTORS, type Sector } from "../../lib/automations";

type Mode = "login" | "register";
type FieldErrors = { email?: string; password?: string; code?: string; sector?: string };
const COMING_SOON: Sector[] = ["agency", "other"];


export default function Login() {
  const { t } = useLocale();
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  // The password only lives in component state for the duration of the request; it is never
  // written to localStorage/sessionStorage and is cleared as soon as it is no longer needed.
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [sector, setSector] = useState<Sector | "">("");
  const sectorRef = useRef<HTMLSelectElement>(null);
  const [mfa, setMfa] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const titleRef = useRef<HTMLHeadingElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const codeRef = useRef<HTMLInputElement>(null);
  const firstRender = useRef(true);

  useEffect(() => {
    if (firstRender.current) { firstRender.current = false; return; }
    if (mfa) codeRef.current?.focus();
    else titleRef.current?.focus();
  }, [mfa]);

  function switchMode(next: Mode) {
    setMode(next);
    setFormError("");
    setFieldErrors({});
  }

  function validateCredentials(): boolean {
    const errors: FieldErrors = {};
    const trimmed = email.trim();
    if (!trimmed) errors.email = t("login.error.emailRequired");
    else if (!EMAIL_PATTERN.test(trimmed)) errors.email = t("login.error.emailInvalid");
    if (!password) errors.password = t("login.error.passwordRequired");
    else if (mode === "register" && !meetsPasswordPolicy(password)) errors.password = t("login.error.passwordPolicy");
    setFieldErrors(errors);
    if (mode === "register" && !sector) errors.sector = t("login.error.sector");
    if (errors.email) emailRef.current?.focus();
    else if (errors.password) passwordRef.current?.focus();
    else if (errors.sector) sectorRef.current?.focus();
    return !errors.email && !errors.password && !errors.sector;
  }

  async function handleCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setFormError("");
    if (!validateCredentials()) return;
    setBusy(true);
    try {
      const outcome = await authenticate(mode, email.trim(), password, mode === "register" ? sector || undefined : undefined);
      if (outcome.kind === "mfa") {
        setPassword("");
        setMfa(true);
        return;
      }
      if (outcome.kind === "error") {
        if (mode === "login" && outcome.status === 401) setFormError(t("login.error.credentials"));
        else if (mode === "register" && outcome.status === 400) setFormError(t("login.error.register"));
        else setFormError(t(errorKeyForStatus(outcome.status)));
        return;
      }
      setPassword("");
      router.replace("/");
      router.refresh();
    } catch {
      setFormError(t("errors.network"));
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setFormError("");
    const trimmed = code.replace(/\s/g, "");
    if (!/^\d{6}$/.test(trimmed)) {
      setFieldErrors({ code: t("login.mfa.error.format") });
      codeRef.current?.focus();
      return;
    }
    setFieldErrors({});
    setBusy(true);
    try {
      const result = await verifyMfaCode(email.trim(), trimmed);
      if (!result.ok) {
        setFormError(result.status === 401 ? t("login.mfa.error.invalid") : t(errorKeyForStatus(result.status)));
        setCode("");
        codeRef.current?.focus();
        return;
      }
      router.replace("/");
      router.refresh();
    } catch {
      setFormError(t("errors.network"));
    } finally {
      setBusy(false);
    }
  }

  function backToCredentials() {
    setMfa(false);
    setCode("");
    setFormError("");
    setFieldErrors({});
  }

  const title = mfa ? t("login.title.mfa") : mode === "login" ? t("login.title.login") : t("login.title.register");
  const showPasswordHint = mode === "register" && !fieldErrors.password;
  const passwordDescribedBy = fieldErrors.password ? "password-error" : showPasswordHint ? "password-hint" : undefined;

  return (
    <section className="mx-auto w-full max-w-md" aria-labelledby="login-title">
      <div className="card space-y-6">
        <div className="space-y-2">
          <h1 id="login-title" ref={titleRef} tabIndex={-1} className="text-2xl font-bold tracking-tight text-slate-900 focus:outline-none">{title}</h1>
          <p className="text-sm leading-relaxed text-slate-600">{mfa ? t("login.mfa.intro") : t("login.intro")}</p>
        </div>

        {!mfa && (
          <div role="group" aria-label={t("login.mode.aria")} className="grid grid-cols-2 gap-1 rounded-xl bg-slate-100 p-1">
            {(["login", "register"] as const).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={mode === value}
                onClick={() => switchMode(value)}
                className={`min-h-11 rounded-lg px-3 text-sm font-semibold transition ${mode === value ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900"}`}
              >
                {value === "login" ? t("login.mode.login") : t("login.mode.register")}
              </button>
            ))}
          </div>
        )}

        {formError && (
          <div role="alert" className="alert-error text-sm">{formError}</div>
        )}

        {!mfa ? (
          <form noValidate onSubmit={handleCredentials} className="space-y-5">
            <div>
              <label htmlFor="email" className="field-label">{t("login.email")}</label>
              <input
                ref={emailRef}
                id="email"
                name="email"
                type="email"
                inputMode="email"
                autoComplete={mode === "login" ? "username" : "email"}
                spellCheck={false}
                required
                className="input"
                dir="ltr"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                aria-invalid={Boolean(fieldErrors.email)}
                aria-describedby={fieldErrors.email ? "email-error" : undefined}
              />
              {fieldErrors.email && <p id="email-error" className="field-error">{fieldErrors.email}</p>}
            </div>
            <div>
              <label htmlFor="password" className="field-label">{t("login.password")}</label>
              <div className="relative">
                <input
                  ref={passwordRef}
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  required
                  className="input pe-12"
                  dir="ltr"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  aria-invalid={Boolean(fieldErrors.password)}
                  aria-describedby={passwordDescribedBy}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-pressed={showPassword}
                  aria-controls="password"
                  aria-label={showPassword ? t("login.password.hide") : t("login.password.show")}
                  title={showPassword ? t("login.password.hide") : t("login.password.show")}
                  className="absolute inset-y-0 end-0 grid w-11 place-items-center rounded-e-xl text-slate-600 hover:text-slate-900"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5" aria-hidden="true">
                    {showPassword ? (
                      <path d="M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.9 5.2A9.8 9.8 0 0 1 12 5c5 0 9 4.5 10 7-.4 1-1.3 2.4-2.6 3.7M6.2 6.6C4.3 7.9 2.8 9.9 2 12c1 2.5 5 7 10 7 1.6 0 3.1-.4 4.4-1.1" strokeLinecap="round" strokeLinejoin="round" />
                    ) : (
                      <><path d="M2 12c1-2.5 5-7 10-7s9 4.5 10 7c-1 2.5-5 7-10 7S3 14.5 2 12Z" strokeLinejoin="round" /><circle cx="12" cy="12" r="3" /></>
                    )}
                  </svg>
                </button>
              </div>
              {showPasswordHint && <p id="password-hint" className="field-hint">{t("login.password.hint")}</p>}
              {fieldErrors.password && <p id="password-error" className="field-error">{fieldErrors.password}</p>}
            </div>
            {mode === "register" && (
              <div className="space-y-1.5">
                <label htmlFor="sector" className="field-label">{t("login.sector")}</label>
                <select
                  id="sector"
                  ref={sectorRef}
                  value={sector}
                  onChange={(event) => { setSector(event.target.value as Sector); setFieldErrors((current) => ({ ...current, sector: undefined })); }}
                  aria-invalid={Boolean(fieldErrors.sector)}
                  aria-describedby={fieldErrors.sector ? "sector-error" : "sector-hint"}
                  className="input"
                >
                  <option value="">{t("login.sector.placeholder")}</option>
                  {SECTORS.map((value) => (
                    <option key={value} value={value}>
                      {t(`sector.${value}`)}{COMING_SOON.includes(value) ? ` — ${t("sector.status.coming_soon")}` : value === "law_firm" ? ` — ${t("sector.status.limited")}` : ""}
                    </option>
                  ))}
                </select>
                {fieldErrors.sector ? <p id="sector-error" className="field-error">{fieldErrors.sector}</p> : <p id="sector-hint" className="field-hint">{t("login.sector.hint")}</p>}
              </div>
            )}
            <button type="submit" disabled={busy} aria-busy={busy} className="btn-primary w-full">
              {busy ? t("login.busy") : mode === "login" ? t("login.submit.login") : t("login.submit.register")}
            </button>
          </form>
        ) : (
          <form noValidate onSubmit={handleVerify} className="space-y-5">
            <div>
              <label htmlFor="mfa-code" className="field-label">{t("login.mfa.code")}</label>
              <input
                ref={codeRef}
                id="mfa-code"
                name="one-time-code"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]*"
                maxLength={6}
                dir="ltr"
                className="input text-center text-lg font-semibold tracking-[0.3em] tabular-nums"
                value={code}
                onChange={(event) => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                aria-invalid={Boolean(fieldErrors.code)}
                aria-describedby={fieldErrors.code ? "mfa-code-error" : undefined}
              />
              {fieldErrors.code && <p id="mfa-code-error" className="field-error">{fieldErrors.code}</p>}
            </div>
            <div className="flex flex-col gap-3">
              <button type="submit" disabled={busy} aria-busy={busy} className="btn-primary w-full">
                {busy ? t("login.mfa.verifying") : t("login.mfa.submit")}
              </button>
              <button type="button" onClick={backToCredentials} disabled={busy} className="btn-secondary w-full">{t("login.mfa.back")}</button>
            </div>
          </form>
        )}

        <p className="flex items-start gap-2 border-t border-slate-200 pt-4 text-sm leading-relaxed text-slate-600">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="mt-0.5 h-4 w-4 shrink-0 text-slate-500" aria-hidden="true">
            <rect x="5" y="11" width="14" height="9" rx="2" />
            <path d="M8 11V8a4 4 0 0 1 8 0v3" strokeLinecap="round" />
          </svg>
          {t("login.privacy")}
        </p>
      </div>
    </section>
  );
}
