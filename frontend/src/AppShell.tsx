import MapView from "./features/map/MapView";
import type { ActiveRunSession } from "./features/recording/useActiveRunSession";
import { useState, type ComponentProps } from "react";
import NavigationIcon from "./components/NavigationIcon";
import PersonalProfile from "./components/PersonalProfile";
import RunResult from "./components/RunResult";
import ActiveRun from "./components/ActiveRun";
import conquestLogo from "./assets/conquest-logo.png";
import GameDashboard from "./components/GameDashboard";
import PlayerSettings, {
  type ProfilePlayer,
} from "./components/PlayerSettings";
import Achievements from "./components/Achievements";
import RunningHistory from "./components/RunningHistory";
import ConfirmationDialog from "./components/ConfirmationDialog";
import Leaderboard from "./components/Leaderboard";
import StatusMessage from "./components/StatusMessage";

import type {
  ApiState,
  PlayerMeResponse,
  TerritoriesResponse,
} from "./api/types";

type Page =
  | "game"
  | "leaderboard"
  | "history"
  | "achievements"
  | "profile"
  | "running"
  | "result"
  | "managePlayers";

type AppShellProps = {
  mode: "preview" | "app";
  playerState: ApiState<PlayerMeResponse>;
  territoryState: ApiState<TerritoriesResponse>;
  initialPlayers: ProfilePlayer[];
  runningHistory: ComponentProps<typeof RunningHistory>["records"];
  achievements: ComponentProps<typeof Achievements>["achievements"];
  runSession?: ActiveRunSession;
};

function getPlayerData(state: ApiState<PlayerMeResponse>) {
  return state.status === "success"
    ? state.data
    : undefined;
}

function getTerritoryData(
  state: ApiState<TerritoriesResponse>
) {
  return state.status === "success"
    ? state.data
    : undefined;
}

function renderPlayerStatus(
  state: ApiState<PlayerMeResponse>
) {
  switch (state.status) {
    case "idle":
      return null;

    case "loading":
      return (
        <StatusMessage
          type="loading"
          message="Loading player information..."
        />
      );

    case "empty":
      return (
        <StatusMessage
          type="empty"
          message="No player information available."
        />
      );

    case "auth_error":
      return (
        <StatusMessage
          type="auth_error"
          message="Please sign in again."
        />
      );

    case "network_error":
      return (
        <StatusMessage
          type="network_error"
          message="Unable to connect to the server."
        />
      );

    case "api_error":
      return (
        <StatusMessage
          type="api_error"
          message={state.message}
        />
      );

    default:
      return null;
  }
}

function renderTerritoryStatus(
  state: ApiState<TerritoriesResponse>
) {
  switch (state.status) {
    case "idle":
      return null;

    case "loading":
      return (
        <StatusMessage
          type="loading"
          message="Loading territories..."
        />
      );

    case "empty":
      return (
        <StatusMessage
          type="empty"
          message="No territories available."
        />
      );

    case "auth_error":
      return (
        <StatusMessage
          type="auth_error"
          message="Please sign in to load territories."
        />
      );

    case "network_error":
      return (
        <StatusMessage
          type="network_error"
          message="Unable to load territories."
        />
      );

    case "api_error":
      return (
        <StatusMessage
          type="api_error"
          message={state.message}
        />
      );

    case "success":
      return state.data.features.length === 0 ? (
        <StatusMessage
          type="empty"
          message="No territories available."
        />
      ) : null;

    default:
      return null;
  }
}

export default function AppShell({
  mode,
  playerState,
  territoryState,
  initialPlayers,
  runningHistory,
  achievements,
  runSession,
}: AppShellProps) {
  const [page, setPage] = useState<Page>("game");
  const [showConfirm, setShowConfirm] = useState(false);
  const [runSeconds, setRunSeconds] = useState(0);
  const [runDistance, setRunDistance] = useState<number>();

  const [players, setPlayers] = useState<ProfilePlayer[]>(
    initialPlayers
  );

  const isPreview = mode === "preview";

const playerData = getPlayerData(playerState);
const territoryData = getTerritoryData(territoryState);

const mapContent = isPreview || runSession ? (
  <div className="h-[450px] w-full">
    <MapView
      center={[135.1955, 34.6901]}
      zoom={15}
      {...(territoryData ? { territories: territoryData } : {})}
      {...(runSession ? {
        routeLines: runSession.routeLines,
        activePosition: runSession.activePosition,
      } : {})}
    />
  </div>
) : undefined;
  const currentPlayer = isPreview
    ? players.find((player) => player.id === "3") ??
      players[0]
    : undefined;

  const rankedPlayers = [...players].sort(
    (a, b) => b.score - a.score
  );

  const currentRank = currentPlayer
    ? rankedPlayers.findIndex(
        (player) => player.id === currentPlayer.id
      ) + 1
    : null;

  function handleStartRun() {
    setShowConfirm(true);
  }

  return (
    <main className="liquid-background flex min-h-screen flex-col items-center gap-4 p-4 pb-[calc(100px+env(safe-area-inset-bottom))] text-white md:gap-8 md:p-6">

      <img
        src={conquestLogo}
        alt="ConquestRunner"
        className="h-auto w-56 object-contain sm:w-72"
      />

      {/* Application mode */}
      <div className="rounded-md border border-yellow-400 px-4 py-2 text-center text-xs font-bold text-yellow-400">
        {isPreview
          ? "UI PREVIEW — MOCK DATA"
          : "GPS INTEGRATION — BACKEND PENDING"}
      </div>

      {/* Main navigation */}
      {page !== "running" && page !== "result" && (
        <nav
          aria-label="Main navigation"
          className="liquid-glass fixed inset-x-4 bottom-[calc(12px+env(safe-area-inset-bottom))] z-40 rounded-lg p-1.5 md:static md:w-full md:max-w-7xl"
        >
          <div className="grid grid-cols-5 gap-1 sm:gap-3">
            {(
              [
                { id: "game", label: "MAP" },
                { id: "leaderboard", label: "RANKINGS" },
                { id: "history", label: "HISTORY" },
                { id: "achievements", label: "BADGES" },
                { id: "profile", label: "PROFILE" },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setPage(item.id)}
                aria-current={
                  page === item.id ? "page" : undefined
                }
                className={`liquid-nav-item flex min-w-0 flex-col items-center gap-1 rounded-lg px-1 py-2 text-center ${
                  page === item.id
                    ? "liquid-nav-active"
                    : "text-slate-300 hover:text-white"
                }`}
              >
                <NavigationIcon name={item.id} />

                <span className="max-w-full break-words text-[9px] font-black sm:text-xs">
                  {item.label}
                </span>
              </button>
            ))}
          </div>
        </nav>
      )}

      {/* Player API status */}
      {(page === "game" || page === "profile") &&
        renderPlayerStatus(playerState)}

      {/* Territory API status */}
      {page === "game" &&
        renderTerritoryStatus(territoryState)}

      {/* Temporary running simulation */}
      {isPreview && (page === "running" || page === "result") && (
        <p className="text-center text-xs font-bold text-yellow-400">
          SIMULATED RUN — NO GPS RECORDING OR CAPTURE SUBMISSION
        </p>
      )}

      {/* Application screens */}
      {page === "running" ? (
        <ActiveRun
  runSession={isPreview ? undefined : runSession}
      onFinish={(seconds) => {
      if (!isPreview && runSession) {
        const distance = runSession.distanceMeters;
        const completedRoute = runSession.finishRecording();

        if (!completedRoute) return;

        setRunDistance(distance);
      } else {
        setRunDistance(undefined);
      }

      setRunSeconds(seconds);
      setPage("result");
    }}
  onCancel={() => {
    if (!isPreview) {
      runSession?.discardRecording();
    }

    setPage("game");
  }}
/>

      ) : page === "result" ? (
            <RunResult
      seconds={runSeconds}
      distanceMeters={runDistance}
      onBack={() => setPage("game")}
    />

      ) : page === "game" ? (
                <GameDashboard
          player={currentPlayer}
          playerData={playerData}
          territoryData={territoryData}
          rank={currentRank}
          onStartRun={handleStartRun}
          mapContent={mapContent}
        />

      ) : page === "leaderboard" ? (
        <Leaderboard players={players} />

      ) : page === "history" ? (
        <div className="w-full max-w-3xl">
          <RunningHistory records={runningHistory} />
        </div>

      ) : page === "achievements" ? (
        <Achievements achievements={achievements} />

      ) : page === "profile" ? (
        <div className="w-full max-w-3xl space-y-4">
          <PersonalProfile
            isPreview={isPreview}
            player={currentPlayer}
            playerData={playerData}
            rank={currentRank}
            onSave={(updatedPlayer) => {
              if (!isPreview) return;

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

          
        </div>

      ) : (
        <div className="w-full max-w-3xl space-y-4">
          <button
            type="button"
            onClick={() => setPage("profile")}
            className="rounded-xl border border-[#35516E] px-4 py-3 font-bold text-lime-400"
          >
            ← BACK TO PROFILE
          </button>

          {isPreview ? (
            <PlayerSettings
              players={players}
              onChange={setPlayers}
            />
          ) : (
            <StatusMessage
              type="empty"
              message="Player management is available in the UI preview only."
            />
          )}
        </div>
      )}

      {/* Start run confirmation */}
      <ConfirmationDialog
  open={showConfirm}
  onCancel={() => setShowConfirm(false)}
  onConfirm={() => {
    if (!isPreview && !runSession) return;

    setShowConfirm(false);

    if (!isPreview) {
      runSession?.startRecording();
    }

    setPage("running");
  }}
/>
    </main>
  );
}

