import { useEffect, useState } from "react";
import { RefreshCw, Search, XOctagon } from "lucide-react";
import { apiFetch, formatBytes } from "../api/client";
import { ConfirmModal } from "../components/ConfirmModal";
import { Device } from "../types/nexus";

interface ProcessInfo {
  pid: number;
  name: string;
  cpu_percent: number;
  memory_bytes: number;
  username: string;
  status: string;
}

export function TaskManagerPage({ devices }: { devices: Device[] }) {
  const onlineDevices = devices.filter((d) => d.status === "online");
  const [deviceId, setDeviceId] = useState<number>(onlineDevices[0]?.id ?? 0);
  const [processes, setProcesses] = useState<ProcessInfo[]>([]);
  const [search, setSearch] = useState("");
  const [targetProc, setTargetProc] = useState<ProcessInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!deviceId && onlineDevices.length > 0) setDeviceId(onlineDevices[0].id);
  }, [onlineDevices, deviceId]);

  const loadProcesses = async () => {
    if (!deviceId) return;
    setLoading(true);
    setError("");
    try {
      const list = await apiFetch<ProcessInfo[]>(`/api/v1/control/${deviceId}/processes`);
      setProcesses(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to fetch processes");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadProcesses();
  }, [deviceId]);

  const handleTerminate = async () => {
    if (!targetProc) return;
    try {
      await apiFetch(`/api/v1/control/${deviceId}/processes/terminate`, {
        method: "POST",
        body: JSON.stringify({ pid: targetProc.pid }),
      });
      setTargetProc(null);
      loadProcesses();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Terminate failed");
    }
  };

  const filtered = processes.filter(
    (p) =>
      !search ||
      p.name.toLowerCase().includes(search.toLowerCase()) ||
      String(p.pid).includes(search)
  );

  if (onlineDevices.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-10 text-center text-sm text-slate-400">
        No online devices available.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <select
            value={deviceId}
            onChange={(e) => setDeviceId(Number(e.target.value))}
            className="rounded-lg border border-slate-800 bg-[#10141d] px-3 py-2 text-sm text-slate-200"
          >
            {onlineDevices.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter process name or PID..."
              className="rounded-lg border border-slate-800 bg-[#10141d] pl-9 pr-3 py-2 text-sm text-slate-200"
            />
          </div>
        </div>
        <button
          onClick={loadProcesses}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-2 text-xs text-slate-200 hover:bg-slate-700"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-[#10141d] overflow-hidden">
        <div className="max-h-[560px] overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-[#10141d]">
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="p-3">PID</th>
                <th className="p-3">Process Name</th>
                <th className="p-3">CPU %</th>
                <th className="p-3">Memory</th>
                <th className="p-3">User</th>
                <th className="p-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filtered.map((p) => (
                <tr key={p.pid} className="hover:bg-slate-800/30">
                  <td className="p-3 font-mono text-slate-400">{p.pid}</td>
                  <td className="p-3 font-medium text-slate-200">{p.name}</td>
                  <td className="p-3 text-slate-300">{p.cpu_percent}%</td>
                  <td className="p-3 text-slate-300">{formatBytes(p.memory_bytes)}</td>
                  <td className="p-3 text-slate-400">{p.username || "—"}</td>
                  <td className="p-3 text-right">
                    {p.pid > 4 && (
                      <button
                        onClick={() => setTargetProc(p)}
                        className="inline-flex items-center gap-1 rounded bg-rose-600/20 px-2 py-1 text-[11px] text-rose-400 hover:bg-rose-600/30"
                      >
                        <XOctagon className="h-3 w-3" /> End Task
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <ConfirmModal
        open={!!targetProc}
        danger
        title="Terminate Process"
        description={`Terminate process "${targetProc?.name}" (PID ${targetProc?.pid})? Unsaved work in that application may be lost.`}
        confirmLabel="Terminate"
        onConfirm={handleTerminate}
        onCancel={() => setTargetProc(null)}
      />
    </div>
  );
}
