
import { useEffect, useState } from "react";

type ActiveRunProps = {
  onFinish: (seconds: number) => void;
  onCancel: () => void;
};

export default function ActiveRun({
  onFinish,
  onCancel,
}: ActiveRunProps) {
  const [seconds, setSeconds] = useState(0);
  const [paused, setPaused] = useState(false);
  const [showCancel, setShowCancel] = useState(false);

  useEffect(() => {
    if (paused) return;

    const timer = window.setInterval(() => {
      setSeconds((previous) => previous + 1);
    }, 1000);

    return () => window.clearInterval(timer);
  }, [paused]);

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
          ACTIVE SESSION
        </p>

        <p className="text-xs text-slate-400">
          UI PREVIEW
        </p>
      </header>

      {/* RUNNING STATUS */}
      <div
        role="status"
        className={`flex items-center justify-center gap-3 ${
          paused ? "text-yellow-400" : "text-lime-400"
        }`}
      >
        <span
          aria-hidden="true"
          className={`h-2.5 w-2.5 shrink-0 rounded-full ${
            paused ? "bg-yellow-400" : "bg-lime-400"
          }`}
        />

        <h1 className="text-xl font-black tracking-wide sm:text-2xl">
          {paused ? "RUN PAUSED" : "RUN IN PROGRESS"}
        </h1>
      </div>

      {/* TIMER */}
      <div className="py-5 text-center">

        <p className="text-xs font-bold tracking-widest text-slate-400">
          ELAPSED TIME
        </p>

        <p
          className={`mt-3 text-4xl font-black tabular-nums sm:text-6xl ${
            paused ? "text-yellow-400" : "text-lime-400"
          }`}
        >
          {elapsedTime}
        </p>
      </div>

      {/* MAP PLACEHOLDER */}
      <div className="flex h-56 flex-col items-center justify-center rounded-md border border-dashed border-[#35516E] bg-[#0D2038] p-4 text-center">

        <svg
          width="48"
          height="48"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="text-slate-500"
          aria-hidden="true"
        >
          <path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3z" />
          <path d="M9 3v15M15 6v15" />
        </svg>

        <p className="mt-4 text-sm font-bold tracking-wide text-slate-300">
          GPS MAP PLACEHOLDER
        </p>

        <p className="mt-2 text-xs text-slate-400 sm:text-sm">
          GPS integration pending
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

        {/* PACE */}
        <div className="rounded-md border border-[#35516E] bg-[#0D2038] p-4">

          <p className="text-xs font-bold tracking-wide text-slate-400">
            PACE
          </p>

          <p className="mt-2 text-2xl font-black text-white">
            —
            <span className="ml-2 text-sm">/km</span>
          </p>
        </div>
      </div>

      {/* PAUSE AND FINISH BUTTONS */}
      <div className="grid grid-cols-2 gap-3">

        {/* PAUSE / RESUME */}
        <button
          type="button"
          onClick={() => setPaused((previous) => !previous)}
          className="flex items-center justify-center gap-2 rounded-md border border-[#35516E] bg-[#19324D] px-2 py-4 text-sm font-black text-white transition-colors hover:bg-[#29445F] sm:text-base"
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
            {paused ? (
              <path d="m8 5 12 7-12 7z" />
            ) : (
              <>
                <rect x="6" y="4" width="4" height="16" />
                <rect x="14" y="4" width="4" height="16" />
              </>
            )}
          </svg>

          {paused ? "RESUME" : "PAUSE"}
        </button>

        {/* FINISH RUN */}
        <button
          type="button"
          onClick={() => onFinish(seconds)}
          className="flex items-center justify-center gap-2 rounded-md bg-lime-400 px-2 py-4 text-sm font-black text-[#071426] transition-colors hover:bg-lime-300 sm:text-base"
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
            <path d="M5 21V3" />
            <path d="M5 4h14l-4 5 4 5H5" />
          </svg>

          FINISH RUN
        </button>
      </div>

      {/* CANCEL RUN */}
<button
  type="button"
  onClick={() => setShowCancel(true)}
  className="w-full rounded-md border border-transparent py-3 text-sm font-bold text-rose-400 transition-colors hover:border-rose-400/40 hover:bg-rose-400/10"
>
  CANCEL RUN
</button>
    
{/* CANCEL CONFIRMATION MODAL */}
{showCancel && (
  <div
    className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
    onClick={() => setShowCancel(false)}
  >
    <div
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="cancel-title"
      aria-describedby="cancel-description"
      onClick={(event) => event.stopPropagation()}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          setShowCancel(false);
        }
      }}
      className="w-full max-w-md space-y-5 rounded-lg border border-[#35516E] bg-[#0D2038] p-5 text-white sm:p-6"
    >
      {/* HEADER */}
      <div className="flex items-start gap-4">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-md border border-rose-400/30 bg-rose-400/10 text-rose-400">
          <svg
            width="26"
            height="26"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
            <path d="M12 9v4" />
            <path d="M12 17h.01" />
          </svg>
        </div>

        <div>
          <h2
            id="cancel-title"
            className="text-xl font-black text-white"
          >
            CANCEL RUN?
          </h2>

          <p
            id="cancel-description"
            className="mt-2 text-sm leading-relaxed text-slate-400"
          >
            Your current session will be discarded.
            This action cannot be undone.
          </p>
        </div>
      </div>

      {/* ACTION BUTTONS */}
      <div className="grid grid-cols-2 gap-3 border-t border-[#35516E] pt-5">
        <button
          type="button"
          autoFocus
          onClick={() => setShowCancel(false)}
          className="rounded-md border border-[#35516E] bg-[#19324D] px-2 py-3 text-xs font-bold text-white transition-colors hover:bg-[#29445F] sm:text-sm"
        >
          KEEP RUNNING
        </button>

        <button
          type="button"
          onClick={() => {
            setShowCancel(false);
            onCancel();
          }}
          className="rounded-md bg-rose-600 px-2 py-3 text-xs font-bold text-white transition-colors hover:bg-rose-500 sm:text-sm"
        >
          CANCEL RUN
        </button>
      </div>
    </div>
  </div>
)}

    </section>
  );
}
