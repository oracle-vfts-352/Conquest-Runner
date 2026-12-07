
import NavigationIcon from "./NavigationIcon";
import type {
  PlayerMeResponse,
  TerritoriesResponse,
} from "../api/types";

type DashboardPlayer = {
  name: string;
  score: number;
  territories: number;
  avatar?: string;
  avatarColor?: string;
};

type GameDashboardProps = {
  player?: DashboardPlayer;
  playerData?: PlayerMeResponse;
  territoryData?: TerritoriesResponse;
  rank: number | null;
  onStartRun: () => void;
};

export default function GameDashboard({
  player,
  playerData,
  territoryData,
  rank,
  onStartRun,
}: GameDashboardProps) {
  const playerName = player?.name ?? "Guest Runner";
  const playerAvatar = player?.avatar ?? "🏃";
  const playerColor = player?.avatarColor ?? "#A3FF12";

  return (
    <section className="w-full max-w-7xl overflow-hidden rounded-lg border border-[#263F5D] bg-[#071426] text-left font-sans text-white">

      {/* TOP HEADER */}
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-[#29405F] bg-[#0A1B31] px-4 py-5 sm:px-6">

        <div className="border-l-4 border-lime-400 pl-4">
          <p className="text-xs font-bold tracking-[0.2em] text-cyan-400">
            CONQUESTRUNNER
          </p>

          <h2 className="m-0! text-xl! font-black! tracking-tight text-white! sm:text-3xl!">
            COMMAND CENTER
          </h2>

          <p className="mt-1 text-xs text-slate-400">
            RUN YOUR ROUTE. CLAIM THE MAP.
          </p>
        </div>

        <div className="flex min-w-0 items-center gap-3">
          <div
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md border border-white/20 text-2xl"
            style={{ backgroundColor: playerColor }}
            aria-hidden="true"
          >
            {playerAvatar}
          </div>

          <div className="min-w-0">
            <p className="max-w-36 truncate font-bold">
              {playerName}
            </p>

            <p className="text-xs font-semibold tracking-wide text-slate-400">
              RUNNER PROFILE
            </p>
          </div>
        </div>
      </header>

      {/* PLAYER PROGRESS */}
      <div className="border-b border-[#29405F] p-4 sm:p-6">

        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-bold tracking-wider text-slate-300">
            CONQUEST PROGRESS
          </p>

          <span className="border border-cyan-400/30 px-2 py-1 text-[10px] font-bold tracking-wider text-cyan-400">
            DEMO STATS
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">

          {/* SCORE */}
          
          <div className="col-span-2 min-w-0 rounded-md border border-[#35516E] border-l-4 border-l-lime-400 bg-[#0A1B31] p-4 sm:col-span-1">
            <p className="text-xs font-bold tracking-wider text-slate-400">
              CURRENT OWNED AREA
            </p>

            <p className="mt-2 break-words text-3xl font-black tabular-nums text-lime-400 sm:text-4xl">
              {playerData?.currentAreaM2.toLocaleString() ?? "—"}
            </p>

            <p className="mt-1 text-xs text-slate-400">
              m²
            </p>
          </div>

          {/* TERRITORIES */}
          <div className="rounded-md border border-[#35516E] border-l-4 border-l-cyan-400 bg-[#0A1B31] p-4">
            <p className="text-xs font-bold tracking-wider text-slate-400">
              TERRITORY OWNERS
            </p>

            <p className="mt-2 text-3xl font-black tabular-nums text-cyan-400 sm:text-4xl">
              {territoryData?.features.length ?? "—"}
            </p>

            <p className="mt-1 text-xs text-slate-400">
              IN LOADED DATA
            </p>
          </div>


          {/* RANK */}
          <div className="rounded-md border border-[#35516E] bg-[#0A1B31] p-4">
            <p className="text-xs font-bold tracking-wider text-slate-400">
              CURRENT RANK
            </p>

            <p className="mt-2 text-3xl font-black tabular-nums text-white sm:text-4xl">
              {rank === null ? "—" : `#${rank}`}
            </p>

            <p className="mt-1 text-xs text-slate-400">
              LEADERBOARD
            </p>
          </div>
        </div>

        <p className="mt-3 text-xs text-slate-400">
          Demonstration statistics. Points update after
          verified runs are connected to the backend.
        </p>
      </div>

      {/* MAIN GAME AREA */}
      <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1fr)_290px]">

        {/* MAP PLACEHOLDER */}
        <div className="relative flex min-h-[340px] flex-col overflow-hidden rounded-md border border-[#345477] bg-[#102B40] sm:min-h-[520px]">

          {/* Decorative grid — not GPS data */}
          <div
            aria-hidden="true"
            className="absolute inset-0 opacity-40"
            style={{
              backgroundImage:
                "linear-gradient(35deg, transparent 47%, #33516A 48%, #33516A 50%, transparent 51%), linear-gradient(125deg, transparent 47%, #294961 48%, #294961 50%, transparent 51%), linear-gradient(#1B394B 1px, transparent 1px), linear-gradient(90deg, #1B394B 1px, transparent 1px)",
              backgroundSize:
                "160px 160px, 210px 210px, 32px 32px, 32px 32px",
            }}
          />

          {/* MAP HEADER */}
          <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 border-b border-[#35516E] bg-[#071426]/90 p-4">

            <div>
              <p className="text-sm font-black tracking-wider text-cyan-400">
                TERRITORY MAP
              </p>

              <p className="mt-1 text-xs text-slate-400">
                Waiting for GPS integration
              </p>
            </div>

            <span className="border border-yellow-400/30 px-2 py-1 text-[10px] font-bold tracking-wider text-yellow-300">
              PREVIEW ONLY
            </span>
          </div>

          {/* MAP CENTER */}
          <div className="relative z-10 flex flex-1 flex-col items-center justify-center gap-4 px-5 py-8 text-center">

            <div className="flex h-20 w-20 items-center justify-center rounded-md border border-cyan-400/40 bg-[#071426]/80 text-cyan-400">
              <svg
                width="38"
                height="38"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="8" />
                <circle cx="12" cy="12" r="3" />
                <path d="M12 2v5M12 17v5M2 12h5M17 12h5" />
              </svg>
            </div>

            <h3 className="text-xl font-black tracking-wide">
              YOUR CONQUEST STARTS HERE
            </h3>

            <p className="max-w-sm text-sm leading-relaxed text-slate-300">
              Your GPS route, location and captured
              territories will appear here when the
              map component is connected.
            </p>
          </div>

          {/* MAP STATUS */}
          <div className="relative z-10 flex flex-wrap justify-between gap-3 border-t border-[#35516E] bg-[#071426]/95 p-3 text-[10px] font-semibold tracking-wide text-slate-300">

            <span className="flex items-center gap-2">
              <span className="h-2 w-2 rounded-full bg-yellow-400" />
              GPS: NOT CONNECTED
            </span>

            <span>MAP PENDING</span>
          </div>
        </div>

        {/* RIGHT SIDE PANEL */}
        <aside className="flex flex-col gap-4">

          {/* RUN SESSION */}
          <div className="rounded-md border border-[#35516E] bg-[#0A1B31] p-4">

            <div className="mb-5 flex items-center justify-between gap-2">
              <h3 className="text-sm font-black tracking-wider text-white">
                RUN SESSION
              </h3>

              <span className="border border-slate-600 px-2 py-1 text-[10px] font-bold text-slate-400">
                INACTIVE
              </span>
            </div>

            <div className="mb-5 flex items-center justify-between gap-2">
              <span className="text-sm text-slate-300">
                GPS Connection
              </span>

              <span className="text-xs font-bold text-yellow-300">
                PENDING
              </span>
            </div>

            <div className="space-y-4 border-t border-[#35516E] pt-4">

              {/* DURATION */}
              <div>
                <p className="text-xs font-bold tracking-wider text-slate-400">
                  DURATION
                </p>

                <p className="mt-1 text-4xl font-black tabular-nums text-white">
                  00:00
                </p>
              </div>

              {/* DISTANCE */}
              <div className="border-t border-[#35516E] pt-4">
                <p className="text-xs font-bold tracking-wider text-slate-400">
                  DISTANCE
                </p>

                <p className="mt-1 text-3xl font-black tabular-nums text-cyan-400">
                  0.00
                  <span className="ml-2 text-sm text-slate-400">
                    km
                  </span>
                </p>
              </div>

              {/* PACE */}
              <div className="border-t border-[#35516E] pt-4">
                <p className="text-xs font-bold tracking-wider text-slate-400">
                  AVERAGE PACE
                </p>

                <p className="mt-1 text-3xl font-black tabular-nums">
                  --:--
                  <span className="ml-2 text-sm text-slate-400">
                    /km
                  </span>
                </p>
              </div>
            </div>

            {/* START RUN BUTTON */}
            <button
              type="button"
              onClick={onStartRun}
              className="mt-6 flex w-full items-center justify-center gap-3 rounded-md bg-lime-400 px-4 py-4 text-sm font-black tracking-widest text-[#071426] transition-colors hover:bg-lime-300 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-lime-400 active:bg-lime-500"
            >
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="currentColor"
                aria-hidden="true"
              >
                <path d="M7 4l14 8-14 8z" />
              </svg>

              START RUN
            </button>

            <p className="mt-3 text-center text-xs text-slate-400">
              UI preview — real tracking is not enabled.
            </p>
          </div>

          {/* TERRITORY PANEL */}
          <div className="rounded-md border border-[#35516E] bg-[#0A1B31] p-4">

            <h3 className="mb-4 border-b border-[#35516E] pb-3 text-sm font-black tracking-wider">
              TERRITORY
            </h3>

            <div className="flex items-center gap-4">

              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-md border border-cyan-400/30 bg-cyan-400/5 text-cyan-400">
                <svg
                  width="26"
                  height="26"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M12 2l9 5v10l-9 5-9-5V7z" />
                  <path d="M12 2v20M3 7l18 10M21 7L3 17" />
                </svg>
              </div>

              <div>
                <p className="text-xs text-slate-400">
                  LAST CAPTURED AREA
                </p>

                <p className="text-2xl font-black">
                  —
                </p>

                <p className="text-xs text-cyan-400">
                  Awaiting verified capture
                </p>
              </div>
            </div>
          </div>
        </aside>
      </div>

      {/* BOTTOM INFO CARDS */}
      <div className="grid gap-4 px-4 pb-5 md:grid-cols-3">

        <div className="rounded-md border border-[#35516E] bg-[#0A1B31] p-4">
          <h3 className="border-b border-[#35516E] pb-3 text-sm font-black tracking-wider">
            RECENT ACTIVITY
          </h3>

          <p className="mt-4 text-sm text-slate-400">
            No verified activity connected yet.
          </p>
        </div>

        <div className="rounded-md border border-[#35516E] bg-[#0A1B31] p-4">
          <h3 className="border-b border-[#35516E] pb-3 text-sm font-black tracking-wider">
            RUN PROCESSING
          </h3>

          <p className="mt-4 text-sm text-slate-400">
            Ready for backend integration.
          </p>
        </div>

        <div className="rounded-md border border-[#35516E] bg-[#0A1B31] p-4">

          <div className="flex items-center justify-between gap-2 border-b border-[#35516E] pb-3">
            <h3 className="text-sm font-black tracking-wider">
              RUNNER RANKING
            </h3>

            <span className="text-lime-400">
              <NavigationIcon name="leaderboard" />
            </span>
          </div>

          <p className="mt-4 text-xs text-slate-400">
            YOUR CURRENT RANK
          </p>

          <p className="mt-2 text-3xl font-black tabular-nums text-lime-400">
            {rank === null ? "—" : `#${rank}`}
          </p>
        </div>
      </div>
    </section>
  );
}
