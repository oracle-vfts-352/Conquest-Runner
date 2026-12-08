import AppShell from "./AppShell";
import { useActiveRunSession } from "./features/recording/useActiveRunSession";

export default function App() {
  const runSession = useActiveRunSession();

  return (
    <AppShell
      mode="app"
      playerState={{
        status: "idle",
      }}
      territoryState={{
        status: "idle",
      }}
      initialPlayers={[]}
      runningHistory={[]}
      achievements={[]}
      runSession={runSession}
    />
  );
}