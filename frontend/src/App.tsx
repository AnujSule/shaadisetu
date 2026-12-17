import { useCallback, useEffect, useState } from "react";
import { getHealth } from "./api/client";
import type { HealthResponse } from "./types/domain";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; data: HealthResponse }
  | { status: "error"; message: string };

export function App() {
  const [health, setHealth] = useState<LoadState>({ status: "loading" });

  const checkHealth = useCallback(async () => {
    setHealth({ status: "loading" });
    try {
      const data = await getHealth();
      setHealth({ status: "ready", data });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to reach API";
      setHealth({ status: "error", message });
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center px-6 py-12">
      <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-amber-600">
              Phase 1 Foundation
            </p>
            <h1 className="mt-1 text-3xl font-bold tracking-tight text-slate-900">
              ShaadiSetu
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Intelligent wedding seating &amp; accessibility optimization workspace
            </p>
          </div>
          <button
            type="button"
            onClick={() => void checkHealth()}
            className="rounded-lg border border-slate-300 bg-slate-50 px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-100"
          >
            Refresh Health
          </button>
        </div>

        <div className="mt-6 rounded-xl border border-slate-200 bg-slate-50 p-5">
          <h2 className="text-sm font-semibold text-slate-800">
            Backend Health Status
          </h2>

          {health.status === "loading" && (
            <p className="mt-2 text-sm text-slate-500">
              Checking <code>/api/v1/health</code>...
            </p>
          )}

          {health.status === "error" && (
            <p role="alert" className="mt-2 text-sm text-rose-600">
              Backend unreachable: {health.message}
            </p>
          )}

          {health.status === "ready" && (
            <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
              <div>
                <dt className="text-slate-500">Status</dt>
                <dd className="font-semibold text-emerald-700">{health.data.status}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Service</dt>
                <dd className="font-medium text-slate-900">{health.data.service}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Storage Backend</dt>
                <dd className="font-medium text-slate-900">
                  {health.data.storage_backend}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Environment</dt>
                <dd className="font-medium text-slate-900">{health.data.environment}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Python Runtime</dt>
                <dd className="font-medium text-slate-900">
                  {health.data.python_version}
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Version</dt>
                <dd className="font-medium text-slate-900">{health.data.version}</dd>
              </div>
            </dl>
          )}
        </div>
      </section>
    </main>
  );
}

export default App;
