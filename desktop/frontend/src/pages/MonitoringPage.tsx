import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch, getApiBase, getTokens } from "../api/client";
import { Device, DeviceMetricSummary } from "../types/nexus";

export function MonitoringPage({ devices }: { devices: Device[] }) {
  const [deviceId, setDeviceId] = useState<number>(devices[0]?.id ?? 0);
  const [hours, setHours] = useState(24);
  const [metrics, setMetrics] = useState<DeviceMetricSummary[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!deviceId && devices.length > 0) {
      setDeviceId(devices[0].id);
    }
  }, [devices, deviceId]);

  useEffect(() => {
    if (!deviceId) return;
    let cancelled = false;
    const load = async () => {
      setLoading(true);
      try {
        const rows = await apiFetch<DeviceMetricSummary[]>(
          `/api/v1/monitoring/devices/${deviceId}/metrics?hours=${hours}`
        );
        if (!cancelled) setMetrics(rows);
      } catch {
        if (!cancelled) setMetrics([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    load();
    const timer = setInterval(load, 10000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [deviceId, hours]);

  const chartData = metrics.map((m) => ({
    time: new Date(m.recorded_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    cpu: m.cpu_percent,
    ram: m.ram_percent,
    disk: m.storage_percent,
    net_rx_kbps: Math.round(m.net_recv_bps / 1024),
    net_tx_kbps: Math.round(m.net_sent_bps / 1024),
  }));

  const handleExport = async () => {
    const { access } = getTokens();
    const resp = await fetch(
      `${getApiBase()}/api/v1/monitoring/devices/${deviceId}/metrics/export?hours=${hours}`,
      { headers: { Authorization: `Bearer ${access}` } }
    );
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `device_${deviceId}_metrics.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <select
            value={deviceId}
            onChange={(e) => setDeviceId(Number(e.target.value))}
            className="rounded-lg border border-slate-800 bg-[#10141d] px-3 py-2 text-sm text-slate-200"
          >
            {devices.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name} ({d.status})
              </option>
            ))}
          </select>
          <select
            value={hours}
            onChange={(e) => setHours(Number(e.target.value))}
            className="rounded-lg border border-slate-800 bg-[#10141d] px-3 py-2 text-sm text-slate-200"
          >
            <option value={1}>Last 1 Hour</option>
            <option value={6}>Last 6 Hours</option>
            <option value={24}>Last 24 Hours</option>
            <option value={168}>Last 7 Days</option>
          </select>
        </div>
        {deviceId > 0 && (
          <button
            onClick={handleExport}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
        )}
      </div>

      {loading && chartData.length === 0 ? (
        <div className="text-sm text-slate-400">Loading telemetry...</div>
      ) : chartData.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#10141d] p-12 text-center text-sm text-slate-400">
          No telemetry samples recorded for this time window yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-xl border border-slate-800 bg-[#10141d] p-5">
            <h3 className="text-sm font-semibold text-white mb-4">CPU & RAM Utilization (%)</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} domain={[0, 100]} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: "12px" }} />
                  <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.2} />
                  <Area type="monotone" dataKey="ram" name="RAM %" stroke="#06b6d4" fill="#06b6d4" fillOpacity={0.15} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#10141d] p-5">
            <h3 className="text-sm font-semibold text-white mb-4">Network Throughput (KB/s)</h3>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#94a3b8" fontSize={11} />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#1e293b", fontSize: "12px" }} />
                  <Area type="monotone" dataKey="net_rx_kbps" name="Download KB/s" stroke="#10b981" fill="#10b981" fillOpacity={0.2} />
                  <Area type="monotone" dataKey="net_tx_kbps" name="Upload KB/s" stroke="#8b5cf6" fill="#8b5cf6" fillOpacity={0.15} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
