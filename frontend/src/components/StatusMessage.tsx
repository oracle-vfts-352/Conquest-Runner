type StatusType =
  | "loading"
  | "empty"
  | "error"
  | "success"
  | "auth_error"
  | "network_error"
  | "api_error";

type StatusMessageProps = {
  type: StatusType;
  message: string;
};

const colors = {
  loading: "bg-[#39DCCA]",
  empty: "bg-[#F9EA49]",
  error: "bg-[#FF9BCC]",
  success: "bg-[#FFBB81]",
  auth_error: "bg-[#F9EA49]",
  network_error: "bg-[#FF9BCC]",
  api_error: "bg-[#FF9BCC]",
};

const titles = {
  loading: "LOADING",
  empty: "EMPTY",
  error: "ERROR",
  success: "SUCCESS",
  auth_error: "AUTHENTICATION ERROR",
  network_error: "NETWORK ERROR",
  api_error: "API ERROR",
};

export default function StatusMessage({
  type,
  message,
}: StatusMessageProps) {
  const isError =
    type === "error" || type.endsWith("_error");

  return (
    <section
      role={isError ? "alert" : "status"}
      className={`w-full border-[3px] border-black p-4 shadow-[5px_5px_0_#111] ${colors[type]}`}
    >
      <h2 className="text-lg font-black !text-black">
        {titles[type]}
      </h2>

      <p className="mt-2 text-sm text-black">
        {message}
      </p>
    </section>
  );
}