import MapView from "../features/map/MapView";
import type { ActiveRunSession } from "../features/recording/useActiveRunSession";
import { useEffect, useState } from "react";

type ActiveRunProps = {
  onFinish: (seconds: number) => void;
  onCancel: () => void;
  runSession?: ActiveRunSession;
};

export default function ActiveRun({
  onFinish,
  onCancel,
  runSession,
}: ActiveRunProps) {
  const [previewSeconds, setPreviewSeconds] = useState(0);
  const [previewPaused, setPreviewPaused] = useState(false);
  const [showCancel, setShowCancel] = useState(false);

  const isLive = runSession !== undefined;

  const seconds =
    runSession?.elapsedSeconds ?? previewSeconds;

  const paused = runSession
    ? runSession.recorderStatus === "paused"
    : previewPaused;

  const distanceMeters = runSession?.distanceMeters ?? 0;

  useEffect(() => {
    if (isLive || previewPaused) return;

    const timer = window.setInterval(() => {
      setPreviewSeconds((previous) => previous + 1);
    }, 1000);

    return () => window.clearInterval(timer);
  }, [isLive, previewPaused]);

  function handlePauseResume() {
    if (runSession) {
      if (paused) {
        runSession.resumeRecording();
      } else {
        runSession.pauseRecording();
      }
    } else {
      setPreviewPaused((previous) => !previous);
    }
  }

  const canFinish =
    !runSession ||
    runSession.recorderStatus === "recording" ||
    runSession.recorderStatus === "paused";

  const paceSeconds =
    distanceMeters > 0
      ? Math.round(seconds / (distanceMeters / 1000))
      : 0;

  const pace = distanceMeters > 0
    ? `${Math.floor(paceSeconds / 60)}:${String(
        paceSeconds % 60
      ).padStart(2, "0")}`
    : "--:--";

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
          {isLive ? "LIVE GPS SESSION" : "UI PREVIEW"}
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
      {/* LIVE GPS MAP */}
        <div className="h-[350px] w-full overflow-hidden rounded-md border border-[#35516E]">
          {runSession ? (
            <MapView
              center={
                runSession.activePosition
                  ? [
                      runSession.activePosition.longitude,
                      runSession.activePosition.latitude,
                    ]
                  : [135.1955, 34.6901]
              }
              zoom={16}
              routeLines={runSession.routeLines}
              activePosition={runSession.activePosition}
            />
          ) : (
            <div className="flex h-full items-center justify-center bg-[#0D2038] text-slate-400">
              GPS MAP PREVIEW
            </div>
          )}
        </div>

        {runSession && (
          <p className="text-center text-xs font-bold text-cyan-400">
            GPS: {runSession.recorderStatus.toUpperCase()}
          </p>
        )}

        {runSession?.gpsError && (
          <p role="alert" className="text-sm text-rose-400">
            {runSession.gpsError}
          </p>
        )}

        {runSession?.gpsWarning && (
          <p role="status" className="text-sm text-yellow-400">
            {runSession.gpsWarning}
          </p>
        )}

      {/* RUNNING STATISTICS */}
      <div className="grid grid-cols-2 gap-3">

        {/* DISTANCE */}
        <div className="rounded-md border border-[#35516E] border-l-4 border-l-cyan-400 bg-[#0D2038] p-4">

          <p className="text-xs font-bold tracking-wide text-slate-400">
            DISTANCE
          </p>

          <p className="mt-2 text-2xl font-black text-cyan-400">
            {isLive ? (distanceMeters / 1000).toFixed(2) : "—"}
            <span className="ml-2 text-sm">km</span>
          </p>
        </div>

        {/* PACE */}
        <div className="rounded-md border border-[#35516E] bg-[#0D2038] p-4">

          <p className="text-xs font-bold tracking-wide text-slate-400">
            PACE
          </p>

          <p className="mt-2 text-2xl font-black text-white">
            {pace}
            <span className="ml-2 text-sm">/km</span>
          </p>
        </div>
      </div>

      {/* PAUSE AND FINISH BUTTONS */}
      <div className="grid grid-cols-2 gap-3">

        {/* PAUSE / RESUME */}
        <button
          type="button"
          onClick={handlePauseResume}
          disabled={!canFinish}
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
          disabled={!canFinish}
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
