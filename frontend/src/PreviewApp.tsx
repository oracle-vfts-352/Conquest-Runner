import AppShell from "./AppShell";

import { mockPlayerMe } from "./mocks/player";
import { mockTerritories } from "./mocks/territories";
import { mockLeaderboard } from "./mocks/leaderboard";
import { mockRunningHistory } from "./mocks/runningHistory";
import { mockAchievements } from "./mocks/achievements";

export default function PreviewApp() {
  return (
    <AppShell
      mode="preview"
      playerState={{
        status: "success",
        data: mockPlayerMe,
      }}
      territoryState={{
        status: "success",
        data: mockTerritories,
      }}
      initialPlayers={mockLeaderboard}
      runningHistory={mockRunningHistory}
      achievements={mockAchievements}
    />
  );
}