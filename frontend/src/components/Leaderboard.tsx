
import NavigationIcon from "./NavigationIcon";

export type LeaderboardPlayer = {
  id: string;
  name: string;
  score: number;
  territories: number;
};

type LeaderboardProps = {
  players: LeaderboardPlayer[];
};

export default function Leaderboard({
  players,
}: LeaderboardProps) {
  const rankedPlayers = [...players].sort(
    (a, b) => b.score - a.score
  );

  return (
    <section
      aria-label="Leaderboard"
      className="w-full min-w-0 max-w-5xl rounded-lg border border-[#35516E] bg-[#071426] p-3 text-left text-white sm:p-6"
    >
      {/* HEADER */}
      <header className="mb-5 flex items-center gap-3 border-b border-[#35516E] pb-5 sm:gap-4">

        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md border border-lime-400/40 bg-lime-400/10 text-lime-400 sm:h-14 sm:w-14">
          <NavigationIcon name="leaderboard" />
        </div>

        <div>
          <h2 className="text-xl font-black tracking-wide text-white sm:text-3xl">
            RANKINGS
          </h2>

          <p className="text-xs text-slate-400 sm:text-sm">
            Leaderboard — top players by points.
          </p>
        </div>
      </header>

      {/* DEMO LABEL */}
      <p className="mb-4 text-xs font-semibold tracking-wide text-slate-400">
        DEMO RANKINGS — SAMPLE PLAYER DATA
      </p>

      {rankedPlayers.length === 0 ? (
        <div
          role="status"
          className="rounded-md border border-dashed border-[#35516E] bg-[#0D2038] p-8 text-center text-slate-300"
        >
          No players found.
        </div>
      ) : (
        <>
          {/* COLUMN HEADINGS */}
          <div className="mb-2 flex items-center gap-3 px-3 text-[10px] font-bold tracking-wider text-slate-400 sm:px-5 sm:text-xs">
            <span className="w-9 shrink-0 sm:w-12">
              RANK
            </span>

            <span className="flex-1">
              PLAYER
            </span>

            <span>POINTS</span>
          </div>

          {/* PLAYER LIST */}
          <ol className="space-y-2 sm:space-y-3">
            {rankedPlayers.map((player, index) => {
              const first = index === 0;

              return (
                <li
                  key={player.id}
                  className={`flex items-center gap-2 rounded-md border p-3 transition-colors duration-200 sm:gap-4 sm:p-5 ${
                    first
                      ? "border-lime-400 bg-[#132B26]"
                      : "border-[#35516E] bg-[#0D2038] hover:border-cyan-400/60"
                  }`}
                >
                  {/* RANK */}
                  <span
                    className={`w-9 shrink-0 text-lg font-black tabular-nums sm:w-12 sm:text-2xl ${
                      first
                        ? "text-lime-400"
                        : "text-slate-400"
                    }`}
                  >
                    {String(index + 1).padStart(2, "0")}
                  </span>

                  {/* PLAYER ICON */}
                  <div
                    aria-hidden="true"
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-md border sm:h-12 sm:w-12 ${
                      first
                        ? "border-lime-400/40 bg-lime-400/10 text-lime-400"
                        : "border-[#35516E] bg-[#19354B] text-slate-400"
                    }`}
                  >
                    <NavigationIcon name="profile" />
                  </div>

                  {/* PLAYER NAME */}
                  <div className="min-w-0 flex-1">
                    <p
                      title={player.name}
                      className="truncate text-sm font-bold text-white sm:text-lg"
                    >
                      {player.name}
                    </p>

                    <p className="text-[10px] text-slate-400 sm:text-sm">
                      {player.territories} territories
                    </p>
                  </div>

                  {/* POINTS */}
                  <div className="shrink-0 text-right">
                    <p
                      className={`whitespace-nowrap text-sm font-black tabular-nums sm:text-xl ${
                        first
                          ? "text-lime-400"
                          : "text-cyan-400"
                      }`}
                    >
                      {player.score.toLocaleString()}
                    </p>

                    <p className="text-[10px] font-semibold tracking-wide text-slate-400">
                      PTS
                    </p>
                  </div>
                </li>
              );
            })}
          </ol>
        </>
      )}
    </section>
  );
}
