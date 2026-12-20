import { useEffect, useState } from "react";
import { Package, RefreshCw, Search, Wrench } from "lucide-react";
import { apiFetch } from "../api/client";
import { ConfirmModal } from "../components/ConfirmModal";
import { Device } from "../types/nexus";

interface SoftwareItem {
  id: number;
  name: string;
  version: string;
  publisher: string;
  install_date: string;
}

interface SoftwareOp {
  id: number;
  action: string;
  package_id: string;
  status: string;
  output_summary: string;
  created_at: string;
}

export function SoftwarePage({
  devices,
  mode,
}: {
  devices: Device[];
  mode: "inventory" | "management";
}) {
  const [deviceId, setDeviceId] = useState<number>(devices[0]?.id ?? 0);
  const [search, setSearch] = useState("");
  const [items, setItems] = useState<SoftwareItem[]>([]);
  const [ops, setOps] = useState<SoftwareOp[]>([]);
  const [pkgId, setPkgId] = useState("");
  const [actionType, setActionType] = useState<"install" | "update" | "uninstall">("install");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!deviceId && devices.length > 0) setDeviceId(devices[0].id);
  }, [devices, deviceId]);

  const loadSoftware = async () => {
    if (!deviceId) return;
    try {
      const q = search ? `?search=${encodeURIComponent(search)}` : "";
      const [inv, history] = await Promise.all([
        apiFetch<SoftwareItem[]>(`/api/v1/software/${deviceId}${q}`),
        apiFetch<SoftwareOp[]>(`/api/v1/software/${deviceId}/operations`),
      ]);
      setItems(inv);
      setOps(history);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load software");
    }
  };

  useEffect(() => {
    loadSoftware();
  }, [deviceId, search]);

  const handleRefreshFromAgent = async () => {
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/api/v1/software/${deviceId}/refresh`, { method: "POST" });
      await loadSoftware();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Refresh failed");
    } finally {
      setBusy(false);
    }
  };

  const handleExecuteAction = async () => {
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/api/v1/software/${deviceId}/action`, {
        method: "POST",
        body: JSON.stringify({ action: actionType, package_id: pkgId.trim() }),
      });
      setConfirmOpen(false);
      setPkgId("");
      await loadSoftware();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Software action failed");
    } finally {
      setBusy(false);
    }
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
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search installed software..."
              className="rounded-lg border border-slate-800 bg-[#10141d] pl-9 pr-3 py-2 text-sm text-slate-200"
            />
          </div>
        </div>
        <button
          onClick={handleRefreshFromAgent}
          disabled={busy || !deviceId}
          className="inline-flex items-center gap-2 rounded-lg bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-slate-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${busy ? "animate-spin" : ""}`} /> Sync Inventory
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      {mode === "management" && (
        <div className="rounded-xl border border-slate-800 bg-[#10141d] p-5 space-y-4">
          <div className="flex items-center gap-2">
            <Wrench className="h-4 w-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-white">
              Approved Software Deployment (Winget Package ID)
            </h3>
          </div>
          <div className="flex flex-wrap gap-3">
            <select
              value={actionType}
              onChange={(e) => setActionType(e.target.value as "install" | "update" | "uninstall")}
              className="rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-200"
            >
              <option value="install">Install</option>
              <option value="update">Update</option>
              <option value="uninstall">Uninstall</option>
            </select>
            <input
              value={pkgId}
              onChange={(e) => setPkgId(e.target.value)}
              placeholder="Exact Winget ID (e.g., Mozilla.Firefox or 7zip.7zip)"
              className="flex-1 min-w-[260px] rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-200"
            />
            <button
              disabled={!pkgId.trim() || !deviceId}
              onClick={() => setConfirmOpen(true)}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-40"
            >
              Execute Approved Action
            </button>
          </div>

          {ops.length > 0 && (
            <div className="pt-3 border-t border-slate-800">
              <div className="text-xs font-semibold text-slate-400 mb-2">Recent Operations</div>
              <div className="space-y-1.5 text-xs">
                {ops.slice(0, 5).map((o) => (
                  <div key={o.id} className="flex items-center justify-between text-slate-300">
                    <span>
                      <span className="font-mono text-blue-300">{o.action}</span> {o.package_id}
                    </span>
                    <span className="text-slate-400">{o.status}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-[#10141d] overflow-hidden">
        <div className="border-b border-slate-800 px-4 py-3 flex items-center gap-2 text-sm font-semibold text-white">
          <Package className="h-4 w-4 text-blue-400" />
          Installed Applications ({items.length})
        </div>
        {items.length === 0 ? (
          <div className="p-8 text-center text-xs text-slate-500">
            No software inventory synced yet. Click "Sync Inventory" on an online device.
          </div>
        ) : (
          <div className="overflow-x-auto max-h-[520px]">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-[#10141d]">
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="p-3">Application Name</th>
                  <th className="p-3">Version</th>
                  <th className="p-3">Publisher</th>
                  <th className="p-3">Install Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {items.map((item) => (
                  <tr key={item.id} className="hover:bg-slate-800/30">
                    <td className="p-3 font-medium text-slate-200">{item.name}</td>
                    <td className="p-3 font-mono text-slate-400">{item.version || "—"}</td>
                    <td className="p-3 text-slate-400">{item.publisher || "—"}</td>
                    <td className="p-3 text-slate-500">{item.install_date || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ConfirmModal
        open={confirmOpen}
        loading={busy}
        title="Confirm Software Operation"
        description={`Execute "${actionType}" for package "${pkgId}" on the selected device?`}
        confirmLabel="Execute"
        onConfirm={handleExecuteAction}
        onCancel={() => setConfirmOpen(false)}
      />
    </div>
  );
}
