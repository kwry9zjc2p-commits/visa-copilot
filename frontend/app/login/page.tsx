"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { loginOrRegister, verifyMfa } from "../../lib/auth";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [mfa, setMfa] = useState(false);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  async function submit(mode: "login" | "register") {
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      const result = await loginOrRegister(mode, email.trim(), password);
      if (typeof result === "object" && result.mfa_required) {
        setMfa(true);
        return;
      }
      if (!result) {
        setError("Échec de l’authentification. Vérifiez vos informations puis réessayez.");
        return;
      }
      router.push("/");
    } catch {
      setError("Le serveur est injoignable. Vérifiez votre connexion puis réessayez.");
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify() {
    if (busy) return;
    setError("");
    setBusy(true);
    try {
      const verified = await verifyMfa(email.trim(), code.trim());
      if (!verified) {
        setError("Code invalide. Vérifiez-le puis réessayez.");
        return;
      }
      router.push("/");
    } catch {
      setError("La vérification a échoué. Vérifiez votre connexion puis réessayez.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mx-auto max-w-sm space-y-4 rounded-lg bg-white p-6 shadow" aria-labelledby="login-title">
      <h1 id="login-title" className="text-xl font-bold">{mfa ? "Vérification MFA" : "Connexion"}</h1>
      {!mfa && (
        <>
          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium">Adresse e-mail</label>
            <input id="email" type="email" autoComplete="email" required className="w-full rounded border p-2" value={email} onChange={(event) => setEmail(event.target.value)} />
          </div>
          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium">Mot de passe</label>
            <input id="password" type="password" autoComplete={"current-password"} required className="w-full rounded border p-2" value={password} onChange={(event) => setPassword(event.target.value)} />
          </div>
          <div className="flex gap-2">
            <button type="button" onClick={() => submit("login")} disabled={busy} className="rounded bg-blue-600 px-4 py-2 text-white hover:bg-blue-700 disabled:opacity-60">
              {busy ? "Patientez..." : "Connexion"}
            </button>
            <button type="button" onClick={() => submit("register")} disabled={busy} className="rounded bg-gray-200 px-4 py-2 hover:bg-gray-300 disabled:opacity-60">Inscription</button>
          </div>
        </>
      )}
      {mfa && (
        <div className="space-y-3">
          <label htmlFor="mfa-code" className="mb-1 block text-sm font-medium">Code à 6 chiffres</label>
          <input id="mfa-code" inputMode="numeric" autoComplete="one-time-code" className="w-full rounded border p-2" value={code} onChange={(event) => setCode(event.target.value)} />
          <button type="button" onClick={handleVerify} disabled={busy} className="w-full rounded bg-blue-600 px-4 py-2 text-white hover:bg-blue-700 disabled:opacity-60">
            {busy ? "Vérification..." : "Vérifier"}
          </button>
        </div>
      )}
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
    </section>
  );
}
