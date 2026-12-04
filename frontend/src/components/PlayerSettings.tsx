
import { useState } from "react";
import type { LeaderboardPlayer } from "./Leaderboard";
import NavigationIcon from "./NavigationIcon";

export type ProfilePlayer = LeaderboardPlayer & {
  avatar?: string;
  avatarColor?: string;
};

type Props = {
  players: ProfilePlayer[];
  onChange: (players: ProfilePlayer[]) => void;
};

const avatars = ["🏃", "🥷", "🤖", "🦊"];

const colors = [
  "#FF9BCC",
  "#39DCCA",
  "#F9EA49",
  "#FFB876",
  "#B8A4FF",
];

export default function PlayerSettings({
  players,
  onChange,
}: Props) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [deleteId, setDeleteId] = useState<string | null>(null);

  const [nickname, setNickname] = useState("");
  const [avatar, setAvatar] = useState("🏃");
  const [avatarColor, setAvatarColor] = useState("#FF9BCC");

  function startAdd() {
    setAdding(true);
    setEditingId(null);
    setNickname("");
  }

  function addPlayer() {
    const name = nickname.trim();
    if (!name || name.length > 24) return;

    const newPlayer: ProfilePlayer = {
      id: crypto.randomUUID(),
      name,
      score: 0,
      territories: 0,
      avatar: "🏃",
      avatarColor: "#FF9BCC",
    };

    onChange([...players, newPlayer]);
    setAdding(false);
    setNickname("");
  }

  function startEdit(player: ProfilePlayer) {
    setAdding(false);
    setEditingId(player.id);
    setNickname(player.name);
    setAvatar(player.avatar ?? "🏃");
    setAvatarColor(player.avatarColor ?? "#FF9BCC");
  }

  function saveChanges(id: string) {
    const name = nickname.trim();
    if (!name || name.length > 24) return;

    const updatedPlayers = players.map((player) =>
      player.id === id
        ? { ...player, name, avatar, avatarColor }
        : player
    );

    onChange(updatedPlayers);
    setEditingId(null);
  }

  function requestDelete(id: string) {
    setDeleteId(id);
  }

  function confirmDelete() {
    if (deleteId === null) return;

    onChange(
      players.filter((player) => player.id !== deleteId)
    );

    if (editingId === deleteId) {
      setEditingId(null);
    }

    setDeleteId(null);
  }

  return (
    <section className="w-full max-w-5xl space-y-6 rounded-2xl border border-cyan-300/60 bg-gradient-to-br from-[#0D3037] via-[#0B2031] to-[#061421] p-5 text-white shadow-[0_0_24px_#22D3EE22] sm:p-8">
      {/* Header */}
      {/* Header */}
        <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-4">
          <div
            aria-hidden="true"
            className="flex h-14 w-14 items-center justify-center rounded-xl border border-lime-400 bg-lime-400/10 text-3xl"
          >
            <NavigationIcon name="profile" />
          </div>

          <div>
  <h2 className="text-2xl font-black text-white sm:text-3xl">
    MANAGE PLAYERS
  </h2>

  <p className="text-sm text-slate-300">
    Manage your player profiles.
  </p>
</div>
        </div>

        <button
          type="button"
          onClick={() => {
            if (adding) {
              setAdding(false);
            } else {
              startAdd();
            }
          }}
          className="rounded-xl border-2 border-lime-300 bg-lime-400 px-5 py-3 font-black text-[#071426] shadow-[0_0_16px_#A3FF1240] transition-all hover:-translate-y-1 hover:bg-lime-300 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-lime-300"
        >
          {adding ? "CANCEL" : "+ ADD PLAYER"}
        </button>
      </header>

      {/* Create player */}
      {adding && (
        <div className="space-y-4 rounded-xl border border-lime-400 bg-[#102D35] p-5 shadow-[0_0_18px_#A3FF1225]">
          <h3 className="text-xl font-black text-lime-300">
            CREATE PLAYER
          </h3>

          <div className="space-y-2">
            <label htmlFor="new-name" className="block font-bold">
              PLAYER NAME
            </label>

            <input
              id="new-name"
              value={nickname}
              maxLength={24}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="Enter player name"
              className="w-full rounded-lg border border-cyan-300/60 bg-[#071827] p-3 text-white placeholder:text-slate-500 focus:outline-2 focus:outline-lime-400"
            />
          </div>

          <p className="text-sm text-slate-400">
            New players start with 0 points and 0 territories.
          </p>

          <button
            type="button"
            onClick={addPlayer}
            disabled={!nickname.trim()}
            className="rounded-lg border border-lime-300 bg-lime-400 px-5 py-3 font-black text-[#071426] transition-all hover:bg-lime-300 disabled:cursor-not-allowed disabled:opacity-50"
          >
            CREATE PLAYER
          </button>
        </div>
      )}

      {players.length === 0 && (
        <p className="rounded-xl border border-dashed border-cyan-300/50 p-6 text-center text-slate-300">
          No players yet.
        </p>
      )}

      {/* Player cards */}
      {players.map((player) => (
        <article
          key={player.id}
          className="space-y-5 rounded-xl border border-cyan-300/60 bg-gradient-to-r from-[#123A3B] to-[#0B2030] p-5 shadow-[0_0_14px_#22D3EE25] transition-all hover:border-cyan-300 hover:shadow-[0_0_20px_#22D3EE35]"
        >
          <div className="grid grid-cols-[auto_minmax(0,1fr)] items-center gap-4 sm:flex">
            <div
              className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl border-2 border-cyan-300 text-3xl shadow-[0_0_14px_#22D3EE35]"
              style={{
                backgroundColor: player.avatarColor ?? "#FF9BCC",
              }}
              aria-hidden="true"
            >
              {player.avatar ?? "🏃"}
            </div>

            <div className="min-w-0 flex-1">
              <p className="break-words text-xl font-black text-white">
                {player.name}
              </p>
              <p className="text-sm text-slate-300">
                {player.score.toLocaleString()} pts
                {" · "}
                {player.territories} territories
              </p>
            </div>

            {/* Edit and Delete side by side */}
            <div className="col-span-2 grid w-full grid-cols-2 gap-3 sm:flex sm:w-auto sm:shrink-0">
              <button
                type="button"
                aria-expanded={editingId === player.id}
                onClick={() => {
                  if (editingId === player.id) {
                    setEditingId(null);
                  } else {
                    startEdit(player);
                  }
                }}
                className="rounded-lg border border-lime-400 bg-lime-400/10 px-5 py-3 font-black text-lime-300 transition-all hover:-translate-y-0.5 hover:bg-lime-400/20 hover:shadow-[0_0_12px_#A3FF1230]"
              >
                {editingId === player.id ? "CLOSE" : "EDIT"}
              </button>

              <button
                type="button"
                onClick={() => requestDelete(player.id)}
                className="rounded-lg border border-rose-400 bg-rose-400/10 px-5 py-3 font-black text-rose-300 transition-all hover:-translate-y-0.5 hover:bg-rose-500/20"
              >
                DELETE
              </button>
            </div>
          </div>

          {/* Edit player */}
          {editingId === player.id && (
            <div className="space-y-5 border-t border-cyan-300/30 pt-5">
              <div className="space-y-2">
                <label
                  htmlFor={`name-${player.id}`}
                  className="block font-bold text-white"
                >
                  NEW NICKNAME
                </label>

                <input
                  id={`name-${player.id}`}
                  value={nickname}
                  maxLength={24}
                  onChange={(e) => setNickname(e.target.value)}
                  className="w-full rounded-lg border border-cyan-300/60 bg-[#071827] p-3 text-white focus:outline-2 focus:outline-lime-400"
                />
              </div>

              <fieldset>
                <legend className="mb-3 font-bold text-white">
                  CHOOSE YOUR AVATAR
                </legend>

                <div className="flex flex-wrap gap-3">
                  {avatars.map((item) => (
                    <button
                      key={item}
                      type="button"
                      aria-label={`Select avatar ${item}`}
                      aria-pressed={avatar === item}
                      onClick={() => setAvatar(item)}
                      className={`flex h-14 w-14 items-center justify-center rounded-lg border-2 text-2xl transition-all ${
                        avatar === item
                          ? "border-lime-300 bg-lime-400/20 shadow-[0_0_12px_#A3FF1240]"
                          : "border-cyan-300/40 bg-[#0D2939] hover:border-cyan-300"
                      }`}
                    >
                      {item}
                    </button>
                  ))}
                </div>
              </fieldset>

              <fieldset>
                <legend className="mb-3 font-bold text-white">
                  AVATAR BACKGROUND COLOR
                </legend>

                <div className="flex flex-wrap gap-3">
                  {colors.map((color) => (
                    <button
                      key={color}
                      type="button"
                      aria-label={`Select background color ${color}`}
                      aria-pressed={avatarColor === color}
                      onClick={() => setAvatarColor(color)}
                      style={{ backgroundColor: color }}
                      className={`flex h-12 w-12 items-center justify-center rounded-lg border-2 font-black text-[#071426] ${
                        avatarColor === color
                          ? "border-white ring-2 ring-lime-400 ring-offset-2 ring-offset-[#0B2030]"
                          : "border-transparent hover:border-white"
                      }`}
                    >
                      {avatarColor === color ? "✓" : ""}
                    </button>
                  ))}
                </div>
              </fieldset>

              <div
                className="flex items-center gap-3 rounded-lg border border-white/30 p-4 text-[#071426]"
                style={{ backgroundColor: avatarColor }}
              >
                <span className="text-3xl">{avatar}</span>
                <span className="font-black">AVATAR PREVIEW</span>
              </div>

              <button
                type="button"
                onClick={() => saveChanges(player.id)}
                disabled={!nickname.trim()}
                className="rounded-lg border border-lime-300 bg-lime-400 px-5 py-3 font-black text-[#071426] transition-all hover:bg-lime-300 disabled:cursor-not-allowed disabled:opacity-50"
              >
                SAVE CHANGES
              </button>
            </div>
          )}
        </article>
      ))}

      {/* Delete confirmation modal */}
      {deleteId !== null && (
        <div
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="delete-title"
          aria-describedby="delete-description"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
        >
          <div className="w-full max-w-md rounded-2xl border border-cyan-300 bg-[#0B2030] p-6 text-white shadow-[0_0_35px_#22D3EE35]">
            <h3
              id="delete-title"
              className="text-2xl font-black text-white"
            >
              DELETE PLAYER?
            </h3>

            <p
              id="delete-description"
              className="mt-4 text-slate-300"
            >
              Are you sure you want to delete{" "}
              <strong className="text-white">
                {players.find(
                  (player) => player.id === deleteId
                )?.name}
              </strong>
              ?
            </p>

            <div className="mt-8 flex flex-wrap justify-end gap-3">
              <button
                type="button"
                onClick={() => setDeleteId(null)}
                className="rounded-lg border border-cyan-300/60 bg-[#173145] px-5 py-3 font-bold text-white hover:bg-[#244860]"
              >
                CANCEL
              </button>

              <button
                type="button"
                onClick={confirmDelete}
                className="rounded-lg border border-rose-400 bg-rose-500 px-5 py-3 font-black text-white hover:bg-rose-600"
              >
                YES, DELETE
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
