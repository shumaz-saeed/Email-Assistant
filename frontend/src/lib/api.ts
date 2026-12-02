import type { EmailItem, TaskItem, Priority } from "./types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function getUserId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("user_id");
}

async function apiFetch<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
    credentials: "include",
  });
  if (!res.ok) {
    const msg = await res.text().catch(() => res.statusText);
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export async function fetchEmails(
  userId: string,
  priority?: Priority
): Promise<EmailItem[]> {
  const params = new URLSearchParams({ user_id: userId, limit: "200" });
  if (priority) params.set("priority", priority);
  return apiFetch<EmailItem[]>(`/api/emails?${params}`);
}

export async function fetchTasks(
  userId: string,
  status?: "pending" | "completed"
): Promise<TaskItem[]> {
  const params = new URLSearchParams({ user_id: userId, limit: "200" });
  if (status) params.set("status", status);
  return apiFetch<TaskItem[]>(`/api/tasks?${params}`);
}

export async function completeTask(taskId: string, userId: string): Promise<void> {
  await apiFetch(`/api/tasks/${taskId}/complete?user_id=${userId}`, {
    method: "POST",
  });
}

export async function sendReply(
  emailId: string,
  userId: string,
  body: string
): Promise<{ sent_gmail_id: string; body_used: string }> {
  return apiFetch(`/api/emails/${emailId}/reply?user_id=${userId}`, {
    method: "POST",
    body: JSON.stringify({ body }),
  });
}

export function getLoginUrl(): string {
  return `${API_BASE_URL}/api/auth/login`;
}

export async function apiClient(
  endpoint: string,
  options: RequestInit = {}
): Promise<Response> {
  return fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers },
    credentials: "include",
  });
}
