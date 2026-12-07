
import NavigationIcon from "./NavigationIcon";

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

// Calculate average pace
function formatPace(
  distanceKm: number,
  durationSeconds: number
): string {
  if (distanceKm <= 0 || durationSeconds <= 0) {
    return "--:--";
  }

  const paceSeconds = Math.round(
    durationSeconds / distanceKm
  );

  const minutes = Math.floor(paceSeconds / 60);
  const seconds = paceSeconds % 60;

  return `${minutes}:${String(seconds).padStart(2, "0")}`;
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
    <section className="w-full min-w-0 rounded-lg border border-[#35516E] bg-[#071426] p-3 text-left text-white sm:p-6">

      {/* PAGE HEADER */}
      <header className="mb-5 flex items-center gap-3 border-b border-[#35516E] pb-5">

        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md border border-lime-400/40 bg-lime-400/10 text-lime-400 sm:h-14 sm:w-14">
          <NavigationIcon name="history" />
        </div>

        <div className="min-w-0">
          <h2 className="text-xl font-black tracking-wide text-white sm:text-3xl">
            RUNNING HISTORY
          </h2>

          <p className="mt-1 text-xs text-slate-400 sm:text-sm">
            Your running activities and stats.
          </p>
        </div>
      </header>

      <p className="mb-5 text-xs text-slate-400">
        Preview records — not connected to the backend.
      </p>

      {/* SUMMARY */}
      <div className="mb-6 grid grid-cols-2 gap-3">

        {/* TOTAL RUNS */}
        <div className="min-w-0 rounded-md border border-[#35516E] border-l-4 border-l-lime-400 bg-[#0D2038] p-3 sm:p-5">

          <p className="text-[10px] font-bold tracking-wide text-slate-400 sm:text-sm">
            TOTAL RUNS
          </p>

          <p className="mt-2 text-2xl font-black tabular-nums text-lime-400 sm:text-4xl">
            {totalRuns}
          </p>
        </div>

        {/* TOTAL DISTANCE */}
        <div className="min-w-0 rounded-md border border-[#35516E] border-l-4 border-l-cyan-400 bg-[#0D2038] p-3 sm:p-5">

          <p className="text-[10px] font-bold tracking-wide text-slate-400 sm:text-sm">
            TOTAL DISTANCE
          </p>

          <p className="mt-2 break-words text-2xl font-black tabular-nums text-cyan-400 sm:text-4xl">
            {totalDistance.toFixed(2)}

            <span className="ml-1 text-xs sm:text-lg">
              km
            </span>
          </p>
        </div>
      </div>

      {/* RUN RECORDS */}
      {records.length === 0 ? (
        <div className="rounded-md border border-dashed border-[#35516E] bg-[#0D2038] p-8 text-center">

          <p className="font-black text-white">
            NO RUNNING HISTORY YET
          </p>

          <p className="mt-2 text-sm text-slate-400">
            Your completed runs will appear here.
          </p>
        </div>
      ) : (
        <ol className="space-y-3">
          {records.map((record) => (
            <li
              key={record.id}
              className="rounded-md border border-[#35516E] bg-[#0D2038] p-3 transition-colors hover:border-cyan-400/60 sm:p-5"
            >

              {/* RECORD HEADER */}
              <div className="flex items-center gap-3">

                {/* CALENDAR ICON */}
                <svg
                  width="22"
                  height="22"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="shrink-0 text-slate-400"
                  aria-hidden="true"
                >
                  <rect
                    x="3"
                    y="5"
                    width="18"
                    height="16"
                    rx="2"
                  />
                  <path d="M16 3v4M8 3v4M3 10h18" />
                </svg>

                <div className="min-w-0">
                  <h3 className="break-words text-base font-bold text-white sm:text-lg">
                    {record.title}
                  </h3>

                  <p className="mt-1 text-xs text-slate-400 sm:text-sm">
                    {record.date}
                  </p>
                </div>
              </div>

              {/* RUN STATISTICS */}
              <div className="mt-5 grid grid-cols-3 gap-2 border-t border-[#35516E] pt-4 sm:gap-4">

                {/* DISTANCE */}
                <div className="min-w-0">
                  <p className="text-[10px] font-semibold tracking-wide text-slate-400 sm:text-xs">
                    DISTANCE
                  </p>

                  <p className="mt-2 break-words text-lg font-black tabular-nums text-lime-400 sm:text-2xl">
                    {record.distanceKm.toFixed(2)}

                    <span className="ml-1 text-xs">
                      km
                    </span>
                  </p>
                </div>

                {/* DURATION */}
                <div className="min-w-0">
                  <p className="text-[10px] font-semibold tracking-wide text-slate-400 sm:text-xs">
                    DURATION
                  </p>

                  <p className="mt-2 break-words text-lg font-black tabular-nums text-white sm:text-2xl">
                    {formatDuration(record.durationSeconds)}
                  </p>
                </div>

                {/* PACE */}
                <div className="min-w-0">
                  <p className="text-[10px] font-semibold tracking-wide text-slate-400 sm:text-xs">
                    PACE
                  </p>

                  <p className="mt-2 break-words text-lg font-black tabular-nums text-cyan-400 sm:text-2xl">
                    {formatPace(
                      record.distanceKm,
                      record.durationSeconds
                    )}
                  </p>

                  <p className="text-[10px] text-slate-400">
                    /km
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
