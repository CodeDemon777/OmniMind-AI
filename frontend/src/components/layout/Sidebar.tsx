"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Bot,
  BrainCircuit,
  Database,
  FileText,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  LineChart,
  LogOut,
  MessageSquare,
  Monitor,
  Settings,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { useAuth } from "@/components/providers/AuthProvider";
import { cn } from "@/lib/utils";

interface NavItem {
  label: string;
  phase: string;
  href?: string;
  icon: React.ComponentType<{ className?: string }>;
}

const navItems: NavItem[] = [
  { label: "Dashboard", phase: "P1", href: "/dashboard", icon: LayoutDashboard },
  { label: "Settings & RBAC", phase: "P2", href: "/settings", icon: Settings },
  { label: "AI Chat", phase: "P3", href: "/chat", icon: MessageSquare },
  { label: "Engine Lab", phase: "CORE", href: "/engine", icon: ShieldCheck },
  { label: "Knowledge & RAG", phase: "P4", href: "/knowledge", icon: FileText },
  { label: "Prompt Studio", phase: "P5", href: "/prompts", icon: Sparkles },
  { label: "Agent Studio", phase: "P6", href: "/agents", icon: Bot },
  { label: "Rashy Agent", phase: "EXT", href: "/rashy", icon: Monitor },
  { label: "Workflows", phase: "P7", href: "/workflows", icon: GitBranch },
  { label: "Datasets", phase: "P8", href: "/datasets", icon: Database },
  { label: "Multimodal AI", phase: "P9", href: "/multimodal", icon: Sparkles },
  { label: "Model Lab", phase: "P10", href: "/models", icon: FlaskConical },
  { label: "Evaluations", phase: "P11", href: "/evaluations", icon: LineChart },
  { label: "Monitoring", phase: "P12", href: "/monitoring", icon: Activity },
];

export function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, activeOrg, activeWorkspace, logout } = useAuth();

  const handleLogout = async () => {
    await logout();
    router.push("/login");
  };

  return (
    <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-borderSubtle bg-surface/80 backdrop-blur-sm">
      <div className="flex items-center gap-3 border-b border-borderSubtle px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent/15 text-accent ring-1 ring-accent/30">
          <BrainCircuit className="h-5 w-5" />
        </div>
        <div>
          <p className="text-sm font-semibold tracking-tight text-slate-100">
            OmniMind AI
          </p>
          <p className="text-[11px] font-medium text-slate-400">
            Enterprise Intelligence
          </p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
          Platform Modules
        </p>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = item.href ? pathname === item.href : false;
          if (item.href) {
            return (
              <Link
                key={item.label}
                href={item.href}
                className={cn(
                  "flex items-center justify-between rounded-lg px-3 py-2 text-sm transition-colors",
                  isActive
                    ? "bg-accent/15 font-medium text-blue-300 ring-1 ring-accent/25"
                    : "text-slate-300 hover:bg-surfaceHover/60 hover:text-white"
                )}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  {item.label}
                </span>
                <span
                  className={cn(
                    "rounded px-1.5 py-0.5 font-mono text-[10px]",
                    isActive
                      ? "bg-accent/20 text-blue-300"
                      : "bg-slate-800 text-slate-400"
                  )}
                >
                  {item.phase}
                </span>
              </Link>
            );
          }
          return (
            <div
              key={item.label}
              className="flex cursor-not-allowed items-center justify-between rounded-lg px-3 py-2 text-sm text-slate-500"
              title={`Scheduled for ${item.phase.replace("P", "Phase ")}`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4" />
                {item.label}
              </span>
              <span className="rounded bg-slate-800/80 px-1.5 py-0.5 font-mono text-[10px] text-slate-500">
                {item.phase}
              </span>
            </div>
          );
        })}
      </nav>

      <div className="space-y-3 border-t border-borderSubtle p-4">
        <div className="rounded-xl border border-borderSubtle bg-canvas/70 p-3">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-slate-300">Milestone</span>
            <span className="font-mono text-emerald-400">12 / 12</span>
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
            <div className="h-full w-full rounded-full bg-emerald-500" />
          </div>
          <p className="mt-2 truncate text-[11px] text-slate-400">
            {activeOrg ? `${activeOrg.name}${activeWorkspace ? ` / ${activeWorkspace.name}` : ""}` : "Auth & Multi-Tenancy"}
          </p>
        </div>

        {user ? (
          <div className="flex items-center justify-between gap-2 rounded-xl border border-borderSubtle bg-canvas/50 px-3 py-2.5">
            <div className="min-w-0">
              <p className="truncate text-xs font-medium text-slate-100">
                {user.full_name}
              </p>
              <p className="truncate text-[11px] text-slate-400">{user.email}</p>
            </div>
            <button
              onClick={handleLogout}
              title="Sign out"
              className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-rose-500/15 hover:text-rose-300"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        ) : null}
      </div>
    </aside>
  );
}
