import {
  Activity,
  AlertCircle,
  Cpu,
  HardDrive,
  Laptop,
  MemoryStick,
  Wifi,
  WifiOff,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatBytes } from "../api/client";
import { DashboardOverview, Device } from "../types/nexus";

interface OverviewPageProps {
  overview: DashboardOverview | null;
  devices: Device[];
  onNavigateDevices: () => void;
}

export function OverviewPage({ overview, devices, onNavigateDevices }: OverviewPageProps) {
  if (!overview) {
    return <div className="text-sm text-slate-400">Loading dashboard metrics...</div>;
  }

  const statCards = [
    { label: "Total Registered", value: overview.total_devices, icon: Laptop, color: "text-blue-400" },
    { label: "Online Devices", value: overview.online_devices, icon: Wifi, color: "text-emerald-400" },
    { label: "Offline Devices", value: overview.offline_devices, icon: WifiOff, color: "text-slate-400" },
    {
      label: "Requires Attention",
      value: overview.attention_devices + overview.pending_devices,
      icon: AlertCircle,
      color: "text-amber-400",
    },
    { label: "Avg CPU Usage", value: `${overview.avg_cpu_percent}%`, icon: Cpu, color: "text-violet-400" },
    { label: "Avg RAM Usage", value: `${overview.avg_ram_percent}%`, icon: MemoryStick, color: "text-cyan-400" },
  ];

  const chartData = devices.slice(0, 12).map((d) => ({
    name: d.name.length > 14 ? `${d.name.slice(0, 14)}…` : d.name,
    cpu: d.latest_metric?.cpu_percent ?? 0,
    ram: d.latest_metric?.ram_percent ?? 0,
  }));

  const usedStorage = Math.max(0, overview.storage_total_bytes - overview.storage_available_bytes);

  return (
    <div className="space-y-6">
      {overview.pending_devices > 0 && (
        <div className="flex items-center justify-between rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3">
          <div className="flex items-center gap-2.5 text-sm text-amber-300">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>
              <strong>{overview.pending_devices}</strong> device enrollment request(s) awaiting administrator approval.
            </span>
          </div>
          <button
            onClick={onNavigateDevices}
            className="rounded-lg bg-amber-500/20 px-3 py-1.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/30"
          >
            Review Requests
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {statCards.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.label}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-4"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                  {c.label}
                </span>
                <Icon className={`h-4 w-4 ${c.color}`} />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">
                {c.value}
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-5">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-blue-400" />
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Fleet Health Overview (CPU & RAM %)
              </h2>
            </div>
            <span className="text-xs text-slate-400">Live agent telemetry</span>
          </div>
          {chartData.length === 0 ? (
            <div className="h-64 flex items-center justify-center text-sm text-slate-500">
              No registered devices yet. Enroll a device agent to view live telemetry.
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 100]} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f172a",
                      borderColor: "#1e293b",
                      color: "#f1f5f9",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="cpu" name="CPU %" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="ram" name="RAM %" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-2 mb-4">
              <HardDrive className="h-4 w-4 text-emerald-400" />
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                Fleet Storage Summary
              </h2>
            </div>
            <div className="space-y-3 text-sm">
              <div className="flex justify-between">
                <span className="text-slate-400">Total Capacity</span>
                <span className="font-semibold text-slate-100">
                  {formatBytes(overview.storage_total_bytes)}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Used Space</span>
                <span className="font-semibold text-slate-100">{formatBytes(usedStorage)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Available Space</span>
                <span className="font-semibold text-emerald-400">
                  {formatBytes(overview.storage_available_bytes)}
                </span>
              </div>
            </div>
          </div>

          <div className="mt-6 pt-4 border-t border-slate-800">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-3">
              Device Connection Status
            </h3>
            <div className="space-y-2 max-h-36 overflow-y-auto">
              {devices.length === 0 ? (
                <p className="text-xs text-slate-500">No devices registered.</p>
              ) : (
                devices.slice(0, 6).map((d) => (
                  <div key={d.id} className="flex items-center justify-between text-xs">
                    <span className="truncate text-slate-300">{d.name}</span>
                    <span
                      className={`inline-flex items-center gap-1.5 font-medium ${
                        d.status === "online" ? "text-emerald-400" : "text-slate-500"
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          d.status === "online" ? "bg-emerald-400" : "bg-slate-600"
                        }`}
                      />
                      {d.status}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#10141d] p-5">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-3">
          Recent Administrative Activities
        </h2>
        {overview.recent_activities.length === 0 ? (
          <p className="text-sm text-slate-500">No administrative activities recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-4">Timestamp</th>
                  <th className="py-2 pr-4">Administrator</th>
                  <th className="py-2 pr-4">Action</th>
                  <th className="py-2 pr-4">Device</th>
                  <th className="py-2">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {overview.recent_activities.map((a) => (
                  <tr key={a.id} className="text-slate-300">
                    <td className="py-2 pr-4 text-slate-400">
                      {new Date(a.timestamp).toLocaleString()}
                    </td>
                    <td className="py-2 pr-4 font-medium">{a.admin_username}</td>
                    <td className="py-2 pr-4 font-mono text-blue-300">{a.action_type}</td>
                    <td className="py-2 pr-4">{a.device_id ? `#${a.device_id}` : "—"}</td>
                    <td className="py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          a.result === "success"
                            ? "bg-emerald-500/15 text-emerald-400"
                            : "bg-rose-500/15 text-rose-400"
                        }`}
                      >
                        {a.result}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
