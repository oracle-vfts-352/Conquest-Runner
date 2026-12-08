import type { PlayerMeResponse } from "../api/types";
import { useState } from "react";
import type { ProfilePlayer } from "./PlayerSettings";
import NavigationIcon from "./NavigationIcon";

type PersonalProfileProps = {
  player: ProfilePlayer | undefined;
  playerData?: PlayerMeResponse;
  rank: number | null;
  isPreview?: boolean;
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
  playerData,
  rank,
  isPreview = false,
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

  const playerName = player?.name ?? "Guest Runner";
  const playerAvatar = player?.avatar ?? "🏃";
  const playerColor = player?.avatarColor ?? "#39DCCA";

  const canEdit = isPreview && player !== undefined;

  function toggleSection(section: string) {
    setOpenSection((previous) =>
      previous === section ? null : section
    );
  }

  return (
    <section className="w-full max-w-3xl space-y-5 rounded-lg border border-[#35516E] bg-[#0A1B31] p-4 sm:p-8">

      <h1 className="text-center text-2xl font-black text-lime-400">
        MY PROFILE
      </h1>

      {/* Profile avatar */}
      <div className="flex flex-col items-center gap-3 py-5">
        <div
          className="flex h-24 w-24 items-center justify-center rounded-full border-4 border-white/20 text-5xl"
          style={{ backgroundColor: playerColor }}
        >
          {playerAvatar}
        </div>

        <h2 className="max-w-full break-words text-center text-2xl font-black">
          {playerName}
        </h2>

        <p className="font-bold text-lime-400">
          RANK {rank === null ? "—" : `#${rank}`}
        </p>

        {!player && (
          <p className="text-sm text-slate-400">
            Player profile is not connected yet.
          </p>
        )}
      </div>

      {/* Personal statistics */}
      <div className="grid grid-cols-2 gap-3">

        <div className="rounded-md border border-[#35516E] bg-[#071426] p-4 text-center">
          <p className="text-xs font-bold text-slate-400">
            CURRENT OWNED AREA
          </p>

          <p className="mt-2 text-2xl font-black text-lime-400">
            {playerData?.currentAreaM2.toLocaleString() ?? "—"}
          </p>

          <p className="mt-1 text-xs text-slate-400">
            m²
          </p>
        </div>

        <div className="rounded-md border border-[#35516E] bg-[#071426] p-4 text-center">
          <p className="text-xs font-bold text-slate-400">
            TERRITORIES
          </p>

          <p className="mt-2 text-2xl font-black text-lime-400">
            {isPreview ? player?.territories ?? "—" : "—"}
          </p>
        </div>
      </div>

      {/* Edit profile button */}
      {!editing && (
        <button
          type="button"
          disabled={!canEdit}
          onClick={() => {
            if (!canEdit || !player) return;

            setName(player.name);
            setAvatar(player.avatar ?? "🏃");
            setAvatarColor(
              player.avatarColor ?? "#39DCCA"
            );
            setEditing(true);
          }}
          className="w-full rounded-md bg-lime-400 py-4 font-black text-[#071426] hover:bg-lime-300 disabled:cursor-not-allowed disabled:opacity-40"
        >
          EDIT PROFILE
        </button>
      )}

      {!isPreview && (
        <p className="text-center text-xs text-slate-400">
          Profile editing is available in UI preview only.
        </p>
      )}

      {/* Edit profile form */}
      {editing && canEdit && player && (
        <div className="space-y-5 rounded-md border border-[#35516E] bg-[#071426] p-4">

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
                  className={`rounded-md border p-3 text-3xl ${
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
              className="rounded-md border border-[#35516E] py-3 font-bold"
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
              className="rounded-md bg-lime-400 py-3 font-black text-[#071426] disabled:opacity-40"
            >
              SAVE
            </button>
          </div>
        </div>
      )}

      {/* Settings menu */}
      <div className="space-y-2">

        <p className="mb-3 text-xs font-bold tracking-wider text-slate-400">
          ACCOUNT & SETTINGS
        </p>

        {/* My Achievements */}
        <button
          type="button"
          onClick={onAchievements}
          className="flex w-full items-center gap-3 rounded-md border border-[#35516E] bg-[#071426] p-4 text-left font-bold transition-colors hover:bg-[#19324D]"
        >
          <span className="shrink-0 text-cyan-400">
            <NavigationIcon name="achievements" />
          </span>

          <span className="flex-1">
            My Achievements
          </span>

          <span className="text-slate-400">›</span>
        </button>

        {/* Location & GPS */}
        <button
          type="button"
          aria-expanded={openSection === "gps"}
          onClick={() => toggleSection("gps")}
          className="flex w-full items-center gap-3 rounded-md border border-[#35516E] bg-[#071426] p-4 text-left font-bold transition-colors hover:bg-[#19324D]"
        >
          <span className="shrink-0 text-cyan-400">
            <NavigationIcon name="game" />
          </span>

          <span className="flex-1">
            Location & GPS
          </span>

          <span className="text-slate-400">
            {openSection === "gps" ? "−" : "+"}
          </span>
        </button>

        {openSection === "gps" && (
          <div className="rounded-md border border-[#35516E] bg-[#19324D] p-4 text-sm text-slate-300">
            GPS integration is currently pending.
            Location permission will be required
            to record running routes.
          </div>
        )}

        {/* How to Play */}
        <button
          type="button"
          aria-expanded={openSection === "help"}
          onClick={() => toggleSection("help")}
          className="flex w-full items-center gap-3 rounded-md border border-[#35516E] bg-[#071426] p-4 text-left font-bold transition-colors hover:bg-[#19324D]"
        >
          <svg
            width="23"
            height="23"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="shrink-0 text-cyan-400"
            aria-hidden="true"
          >
            <path d="M12 7v14" />
            <path d="M3 4h4a5 5 0 0 1 5 3 5 5 0 0 1 5-3h4v15h-4a5 5 0 0 0-5 2 5 5 0 0 0-5-2H3z" />
          </svg>

          <span className="flex-1">
            How to Play
          </span>

          <span className="text-slate-400">
            {openSection === "help" ? "−" : "+"}
          </span>
        </button>

        {openSection === "help" && (
          <div className="space-y-2 rounded-md border border-[#35516E] bg-[#19324D] p-4 text-sm text-slate-300">
            <p>1. Start a running session.</p>
            <p>2. Record your running route.</p>
            <p>3. Finish your run.</p>
            <p>4. Capture territory and earn points.</p>
            <p>5. Climb the leaderboard.</p>
          </div>
        )}

        {/* About ConquestRunner */}
        <button
          type="button"
          aria-expanded={openSection === "about"}
          onClick={() => toggleSection("about")}
          className="flex w-full items-center gap-3 rounded-md border border-[#35516E] bg-[#071426] p-4 text-left font-bold transition-colors hover:bg-[#19324D]"
        >
          <svg
            width="23"
            height="23"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            className="shrink-0 text-cyan-400"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="9" />
            <path d="M12 11v5M12 7h.01" />
          </svg>

          <span className="flex-1">
            About ConquestRunner
          </span>

          <span className="text-slate-400">
            {openSection === "about" ? "−" : "+"}
          </span>
        </button>

        {openSection === "about" && (
          <div className="rounded-md border border-[#35516E] bg-[#19324D] p-4 text-sm text-slate-300">
            ConquestRunner is a running game
            where players explore, capture territory,
            and compete with other runners.

            <p className="mt-3 text-xs text-slate-400">
              Frontend UI Prototype
            </p>
          </div>
        )}

        {/* Manage Demo Players */}
        {isPreview && (
          <button
            type="button"
            onClick={onManagePlayers}
            className="flex w-full items-center gap-3 rounded-md border border-[#35516E] bg-[#071426] p-4 text-left font-bold transition-colors hover:bg-[#19324D]"
          >
            <svg
              width="23"
              height="23"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="shrink-0 text-cyan-400"
              aria-hidden="true"
            >
              <circle cx="9" cy="7" r="3" />
              <path d="M3 21v-3a6 6 0 0 1 12 0v3" />
              <path d="M16 4a3 3 0 0 1 0 6M21 21v-3a6 6 0 0 0-4-5" />
            </svg>

            <span className="flex-1">
              Manage Demo Players
            </span>

            <span className="text-slate-400">›</span>
          </button>
        )}

      </div>
    </section>
  );
}