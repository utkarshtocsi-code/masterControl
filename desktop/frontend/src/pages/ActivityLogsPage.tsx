import { useEffect, useState } from "react";
import { Download, Search } from "lucide-react";
import { apiFetch, getApiBase, getTokens } from "../api/client";
import { AuditLogEntry } from "../types/nexus";

export function ActivityLogsPage() {
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(false);

  const loadLogs = async () => {
    setLoading(true);
    try {
      const q = search ? `?search=${encodeURIComponent(search)}` : "";
      const rows = await apiFetch<AuditLogEntry[]>(`/api/v1/audit-logs${q}`);
      setLogs(rows);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadLogs();
  }, [search]);

  const handleExport = async () => {
    const { access } = getTokens();
    const resp = await fetch(`${getApiBase()}/api/v1/audit-logs/export`, {
      headers: { Authorization: `Bearer ${access}` },
    });
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "nexus_audit_logs.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by admin, action type, or metadata..."
            className="w-full rounded-lg border border-slate-800 bg-[#10141d] pl-9 pr-3 py-2 text-sm text-slate-200"
          />
        </div>
        <button
          onClick={handleExport}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700"
        >
          <Download className="h-3.5 w-3.5" /> Export Audit CSV
        </button>
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#10141d] overflow-hidden">
        <div className="overflow-x-auto max-h-[600px]">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-[#10141d]">
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="p-3">Timestamp</th>
                <th className="p-3">Administrator</th>
                <th className="p-3">Action Type</th>
                <th className="p-3">Device</th>
                <th className="p-3">IP Address</th>
                <th className="p-3">Result</th>
                <th className="p-3">Metadata</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {loading && logs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-6 text-center text-slate-400">
                    Loading audit logs...
                  </td>
                </tr>
              ) : (
                logs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-800/30">
                    <td className="p-3 text-slate-400 whitespace-nowrap">
                      {new Date(l.timestamp).toLocaleString()}
                    </td>
                    <td className="p-3 font-medium text-slate-200">{l.admin_username}</td>
                    <td className="p-3 font-mono text-blue-300">{l.action_type}</td>
                    <td className="p-3 text-slate-400">{l.device_id ? `#${l.device_id}` : "—"}</td>
                    <td className="p-3 font-mono text-slate-400">{l.ip_address || "—"}</td>
                    <td className="p-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          l.result === "success"
                            ? "bg-emerald-500/15 text-emerald-400"
                            : "bg-rose-500/15 text-rose-400"
                        }`}
                      >
                        {l.result}
                      </span>
                    </td>
                    <td className="p-3 font-mono text-[11px] text-slate-400 max-w-xs truncate">
                      {JSON.stringify(l.metadata)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
