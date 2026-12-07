
import { useState } from "react";
import NavigationIcon from "./NavigationIcon";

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
  { id: "distance", label: "DISTANCE" },
  { id: "territory", label: "TERRITORY" },
  { id: "consistency", label: "CONSISTENCY" },
  { id: "ranking", label: "RANKING" },
] as const;

// SVG icons instead of emoji
function AchievementIcon({
  category,
}: {
  category: AchievementCategory | "locked";
}) {
  const icons = {
    distance: (
      <>
        <circle cx="6" cy="18" r="2" />
        <path d="M8 18h9a4 4 0 0 0 0-8H7a4 4 0 0 1 0-8h9" />
        <circle cx="18" cy="2" r="2" />
      </>
    ),

    territory: (
      <>
        <path d="M5 21V3" />
        <path d="M5 4h14l-4 5 4 5H5" />
      </>
    ),

    consistency: (
      <>
        <rect x="3" y="5" width="18" height="16" rx="2" />
        <path d="M8 3v4M16 3v4M3 10h18" />
        <path d="m9 15 2 2 4-4" />
      </>
    ),

    ranking: (
      <>
        <path d="M8 3h8v7a4 4 0 0 1-8 0Z" />
        <path d="M8 5H4v3a4 4 0 0 0 4 4" />
        <path d="M16 5h4v3a4 4 0 0 1-4 4" />
        <path d="M12 14v7M7 21h10" />
      </>
    ),

    locked: (
      <>
        <rect x="5" y="10" width="14" height="11" rx="2" />
        <path d="M8 10V7a4 4 0 0 1 8 0v3" />
        <path d="M12 14v3" />
      </>
    ),
  };

  return (
    <svg
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {icons[category]}
    </svg>
  );
}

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

  const unlockedCount =
    achievements.filter(isUnlocked).length;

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
    <section className="w-full min-w-0 max-w-5xl space-y-5 rounded-lg border border-[#35516E] bg-[#071426] p-3 text-left text-white sm:p-6">

      {/* PAGE HEADER */}
      <header className="flex items-center gap-3 border-b border-[#35516E] pb-5">

        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md border border-lime-400/40 bg-lime-400/10 text-lime-400 sm:h-14 sm:w-14">
          <NavigationIcon name="achievements" />
        </div>

        <div className="min-w-0">
          <h2 className="text-xl font-black tracking-wide text-white sm:text-3xl">
            ACHIEVEMENTS
          </h2>

          <p className="text-xs text-slate-400 sm:text-sm">
            Your achievements and milestones.
          </p>
        </div>
      </header>

      <p className="text-xs text-slate-400">
        Preview progress — achievement rules are not yet
        connected to the game backend.
      </p>

      {/* OVERALL PROGRESS */}
      <div className="rounded-md border border-[#35516E] border-l-4 border-l-lime-400 bg-[#0D2038] p-4 sm:p-5">

        <h3 className="text-xs font-bold tracking-wider text-slate-400">
          OVERALL PROGRESS
        </h3>

        <div className="my-3 flex items-center justify-between gap-2">

          <p className="text-3xl font-black tabular-nums text-lime-400">
            {unlockedCount}
            <span className="ml-2 text-xl text-slate-400">
              / {achievements.length}
            </span>
          </p>

          <span className="text-xl font-black tabular-nums text-lime-400">
            {overallPercentage}%
          </span>
        </div>

        <div
          role="progressbar"
          aria-label="Overall achievement progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={overallPercentage}
          className="h-2 overflow-hidden rounded-sm bg-[#263B50]"
        >
          <div
            className="h-full rounded-sm bg-lime-400 transition-all duration-300"
            style={{ width: `${overallPercentage}%` }}
          />
        </div>
      </div>

      {/* CATEGORY SUMMARY */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">

        {categories.map((category) => {
          const count = achievements.filter(
            (achievement) =>
              achievement.category === category.id
          ).length;

          return (
            <div
              key={category.id}
              className="flex min-w-0 flex-col items-center justify-center gap-2 rounded-md border border-[#35516E] bg-[#0D2038] p-3 text-center"
            >
              <span className="text-cyan-400">
                <AchievementIcon category={category.id} />
              </span>

              <span className="text-2xl font-black tabular-nums text-white">
                {count}
              </span>

              <span className="break-words text-[10px] font-bold tracking-wide text-slate-400">
                {category.label}
              </span>
            </div>
          );
        })}
      </div>

      {/* CATEGORY FILTERS */}
      <div
        aria-label="Achievement categories"
        className="flex flex-wrap gap-2"
      >
        <button
          type="button"
          aria-pressed={filter === "all"}
          onClick={() => setFilter("all")}
          className={`rounded-md border px-3 py-2 text-xs font-bold transition-colors ${
            filter === "all"
              ? "border-lime-400 bg-lime-400/10 text-lime-400"
              : "border-[#35516E] bg-[#0D2038] text-slate-400 hover:border-cyan-400"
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
              className={`rounded-md border px-3 py-2 text-xs font-bold transition-colors ${
                filter === category.id
                  ? "border-lime-400 bg-lime-400/10 text-lime-400"
                  : "border-[#35516E] bg-[#0D2038] text-slate-400 hover:border-cyan-400"
              }`}
            >
              {category.label} ({count})
            </button>
          );
        })}
      </div>

      {/* ACHIEVEMENT CARDS */}
      {filteredAchievements.length === 0 ? (
        <div
          role="status"
          className="rounded-md border border-dashed border-[#35516E] bg-[#0D2038] p-7 text-center text-slate-400"
        >
          No achievements found.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">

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
                className={`flex min-w-0 flex-col gap-5 rounded-md border bg-[#0D2038] p-4 transition-colors ${
                  unlocked
                    ? "border-lime-400/60"
                    : "border-[#35516E] hover:border-cyan-400/60"
                }`}
              >

                {/* ACHIEVEMENT HEADER */}
                <div className="flex items-start gap-3">

                  <div
                    aria-hidden="true"
                    className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-md border ${
                      unlocked
                        ? "border-lime-400/40 bg-lime-400/10 text-lime-400"
                        : "border-[#35516E] bg-[#19354B] text-slate-400"
                    }`}
                  >
                    <AchievementIcon
                      category={
                        unlocked
                          ? achievement.category
                          : "locked"
                      }
                    />
                  </div>

                  <div className="min-w-0 flex-1">

                    <span
                      className={`inline-block text-[10px] font-bold tracking-wider ${
                        unlocked
                          ? "text-lime-400"
                          : "text-slate-400"
                      }`}
                    >
                      {unlocked ? "UNLOCKED" : "LOCKED"}
                    </span>

                    <h3 className="mt-1 break-words text-lg font-bold text-white">
                      {achievement.title}
                    </h3>

                    <p className="mt-1 text-sm text-slate-400">
                      {achievement.description}
                    </p>
                  </div>
                </div>

                {/* ACHIEVEMENT PROGRESS */}
                <div className="mt-auto space-y-3 border-t border-[#35516E] pt-4">

                  <div className="flex flex-wrap items-center justify-between gap-2">

                    <span className="text-xs font-bold tracking-wide text-slate-400">
                      PROGRESS
                    </span>

                    <span className="text-xs font-bold tabular-nums text-white">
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
                    className="h-2 overflow-hidden rounded-sm bg-[#263B50]"
                  >
                    <div
                      className={`h-full rounded-sm transition-all duration-300 ${
                        unlocked
                          ? "bg-lime-400"
                          : "bg-cyan-400"
                      }`}
                      style={{ width: `${percentage}%` }}
                    />
                  </div>

                  <p
                    className={`text-right text-xs font-bold tabular-nums ${
                      unlocked
                        ? "text-lime-400"
                        : "text-slate-400"
                    }`}
                  >
                    {Math.round(percentage)}% COMPLETE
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
