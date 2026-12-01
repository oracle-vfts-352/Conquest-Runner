
import { useState } from "react";

type CaptureStatus =
  | "PENDING"
  | "PROCESSING"
  | "SUCCEEDED"
  | "REJECTED"
  | "FAILED";

type RunResultProps = {
  seconds: number;
  onBack: () => void;
};

const statusMessages: Record<CaptureStatus, string> = {
  PENDING: "Waiting for territory calculation...",
  PROCESSING: "Calculating captured territory...",
  SUCCEEDED: "Territory captured successfully!",
  REJECTED: "Territory capture was rejected.",
  FAILED: "Territory calculation failed.",
};

export default function RunResult({
  seconds,
  onBack,
}: RunResultProps) {
  const [status, setStatus] =
    useState<CaptureStatus>("SUCCEEDED");

  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainingSeconds = seconds % 60;

  const elapsedTime = [
    hours,
    minutes,
    remainingSeconds,
  ]
    .map((value) => String(value).padStart(2, "0"))
    .join(":");

  return (
    <section className="w-full max-w-3xl space-y-5 rounded-2xl border border-[#35516E] bg-[#0A1B31] p-4 sm:p-8">

      {/* Completion message */}
      <div className="py-4 text-center">
        <span className="text-6xl">🏁</span>

        <h1 className="mt-4 text-3xl font-black text-lime-400">
          RUN COMPLETED!
        </h1>

        <p className="mt-2 text-slate-400">
          Great work, Runner!
        </p>
      </div>

      {/* Total time */}
      <div className="rounded-xl border border-[#35516E] bg-[#071426] p-5 text-center">
        <p className="text-sm font-bold text-slate-400">
          TOTAL RUN TIME
        </p>

        <p className="mt-2 text-5xl font-black tabular-nums text-lime-400">
          {elapsedTime}
        </p>
      </div>

      {/* Running statistics */}
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-xl border border-[#35516E] bg-[#071426] p-4">
          <p className="text-sm text-slate-400">
            DISTANCE
          </p>
          <p className="mt-2 text-2xl font-black">
            — km
          </p>
        </div>

        <div className="rounded-xl border border-[#35516E] bg-[#071426] p-4">
          <p className="text-sm text-slate-400">
            AVG. PACE
          </p>
          <p className="mt-2 text-2xl font-black">
            — /km
          </p>
        </div>
      </div>

      {/* Territory capture result */}
      <div className="rounded-xl border border-lime-400/40 bg-lime-400/5 p-5 text-center">
        <p className="text-sm font-bold text-lime-400">
          TERRITORY CAPTURE
        </p>

        <p className="mt-2 text-sm text-slate-300">
          {statusMessages[status]}
        </p>

        {status === "SUCCEEDED" && (
          <>
            <p className="mt-3 text-4xl font-black text-lime-400">
              +12,500 m²
            </p>
            <p className="mt-2 text-sm text-slate-400">
              Total territory: 48,700 m²
            </p>
          </>
        )}

        {status === "PROCESSING" && (
          <div className="mx-auto mt-4 h-8 w-8 animate-spin rounded-full border-4 border-slate-600 border-t-lime-400" />
        )}
      </div>

      {/* Demo status selector */}
      <div className="rounded-xl border border-[#35516E] p-4">
        <label
          htmlFor="capture-status"
          className="text-sm font-bold text-slate-400"
        >
          DEMO CAPTURE STATUS
        </label>

        <select
          id="capture-status"
          value={status}
          onChange={(event) =>
            setStatus(event.target.value as CaptureStatus)
          }
          className="mt-2 w-full rounded-lg border border-[#35516E] bg-[#071426] p-3 text-white"
        >
          <option value="PENDING">Pending</option>
          <option value="PROCESSING">Processing</option>
          <option value="SUCCEEDED">Succeeded</option>
          <option value="REJECTED">Rejected</option>
          <option value="FAILED">Failed</option>
        </select>

        <p className="mt-3 text-xs text-slate-400">
          UI preview only. Territory values are mock data.
        </p>
      </div>

      {/* Return button */}
      <button
        type="button"
        onClick={onBack}
        className="w-full rounded-xl bg-lime-400 py-4 font-black text-[#071426] transition hover:bg-lime-300"
      >
        BACK TO MAP
      </button>

    </section>
  );
}
