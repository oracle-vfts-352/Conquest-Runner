
type NavigationIconProps = {
  name: "game" | "leaderboard" | "history"
    | "achievements" | "profile";
};

export default function NavigationIcon({
  name,
}: NavigationIconProps) {
  const icons = {
    game: (
      <>
        <path d="M20 9c0 6-8 12-8 12S4 15 4 9a8 8 0 1 1 16 0Z" />
        <circle cx="12" cy="9" r="2.5" />
      </>
    ),

    leaderboard: (
      <>
        <path d="M8 3h8v7a4 4 0 0 1-8 0Z" />
        <path d="M8 5H4v3a4 4 0 0 0 4 4" />
        <path d="M16 5h4v3a4 4 0 0 1-4 4" />
        <path d="M12 14v7M7 21h10" />
      </>
    ),

    history: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 6v6l4 3" />
      </>
    ),

    achievements: (
      <>
        <circle cx="12" cy="9" r="6" />
        <path d="m8 14-2 8 6-3 6 3-2-8" />
      </>
    ),

    profile: (
      <>
        <circle cx="12" cy="7" r="4" />
        <path d="M4 21v-2a8 8 0 0 1 16 0v2" />
      </>
    ),
  };

  return (
    <svg
      width="23"
      height="23"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {icons[name]}
    </svg>
  );
}
