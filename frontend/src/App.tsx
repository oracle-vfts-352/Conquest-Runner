import AppShell from "./AppShell";

export default function App() {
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
    />
  );
}