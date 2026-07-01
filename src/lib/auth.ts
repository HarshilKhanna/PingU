import { api } from "./api";

export const auth = {
  getToken: () => {
    if (typeof window === "undefined") return null;
    return localStorage.getItem("access_token");
  },

  isAuthenticated: () => {
    return !!auth.getToken();
  },

  login: async (credentials: any) => {
    const data = await api.post("/auth/login", credentials);
    if (data.access_token) {
      localStorage.setItem("access_token", data.access_token);
      localStorage.setItem("refresh_token", data.refresh_token);
    }
    return data;
  },

  signup: async (credentials: any) => {
    const data = await api.post("/auth/signup", credentials);
    if (data.access_token) {
      localStorage.setItem("access_token", data.access_token);
      localStorage.setItem("refresh_token", data.refresh_token);
    }
    return data;
  },

  getGoogleAuthUrl: async () => {
    const data = await api.get("/auth/google/url");
    return data.url;
  },

  googleLogin: async (code: string) => {
    const data = await api.post("/auth/google", { code });
    if (data.access_token) {
      localStorage.setItem("access_token", data.access_token);
      localStorage.setItem("refresh_token", data.refresh_token);
    }
    return data;
  },

  logout: () => {
    if (typeof window !== "undefined") {
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
      window.location.href = "/login";
    }
  },
};
