
import { useState } from "react";

export type AchievementCategory =
  | "distance"
  | "territory"
  | "consistency"
  | "ranking";

export type Achievement = {
  id: string;
  title: string;
  description: string;
  category: AchievementCategory;
  icon: string;
  progress: number;
  target: number;
  unit: string;
};

type AchievementsProps = {
  achievements: Achievement[];
};

type Filter = "all" | AchievementCategory;

const categories = [
  { id: "distance", label: "DISTANCE", icon: "🏃" },
  { id: "territory", label: "TERRITORY", icon: "🚩" },
  { id: "consistency", label: "CONSISTENCY", icon: "📅" },
  { id: "ranking", label: "RANKING", icon: "👑" },
] as const;

function isUnlocked(achievement: Achievement) {
  return achievement.progress >= achievement.target;
}

function getPercentage(achievement: Achievement) {
  if (achievement.target <= 0) return 0;

  return Math.min(
    100,
    Math.max(
      0,
      (achievement.progress / achievement.target) * 100
    )
  );
}

export default function Achievements({
  achievements,
}: AchievementsProps) {
  const [filter, setFilter] = useState<Filter>("all");

  const unlockedCount = achievements.filter(isUnlocked).length;

  const overallPercentage =
    achievements.length === 0
      ? 0
      : Math.round(
          (unlockedCount / achievements.length) * 100
        );

  const filteredAchievements =
    filter === "all"
      ? achievements
      : achievements.filter(
          (achievement) => achievement.category === filter
        );

  return (
    <section className="w-full max-w-5xl space-y-6 rounded-2xl border border-cyan-300/60 bg-gradient-to-br from-[#0D3037] via-[#0B2031] to-[#061421] p-5 text-white shadow-[0_0_24px_#22D3EE22] sm:p-8">
      <header className="flex flex-wrap items-center gap-4">
        <div
          aria-hidden="true"
          className="flex h-16 w-16 items-center justify-center rounded-xl border border-lime-400 bg-lime-400/10 text-4xl shadow-[0_0_18px_#A3FF1230]"
        >
          🏅
        </div>

        <div>
          <h2 className="text-2xl font-black text-lime-400 sm:text-3xl">
            NEON BADGES TEST
          </h2>
          <p className="text-sm text-slate-300">
            Your achievements and milestones.
          </p>
        </div>
      </header>

      <p className="text-xs text-slate-400">
        Preview progress — achievement rules are not yet
        connected to the game backend.
      </p>

      {/* Overall progress */}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="rounded-xl border border-lime-400 bg-gradient-to-r from-[#16432F] to-[#0B2B32] p-5 shadow-[0_0_18px_#A3FF1228]">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-black text-white">
              OVERALL PROGRESS
            </h3>
            <span className="font-black text-lime-300">
              {unlockedCount} / {achievements.length}
              {" "}
              ({overallPercentage}%)
            </span>
          </div>

          <div
            role="progressbar"
            aria-label="Overall achievement progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={overallPercentage}
            className="h-4 overflow-hidden rounded-full bg-[#061421]"
          >
            <div
              className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-lime-400 transition-all duration-300"
              style={{ width: `${overallPercentage}%` }}
            />
          </div>
        </div>

        <div className="grid grid-cols-4 gap-2">
          {categories.map((category) => {
            const count = achievements.filter(
              (achievement) =>
                achievement.category === category.id
            ).length;

            return (
              <div
                key={category.id}
                className="flex flex-col items-center justify-center gap-1 rounded-xl border border-cyan-300/50 bg-[#102B3C] p-2 text-center"
              >
                <span aria-hidden="true" className="text-2xl">
                  {category.icon}
                </span>
                <span className="text-lg font-black text-cyan-300">
                  {count}
                </span>
                <span className="break-words text-[9px] font-bold text-slate-300 sm:text-[11px]">
                  {category.label}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Category filters */}
      <div
        aria-label="Achievement categories"
        className="flex flex-wrap gap-2"
      >
        <button
          type="button"
          aria-pressed={filter === "all"}
          onClick={() => setFilter("all")}
          className={`rounded-full border px-4 py-2 text-xs font-black transition-colors ${
            filter === "all"
              ? "border-lime-400 bg-lime-400/15 text-lime-300 shadow-[0_0_12px_#A3FF1230]"
              : "border-cyan-300/40 bg-[#10283A] text-slate-300 hover:border-cyan-300"
          }`}
        >
          ALL ({achievements.length})
        </button>

        {categories.map((category) => {
          const count = achievements.filter(
            (achievement) =>
              achievement.category === category.id
          ).length;

          return (
            <button
              key={category.id}
              type="button"
              aria-pressed={filter === category.id}
              onClick={() => setFilter(category.id)}
              className={`rounded-full border px-4 py-2 text-xs font-black transition-colors ${
                filter === category.id
                  ? "border-lime-400 bg-lime-400/15 text-lime-300 shadow-[0_0_12px_#A3FF1230]"
                  : "border-cyan-300/40 bg-[#10283A] text-slate-300 hover:border-cyan-300"
              }`}
            >
              {category.label} ({count})
            </button>
          );
        })}
      </div>

      {/* Achievement cards */}
      {filteredAchievements.length === 0 ? (
        <div className="rounded-xl border border-dashed border-cyan-300/40 p-7 text-center text-slate-300">
          No achievements found.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {filteredAchievements.map((achievement) => {
            const unlocked = isUnlocked(achievement);
            const percentage = getPercentage(achievement);

            const progress =
              typeof achievement.progress === "number"
                ? achievement.progress
                : 0;

            const target =
              typeof achievement.target === "number"
                ? achievement.target
                : 1;

            return (
              <article
                key={achievement.id}
                className={`flex min-w-0 flex-col gap-5 rounded-xl border p-5 transition-all duration-200 hover:-translate-y-1 ${
                  unlocked
                    ? "border-lime-400 bg-gradient-to-br from-[#11432E] to-[#082A30] shadow-[0_0_20px_#A3FF1230]"
                    : "border-cyan-300/40 bg-gradient-to-br from-[#112C3A] to-[#081C2A]"
                }`}
              >
                <div className="flex items-start gap-4">
                  <div
                    aria-hidden="true"
                    className={`flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl border-2 text-3xl ${
                      unlocked
                        ? "border-lime-300 bg-lime-400/10 shadow-[0_0_18px_#A3FF1240]"
                        : "border-cyan-300/40 bg-[#0D2432]"
                    }`}
                  >
                    {unlocked ? achievement.icon : "🔒"}
                  </div>

                  <div className="min-w-0 flex-1">
                    <span
                      className={`inline-block rounded-full border px-3 py-1 text-[10px] font-black ${
                        unlocked
                          ? "border-lime-300 text-lime-300"
                          : "border-cyan-300/50 text-slate-300"
                      }`}
                    >
                      {unlocked ? "UNLOCKED" : "LOCKED"}
                    </span>

                    <h3 className="mt-2 break-words text-lg font-black text-white">
                      {achievement.title}
                    </h3>

                    <p className="mt-1 text-sm text-slate-300">
                      {achievement.description}
                    </p>
                  </div>
                </div>

                <div className="mt-auto space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-400">
                      PROGRESS
                    </span>

                    <span className="text-xs font-bold text-white">
                      {Math.min(progress, target).toLocaleString()}
                      {" / "}
                      {target.toLocaleString()}
                      {" "}
                      {achievement.unit}
                    </span>
                  </div>

                  <div
                    role="progressbar"
                    aria-label={`${achievement.title} progress`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Math.round(percentage)}
                    className="h-3 overflow-hidden rounded-full bg-[#061421]"
                  >
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${
                        unlocked
                          ? "bg-lime-400"
                          : "bg-gradient-to-r from-cyan-400 to-lime-400"
                      }`}
                      style={{ width: `${percentage}%` }}
                    />
                  </div>

                  <p
                    className={`text-right text-xs font-black ${
                      unlocked
                        ? "text-lime-300"
                        : "text-slate-400"
                    }`}
                  >
                    {unlocked ? "✓ UNLOCKED" : "🔒 LOCKED"}
                  </p>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
