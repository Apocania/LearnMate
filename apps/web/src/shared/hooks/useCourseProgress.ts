import { useEffect, useState } from "react";
import { updateCourseProgress } from "../../api/learningRecords";
import { ProgressSync } from "../utils/progressSync";
import type { ProgressSyncState } from "../utils/progressSync";

function scrollProgress() {
  const top = window.scrollY || document.documentElement.scrollTop;
  const height = Math.max(1, document.documentElement.scrollHeight, document.body.scrollHeight);
  return Math.min(100, Math.max(0, Math.round(((top + window.innerHeight) / height) * 100)));
}

export function useCourseProgress(courseId: number, userId: number | undefined, enabled: boolean) {
  const [state, setState] = useState<ProgressSyncState>("idle");
  useEffect(() => {
    setState("idle");
    if (!enabled || !userId || !Number.isInteger(courseId) || courseId <= 0) return;
    let active = true;
    const token = localStorage.getItem("learnmate_access_token");
    const sync = new ProgressSync(courseId, payload => {
      // Never attach the new account's credential to time collected by a previous account.
      if (!token || localStorage.getItem("learnmate_access_token") !== token) return Promise.reject(new Error("session changed"));
      return updateCourseProgress(payload);
    }, next => { if (active) setState(next); });
    let lastTick = performance.now();
    let wasVisible = !document.hidden;
    let remainder = 0;
    let ticks = 0;
    function tick(includePosition = true) {
      const now = performance.now();
      if (wasVisible) {
        // A suspended/throttled tab must not count hours of elapsed wall-clock time as study.
        remainder += Math.min(15, Math.max(0, (now - lastTick) / 1000));
        const seconds = Math.floor(remainder);
        remainder -= seconds;
        sync.add(seconds, includePosition ? scrollProgress() : 0);
      }
      lastTick = now;
      wasVisible = !document.hidden;
    }
    const onScroll = () => { if (!document.hidden) sync.add(0, scrollProgress()); };
    const onVisibility = () => { tick(); if (document.hidden) void sync.flush(); };
    const onPageHide = () => { tick(); void sync.flush(); };
    const onOnline = () => { void sync.flush(); };
    sync.add(0, scrollProgress());
    void sync.flush();
    const timer = window.setInterval(() => {
      tick();
      if (++ticks % 3 === 0) void sync.flush();
    }, 10000);
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("pagehide", onPageHide);
    window.addEventListener("online", onOnline);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      tick(false);
      active = false;
      window.clearInterval(timer);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("pagehide", onPageHide);
      window.removeEventListener("online", onOnline);
      document.removeEventListener("visibilitychange", onVisibility);
      void sync.close();
    };
  }, [courseId, userId, enabled]);
  return state;
}
