import { useEffect } from "react";
import { MotionConfig } from "motion/react";
import { Outlet } from "react-router";
import { useSettings } from "@/hooks/use-settings";
import { CommandPalette } from "./command-palette";
import { Sidebar } from "./sidebar";
import { TopWorkspaceBar } from "./top-bar";

export function AppLayout() {
  const { settings } = useSettings();

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", settings.theme === "dark");
    root.dataset.reducedMotion = settings.reducedMotion ? "true" : "false";
  }, [settings.theme, settings.reducedMotion]);

  return (
    <MotionConfig reducedMotion={settings.reducedMotion ? "always" : "user"}>
      <div className="grid h-dvh w-screen grid-cols-[auto_1fr] overflow-hidden bg-background">
        <Sidebar />
        <div className="flex min-w-0 flex-col overflow-hidden bg-background">
          <TopWorkspaceBar />
          <main className="flex-1 min-h-0 overflow-hidden bg-background">
            <Outlet />
          </main>
        </div>
        <CommandPalette />
      </div>
    </MotionConfig>
  );
}
