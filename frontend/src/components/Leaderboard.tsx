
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
      className="w-full min-w-0 max-w-5xl rounded-2xl border border-cyan-300/60 bg-gradient-to-br from-[#0D3037] via-[#0B2031] to-[#061421] p-3 text-white shadow-[0_0_24px_#22D3EE22] sm:p-8"
    >
      <header className="mb-5 flex items-center gap-3 sm:mb-7 sm:gap-4">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-lime-400/70 bg-lime-400/10 text-2xl shadow-[0_0_18px_#A3FF1230] sm:h-14 sm:w-14 sm:text-3xl">
          🏆
        </div>

        <div>
          <h2 className="text-xl font-black text-white sm:text-3xl">
            RANKINGS
          </h2>

          <p className="text-xs text-slate-300 sm:text-sm">
            Leaderboard — top players by points.
          </p>
        </div>
      </header>

      <p className="mb-4 text-xs text-slate-400 sm:mb-5">
        Demo rankings — sample player data
      </p>

      {rankedPlayers.length === 0 ? (
        <div
          role="status"
          className="rounded-xl border border-dashed border-cyan-300/40 bg-[#10283A] p-8 text-center text-slate-300"
        >
          No players found.
        </div>
      ) : (
        <ol className="space-y-3 sm:space-y-4">
          {rankedPlayers.map((player, index) => {
            const first = index === 0;

            return (
              <li
                key={player.id}
                className={`flex items-center gap-2 rounded-xl border p-3 transition-all duration-200 hover:-translate-y-0.5 sm:gap-4 sm:p-5 ${
                  first
                    ? "border-2 border-lime-400 bg-gradient-to-r from-[#16482E] to-[#082C31] shadow-[0_0_22px_#A3FF1240]"
                    : "border-cyan-300/50 bg-gradient-to-r from-[#142F42] to-[#0B2130] hover:border-cyan-300 hover:shadow-[0_0_18px_#22D3EE30]"
                }`}
              >
                {/* Rank */}
                <span
                  className={`w-7 shrink-0 text-base font-black sm:w-12 sm:text-2xl ${
                    first ? "text-lime-300" : "text-white"
                  }`}
                >
                  #{index + 1}
                </span>

                {/* Avatar */}
                <div
                  aria-hidden="true"
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border text-xl sm:h-14 sm:w-14 sm:rounded-xl sm:text-3xl ${
                    first
                      ? "border-lime-300 bg-lime-400 text-[#061421]"
                      : "border-cyan-300 bg-cyan-400/20"
                  }`}
                >
                  🏃
                </div>

                {/* Player Name */}
                <div className="min-w-0 flex-1">
                  <p
                    title={player.name}
                    className="truncate text-sm font-black text-white sm:text-lg"
                  >
                    {player.name}
                  </p>

                  <p className="whitespace-nowrap text-[10px] text-slate-300 sm:text-sm">
                    {player.territories} territories
                  </p>
                </div>

                {/* Points */}
                <span
                  className={`shrink-0 whitespace-nowrap text-sm font-black sm:text-xl ${
                    first ? "text-lime-300" : "text-cyan-300"
                  }`}
                >
                  {player.score.toLocaleString()} pts
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
