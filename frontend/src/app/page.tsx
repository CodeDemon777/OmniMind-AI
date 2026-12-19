"use client";

import Link from "next/link";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, BrainCircuit, Lock, Layers, ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";

export default function HomePage() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && user) {
      router.replace("/dashboard");
    }
  }, [loading, user, router]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-canvas px-6 py-16">
      <div className="max-w-2xl text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-accent/15 text-accent ring-1 ring-accent/30">
          <BrainCircuit className="h-7 w-7" />
        </div>
        <h1 className="mt-6 text-4xl font-bold tracking-tight text-white sm:text-5xl">
          OmniMind AI
        </h1>
        <p className="mt-3 text-base text-slate-400 sm:text-lg">
          Enterprise Intelligence &amp; Autonomous AI Platform — modular-monolith
          architecture built locally with open-source technologies.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link
            href="/login"
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-3 text-sm font-medium text-white transition-colors hover:bg-blue-500"
          >
            Sign in
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            href="/register"
            className="inline-flex items-center gap-2 rounded-xl border border-borderSubtle bg-surface px-5 py-3 text-sm font-medium text-slate-200 transition-colors hover:bg-surfaceHover"
          >
            Create account
          </Link>
        </div>

        <div className="mt-12 grid gap-4 text-left sm:grid-cols-3">
          <div className="rounded-2xl border border-borderSubtle bg-surface/80 p-4">
            <Lock className="h-4 w-4 text-blue-400" />
            <p className="mt-2.5 text-sm font-semibold text-slate-100">Argon2 &amp; JWT</p>
            <p className="mt-1 text-xs text-slate-400">
              HttpOnly cookies, refresh rotation, reuse detection, and CSRF protection.
            </p>
          </div>
          <div className="rounded-2xl border border-borderSubtle bg-surface/80 p-4">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <p className="mt-2.5 text-sm font-semibold text-slate-100">Multi-Tenant RBAC</p>
            <p className="mt-1 text-xs text-slate-400">
              Isolated organizations, workspaces, member roles, API keys, and audit logs.
            </p>
          </div>
          <div className="rounded-2xl border border-borderSubtle bg-surface/80 p-4">
            <Layers className="h-4 w-4 text-amber-400" />
            <p className="mt-2.5 text-sm font-semibold text-slate-100">pgvector Ready</p>
            <p className="mt-1 text-xs text-slate-400">
              PostgreSQL 16 + pgvector + Redis foundation prepared for RAG and agents.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
