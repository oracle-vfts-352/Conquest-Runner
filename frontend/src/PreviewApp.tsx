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
  | "profile";


export default function PreviewApp() {
  const [page, setPage] = useState<Page>("game");
  const [showConfirm, setShowConfirm] = useState(false);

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
  <main className="flex min-h-screen flex-col items-center gap-8 bg-[#071426] p-4 text-white sm:p-6">

    

<img
  src={conquestLogo}
  alt="ConquestRunner"
  className="h-auto w-56 object-contain sm:w-72"
/>
  


      

<nav
  aria-label="Main navigation"
  className="w-full max-w-7xl rounded-2xl border border-[#35516E] bg-[#0A1B31] p-3 shadow-[0_8px_25px_#07142630]"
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
        className={`flex min-w-0 flex-col items-center gap-2 rounded-xl px-1 py-3 text-center transition-all sm:px-3 ${
          page === item.id
            ? "bg-lime-400/10 text-lime-400 ring-1 ring-lime-400"
            : "text-slate-300 hover:bg-[#19324D] hover:text-white"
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




{page === "game" ? (
  <GameDashboard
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
) : (
  <PlayerSettings
    players={players}
    onChange={setPlayers}
  />
)}

    <ConfirmationDialog
      open={showConfirm}
      onCancel={() => setShowConfirm(false)}
      onConfirm={() => {
      setShowConfirm(false);
        alert("UI Preview only — GPS has not started.");
     }}
/>  
    </main>
  );
}
