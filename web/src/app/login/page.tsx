"use client";
import { useState, type FormEvent } from "react";
import { Button, Input } from "@/shared/ui";

export default function Login() {
  const [id, setId] = useState("");
  const [code, setCode] = useState("");
  const [step, setStep] = useState<"id" | "code">("id");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send(body: object, next: () => void) {
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/session", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (r.ok) next();
      else setError((await r.json().catch(() => null))?.message ?? "Something went wrong. Please try again.");
    } catch {
      setError("No connection. Check the internet and try again.");
    }
    setBusy(false);
  }
  function submit(e: FormEvent) {
    e.preventDefault();
    if (step === "id") void send({ employee_code: id }, () => setStep("code"));
    else void send({ employee_code: id, code }, () => window.location.assign("/"));
  }
  return (
    <main className="grid min-h-dvh place-items-center p-4">
      <form onSubmit={submit} className="flex w-full max-w-sm flex-col gap-5">
        <div>
          <p className="font-medium text-brand">KJS People</p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">{step === "id" ? "Sign in" : "Enter your code"}</h1>
          <p className="mt-2 text-soft">
            {step === "id" ? "For HR, supervisors and admins." : `If ${id.toUpperCase()} has an email, a 6-digit code is on its way. An activation code from HR works too.`}
          </p>
        </div>
        {step === "id"
          ? <Input key="id" label="Employee ID" value={id} onChange={(e) => setId(e.target.value)} autoComplete="username" autoCapitalize="characters" autoFocus required maxLength={20} />
          : <Input key="code" label="Code" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" autoFocus required maxLength={20} />}
        {error && <p role="alert" className="rounded-lg bg-stop-tint px-4 py-3 text-stop">{error}</p>}
        <Button type="submit" look="main" busy={busy}>{step === "id" ? "Send code" : "Sign in"}</Button>
        {step === "code" && <Button look="quiet" onClick={() => { setStep("id"); setCode(""); setError(""); }}>Use another ID or send a new code</Button>}
      </form>
    </main>
  );
}
