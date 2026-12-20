export interface AdminProfile {
  id: number;
  username: string;
  email: string;
  full_name: string;
  role: string;
  permissions: string[];
  mfa_enabled: boolean;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface DeviceMetricSummary {
  cpu_percent: number;
  ram_used_bytes: number;
  ram_percent: number;
  storage_used_bytes: number;
  storage_percent: number;
  net_sent_bps: number;
  net_recv_bps: number;
  uptime_seconds: number;
  recorded_at: string;
}

export interface Device {
  id: number;
  device_uid: string;
  name: string;
  description: string;
  hostname: string;
  os_name: string;
  os_version: string;
  cpu_model: string;
  cpu_cores: number;
  ram_total_bytes: number;
  storage_total_bytes: number;
  storage_available_bytes: number;
  network_info: { interfaces?: Record<string, string[]> };
  agent_version: string;
  status: string;
  registration_status: string;
  requires_attention: boolean;
  attention_reason: string;
  auto_remote_enabled?: boolean;
  last_seen_at: string | null;
  approved_at: string | null;
  created_at: string;
  groups: string[];
  latest_metric: DeviceMetricSummary | null;
}

export interface DashboardOverview {
  total_devices: number;
  online_devices: number;
  offline_devices: number;
  pending_devices: number;
  attention_devices: number;
  avg_cpu_percent: number;
  avg_ram_percent: number;
  storage_total_bytes: number;
  storage_available_bytes: number;
  recent_activities: {
    id: number;
    timestamp: string;
    admin_username: string;
    device_id: number | null;
    action_type: string;
    result: string;
  }[];
}

export interface DeviceGroup {
  id: number;
  name: string;
  description: string;
  device_count: number;
  online_count: number;
  device_ids: number[];
  created_at: string;
}

export interface AuditLogEntry {
  id: number;
  timestamp: string;
  admin_username: string;
  device_id: number | null;
  action_type: string;
  result: string;
  ip_address: string;
  metadata: Record<string, unknown>;
}

export interface NotificationItem {
  id: number;
  device_id: number | null;
  severity: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface RemoteSession {
  id: number;
  session_uid: string;
  device_id: number;
  device_name: string;
  admin_username: string;
  engine: string;
  status: string;
  session_url: string;
  started_at: string;
  ended_at: string | null;
  termination_reason: string;
}
