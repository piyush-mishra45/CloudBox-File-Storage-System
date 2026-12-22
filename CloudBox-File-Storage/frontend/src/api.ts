export const base = "/api/v1";
export const bytes = (n: number) =>
  n >= 1073741824
    ? +(n / 1073741824).toFixed(2) + " GB"
    : n >= 1048576
      ? +(n / 1048576).toFixed(2) + " MB"
      : n >= 1024
        ? +(n / 1024).toFixed(1) + " KB"
        : n + " B";
export const date = (s: string) =>
  new Date(/[Z+]/.test(s) ? s : s + "Z").toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export type Item = {
  id: string;
  name: string;
  parent: string | null;
  kind: "folder" | "file";
  size: number;
  modified: string;
  starred: boolean;
  number: number;
  version: string;
  scan: string;
  mime: string;
};
export type Account = {
  name: string;
  id: string;
  email: string;
  admin: boolean;
  csrf: string;
  verified: boolean;
  local: boolean;
  maxFile: number;
};
export type Page = {
  items: Item[];
  breadcrumbs: Item[];
  cursor: string | null;
};
export type Upload = {
  id: string;
  parts: number[];
  chunk: number;
  size: number;
  name: string;
  fingerprint: string;
  parent: string | null;
  target: string | null;
  state: string;
};
let csrf = "";
export function setToken(t: string) {
  csrf = t;
}
export async function api<T = any>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const binary = body instanceof Blob;
  const r = await fetch(base + path, {
    method,
    signal,
    headers: {
      "X-CSRF-Token": csrf,
      ...(body && !binary ? { "Content-Type": "application/json" } : {}),
    },
    body: binary ? body : JSON.stringify(body),
  });
  if (!r.ok) {
    const data = await r.json().catch(() => ({}));
    if (r.status === 401 && path != "/me" && !path.startsWith("/auth"))
      window.location.assign("/login");
    throw Object.assign(
      new Error(data.message || "Server unavailable. Please retry."),
      { code: data.code, status: r.status },
    );
  }
  if (r.headers.has("content-disposition")) return (await r.blob()) as T;
  return await r.json();
}
export const post = (path: string, body?: unknown) => api(path, "POST", body);
export function save(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
