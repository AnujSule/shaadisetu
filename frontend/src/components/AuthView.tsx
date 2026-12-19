import { FormEvent, useState } from "react";
import { loginAccount, registerAccount } from "../api/client";
import type { AuthSessionResponse } from "../types/domain";

interface AuthViewProps {
  onAuthenticated: (session: AuthSessionResponse) => void;
}

export function AuthView({ onAuthenticated }: AuthViewProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const session =
        mode === "register"
          ? await registerAccount({
              email: email.trim(),
              display_name: displayName.trim(),
              password,
            })
          : await loginAccount({ email: email.trim(), password });
      onAuthenticated(session);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#FAF7F2] px-4 py-12 text-[#2B1D1B]">
      <div className="w-full max-w-md rounded-2xl border border-[#E7DDD0] bg-white p-8 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#6D1D3A] text-sm font-bold tracking-wider text-white">
            SS
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-[#2B1D1B]">
              ShaadiSetu
            </h1>
            <p className="text-xs text-[#6B544F]">
              Collaborative Wedding Seating Workspace
            </p>
          </div>
        </div>

        <div className="mt-6 flex rounded-lg border border-[#E7DDD0] bg-[#FAF7F2] p-1">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`flex-1 rounded-md py-1.5 text-sm font-semibold transition-colors ${
              mode === "login"
                ? "bg-white text-[#6D1D3A] shadow-sm"
                : "text-[#6B544F] hover:text-[#2B1D1B]"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            className={`flex-1 rounded-md py-1.5 text-sm font-semibold transition-colors ${
              mode === "register"
                ? "bg-white text-[#6D1D3A] shadow-sm"
                : "text-[#6B544F] hover:text-[#2B1D1B]"
            }`}
          >
            Create Account
          </button>
        </div>

        <form className="mt-6 space-y-4" onSubmit={(e) => void handleSubmit(e)}>
          {mode === "register" && (
            <div>
              <label
                htmlFor="auth-display-name"
                className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]"
              >
                Full Name
              </label>
              <input
                id="auth-display-name"
                type="text"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Ananya Sharma"
                className="mt-1 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
              />
            </div>
          )}

          <div>
            <label
              htmlFor="auth-email"
              className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]"
            >
              Email Address
            </label>
            <input
              id="auth-email"
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="organizer@example.com"
              className="mt-1 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="auth-password"
              className="block text-xs font-semibold uppercase tracking-wide text-[#6B544F]"
            >
              Password
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={mode === "register" ? 8 : 1}
              autoComplete={mode === "register" ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "At least 8 characters" : "Enter password"}
              className="mt-1 w-full rounded-lg border border-[#DDD0C0] bg-[#FAF7F2] px-3 py-2 text-sm text-[#2B1D1B] focus:border-[#6D1D3A] focus:outline-none"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-[#6D1D3A] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#56142C] disabled:opacity-60"
          >
            {submitting
              ? "Please wait..."
              : mode === "register"
              ? "Create Organizer Account"
              : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}
