import type { ReadinessResponse } from "@/types/health";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export async function fetchReadiness(): Promise<{
  data: ReadinessResponse | null;
  latencyMs: number;
  error: string | null;
}> {
  const start = performance.now();
  try {
    const response = await fetch(`${API_BASE_URL}/api/v1/health/ready`, {
      cache: "no-store",
    });
    const latencyMs = Math.round(performance.now() - start);
    const data = (await response.json()) as ReadinessResponse;
    return {
      data,
      latencyMs,
      error: response.ok ? null : `Backend returned HTTP ${response.status}`,
    };
  } catch (err) {
    const latencyMs = Math.round(performance.now() - start);
    return {
      data: null,
      latencyMs,
      error:
        err instanceof Error
          ? err.message
          : "Unable to reach FastAPI backend at " + API_BASE_URL,
    };
  }
}
