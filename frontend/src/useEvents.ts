import { useEffect } from "react";
import { useAuth } from "./auth";

export function useEvents(enabled: boolean) {
  const { refresh } = useAuth();

  useEffect(() => {
    if (!enabled) return undefined;
    const source = new EventSource("/api/events", { withCredentials: true });
    const reload = () => {
      void refresh();
    };
    source.addEventListener("answer.created", reload);
    source.addEventListener("answer.reviewed", reload);
    source.addEventListener("bereal.started", reload);
    source.addEventListener("bereal.ended", reload);
    source.addEventListener("announcement", reload);
    source.addEventListener("leaderboard.changed", reload);
    source.onerror = () => {
      source.close();
      window.setTimeout(() => {
        void refresh();
      }, 2000);
    };
    return () => source.close();
  }, [enabled, refresh]);
}
