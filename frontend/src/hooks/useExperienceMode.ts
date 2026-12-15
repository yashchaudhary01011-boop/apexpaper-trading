"use client";

import { useEffect, useState } from "react";

export type ExperienceMode = "beginner" | "advanced";

const STORAGE_KEY = "apexpaper_experience_mode";

export function useExperienceMode() {
  const [mode, setMode] = useState<ExperienceMode>("beginner");

  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "beginner" || saved === "advanced") {
        setMode(saved);
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  const updateMode = (next: ExperienceMode) => {
    setMode(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // ignore storage errors
    }
  };

  return {
    experienceMode: mode,
    isBeginner: mode === "beginner",
    setExperienceMode: updateMode,
  };
}
