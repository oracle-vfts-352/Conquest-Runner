
type DashboardPlayer = {
  name: string;
  score: number;
  territories: number;
  avatar?: string;
  avatarColor?: string;
};

type GameDashboardProps = {
  player?: DashboardPlayer;
  rank: number | null;
  onStartRun: () => void;
};

export default function GameDashboard({
  player,
  rank,
  onStartRun,
}: GameDashboardProps) {
  const playerName = player?.name ?? "Guest Runner";
  const playerAvatar = player?.avatar ?? "🏃";
  const playerColor = player?.avatarColor ?? "#A3FF12";

  return (
    <section className="w-full max-w-7xl overflow-hidden rounded-2xl border border-[#263F5D] bg-[#071426] font-sans text-white shadow-[0_15px_45px_#07142633]">
      {/* TOP HEADER */}
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#29405F] bg-[#0A1B31] px-5 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl border border-lime-400 bg-lime-400/10 text-3xl">
            🏃
          </div>

          <div>
            <h2 className="text-2xl font-black tracking-tight italic sm:text-3xl">
              Conquest
              <span className="text-lime-400">Runner</span>
            </h2>

            <p className="text-xs text-slate-400">
              RUN YOUR ROUTE. CLAIM THE MAP.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div
            className="flex h-12 w-12 items-center justify-center rounded-full border-2 border-lime-400 text-2xl"
            style={{ backgroundColor: playerColor }}
            aria-hidden="true"
          >
            {playerAvatar}
          </div>

          <div className="min-w-0">
            <p className="max-w-36 truncate font-bold">
              {playerName}
            </p>
            <p className="text-xs text-lime-400">
              RUNNER PROFILE
            </p>
          </div>
        </div>
      </header>

      {/* PLAYER PROGRESS */}
      <div className="grid gap-4 border-b border-[#29405F] bg-[#0D2038] p-5 sm:grid-cols-3">
        <div className="sm:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-bold text-slate-300">
              🏆 YOUR CONQUEST PROGRESS
            </p>
            <span className="rounded-md border border-lime-400/50 px-3 py-1 text-xs font-bold text-lime-400">
              PROFILE STATS
            </span>
          </div>

          <p className="text-3xl font-black text-lime-400">
            {(player?.score ?? 0).toLocaleString()}
            <span className="ml-2 text-sm text-slate-400">
              POINTS
            </span>
          </p>

          <p className="mt-2 text-xs text-slate-400">
            Points update after verified runs are
            connected to the game backend.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-xl border border-[#35516E] bg-[#071426] p-3">
            <p className="text-xs text-slate-400">
              TERRITORIES
            </p>
            <p className="mt-2 text-2xl font-black text-lime-400">
              {player?.territories ?? 0}
            </p>
          </div>

          <div className="rounded-xl border border-[#35516E] bg-[#071426] p-3">
            <p className="text-xs text-slate-400">
              RANK
            </p>
            <p className="mt-2 text-2xl font-black text-white">
              {rank === null ? "—" : `#${rank}`}
            </p>
          </div>
        </div>
      </div>

      {/* MAIN GAME AREA */}
      <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1fr)_290px]">
        {/* MAP PLACEHOLDER */}
        <div className="relative flex min-h-[390px] flex-col overflow-hidden rounded-2xl border border-[#345477] bg-[#102B40] sm:min-h-[520px]">
          {/* Decorative map grid, not GPS data */}
          <div
            aria-hidden="true"
            className="absolute inset-0 opacity-50"
            style={{
              backgroundImage:
                "linear-gradient(35deg, transparent 47%, #33516A 48%, #33516A 50%, transparent 51%), linear-gradient(125deg, transparent 47%, #294961 48%, #294961 50%, transparent 51%), linear-gradient(#1B394B 1px, transparent 1px), linear-gradient(90deg, #1B394B 1px, transparent 1px)",
              backgroundSize:
                "160px 160px, 210px 210px, 32px 32px, 32px 32px",
            }}
          />

          {/* Map heading */}
          <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 p-4">
            <div className="rounded-xl border border-[#416181] bg-[#071426]/95 px-4 py-3 shadow-lg">
              <p className="font-black text-lime-400">
                🗺️ TERRITORY MAP
              </p>
              <p className="text-xs text-slate-300">
                Waiting for GPS integration
              </p>
            </div>

            <div className="rounded-lg border border-yellow-400/50 bg-[#071426] px-3 py-2 text-xs font-bold text-yellow-300">
              ● PREVIEW ONLY
            </div>
          </div>

          {/* Center map placeholder */}
          <div className="relative z-10 flex flex-1 flex-col items-center justify-center gap-4 px-5 text-center">
            <div className="flex h-24 w-24 items-center justify-center rounded-full border-4 border-lime-400 bg-lime-400/10 text-5xl shadow-[0_0_35px_#A3FF1240]">
              📍
            </div>

            <h3 className="text-2xl font-black">
              YOUR CONQUEST STARTS HERE
            </h3>

            <p className="max-w-sm text-sm leading-relaxed text-slate-300">
              Your GPS route, location and captured
              territories will appear here when the
              map component is connected.
            </p>
          </div>

          <div className="relative z-10 flex justify-between gap-3 border-t border-[#35516E] bg-[#071426]/95 p-4 text-xs text-slate-300">
            <span>📍 GPS: NOT CONNECTED</span>
            <span>🛡️ MAP PENDING</span>
          </div>
        </div>

        {/* RIGHT SIDE PANEL */}
        <aside className="flex flex-col gap-4">
          {/* RUN STATUS */}
          <div className="rounded-2xl border border-[#35516E] bg-[#0D2038] p-5">
            <div className="mb-5 flex items-center justify-between gap-2">
              <h3 className="text-lg font-black text-lime-400">
                ● RUN SESSION
              </h3>

              <span className="rounded bg-slate-700 px-2 py-1 text-[10px] font-bold">
                INACTIVE
              </span>
            </div>

            <div className="mb-5 flex items-center justify-between">
              <span className="text-sm text-slate-300">
                GPS Connection
              </span>
              <span className="text-sm font-bold text-yellow-300">
                Pending
              </span>
            </div>

            <div className="space-y-5 border-t border-[#35516E] pt-5">
              <div>
                <p className="text-sm text-slate-400">
                  ⏱️ Duration
                </p>
                <p className="mt-1 text-3xl font-black">
                  00:00
                </p>
              </div>

              <div>
                <p className="text-sm text-slate-400">
                  📍 Distance
                </p>
                <p className="mt-1 text-3xl font-black">
                  0.00
                  <span className="ml-2 text-base text-slate-400">
                    km
                  </span>
                </p>
              </div>

              <div>
                <p className="text-sm text-slate-400">
                  ⚡ Average Pace
                </p>
                <p className="mt-1 text-3xl font-black">
                  --:--
                  <span className="ml-2 text-base text-slate-400">
                    /km
                  </span>
                </p>
              </div>
            </div>

            <button
              type="button"
              onClick={onStartRun}
              className="mt-6 w-full rounded-xl border-2 border-lime-300 bg-lime-400 px-5 py-4 text-lg font-black text-[#071426] shadow-[0_0_20px_#A3FF1250] transition-all hover:-translate-y-1 hover:bg-lime-300 hover:shadow-[0_0_30px_#A3FF1280] active:translate-y-0"
            >
              ▶ START RUN
            </button>

            <p className="mt-3 text-center text-xs text-slate-400">
              UI preview — real tracking is not enabled.
            </p>
          </div>

          {/* TERRITORY PANEL */}
          <div className="rounded-2xl border border-[#35516E] bg-[#0D2038] p-5">
            <h3 className="mb-4 text-lg font-black">
              👑 TERRITORY
            </h3>

            <div className="flex items-center gap-4">
              <div className="flex h-16 w-16 items-center justify-center rounded-xl border-2 border-lime-400 bg-lime-400/10 text-3xl">
                🛡️
              </div>

              <div>
                <p className="text-sm text-slate-400">
                  Last captured area
                </p>
                <p className="text-2xl font-black">
                  —
                </p>
                <p className="text-xs text-lime-400">
                  Awaiting verified capture
                </p>
              </div>
            </div>
          </div>
        </aside>
      </div>

      {/* BOTTOM INFO CARDS */}
      <div className="grid gap-4 px-4 pb-5 md:grid-cols-3">
        <div className="rounded-xl border border-[#35516E] bg-[#0D2038] p-5">
          <h3 className="font-black text-white">
            🔥 RECENT ACTIVITY
          </h3>
          <p className="mt-4 text-sm text-slate-400">
            No verified activity connected yet.
          </p>
        </div>

        <div className="rounded-xl border border-[#35516E] bg-[#0D2038] p-5">
          <h3 className="font-black text-white">
            ⚙️ RUN PROCESSING
          </h3>
          <p className="mt-4 text-sm text-slate-400">
            Ready for backend integration.
          </p>
        </div>

        <div className="rounded-xl border border-[#35516E] bg-[#0D2038] p-5">
          <h3 className="font-black text-white">
            🏆 RUNNER RANKING
          </h3>
          <p className="mt-4 text-sm text-slate-400">
            Your current rank
          </p>
          <p className="mt-2 text-3xl font-black text-lime-400">
            {rank === null ? "—" : `#${rank}`}
          </p>
        </div>
      </div>
    </section>
  );
}
