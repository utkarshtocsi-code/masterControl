import { useState } from "react";
import { Power, RotateCw } from "lucide-react";
import { apiFetch } from "../api/client";
import { ConfirmModal } from "../components/ConfirmModal";
import { Device } from "../types/nexus";

export function PowerManagementPage({ devices }: { devices: Device[] }) {
  const [delay, setDelay] = useState(15);
  const [confirm, setConfirm] = useState<{ device: Device; action: "restart" | "shutdown" } | null>(
    null
  );
  const [resultMsg, setResultMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleConfirm = async () => {
    if (!confirm) return;
    setBusy(true);
    setError("");
    try {
      await apiFetch(`/api/v1/control/${confirm.device.id}/power`, {
        method: "POST",
        body: JSON.stringify({ action: confirm.action, delay_seconds: delay }),
      });
      setResultMsg(
        `${confirm.action.toUpperCase()} scheduled on ${confirm.device.name} in ${delay}s.`
      );
      setConfirm(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Power action failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between rounded-xl border border-slate-800 bg-[#10141d] p-4">
        <div className="text-xs text-slate-300">
          Graceful notification delay before execution (seconds):
        </div>
        <input
          type="number"
          min={5}
          max={3600}
          value={delay}
          onChange={(e) => setDelay(Number(e.target.value))}
          className="w-24 rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-white"
        />
      </div>

      {resultMsg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
          {resultMsg}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {devices
          .filter((d) => d.registration_status === "approved")
          .map((d) => (
            <div key={d.id} className="rounded-xl border border-slate-800 bg-[#10141d] p-4 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-sm font-semibold text-white">{d.name}</div>
                  <div className="text-xs text-slate-400">{d.hostname}</div>
                </div>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
                    d.status === "online"
                      ? "bg-emerald-500/15 text-emerald-400"
                      : "bg-slate-800 text-slate-400"
                  }`}
                >
                  {d.status}
                </span>
              </div>
              <div className="flex gap-2">
                <button
                  disabled={d.status !== "online"}
                  onClick={() => setConfirm({ device: d, action: "restart" })}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-amber-600/20 py-2 text-xs font-semibold text-amber-300 hover:bg-amber-600/30 disabled:opacity-40"
                >
                  <RotateCw className="h-3.5 w-3.5" /> Restart
                </button>
                <button
                  disabled={d.status !== "online"}
                  onClick={() => setConfirm({ device: d, action: "shutdown" })}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg bg-rose-600/20 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-600/30 disabled:opacity-40"
                >
                  <Power className="h-3.5 w-3.5" /> Shutdown
                </button>
              </div>
            </div>
          ))}
      </div>

      <ConfirmModal
        open={!!confirm}
        danger
        loading={busy}
        title={`Confirm ${confirm?.action?.toUpperCase()}`}
        description={`Are you sure you want to ${confirm?.action} "${confirm?.device.name}"? A ${delay}-second notice will be shown to the logged-in user.`}
        confirmLabel={`Schedule ${confirm?.action}`}
        onConfirm={handleConfirm}
        onCancel={() => setConfirm(null)}
      />
    </div>
  );
}
