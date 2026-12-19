"use client";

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
  MessageSquare,
  Settings,
  Sparkles,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface NavItem {
  label: string;
  phase: string;
  icon: React.ComponentType<{ className?: string }>;
  active?: boolean;
}

const navItems: NavItem[] = [
  { label: "Dashboard", phase: "P1", icon: LayoutDashboard, active: true },
  { label: "AI Chat", phase: "P3", icon: MessageSquare },
  { label: "Knowledge & RAG", phase: "P4", icon: FileText },
  { label: "Prompt Studio", phase: "P5", icon: Sparkles },
  { label: "Agent Studio", phase: "P6", icon: Bot },
  { label: "Workflows", phase: "P7", icon: GitBranch },
  { label: "Datasets", phase: "P8", icon: Database },
  { label: "Model Lab", phase: "P10", icon: FlaskConical },
  { label: "Evaluations", phase: "P11", icon: LineChart },
  { label: "Monitoring", phase: "P11", icon: Activity },
  { label: "Settings", phase: "P2", icon: Settings },
];

export function Sidebar() {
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
          return (
            <div
              key={item.label}
              className={cn(
                "flex items-center justify-between rounded-lg px-3 py-2 text-sm transition-colors",
                item.active
                  ? "bg-accent/15 font-medium text-blue-300 ring-1 ring-accent/25"
                  : "cursor-not-allowed text-slate-500 hover:bg-surfaceHover/40"
              )}
              title={
                item.active
                  ? "Active in Phase 1"
                  : `Scheduled for ${item.phase.replace("P", "Phase ")}`
              }
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4" />
                {item.label}
              </span>
              <span
                className={cn(
                  "rounded px-1.5 py-0.5 font-mono text-[10px]",
                  item.active
                    ? "bg-accent/20 text-blue-300"
                    : "bg-slate-800/80 text-slate-500"
                )}
              >
                {item.phase}
              </span>
            </div>
          );
        })}
      </nav>

      <div className="border-t border-borderSubtle p-4">
        <div className="rounded-xl border border-borderSubtle bg-canvas/70 p-3">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-slate-300">Milestone</span>
            <span className="font-mono text-blue-400">01 / 12</span>
          </div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
            <div className="h-full w-[8.3%] rounded-full bg-accent" />
          </div>
          <p className="mt-2 text-[11px] text-slate-400">
            Foundation &amp; Environment
          </p>
        </div>
      </div>
    </aside>
  );
}
