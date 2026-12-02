import type { CourseProgressUpdate } from "../../api/learningRecords";

export type ProgressSyncState = "idle" | "saving" | "saved" | "retrying";

function requestId(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  // getRandomValues also works on HTTP development deployments.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** A page-local queue: retry the exact batch, never fold new time into an ambiguous request. */
export class ProgressSync {
  private courseId: number;
  private send: (payload: CourseProgressUpdate) => Promise<unknown>;
  private notify: (state: ProgressSyncState) => void;
  private queuedSeconds = 0;
  private maxProgress = 0;
  private acknowledgedProgress = 0;
  private pending: CourseProgressUpdate | null = null;
  private inFlight: Promise<void> | null = null;
  private closed = false;

  constructor(courseId: number, send: (payload: CourseProgressUpdate) => Promise<unknown>,
    notify: (state: ProgressSyncState) => void = () => {}) {
    this.courseId = courseId;
    this.send = send;
    this.notify = notify;
  }

  add(seconds: number, progress: number) {
    if (this.closed) return;
    if (Number.isFinite(seconds)) this.queuedSeconds += Math.max(0, Math.floor(seconds));
    if (Number.isFinite(progress)) this.maxProgress = Math.max(this.maxProgress, Math.min(100, Math.max(0, Math.round(progress))));
  }

  flush(): Promise<void> {
    if (this.inFlight) return this.inFlight;
    if (!this.pending && this.queuedSeconds === 0 && this.maxProgress <= this.acknowledgedProgress) return Promise.resolve();
    if (!this.pending) {
      const seconds = Math.min(this.queuedSeconds, 600);
      this.queuedSeconds -= seconds;
      this.pending = { request_id: requestId(), course_id: this.courseId, study_seconds_delta: seconds,
        progress_percent: this.maxProgress, last_position: `scroll:${this.maxProgress}` };
    }
    const batch = this.pending;
    this.notify("saving");
    let failed = false;
    this.inFlight = Promise.resolve().then(() => this.send({ ...batch })).then(() => {
      this.acknowledgedProgress = Math.max(this.acknowledgedProgress, batch.progress_percent);
      this.pending = null;
      this.notify(this.queuedSeconds || this.maxProgress > this.acknowledgedProgress ? "idle" : "saved");
    }).catch(() => {
      failed = true;
      this.notify("retrying");
    }).finally(() => {
      this.inFlight = null;
      // Finish the queued tail on a route change, after the preceding batch has settled.
      if (this.closed && !failed) void this.flush();
    });
    return this.inFlight;
  }

  close() {
    this.closed = true;
    return this.flush();
  }
}
