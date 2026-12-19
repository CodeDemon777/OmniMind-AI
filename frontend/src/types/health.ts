export interface DatabaseStatus {
  connected: boolean;
  postgres_version: string | null;
  pgvector_enabled: boolean;
  pgvector_version: string | null;
  error: string | null;
}

export interface RedisStatus {
  connected: boolean;
  redis_version: string | null;
  error: string | null;
}

export interface ReadinessResponse {
  status: "ready" | "degraded";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  database: DatabaseStatus;
  redis: RedisStatus;
}
