import PersonalProfile from "./components/PersonalProfile";
import RunResult from "./components/RunResult";
import ActiveRun from "./components/ActiveRun";
import conquestLogo from "./assets/conquest-logo.png";
import GameDashboard from "./components/GameDashboard";
import PlayerSettings, {
  type ProfilePlayer,
} from "./components/PlayerSettings";
import Achievements from "./components/Achievements";
import { mockAchievements } from "./mocks/achievements";
import RunningHistory from "./components/RunningHistory";
import { mockRunningHistory } from "./mocks/runningHistory";

import ConfirmationDialog from "./components/ConfirmationDialog";
import { useState } from "react";


import Leaderboard from "./components/Leaderboard";
import { mockLeaderboard } from "./mocks/leaderboard";

type Page =
  | "game"
  | "leaderboard"
  | "history"
  | "achievements"
  | "profile"
  | "running"
  | "result"
  | "managePlayers";


export default function PreviewApp() {
  const [page, setPage] = useState<Page>("game");
  const [showConfirm, setShowConfirm] = useState(false);
  const [runSeconds, setRunSeconds] = useState(0);

  const [players, setPlayers] = useState<ProfilePlayer[]>(
    mockLeaderboard
  );

  
const currentPlayer =
  players.find((player) => player.id === "3") ??
  players[0];

const rankedPlayers = [...players].sort(
  (a, b) => b.score - a.score
);

const currentRank = currentPlayer
  ? rankedPlayers.findIndex(
      (player) => player.id === currentPlayer.id
    ) + 1
  : null;


  return (
    <main className="liquid-background flex min-h-screen flex-col items-center gap-4 p-4 pb-[calc(100px+env(safe-area-inset-bottom))] text-white md:gap-8 md:p-6">
    

<img
  src={conquestLogo}
  alt="ConquestRunner"
  className="h-auto w-56 object-contain sm:w-72"
/>
  


      
{page !== "running" && page !== "result" && (
<nav
  aria-label="Main navigation"
  className="liquid-glass fixed inset-x-3 bottom-[calc(12px+env(safe-area-inset-bottom))] z-40 rounded-[28px] p-2 md:static md:w-full md:max-w-7xl md:p-3"
>
    <div className="grid grid-cols-5 gap-1 sm:gap-3">
    {(
      [
        { id: "game", label: "MAP", icon: "📍" },
        { id: "leaderboard", label: "RANKINGS", icon: "🏆" },
        { id: "history", label: "HISTORY", icon: "🕘" },
        { id: "achievements", label: "BADGES", icon: "🏅" },
        { id: "profile", label: "PROFILE", icon: "👤" },
      ] as const
    ).map((item) => (
      <button
        key={item.id}
        type="button"
        onClick={() => setPage(item.id)}
        aria-current={page === item.id ? "page" : undefined}
        className={`liquid-nav-item flex min-w-0 flex-col items-center gap-1 rounded-[22px] px-1 py-3 text-center sm:px-3 ${
  page === item.id
    ? "liquid-nav-active"
    : "text-slate-300 hover:text-white"
}`}
      >
        <span aria-hidden="true" className="text-xl">
          {item.icon}
        </span>

        <span className="max-w-full break-words text-[9px] font-black sm:text-xs">
          {item.label}
        </span>
      </button>
    ))}
  </div>
</nav>
)}




{page === "running" ? (
  <ActiveRun
    onFinish={(seconds) => {
      setRunSeconds(seconds);
      setPage("result");
    }}
    onCancel={() => setPage("game")}
  />
) : page === "result" ? (
  <RunResult
    seconds={runSeconds}
    onBack={() => setPage("game")}
  />
) : page === "game" ? ( <GameDashboard
    player={currentPlayer}
    rank={currentRank}
    onStartRun={() => setShowConfirm(true)}
  />
) : page === "leaderboard" ? (


      
  <Leaderboard players={players} />
) : page === "history" ? (
  <div className="w-full max-w-3xl">
    <RunningHistory records={mockRunningHistory} />
  </div>

) : page === "achievements" ? (
  <Achievements achievements={mockAchievements} />
) : page === "profile" ? (
  <PersonalProfile
    player={currentPlayer}
    rank={currentRank}
    onSave={(updatedPlayer) => {
      setPlayers((previous) =>
        previous.map((player) =>
          player.id === updatedPlayer.id
            ? updatedPlayer
            : player
        )
      );
    }}
    onAchievements={() => setPage("achievements")}
    onManagePlayers={() => setPage("managePlayers")}
  />
) : (
  <div className="w-full max-w-3xl space-y-4">
    <button
      type="button"
      onClick={() => setPage("profile")}
      className="rounded-xl border border-[#35516E] px-4 py-3 font-bold text-lime-400"
    >
      ← BACK TO PROFILE
    </button>

    <PlayerSettings
      players={players}
      onChange={setPlayers}
    />
  </div>
)}

    <ConfirmationDialog
  open={showConfirm}
  onCancel={() => setShowConfirm(false)}
  onConfirm={() => {
    setShowConfirm(false);
    setPage("running");
  }}
/>
    </main>
  );
}
