const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  constructor(public status: number, public data: any) {
    super(`API Error: ${status}`);
  }
}

async function fetchWithAuth(path: string, options: RequestInit = {}) {
  const token = typeof window !== "undefined" ? localStorage.getItem("access_token") : null;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as any),
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined" && !(options.headers as any)?.["X-Is-Retry"]) {
      const refreshToken = localStorage.getItem("refresh_token");
      if (refreshToken) {
        try {
          const refreshRes = await fetch(`${API_URL}/auth/refresh`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ refresh_token: refreshToken }),
          });

          if (refreshRes.ok) {
            const tokens = await refreshRes.json();
            localStorage.setItem("access_token", tokens.access_token);
            if (tokens.refresh_token) {
              localStorage.setItem("refresh_token", tokens.refresh_token);
            }
            
            // Retry original request
            const newHeaders = { ...headers, Authorization: `Bearer ${tokens.access_token}`, "X-Is-Retry": "true" };
            const retryRes = await fetch(`${API_URL}${path}`, { ...options, headers: newHeaders });
            
            if (!retryRes.ok) {
                const data = await retryRes.json().catch(() => null);
                throw new ApiError(retryRes.status, data);
            }
            if (retryRes.status === 204) return null;
            return retryRes.json();
          }
        } catch (e) {
          // refresh failed, fall through to logout
        }
      }

      // Refresh failed or no refresh token
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      window.location.href = "/login";
    }
    const data = await response.json().catch(() => null);
    throw new ApiError(response.status, data);
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return null;
  }

  return response.json();
}

export const api = {
  get: (path: string) => fetchWithAuth(path),
  post: (path: string, data: any) =>
    fetchWithAuth(path, { method: "POST", body: JSON.stringify(data) }),
  put: (path: string, data: any) =>
    fetchWithAuth(path, { method: "PUT", body: JSON.stringify(data) }),
  delete: (path: string) => fetchWithAuth(path, { method: "DELETE" }),
};
