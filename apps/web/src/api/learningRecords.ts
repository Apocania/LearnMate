import { request } from "./client";

export type CourseProgressUpdate = {
  request_id?: string;
  course_id: number;
  progress_percent: number;
  study_seconds_delta: number;
  last_position?: string;
};

export type CourseProgress = {
  id: number;
  user_id: number;
  course_id: number;
  progress_percent: number;
  study_seconds: number;
  last_position: string;
  created_at: string;
  updated_at: string;
};

export async function updateCourseProgress(payload: CourseProgressUpdate) {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);
  try {
    return await request<CourseProgress>("/learning-records/course-progress", {
      method: "POST", body: JSON.stringify(payload), keepalive: true, signal: controller.signal
    });
  } finally {
    window.clearTimeout(timeout);
  }
}
