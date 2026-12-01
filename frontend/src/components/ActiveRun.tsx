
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
    <section className="w-full max-w-3xl space-y-5 rounded-2xl border border-[#35516E] bg-[#0A1B31] p-4 sm:p-8">

      {/* Running status */}
      <div className="text-center">
        <p className="text-xs font-bold text-slate-400">
          UI PREVIEW
        </p>

        <h1 className="mt-2 text-2xl font-black text-lime-400">
          {paused ? "RUN PAUSED" : "RUN IN PROGRESS"}
        </h1>
      </div>

      {/* Map placeholder */}
      <div className="flex h-56 flex-col items-center justify-center rounded-2xl border border-[#35516E] bg-[#14283B]">
        <span className="text-5xl">🗺️</span>

        <p className="mt-3 font-bold text-slate-300">
          GPS MAP PLACEHOLDER
        </p>

        <p className="mt-2 text-sm text-slate-400">
          GPS integration pending
        </p>
      </div>

      {/* Timer */}
      <div className="py-4 text-center">
        <p className="font-bold text-slate-400">
          ELAPSED TIME
        </p>

        <p className="mt-2 text-5xl font-black tabular-nums text-lime-400 sm:text-6xl">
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
            PACE
          </p>

          <p className="mt-2 text-2xl font-black">
            — /km
          </p>
        </div>
      </div>

      {/* Pause and Finish buttons */}
      <div className="grid grid-cols-2 gap-3">
        <button
          type="button"
          onClick={() => setPaused((previous) => !previous)}
          className="rounded-xl border border-[#35516E] bg-[#19324D] px-3 py-4 font-black text-white transition hover:bg-[#29445F]"
        >
          {paused ? "▶ RESUME" : "Ⅱ PAUSE"}
        </button>

        <button
          type="button"
          onClick={() => onFinish(seconds)}
          className="rounded-xl bg-lime-400 px-3 py-4 font-black text-[#071426] transition hover:bg-lime-300"
        >
          FINISH RUN
        </button>
      </div>

      {/* Cancel button */}
      <button
        type="button"
        onClick={() => {
          if (window.confirm("Are you sure you want to cancel this run?")) {
            onCancel();
          }
        }}
        className="w-full rounded-xl py-3 font-bold text-red-400 hover:bg-red-400/10"
      >
        CANCEL RUN
      </button>
    </section>
  );
}
