import { useEffect, useState } from "react";
import { Moon, Save, Sun } from "lucide-react";
import { apiFetch } from "../api/client";
import { AdminProfile } from "../types/nexus";

export function SettingsPage({
  profile,
  theme,
  onToggleTheme,
}: {
  profile: AdminProfile;
  theme: "dark" | "light";
  onToggleTheme: () => void;
}) {
  const [settings, setSettings] = useState<Record<string, string>>({
    server_display_name: "NEXUS ADMIN Primary",
    metrics_interval_seconds: "5",
    backup_retention_days: "30",
    default_allowed_paths: "C:\\Users\\Public",
  });
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    apiFetch<Record<string, string>>("/api/v1/settings")
      .then((data) => {
        if (data && Object.keys(data).length > 0) {
          setSettings((prev) => ({ ...prev, ...data }));
        }
      })
      .catch(() => {});
  }, []);

  const handleSave = async () => {
    await apiFetch("/api/v1/settings", {
      method: "PUT",
      body: JSON.stringify({ settings }),
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 3000);
  };

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-5 space-y-3">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Administrator Profile</h3>
        <div className="grid grid-cols-2 gap-4 text-xs">
          <div>
            <span className="text-slate-400">Username:</span>{" "}
            <strong className="text-slate-200">{profile.username}</strong>
          </div>
          <div>
            <span className="text-slate-400">Role:</span>{" "}
            <strong className="text-blue-400">{profile.role}</strong>
          </div>
          <div>
            <span className="text-slate-400">Email:</span>{" "}
            <strong className="text-slate-200">{profile.email}</strong>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-5 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-slate-900 dark:text-white">Appearance Theme</h3>
          <p className="text-xs text-slate-400">Switch between Dark (default) and Light mode.</p>
        </div>
        <button
          onClick={onToggleTheme}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
        >
          {theme === "dark" ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
          {theme === "dark" ? "Switch to Light" : "Switch to Dark"}
        </button>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-5 space-y-4">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
          Server, Agent & Backup Configuration
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="block text-slate-400 mb-1">Server Display Name</label>
            <input
              value={settings.server_display_name}
              onChange={(e) => setSettings({ ...settings, server_display_name: e.target.value })}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Agent Metrics Interval (seconds)</label>
            <input
              value={settings.metrics_interval_seconds}
              onChange={(e) => setSettings({ ...settings, metrics_interval_seconds: e.target.value })}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Audit & Backup Retention (days)</label>
            <input
              value={settings.backup_retention_days}
              onChange={(e) => setSettings({ ...settings, backup_retention_days: e.target.value })}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Default Allowed File Paths</label>
            <input
              value={settings.default_allowed_paths}
              onChange={(e) => setSettings({ ...settings, default_allowed_paths: e.target.value })}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-200"
            />
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={handleSave}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
          >
            <Save className="h-3.5 w-3.5" /> Save Settings
          </button>
          {saved && <span className="text-xs text-emerald-400">Saved!</span>}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-5 text-xs text-slate-400 space-y-1">
        <div className="text-sm font-semibold text-white">About NEXUS ADMIN</div>
        <p>Version 1.0.0 · Centralized Authorized Laptop Management Platform</p>
        <p>Stack: FastAPI + SQLAlchemy + WebSockets + PySide6 + React + TypeScript</p>
      </div>
    </div>
  );
}
