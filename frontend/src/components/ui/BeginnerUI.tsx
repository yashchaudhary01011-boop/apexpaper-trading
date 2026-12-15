"use client";

import React, { useState } from "react";
import { HelpCircle } from "lucide-react";

export function HelpTooltip({
  text,
  technicalTerm,
}: {
  text: string;
  technicalTerm?: string;
}) {
  const [open, setOpen] = useState(false);

  return (
    <span className="relative inline-flex items-center ml-1 align-middle">
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        aria-label={technicalTerm ? `Explain ${technicalTerm}` : "More information"}
        className="text-[#8492a6] hover:text-white focus:outline-none focus:ring-1 focus:ring-terminal-accent rounded-full"
      >
        <HelpCircle className="w-3.5 h-3.5" />
      </button>
      {open && (
        <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 w-56 z-50 p-2.5 rounded-lg bg-[#0f172a] border border-[#334155] shadow-xl text-[11px] leading-relaxed text-[#e2e8f0] text-left pointer-events-none">
          {technicalTerm && (
            <div className="text-[10px] font-semibold text-terminal-accent mb-0.5 uppercase tracking-wide">
              Term: {technicalTerm}
            </div>
          )}
          {text}
        </div>
      )}
    </span>
  );
}
