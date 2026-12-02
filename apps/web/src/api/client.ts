import { apiErrorMessage, buildRequestHeaders } from "./httpUtils";
import { clearStoredSession } from "../shared/utils/currentUser";

const configuredApiBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim() || "/api";
const API_BASE_URL = configuredApiBaseUrl.replace(/\/+$/, "");

export function getApiBaseUrl() {
  return API_BASE_URL;
}

export function resolveApiAssetUrl(url?: string | null) {
  if (!url) {
    return undefined;
  }
  if (/^(https?:|data:|blob:)/.test(url)) {
    return url;
  }

  const absoluteBase = API_BASE_URL.startsWith("http")
    ? API_BASE_URL
    : `${window.location.origin}${API_BASE_URL.startsWith("/") ? "" : "/"}${API_BASE_URL}`;
  return new URL(url, absoluteBase).toString();
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = localStorage.getItem("learnmate_access_token");
  const isFormData = init?.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: buildRequestHeaders(token, init?.headers, isFormData)
  });

  if (!response.ok) {
    let message = apiErrorMessage(undefined, response.status);
    try {
      const body = await response.json();
      message = apiErrorMessage(body.detail, response.status);
    } catch {
      // Keep the default message when the response is not JSON.
    }
    const requestId = response.headers.get("X-Request-ID");
    if (response.status >= 500 && requestId && /^[a-f0-9]{32}$/.test(requestId)) {
      message += `（问题编号：${requestId}）`;
    }
    if (response.status === 401) {
      clearStoredSession();
      if (!window.location.pathname.startsWith("/login")) {
        window.location.href = "/login";
      }
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  if (!text) {
    return undefined as T;
  }

  return JSON.parse(text) as T;
}
