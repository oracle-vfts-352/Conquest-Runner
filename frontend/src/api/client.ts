export type AccessTokenProvider = () => Promise<string | null>;

export type ApiRequestOptions = {
  headers?: Record<string, string>;
  signal?: AbortSignal;
};

export interface ApiClient {
  get<T>(
    path: string,
    options?: ApiRequestOptions
  ): Promise<T>;

  post<T>(
    path: string,
    body: unknown,
    options?: ApiRequestOptions
  ): Promise<T>;
}

export type ApiErrorType =
  | "auth_error"
  | "network_error"
  | "api_error";

export class ApiError extends Error {
  readonly type: ApiErrorType;
  readonly status: number | undefined;
  readonly code: string | undefined;

  constructor(
    type: ApiErrorType,
    message: string,
    status?: number,
    code?: string
  ) {
    super(message);

    this.name = "ApiError";
    this.type = type;
    this.status = status;
    this.code = code;
  }
}