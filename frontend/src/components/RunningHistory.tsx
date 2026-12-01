
export type RunRecord = {
  id: string;
  title: string;
  date: string;
  distanceKm: number;
  durationSeconds: number;
};

type RunningHistoryProps = {
  records: RunRecord[];
};

function formatDuration(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;

  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
  }

  return `${minutes}:${String(secs).padStart(2, "0")}`;
}

function getRunIcon(title: string): string {
  const name = title.toLowerCase();

  if (name.includes("morning")) return "☀️";
  if (name.includes("evening")) return "🌙";

  return "🏃";
}

export default function RunningHistory({
  records,
}: RunningHistoryProps) {
  const totalRuns = records.length;

  const totalDistance = records.reduce(
    (sum, run) => sum + run.distanceKm,
    0
  );

  return (
    <section className="w-full rounded-2xl border border-cyan-300/60 bg-gradient-to-br from-[#0C3034] via-[#0B2030] to-[#061421] p-5 text-white shadow-[0_0_28px_#22D3EE20] sm:p-8">

      {/* PAGE HEADER */}
      <header className="mb-7 flex items-center gap-4">
        <div className="flex h-14 w-14 items-center justify-center rounded-xl border border-lime-400 bg-lime-400/10 text-3xl shadow-[0_0_18px_#A3FF1240]">
          🕒
        </div>

        <div>
          <h2 className="text-2xl font-black text-white sm:text-3xl">
            RUNNING HISTORY
          </h2>

          <p className="mt-1 text-sm text-slate-300">
            Your running activities and stats.
          </p>
        </div>
      </header>

      <p className="mb-5 text-xs text-slate-400">
        Preview records — not connected to the backend.
      </p>

      {/* SUMMARY */}
      <div className="mb-7 grid grid-cols-1 gap-4 sm:grid-cols-2">

        <div className="rounded-xl border border-lime-400 bg-gradient-to-r from-[#15412B] to-[#0B2830] p-5 shadow-[0_0_18px_#A3FF1235]">
          <div className="flex items-center gap-2">
            <span className="text-xl">🏃</span>
            <p className="text-sm font-bold text-slate-200">
              TOTAL RUNS
            </p>
          </div>

          <p className="mt-3 text-4xl font-black text-lime-300">
            {totalRuns}
          </p>
        </div>

        <div className="rounded-xl border border-cyan-400 bg-gradient-to-r from-[#103F46] to-[#0B2830] p-5 shadow-[0_0_18px_#22D3EE35]">
          <div className="flex items-center gap-2">
            <span className="text-xl">📍</span>
            <p className="text-sm font-bold text-slate-200">
              TOTAL DISTANCE
            </p>
          </div>

          <p className="mt-3 text-4xl font-black text-cyan-300">
            {totalDistance.toFixed(2)}
            <span className="ml-2 text-lg">km</span>
          </p>
        </div>

      </div>

      {/* RUN CARDS */}
      {records.length === 0 ? (
        <div className="rounded-xl border border-dashed border-cyan-300/50 bg-[#10283A] p-8 text-center">
          <p className="font-black text-white">
            NO RUNNING HISTORY YET
          </p>

          <p className="mt-2 text-sm text-slate-400">
            Your completed runs will appear here.
          </p>
        </div>
      ) : (
        <ol className="space-y-4">
          {records.map((record) => (
            <li
              key={record.id}
              className="rounded-xl border border-cyan-300/60 bg-gradient-to-r from-[#103C3D] to-[#0B2230] p-5 shadow-[0_0_14px_#22D3EE20] transition-all duration-200 hover:-translate-y-1 hover:border-lime-400 hover:shadow-[0_0_22px_#A3FF1228]"
            >

              <div className="flex items-center gap-4">
                <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl border border-lime-400 bg-lime-400/10 text-3xl shadow-[0_0_12px_#A3FF1230]">
                  {getRunIcon(record.title)}
                </div>

                <div className="min-w-0">
                  <h3 className="break-words text-xl font-black text-white">
                    {record.title}
                  </h3>

                  <p className="mt-1 text-sm text-slate-300">
                    {record.date}
                  </p>
                </div>
              </div>

              <div className="mt-5 grid grid-cols-2 gap-4 border-t border-cyan-300/30 pt-4">

                <div>
                  <p className="text-xs font-bold text-slate-400">
                    DISTANCE
                  </p>

                  <p className="mt-1 text-xl font-black text-cyan-300">
                    {record.distanceKm.toFixed(2)} km
                  </p>
                </div>

                <div className="border-l border-cyan-300/30 pl-4">
                  <p className="text-xs font-bold text-slate-400">
                    DURATION
                  </p>

                  <p className="mt-1 text-xl font-black text-white">
                    {formatDuration(record.durationSeconds)}
                  </p>
                </div>

              </div>
            </li>
          ))}
        </ol>
      )}

    </section>
  );
}
