import { useEffect, useState } from "react";
import { ExternalLink, Monitor, PhoneOff, Play } from "lucide-react";
import { apiFetch } from "../api/client";
import { Device, RemoteSession } from "../types/nexus";

export function RemoteDesktopPage({ devices }: { devices: Device[] }) {
  const [sessions, setSessions] = useState<RemoteSession[]>([]);
  const [config, setConfig] = useState<{ engine: string; enabled: boolean; meshcentral_url: string } | null>(null);
  const [activeSession, setActiveSession] = useState<RemoteSession | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadData = async () => {
    try {
      const [cfg, list] = await Promise.all([
        apiFetch<{ engine: string; enabled: boolean; meshcentral_url: string }>("/api/v1/remote/config"),
        apiFetch<RemoteSession[]>("/api/v1/remote/sessions"),
      ]);
      setConfig(cfg);
      setSessions(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load remote desktop state");
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleStart = async (device: Device) => {
    setBusy(true);
    setError("");
    try {
      const res = await apiFetch<{
        session_uid: string;
        session_url: string;
        meshcentral_enabled: boolean;
      }>(`/api/v1/remote/${device.id}/start`, { method: "POST" });
      await loadData();
      setActiveSession({
        id: 0,
        session_uid: res.session_uid,
        device_id: device.id,
        device_name: device.name,
        admin_username: "You",
        engine: "meshcentral",
        status: "active",
        session_url: res.session_url,
        started_at: new Date().toISOString(),
        ended_at: null,
        termination_reason: "",
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start remote session");
    } finally {
      setBusy(false);
    }
  };

  const handleEnd = async (sessionUid: string) => {
    setBusy(true);
    try {
      await apiFetch(`/api/v1/remote/sessions/${sessionUid}/end`, { method: "POST" });
      if (activeSession?.session_uid === sessionUid) setActiveSession(null);
      await loadData();
    } finally {
      setBusy(false);
    }
  };

  const onlineDevices = devices.filter((d) => d.registration_status === "approved");

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {config && !config.enabled && (
        <div className="rounded-xl border border-blue-500/30 bg-blue-500/10 p-4 text-xs text-blue-200">
          <strong>MeshCentral Relay Not Enabled:</strong> Set{" "}
          <code className="text-blue-300">MESHCENTRAL_ENABLED=true</code> and{" "}
          <code className="text-blue-300">MESHCENTRAL_URL</code> in <code>.env</code> to embed live MeshCentral WebRTC/WebSocket desktop streams. Session authorization, user notification banners, and audit logging remain active.
        </div>
      )}

      {activeSession && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-sm font-semibold text-emerald-300">
              Active Authorized Session: {activeSession.device_name} (ID: {activeSession.session_uid.slice(0, 8)})
            </div>
            <div className="flex items-center gap-2">
              {activeSession.session_url && (
                <a
                  href={activeSession.session_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500"
                >
                  Open MeshCentral <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
              <button
                onClick={() => handleEnd(activeSession.session_uid)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
              >
                <PhoneOff className="h-3.5 w-3.5" /> End Session
              </button>
            </div>
          </div>
          {activeSession.session_url && (
            <iframe
              title="MeshCentral Remote Desktop"
              src={activeSession.session_url}
              className="w-full h-[500px] rounded-lg border border-slate-800 bg-black"
            />
          )}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {onlineDevices.map((d) => (
          <div key={d.id} className="rounded-xl border border-slate-800 bg-[#10141d] p-4 flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <Monitor className="h-4 w-4 text-blue-400" />
                <span className="text-sm font-semibold text-white">{d.name}</span>
              </div>
              <div className="text-xs text-slate-400 mt-1">
                {d.hostname} ·{" "}
                <span className={d.status === "online" ? "text-emerald-400" : "text-slate-500"}>
                  {d.status}
                </span>
              </div>
            </div>
            <button
              disabled={d.status !== "online" || busy}
              onClick={() => handleStart(d)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5" /> Connect
            </button>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-5">
        <h3 className="text-sm font-semibold text-white mb-3">Remote Session Audit History</h3>
        {sessions.length === 0 ? (
          <p className="text-xs text-slate-500">No remote sessions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-4">Device</th>
                  <th className="py-2 pr-4">Initiated By</th>
                  <th className="py-2 pr-4">Engine</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Started</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {sessions.map((s) => (
                  <tr key={s.session_uid} className="text-slate-300">
                    <td className="py-2 pr-4 font-medium">{s.device_name}</td>
                    <td className="py-2 pr-4">{s.admin_username}</td>
                    <td className="py-2 pr-4 font-mono">{s.engine}</td>
                    <td className="py-2 pr-4">{s.status}</td>
                    <td className="py-2 pr-4 text-slate-400">
                      {new Date(s.started_at).toLocaleString()}
                    </td>
                    <td className="py-2">
                      {s.status === "active" && (
                        <button
                          onClick={() => handleEnd(s.session_uid)}
                          className="text-rose-400 hover:underline"
                        >
                          Terminate
                        </button>
                      )}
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
