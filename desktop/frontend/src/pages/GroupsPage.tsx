import { useEffect, useState } from "react";
import { Layers, Plus, Power, Trash2 } from "lucide-react";
import { apiFetch } from "../api/client";
import { ConfirmModal } from "../components/ConfirmModal";
import { Device, DeviceGroup } from "../types/nexus";

export function GroupsPage({ devices, onRefreshDevices }: { devices: Device[]; onRefreshDevices: () => void }) {
  const [groups, setGroups] = useState<DeviceGroup[]>([]);
  const [name, setName] = useState("");
  const [desc, setDesc] = useState("");
  const [bulkConfirm, setBulkConfirm] = useState<{ group: DeviceGroup; action: "restart" | "shutdown" } | null>(null);
  const [error, setError] = useState("");

  const loadGroups = async () => {
    try {
      const data = await apiFetch<DeviceGroup[]>("/api/v1/groups");
      setGroups(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load groups");
    }
  };

  useEffect(() => {
    loadGroups();
  }, []);

  const handleCreate = async () => {
    if (!name.trim()) return;
    try {
      await apiFetch("/api/v1/groups", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), description: desc.trim() }),
      });
      setName("");
      setDesc("");
      loadGroups();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create group");
    }
  };

  const handleToggleDevice = async (group: DeviceGroup, deviceId: number) => {
    const inGroup = group.device_ids.includes(deviceId);
    await apiFetch(`/api/v1/groups/${group.id}/devices/${deviceId}`, {
      method: inGroup ? "DELETE" : "POST",
    });
    loadGroups();
    onRefreshDevices();
  };

  const handleDeleteGroup = async (groupId: number) => {
    await apiFetch(`/api/v1/groups/${groupId}`, { method: "DELETE" });
    loadGroups();
  };

  const handleBulkPower = async () => {
    if (!bulkConfirm) return;
    await apiFetch(`/api/v1/groups/${bulkConfirm.group.id}/bulk-power`, {
      method: "POST",
      body: JSON.stringify({ action: bulkConfirm.action, delay_seconds: 30 }),
    });
    setBulkConfirm(null);
  };

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-4 flex flex-wrap gap-3">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="New group name (e.g., Office Laptops)"
          className="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <input
          value={desc}
          onChange={(e) => setDesc(e.target.value)}
          placeholder="Description (optional)"
          className="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
        />
        <button
          onClick={handleCreate}
          className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
        >
          <Plus className="h-4 w-4" /> Create Group
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {groups.map((g) => (
          <div key={g.id} className="rounded-xl border border-slate-800 bg-[#10141d] p-5 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-blue-400" />
                  <h3 className="text-sm font-semibold text-white">{g.name}</h3>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  {g.description || "No description"} · {g.online_count}/{g.device_count} online
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setBulkConfirm({ group: g, action: "restart" })}
                  className="inline-flex items-center gap-1 rounded bg-amber-600/20 px-2.5 py-1 text-[11px] text-amber-300 hover:bg-amber-600/30"
                >
                  <Power className="h-3 w-3" /> Bulk Restart
                </button>
                <button
                  onClick={() => handleDeleteGroup(g.id)}
                  className="rounded p-1 text-rose-400 hover:bg-rose-500/15"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="border-t border-slate-800 pt-3">
              <div className="text-[11px] font-semibold uppercase text-slate-400 mb-2">
                Group Memberships
              </div>
              <div className="flex flex-wrap gap-2">
                {devices.map((d) => {
                  const active = g.device_ids.includes(d.id);
                  return (
                    <button
                      key={d.id}
                      onClick={() => handleToggleDevice(g, d.id)}
                      className={`rounded-full px-3 py-1 text-xs font-medium border transition-colors ${
                        active
                          ? "border-blue-500/40 bg-blue-500/20 text-blue-300"
                          : "border-slate-800 bg-slate-900 text-slate-400 hover:border-slate-700"
                      }`}
                    >
                      {active ? "✓ " : "+ "}
                      {d.name}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        ))}
      </div>

      <ConfirmModal
        open={!!bulkConfirm}
        danger
        title={`Review Bulk ${bulkConfirm?.action?.toUpperCase()}`}
        description={`This will schedule a ${bulkConfirm?.action} on all ${bulkConfirm?.group.device_count} device(s) in "${bulkConfirm?.group.name}" with a 30-second user notice.`}
        confirmLabel="Execute Bulk Action"
        onConfirm={handleBulkPower}
        onCancel={() => setBulkConfirm(null)}
      />
    </div>
  );
}
