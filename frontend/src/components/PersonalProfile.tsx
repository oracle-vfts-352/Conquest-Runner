
import { useState } from "react";
import type { ProfilePlayer } from "./PlayerSettings";

type PersonalProfileProps = {
  player: ProfilePlayer | undefined;
  rank: number | null;
  onSave: (player: ProfilePlayer) => void;
  onAchievements: () => void;
  onManagePlayers: () => void;
};

const avatars = ["🏃", "🥷", "🤖", "🦊"];

const colors = [
  "#FF9BCC",
  "#39DCCA",
  "#F9EA49",
  "#FFB876",
  "#B8A4FF",
];

export default function PersonalProfile({
  player,
  rank,
  onSave,
  onAchievements,
  onManagePlayers,
}: PersonalProfileProps) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState("");
  const [avatar, setAvatar] = useState("🏃");
  const [avatarColor, setAvatarColor] =
    useState("#39DCCA");

  const [openSection, setOpenSection] =
    useState<string | null>(null);

  if (!player) {
    return (
      <section className="w-full max-w-3xl rounded-2xl border border-[#35516E] bg-[#0A1B31] p-6 text-center">
        <p>No player found.</p>

        <button
          type="button"
          onClick={onManagePlayers}
          className="mt-4 rounded-xl bg-lime-400 px-6 py-3 font-bold text-[#071426]"
        >
          ADD PLAYER
        </button>
      </section>
    );
  }

  function toggleSection(section: string) {
    setOpenSection((previous) =>
      previous === section ? null : section
    );
  }

  return (
    <section className="w-full max-w-3xl space-y-5 rounded-2xl border border-[#35516E] bg-[#0A1B31] p-4 sm:p-8">

      <h1 className="text-center text-2xl font-black text-lime-400">
        MY PROFILE
      </h1>

      {/* Profile avatar */}
      <div className="flex flex-col items-center gap-3 py-5">
        <div
          className="flex h-24 w-24 items-center justify-center rounded-full border-4 border-white/20 text-5xl"
          style={{
            backgroundColor:
              player.avatarColor || "#39DCCA",
          }}
        >
          {player.avatar || "🏃"}
        </div>

        <h2 className="max-w-full break-words text-center text-2xl font-black">
          {player.name}
        </h2>

        <p className="font-bold text-lime-400">
          RANK #{rank ?? "—"}
        </p>
      </div>

      {/* Personal statistics */}
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-xl border border-[#35516E] bg-[#071426] p-4 text-center">
          <p className="text-xs font-bold text-slate-400">
            TOTAL SCORE
          </p>

          <p className="mt-2 text-2xl font-black text-lime-400">
            {player.score.toLocaleString()}
          </p>
        </div>

        <div className="rounded-xl border border-[#35516E] bg-[#071426] p-4 text-center">
          <p className="text-xs font-bold text-slate-400">
            TERRITORIES
          </p>

          <p className="mt-2 text-2xl font-black text-lime-400">
            {player.territories}
          </p>
        </div>
      </div>

      {/* Edit profile button */}
      {!editing && (
        <button
          type="button"
          onClick={() => {
            setName(player.name);
            setAvatar(player.avatar || "🏃");
            setAvatarColor(
              player.avatarColor || "#39DCCA"
            );
            setEditing(true);
          }}
          className="w-full rounded-xl bg-lime-400 py-4 font-black text-[#071426] hover:bg-lime-300"
        >
          EDIT PROFILE
        </button>
      )}

      {/* Edit profile form */}
      {editing && (
        <div className="space-y-5 rounded-xl border border-[#35516E] bg-[#071426] p-4">

          <div>
            <label
              htmlFor="profile-name"
              className="text-sm font-bold text-slate-400"
            >
              NICKNAME
            </label>

            <input
              id="profile-name"
              value={name}
              maxLength={24}
              onChange={(event) =>
                setName(event.target.value)
              }
              className="mt-2 w-full rounded-lg border border-[#35516E] bg-[#0A1B31] p-3 text-white"
            />

            <p className="mt-1 text-right text-xs text-slate-400">
              {name.length}/24
            </p>
          </div>

          {/* Avatar selection */}
          <div>
            <p className="mb-3 text-sm font-bold text-slate-400">
              CHOOSE AVATAR
            </p>

            <div className="grid grid-cols-4 gap-2">
              {avatars.map((item) => (
                <button
                  key={item}
                  type="button"
                  aria-pressed={avatar === item}
                  onClick={() => setAvatar(item)}
                  className={`rounded-xl border p-3 text-3xl ${
                    avatar === item
                      ? "border-lime-400 bg-lime-400/10"
                      : "border-[#35516E]"
                  }`}
                >
                  {item}
                </button>
              ))}
            </div>
          </div>

          {/* Avatar color */}
          <div>
            <p className="mb-3 text-sm font-bold text-slate-400">
              AVATAR COLOR
            </p>

            <div className="flex flex-wrap gap-3">
              {colors.map((color) => (
                <button
                  key={color}
                  type="button"
                  aria-label={`Avatar color ${color}`}
                  aria-pressed={avatarColor === color}
                  onClick={() => setAvatarColor(color)}
                  style={{ backgroundColor: color }}
                  className={`h-10 w-10 rounded-full ${
                    avatarColor === color
                      ? "ring-2 ring-white ring-offset-2 ring-offset-[#071426]"
                      : ""
                  }`}
                />
              ))}
            </div>
          </div>

          {/* Avatar preview */}
          <div className="flex justify-center py-3">
            <div
              className="flex h-20 w-20 items-center justify-center rounded-full text-4xl"
              style={{ backgroundColor: avatarColor }}
            >
              {avatar}
            </div>
          </div>

          {/* Save and cancel */}
          <div className="grid grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded-xl border border-[#35516E] py-3 font-bold"
            >
              CANCEL
            </button>

            <button
              type="button"
              disabled={!name.trim()}
              onClick={() => {
                onSave({
                  ...player,
                  name: name.trim(),
                  avatar,
                  avatarColor,
                });

                setEditing(false);
              }}
              className="rounded-xl bg-lime-400 py-3 font-black text-[#071426] disabled:opacity-40"
            >
              SAVE
            </button>
          </div>
        </div>
      )}

      {/* Settings menu */}
      <div className="space-y-3">

        <button
          type="button"
          onClick={onAchievements}
          className="w-full rounded-xl border border-[#35516E] bg-[#071426] p-4 text-left font-bold hover:bg-[#19324D]"
        >
          🏅 My Achievements →
        </button>

        <button
          type="button"
          aria-expanded={openSection === "gps"}
          onClick={() => toggleSection("gps")}
          className="w-full rounded-xl border border-[#35516E] bg-[#071426] p-4 text-left font-bold hover:bg-[#19324D]"
        >
          📍 Location & GPS
        </button>

        {openSection === "gps" && (
          <div className="rounded-xl bg-[#19324D] p-4 text-sm text-slate-300">
            GPS integration is currently pending.
            Location permission will be required
            to record running routes.
          </div>
        )}

        <button
          type="button"
          aria-expanded={openSection === "help"}
          onClick={() => toggleSection("help")}
          className="w-full rounded-xl border border-[#35516E] bg-[#071426] p-4 text-left font-bold hover:bg-[#19324D]"
        >
          📖 How to Play
        </button>

        {openSection === "help" && (
          <div className="space-y-2 rounded-xl bg-[#19324D] p-4 text-sm text-slate-300">
            <p>1. Start a running session.</p>
            <p>2. Record your running route.</p>
            <p>3. Finish your run.</p>
            <p>4. Capture territory and earn points.</p>
            <p>5. Climb the leaderboard.</p>
          </div>
        )}

        <button
          type="button"
          aria-expanded={openSection === "about"}
          onClick={() => toggleSection("about")}
          className="w-full rounded-xl border border-[#35516E] bg-[#071426] p-4 text-left font-bold hover:bg-[#19324D]"
        >
          ℹ️ About ConquestRunner
        </button>

        {openSection === "about" && (
          <div className="rounded-xl bg-[#19324D] p-4 text-sm text-slate-300">
            ConquestRunner is a running game
            where players explore, capture territory,
            and compete with other runners.

            <p className="mt-3 text-xs text-slate-400">
              Frontend UI Prototype
            </p>
          </div>
        )}

        <button
          type="button"
          onClick={onManagePlayers}
          className="w-full rounded-xl border border-[#35516E] bg-[#071426] p-4 text-left font-bold hover:bg-[#19324D]"
        >
          👥 Manage Demo Players →
        </button>

      </div>
    </section>
  );
}
