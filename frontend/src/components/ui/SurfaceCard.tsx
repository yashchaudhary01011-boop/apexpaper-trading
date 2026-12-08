"use client";

import React from "react";

export function SurfaceCard({
  children,
  className = "",
  padded = true,
}: {
  children: React.ReactNode;
  className?: string;
  padded?: boolean;
}) {
  return (
    <div
      className={`bg-[#0f141e] border border-[#1e293b] rounded-xl shadow-[0_1px_2px_rgba(0,0,0,0.35)] ${
        padded ? "p-4" : ""
      } ${className}`}
    >
      {children}
    </div>
  );
}

export function SectionHeader({
  title,
  subtitle,
  right,
  badge,
}: {
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
  badge?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#1e293b]">
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold tracking-tight text-white truncate">{title}</h2>
          {badge}
        </div>
        {subtitle && <p className="text-xs text-[#8492a6] mt-0.5">{subtitle}</p>}
      </div>
      {right && <div className="flex flex-wrap items-center gap-2 max-w-full min-w-0">{right}</div>}
    </div>
  );
}

export function StatTile({
  label,
  value,
  sub,
  tone = "neutral",
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "neutral" | "bull" | "bear" | "warn" | "accent";
}) {
  const toneCls =
    tone === "bull"
      ? "text-terminal-bull"
      : tone === "bear"
      ? "text-terminal-bear"
      : tone === "warn"
      ? "text-terminal-warn"
      : tone === "accent"
      ? "text-terminal-accent"
      : "text-white";

  return (
    <div className="bg-[#141b29] border border-[#1e293b] rounded-lg px-3.5 py-2.5">
      <div className="text-[11px] font-medium text-[#8492a6] uppercase tracking-wider">{label}</div>
      <div className={`text-base font-bold font-mono mt-0.5 ${toneCls}`}>{value}</div>
      {sub && <div className="text-[11px] text-[#8492a6] mt-0.5 truncate">{sub}</div>}
    </div>
  );
}

export function StatusBadge({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: "neutral" | "bull" | "bear" | "warn" | "accent";
}) {
  const cls =
    tone === "bull"
      ? "bg-emerald-500/12 text-emerald-400 border-emerald-500/30"
      : tone === "bear"
      ? "bg-red-500/12 text-red-400 border-red-500/30"
      : tone === "warn"
      ? "bg-amber-500/12 text-amber-400 border-amber-500/30"
      : tone === "accent"
      ? "bg-blue-500/12 text-blue-400 border-blue-500/30"
      : "bg-slate-500/12 text-slate-300 border-slate-500/30";

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-semibold uppercase tracking-wide border ${cls}`}
    >
      {label}
    </span>
  );
}

export function PlannedBadge({ label = "Planned V2 Backend" }: { label?: string }) {
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-md text-[10px] font-medium bg-slate-800/80 text-slate-300 border border-slate-700">
      {label}
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="bg-[#0f141e] border border-dashed border-[#1e293b] rounded-xl p-8 text-center flex flex-col items-center justify-center">
      {icon && <div className="mb-3 text-[#8492a6]">{icon}</div>}
      <div className="text-sm font-semibold text-white">{title}</div>
      <p className="text-xs text-[#8492a6] max-w-md mt-1">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
