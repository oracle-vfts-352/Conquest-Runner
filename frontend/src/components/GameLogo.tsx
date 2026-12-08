
export default function GameLogo() {
  return (
    <div className="flex items-center justify-center gap-3 py-5 sm:gap-4">

      {/* GPS Territory Logo */}
      <svg
        viewBox="0 0 52 56"
        className="h-11 w-11 shrink-0 sm:h-14 sm:w-14"
        fill="none"
        stroke="#B3EF42"
        strokeWidth="2.8"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M26 2 L49 15 L49 41 L26 54 L3 41 L3 15 Z" />

        <path d="M12 37 L23 15 L31 31 L41 18" />

        <circle cx="12" cy="37" r="3" fill="#B3EF42" />
        <circle cx="41" cy="18" r="3" fill="#B3EF42" />
      </svg>

      {/* Game Title */}
      <div className="text-left">
        <h1 className="text-lg font-black tracking-wider sm:text-3xl">
          <span className="text-white">CONQUEST</span>
          <span className="text-[#B3EF42]">RUNNER</span>
        </h1>

        <p className="mt-1 text-[9px] font-medium tracking-[0.2em] text-slate-400 sm:text-xs">
          RUN. CAPTURE. CONQUER.
        </p>
      </div>

    </div>
  );
}
