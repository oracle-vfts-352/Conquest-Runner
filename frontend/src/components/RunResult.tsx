
export type CaptureStatus =
  | "PENDING"
  | "PROCESSING"
  | "SUCCEEDED"
  | "REJECTED"
  | "FAILED";

export type CaptureUIStatus =
  | CaptureStatus
  | "NOT_SUBMITTED"
  | "SUBMITTING"
  | "NETWORK_ERROR";

type RunResultProps = {
  seconds: number;
  onBack: () => void;
  status?: CaptureUIStatus;
  distanceMeters?: number;
  capturedAreaM2?: number;
  totalOwnedAreaM2?: number;
  errorMessage?: string;
};

const statusMessages: Record<CaptureUIStatus, string> = {
  NOT_SUBMITTED: "Territory capture has not been submitted yet.",
  SUBMITTING: "Submitting your running route...",
  PENDING: "Waiting for territory calculation...",
  PROCESSING: "Calculating captured territory...",
  SUCCEEDED: "Territory captured successfully!",
  REJECTED: "Territory capture was rejected.",
  FAILED: "Territory calculation failed.",
  NETWORK_ERROR: "Unable to connect to the server.",
};

const statusHeadings: Record<CaptureUIStatus, string> = {
  NOT_SUBMITTED: "RUN RECORDED",
  SUBMITTING: "SUBMITTING ROUTE",
  PENDING: "CAPTURE PENDING",
  PROCESSING: "CAPTURE PROCESSING",
  SUCCEEDED: "TERRITORY CAPTURED",
  REJECTED: "CAPTURE REJECTED",
  FAILED: "CAPTURE FAILED",
  NETWORK_ERROR: "CONNECTION ERROR",
};


const statusColors: Record<CaptureUIStatus, string> = {
  NOT_SUBMITTED: "text-slate-400",
  SUBMITTING: "text-cyan-400",
  PENDING: "text-yellow-400",
  PROCESSING: "text-cyan-400",
  SUCCEEDED: "text-lime-400",
  REJECTED: "text-orange-400",
  FAILED: "text-rose-400",
  NETWORK_ERROR: "text-rose-400",
};

export default function RunResult({
  seconds,
  onBack,
  status = "NOT_SUBMITTED",
  distanceMeters,
  capturedAreaM2,
  totalOwnedAreaM2,
  errorMessage,
}: RunResultProps) {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainingSeconds = seconds % 60;

  const elapsedTime = [
    hours,
    minutes,
    remainingSeconds,
  ]
    .map((value) => String(value).padStart(2, "0"))
    .join(":");

  const distanceKm =
    distanceMeters !== undefined
      ? distanceMeters / 1000
      : undefined;

  const paceSeconds =
    distanceKm !== undefined && distanceKm > 0
      ? Math.round(seconds / distanceKm)
      : undefined;

  const averagePace =
    paceSeconds !== undefined
      ? `${Math.floor(paceSeconds / 60)}:${String(
          paceSeconds % 60
        ).padStart(2, "0")}`
      : "—";

  return (
    <section className="w-full min-w-0 max-w-3xl space-y-5 rounded-lg border border-[#35516E] bg-[#071426] p-4 text-white sm:p-6">

      {/* SESSION HEADER */}
      <header className="flex items-center justify-between gap-2 border-b border-[#35516E] pb-4">
        <p className="text-xs font-bold tracking-wider text-slate-400">
          SESSION REPORT
        </p>
      </header>

      {/* COMPLETION MESSAGE */}
      {/* COMPLETION MESSAGE */}
<div className="flex flex-col items-center py-5 text-center">
  {status === "SUCCEEDED" && (
    <svg
      width="56"
      height="56"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="text-lime-400"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="10" />
      <path d="m7 12 3 3 7-7" />
    </svg>
  )}

  <h1
    className={`mt-4 text-2xl font-black tracking-wide sm:text-3xl ${statusColors[status]}`}
  >
    {statusHeadings[status]}
  </h1>

  <p className="mt-2 text-sm text-slate-400">
    {statusMessages[status]}
  </p>
</div>

      {/* TOTAL RUN TIME */}
      <div className="rounded-md border border-[#35516E] bg-[#0D2038] p-5 text-center">
        <p className="text-xs font-bold tracking-widest text-slate-400">
          TOTAL RUN TIME
        </p>

        <p className="mt-3 text-4xl font-black tabular-nums text-lime-400 sm:text-6xl">
          {elapsedTime}
        </p>
      </div>

      {/* RUNNING STATISTICS */}
      <div className="grid grid-cols-2 gap-3">

        {/* DISTANCE */}
        <div className="rounded-md border border-[#35516E] border-l-4 border-l-cyan-400 bg-[#0D2038] p-4">
          <p className="text-xs font-bold tracking-wide text-slate-400">
            DISTANCE
          </p>

          <p className="mt-2 text-2xl font-black text-cyan-400">
            {distanceKm !== undefined
              ? distanceKm.toFixed(2)
              : "—"}
            <span className="ml-2 text-sm">km</span>
          </p>
        </div>

        {/* AVERAGE PACE */}
        <div className="rounded-md border border-[#35516E] bg-[#0D2038] p-4">
          <p className="text-xs font-bold tracking-wide text-slate-400">
            AVG. PACE
          </p>

          <p className="mt-2 text-2xl font-black">
            {averagePace}
            <span className="ml-2 text-sm">/km</span>
          </p>
        </div>
      </div>

      {/* TERRITORY CAPTURE RESULT */}
      <div className="space-y-4 rounded-md border border-[#35516E] bg-[#0D2038] p-5 text-left">
        <div className="flex items-center gap-3 border-b border-[#35516E] pb-4">
          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="shrink-0 text-cyan-400"
            aria-hidden="true"
          >
            <path d="M5 21V3" />
            <path d="M5 4h14l-4 5 4 5H5" />
          </svg>

          <h2 className="text-sm font-black tracking-wide">
            TERRITORY CAPTURE
          </h2>
        </div>

        {/* CAPTURE STATUS */}
        <div role="status" className="space-y-2">
          <div
            className={`flex items-center gap-2 font-black ${statusColors[status]}`}
          >
            <span
              aria-hidden="true"
              className="h-2.5 w-2.5 shrink-0 rounded-full bg-current"
            />

            {status.replaceAll("_", " ")}
          </div>

          <p className="text-sm text-slate-400">
            {statusMessages[status]}
          </p>

          {errorMessage && (
            <p className="text-sm text-rose-400">
              {errorMessage}
            </p>
          )}

          {/* SUCCESS RESULT */}
          {status === "SUCCEEDED" && (
            <div className="mt-4 border-t border-[#35516E] pt-4">
              <p className="text-3xl font-black tabular-nums text-lime-400 sm:text-4xl">
                {capturedAreaM2 !== undefined
                  ? `+${capturedAreaM2.toLocaleString()}`
                  : "—"} m²
              </p>

              <p className="mt-2 text-sm text-slate-300">
                Total territory:{" "}
                {totalOwnedAreaM2 !== undefined
                  ? totalOwnedAreaM2.toLocaleString()
                  : "—"} m²
              </p>
            </div>
          )}

          {/* PROCESSING INDICATOR */}
          {(status === "SUBMITTING" ||
            status === "PENDING" ||
            status === "PROCESSING") && (
            <div
              aria-hidden="true"
              className="mt-4 h-7 w-7 animate-spin rounded-full border-2 border-slate-600 border-t-cyan-400 motion-reduce:animate-none"
            />
          )}
        </div>
      </div>

      {/* BACK TO MAP */}
      <button
        type="button"
        onClick={onBack}
        className="flex w-full items-center justify-center gap-3 rounded-md bg-lime-400 px-4 py-4 font-black text-[#071426] transition-colors hover:bg-lime-300"
      >
        <svg
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="m12 19-7-7 7-7" />
          <path d="M5 12h14" />
        </svg>

        BACK TO MAP
      </button>
    </section>
  );
}
