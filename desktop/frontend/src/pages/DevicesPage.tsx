import { useState } from "react";
import {
  CheckCircle2,
  Edit3,
  Laptop,
  Search,
  ShieldOff,
  Trash2,
  XCircle,
} from "lucide-react";
import { apiFetch, formatBytes } from "../api/client";
import { ConfirmModal } from "../components/ConfirmModal";
import { Device } from "../types/nexus";

interface DevicesPageProps {
  devices: Device[];
  onRefresh: () => void;
}

export function DevicesPage({ devices, onRefresh }: DevicesPageProps) {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [regFilter, setRegFilter] = useState("all");
  const [selected, setSelected] = useState<Device | null>(null);
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editing, setEditing] = useState<Device | null>(null);
  const [confirmAction, setConfirmAction] = useState<{
    type: "revoke" | "delete" | "reject";
    device: Device;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const filtered = devices.filter((d) => {
    const q = search.toLowerCase();
    const matchesSearch =
      !q ||
      d.name.toLowerCase().includes(q) ||
      d.hostname.toLowerCase().includes(q) ||
      d.device_uid.toLowerCase().includes(q);
    const matchesStatus = statusFilter === "all" || d.status === statusFilter;
    const matchesReg = regFilter === "all" || d.registration_status === regFilter;
    return matchesSearch && matchesStatus && matchesReg;
  });

  const handleApprove = async (device: Device) => {
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/api/v1/devices/${device.id}/approve`, { method: "POST" });
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to approve device");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveEdit = async () => {
    if (!editing) return;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/devices/${editing.id}`, {
        method: "PATCH",
        body: JSON.stringify({ name: editName, description: editDesc }),
      });
      setEditing(null);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Update failed");
    } finally {
      setBusy(false);
    }
  };

  const executeConfirm = async () => {
    if (!confirmAction) return;
    setBusy(true);
    setError("");
    try {
      const { type, device } = confirmAction;
      if (type === "revoke") {
        await apiFetch(`/api/v1/devices/${device.id}/revoke`, { method: "POST" });
      } else if (type === "reject") {
        await apiFetch(`/api/v1/devices/${device.id}/reject`, { method: "POST" });
      } else if (type === "delete") {
        await apiFetch(`/api/v1/devices/${device.id}`, { method: "DELETE" });
      }
      setConfirmAction(null);
      if (selected?.id === device.id) setSelected(null);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative flex-1 min-w-[240px] max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, hostname, or device UID..."
            className="w-full rounded-lg border border-slate-800 bg-[#10141d] pl-9 pr-3 py-2 text-sm text-slate-200 focus:border-blue-500 focus:outline-none"
          />
        </div>
        <div className="flex items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-800 bg-[#10141d] px-3 py-2 text-xs text-slate-200"
          >
            <option value="all">All Statuses</option>
            <option value="online">Online</option>
            <option value="offline">Offline</option>
          </select>
          <select
            value={regFilter}
            onChange={(e) => setRegFilter(e.target.value)}
            className="rounded-lg border border-slate-800 bg-[#10141d] px-3 py-2 text-xs text-slate-200"
          >
            <option value="all">All Registrations</option>
            <option value="pending">Pending Approval</option>
            <option value="approved">Approved</option>
            <option value="revoked">Revoked</option>
          </select>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#10141d] p-12 text-center">
          <Laptop className="mx-auto h-10 w-10 text-slate-600 mb-3" />
          <p className="text-sm font-medium text-slate-300">No matching devices found</p>
          <p className="mt-1 text-xs text-slate-500">
            Run <code className="text-blue-400">python agent/main.py enroll</code> on an authorized laptop to register it.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#10141d]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="p-3.5">Device</th>
                <th className="p-3.5">OS / Agent</th>
                <th className="p-3.5">Hardware</th>
                <th className="p-3.5">Status</th>
                <th className="p-3.5">Registration</th>
                <th className="p-3.5">Last Seen</th>
                <th className="p-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {filtered.map((d) => (
                <tr key={d.id} className="hover:bg-slate-800/30">
                  <td className="p-3.5">
                    <button
                      onClick={() => setSelected(d)}
                      className="text-left font-semibold text-slate-100 hover:text-blue-400"
                    >
                      {d.name}
                    </button>
                    <div className="text-[11px] text-slate-400">
                      {d.hostname} · <span className="font-mono">{d.device_uid}</span>
                    </div>
                  </td>
                  <td className="p-3.5 text-slate-300">
                    <div>{d.os_name} {d.os_version}</div>
                    <div className="text-[11px] text-slate-500">Agent v{d.agent_version}</div>
                  </td>
                  <td className="p-3.5 text-slate-300">
                    <div>{d.cpu_cores} cores · {formatBytes(d.ram_total_bytes)} RAM</div>
                    <div className="text-[11px] text-slate-500">
                      {formatBytes(d.storage_available_bytes)} free / {formatBytes(d.storage_total_bytes)}
                    </div>
                  </td>
                  <td className="p-3.5">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                        d.status === "online"
                          ? "bg-emerald-500/15 text-emerald-400"
                          : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          d.status === "online" ? "bg-emerald-400" : "bg-slate-500"
                        }`}
                      />
                      {d.status}
                    </span>
                  </td>
                  <td className="p-3.5">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                        d.registration_status === "approved"
                          ? "bg-blue-500/15 text-blue-400"
                          : d.registration_status === "pending"
                          ? "bg-amber-500/15 text-amber-400"
                          : "bg-rose-500/15 text-rose-400"
                      }`}
                    >
                      {d.registration_status}
                    </span>
                  </td>
                  <td className="p-3.5 text-slate-400">
                    {d.last_seen_at ? new Date(d.last_seen_at).toLocaleString() : "Never"}
                  </td>
                  <td className="p-3.5 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      {d.registration_status === "pending" && (
                        <>
                          <button
                            onClick={() => handleApprove(d)}
                            disabled={busy}
                            title="Approve device"
                            className="rounded-md bg-emerald-600/20 p-1.5 text-emerald-400 hover:bg-emerald-600/30"
                          >
                            <CheckCircle2 className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => setConfirmAction({ type: "reject", device: d })}
                            title="Reject device"
                            className="rounded-md bg-rose-600/20 p-1.5 text-rose-400 hover:bg-rose-600/30"
                          >
                            <XCircle className="h-4 w-4" />
                          </button>
                        </>
                      )}
                      <button
                        onClick={() => {
                          setEditing(d);
                          setEditName(d.name);
                          setEditDesc(d.description);
                        }}
                        title="Rename / edit"
                        className="rounded-md bg-slate-800 p-1.5 text-slate-300 hover:bg-slate-700"
                      >
                        <Edit3 className="h-4 w-4" />
                      </button>
                      {d.registration_status === "approved" && (
                        <button
                          onClick={() => setConfirmAction({ type: "revoke", device: d })}
                          title="Revoke credentials"
                          className="rounded-md bg-amber-600/20 p-1.5 text-amber-400 hover:bg-amber-600/30"
                        >
                          <ShieldOff className="h-4 w-4" />
                        </button>
                      )}
                      <button
                        onClick={() => setConfirmAction({ type: "delete", device: d })}
                        title="Remove device"
                        className="rounded-md bg-rose-600/20 p-1.5 text-rose-400 hover:bg-rose-600/30"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected && (
        <div className="rounded-xl border border-slate-800 bg-[#10141d] p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white">
              Device Details: {selected.name} ({selected.device_uid})
            </h3>
            <button
              onClick={() => setSelected(null)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
            <div>
              <div className="text-slate-400">CPU Model</div>
              <div className="text-slate-200 font-medium">{selected.cpu_model || "—"}</div>
            </div>
            <div>
              <div className="text-slate-400">Description</div>
              <div className="text-slate-200 font-medium">{selected.description || "—"}</div>
            </div>
            <div>
              <div className="text-slate-400">Network Interfaces</div>
              <div className="text-slate-200 font-mono text-[11px] break-all">
                {JSON.stringify(selected.network_info?.interfaces || {})}
              </div>
            </div>
          </div>
        </div>
      )}

      {editing && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-900 p-6 space-y-4">
            <h3 className="text-base font-semibold text-white">Edit Device</h3>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Device Name</label>
              <input
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Description</label>
              <textarea
                rows={3}
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setEditing(null)}
                className="rounded-lg bg-slate-800 px-4 py-2 text-xs text-slate-300"
              >
                Cancel
              </button>
              <button
                onClick={handleSaveEdit}
                disabled={busy}
                className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white"
              >
                Save Changes
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmModal
        open={!!confirmAction}
        danger
        loading={busy}
        title={
          confirmAction?.type === "revoke"
            ? "Revoke Device Credentials"
            : confirmAction?.type === "reject"
            ? "Reject Device Enrollment"
            : "Remove Device"
        }
        description={`Are you sure you want to ${confirmAction?.type} "${confirmAction?.device.name}"? This action is logged in the audit trail.`}
        confirmLabel="Confirm"
        onConfirm={executeConfirm}
        onCancel={() => setConfirmAction(null)}
      />
    </div>
  );
}
