export function getCsrfToken(): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("omnimind_csrf="));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}
