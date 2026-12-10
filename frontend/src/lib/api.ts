// Thin fetch wrapper: every call goes to /api/* (same origin) and includes
// credentials so the httpOnly session cookie flows with each request.
// Throws an Error with the backend's `detail` message on non-2xx responses.

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...options,
      credentials: options.credentials ?? "include", // send the session cookie
      headers: {
        "Content-Type": "application/json",
        ...(options.headers ?? {}),
      },
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw new ApiError(
        0,
        path === "/ai/chat"
          ? "The assistant request timed out. Please try again."
          : "The request timed out. Please try again.",
      );
    }
    if (error instanceof TypeError) {
      throw new ApiError(
        0,
        path === "/ai/chat"
          ? "Couldn't reach the assistant service. Check your connection and try again."
          : "Couldn't connect to DeliveryOS. Check your connection and try again.",
      );
    }
    throw error;
  }

  if (!res.ok) {
    // FastAPI error body: {"detail": "..."}
    let message = `Request failed (${res.status})`;
    if (path === "/ai/chat" && res.status >= 500) {
      message = "The assistant service is temporarily unavailable. Please try again shortly.";
    }
    try {
      const body = await res.json();
      if (res.status < 500 && typeof body.detail === "string") message = body.detail;
      else if (res.status < 500 && Array.isArray(body.detail)) {
        // Pydantic validation errors — show the first one readably
        const first = body.detail[0];
        message = `${(first.loc ?? []).join(".")}: ${first.msg}`;
      }
    } catch {
      // not JSON — keep the generic message
    }
    throw new ApiError(res.status, message);
  }

  return res.json() as Promise<T>;
}

// Convenience helpers used across pages. apiPost accepts extra headers
// (e.g. the Idempotency-Key on order creation).
export const apiGet = <T>(path: string) => api<T>(path);
export const apiPost = <T>(
  path: string,
  body?: unknown,
  headers?: Record<string, string>,
  signal?: AbortSignal,
) =>
  api<T>(path, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
    headers,
    signal,
  });
