
import { useState } from "react";

type CaptureStatus =
  | "PENDING"
  | "PROCESSING"
  | "SUCCEEDED"
  | "REJECTED"
  | "FAILED";

type CaptureUIStatus =
  | CaptureStatus
  | "SUBMITTING"
  | "NETWORK_ERROR";

type RunResultProps = {
  seconds: number;
  onBack: () => void;
};

const statusMessages: Record<CaptureUIStatus, string> = {
  SUBMITTING: "Submitting your running route...",
  PENDING: "Waiting for territory calculation...",
  PROCESSING: "Calculating captured territory...",
  SUCCEEDED: "Territory captured successfully!",
  REJECTED: "Territory capture was rejected.",
  FAILED: "Territory calculation failed.",
  NETWORK_ERROR: "Unable to connect. Please try again.",
};

const statusColors: Record<CaptureUIStatus, string> = {
  SUBMITTING: "text-cyan-400",
  PENDING: "text-yellow-400",
  PROCESSING: "text-cyan-400",
  SUCCEEDED: "text-lime-400",
  REJECTED: "text-orange-400",
  FAILED: "text-rose-400",
  NETWORK_ERROR: "text-rose-400",
};

export default function RunResult({
  seconds,
  onBack,
}: RunResultProps) {
  const [status, setStatus] =
    useState<CaptureUIStatus>("PENDING");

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
    <section className="w-full min-w-0 max-w-3xl space-y-5 rounded-lg border border-[#35516E] bg-[#071426] p-4 text-white sm:p-6">

      {/* SESSION HEADER */}
      <header className="flex items-center justify-between gap-2 border-b border-[#35516E] pb-4">
        <p className="text-xs font-bold tracking-wider text-slate-400">
          SESSION REPORT
        </p>

        <p className="text-xs text-slate-400">
          UI PREVIEW
        </p>
      </header>

      {/* COMPLETION MESSAGE */}
      <div className="flex flex-col items-center py-5 text-center">

        <svg
          width="56"
          height="56"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="text-lime-400"
          aria-hidden="true"
        >
          <circle cx="12" cy="12" r="10" />
          <path d="m7 12 3 3 7-7" />
        </svg>

        <h1 className="mt-4 text-2xl font-black tracking-wide text-lime-400 sm:text-3xl">
          RUN COMPLETED
        </h1>

        <p className="mt-2 text-sm text-slate-400">
          Great work, Runner!
        </p>
      </div>

      {/* TOTAL RUN TIME */}
      <div className="rounded-md border border-[#35516E] bg-[#0D2038] p-5 text-center">

        <p className="text-xs font-bold tracking-widest text-slate-400">
          TOTAL RUN TIME
        </p>

        <p className="mt-3 text-4xl font-black tabular-nums text-lime-400 sm:text-6xl">
          {elapsedTime}
        </p>
      </div>

      {/* RUNNING STATISTICS */}
      <div className="grid grid-cols-2 gap-3">

        {/* DISTANCE */}
        <div className="rounded-md border border-[#35516E] border-l-4 border-l-cyan-400 bg-[#0D2038] p-4">

          <p className="text-xs font-bold tracking-wide text-slate-400">
            DISTANCE
          </p>

          <p className="mt-2 text-2xl font-black text-cyan-400">
            —
            <span className="ml-2 text-sm">km</span>
          </p>
        </div>

        {/* AVERAGE PACE */}
        <div className="rounded-md border border-[#35516E] bg-[#0D2038] p-4">

          <p className="text-xs font-bold tracking-wide text-slate-400">
            AVG. PACE
          </p>

          <p className="mt-2 text-2xl font-black">
            —
            <span className="ml-2 text-sm">/km</span>
          </p>
        </div>
      </div>

      {/* TERRITORY CAPTURE RESULT */}
      <div className="space-y-4 rounded-md border border-[#35516E] bg-[#0D2038] p-5 text-left">

        <div className="flex items-center gap-3 border-b border-[#35516E] pb-4">

          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="shrink-0 text-cyan-400"
            aria-hidden="true"
          >
            <path d="M5 21V3" />
            <path d="M5 4h14l-4 5 4 5H5" />
          </svg>

          <h2 className="text-sm font-black tracking-wide">
            TERRITORY CAPTURE
          </h2>
        </div>

        {/* CAPTURE STATUS */}
        <div role="status" className="space-y-2">

          <div
            className={`flex items-center gap-2 font-black ${statusColors[status]}`}
          >
            <span
              aria-hidden="true"
              className="h-2.5 w-2.5 shrink-0 rounded-full bg-current"
            />

            {status.replaceAll("_", " ")}
          </div>

          <p className="text-sm text-slate-400">
            {statusMessages[status]}
          </p>

          {/* SUCCESS RESULT */}
          {status === "SUCCEEDED" && (
            <div className="mt-4 border-t border-[#35516E] pt-4">

              <p className="text-3xl font-black tabular-nums text-lime-400 sm:text-4xl">
                +12,500 m²
              </p>

              <p className="mt-2 text-sm text-slate-300">
                Total territory: 48,700 m²
              </p>

              <p className="mt-2 text-xs text-slate-400">
                Mock territory data
              </p>
            </div>
          )}

          {/* PROCESSING INDICATOR */}
{(status === "SUBMITTING" ||
  status === "PENDING" ||
  status === "PROCESSING") && (
  <div
    aria-hidden="true"
    className="mt-4 h-7 w-7 animate-spin rounded-full border-2 border-slate-600 border-t-cyan-400 motion-reduce:animate-none"
  />
)}
        </div>
      </div>

      {/* DEMO STATUS SELECTOR */}
      <div className="rounded-md border border-[#35516E] bg-[#0A1B31] p-4">

        <label
          htmlFor="capture-status"
          className="text-xs font-bold tracking-wide text-slate-400"
        >
          DEMO CAPTURE STATUS
        </label>

        <select
          id="capture-status"
          value={status}
          onChange={(event) =>
          setStatus(event.target.value as CaptureUIStatus)
          }
          className="mt-3 w-full rounded-md border border-[#35516E] bg-[#071426] p-3 text-sm text-white focus:outline-2 focus:outline-cyan-400"
          >
          <option value="SUBMITTING">Submitting</option>
          <option value="PENDING">Pending</option>
          <option value="PROCESSING">Processing</option>
          <option value="SUCCEEDED">Succeeded</option>
          <option value="REJECTED">Rejected</option>
          <option value="FAILED">Failed</option>
          <option value="NETWORK_ERROR">Network Error</option>
        </select>

        <p className="mt-3 text-xs leading-relaxed text-slate-400">
          UI preview only. Territory values are mock data.
          GPS and backend integration are pending.
        </p>
      </div>

      {/* BACK TO MAP */}
      <button
        type="button"
        onClick={onBack}
        className="flex w-full items-center justify-center gap-3 rounded-md bg-lime-400 px-4 py-4 font-black text-[#071426] transition-colors hover:bg-lime-300"
      >
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="m12 19-7-7 7-7" />
          <path d="M5 12h14" />
        </svg>

        BACK TO MAP
      </button>
    </section>
  );
}
