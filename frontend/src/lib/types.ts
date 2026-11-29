export type Priority = "urgent" | "high" | "medium" | "low";
export type TaskStatus = "pending" | "completed";

export interface TaskItem {
  id: string;
  email_id: string;
  task_text: string;
  deadline: string | null;
  urgency_score: number | null;
  status: TaskStatus;
  created_at: string | null;
  updated_at: string | null;
  email?: {
    id: string;
    sender: string;
    subject: string;
    priority: string | null;
  };
}

export interface EmailItem {
  id: string;
  gmail_message_id: string | null;
  sender: string;
  subject: string;
  summary: string | null;
  priority: Priority | null;
  reply_draft: string | null;
  received_at: string | null;
  processed: boolean;
  tasks: TaskItem[];
}

export interface DashboardStats {
  totalProcessed: number;
  pendingTasks: number;
  urgentAlerts: number;
  completedTasks: number;
}

export interface ChartDay {
  day: string;
  date: string;
  total: number;
  urgent: number;
  high: number;
}
