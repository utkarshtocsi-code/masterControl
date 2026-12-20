import { useEffect, useRef, useState } from "react";
import { ExternalLink, Maximize2, Monitor, MousePointer, PhoneOff, Play } from "lucide-react";
import { apiFetch, getApiBase, getTokens } from "../api/client";
import { Device, RemoteSession } from "../types/nexus";

export function RemoteDesktopPage({ devices }: { devices: Device[] }) {
  const [sessions, setSessions] = useState<RemoteSession[]>([]);
  const [activeSession, setActiveSession] = useState<{
    session_uid: string;
    device_name: string;
    engine: string;
    session_url: string;
  } | null>(null);
  const [controlEnabled, setControlEnabled] = useState(true);
  const [fps, setFps] = useState(0);
  const [streamStatus, setStreamStatus] = useState("Idle");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const lastMoveRef = useRef<number>(0);
  const frameCountRef = useRef<number>(0);

  const loadData = async () => {
    try {
      const list = await apiFetch<RemoteSession[]>("/api/v1/remote/sessions");
      setSessions(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load remote desktop state");
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  useEffect(() => {
    if (!activeSession || activeSession.engine === "meshcentral") return;

    const { access } = getTokens();
    const base = getApiBase() || window.location.origin;
    const wsUrl = `${base.replace(/^http/, "ws")}/ws/remote/${activeSession.session_uid}?token=${encodeURIComponent(
      access || ""
    )}`;

    setStreamStatus("Connecting to live stream...");
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    const fpsTimer = setInterval(() => {
      setFps(frameCountRef.current);
      frameCountRef.current = 0;
    }, 1000);

    ws.onopen = () => setStreamStatus("Live Stream Active");
    ws.onclose = () => setStreamStatus("Disconnected");
    ws.onerror = () => setStreamStatus("Stream error");

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "screen_frame" && msg.data?.image_b64) {
          const img = new Image();
          img.onload = () => {
            const canvas = canvasRef.current;
            if (!canvas) return;
            if (canvas.width !== img.width || canvas.height !== img.height) {
              canvas.width = img.width;
              canvas.height = img.height;
            }
            const ctx = canvas.getContext("2d");
            ctx?.drawImage(img, 0, 0);
            frameCountRef.current += 1;
          };
          img.src = `data:image/jpeg;base64,${msg.data.image_b64}`;
        }
      } catch {
        // ignore malformed frame
      }
    };

    return () => {
      clearInterval(fpsTimer);
      ws.close();
      wsRef.current = null;
    };
  }, [activeSession]);

  const sendInput = (payload: Record<string, unknown>) => {
    if (!controlEnabled || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify(payload));
  };

  const getNormCoords = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return { x: 0, y: 0 };
    const rect = canvas.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height)),
    };
  };

  const handleStart = async (device: Device) => {
    setBusy(true);
    setError("");
    try {
      const res = await apiFetch<{
        session_uid: string;
        engine: string;
        session_url: string;
        meshcentral_enabled: boolean;
      }>(`/api/v1/remote/${device.id}/start`, { method: "POST" });
      await loadData();
      setActiveSession({
        session_uid: res.session_uid,
        device_name: device.name,
        engine: res.meshcentral_enabled ? "meshcentral" : "nexus_relay",
        session_url: res.session_url,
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

  const toggleFullscreen = () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      containerRef.current.requestFullscreen?.();
    } else {
      document.exitFullscreen?.();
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

      {activeSession && (
        <div
          ref={containerRef}
          className="rounded-xl border border-emerald-500/30 bg-[#0b0f17] p-4 space-y-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <span className="inline-block h-2.5 w-2.5 rounded-full bg-emerald-400 animate-pulse" />
              <span className="text-sm font-semibold text-emerald-300">
                {activeSession.device_name} — {streamStatus}
              </span>
              {activeSession.engine !== "meshcentral" && (
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
                  {fps} FPS
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              {activeSession.engine !== "meshcentral" && (
                <>
                  <button
                    onClick={() => setControlEnabled((c) => !c)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                      controlEnabled
                        ? "bg-blue-600 text-white"
                        : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    <MousePointer className="h-3.5 w-3.5" />
                    {controlEnabled ? "Control: ON" : "View Only"}
                  </button>
                  <button
                    onClick={toggleFullscreen}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                  >
                    <Maximize2 className="h-3.5 w-3.5" /> Fullscreen
                  </button>
                </>
              )}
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

          {activeSession.engine === "meshcentral" && activeSession.session_url ? (
            <iframe
              title="MeshCentral Remote Desktop"
              src={activeSession.session_url}
              className="w-full h-[540px] rounded-lg border border-slate-800 bg-black"
            />
          ) : (
            <div className="rounded-lg border border-slate-800 bg-black flex items-center justify-center overflow-hidden">
              <canvas
                ref={canvasRef}
                tabIndex={0}
                onContextMenu={(e) => e.preventDefault()}
                onMouseMove={(e) => {
                  const now = performance.now();
                  if (now - lastMoveRef.current < 35) return;
                  lastMoveRef.current = now;
                  const { x, y } = getNormCoords(e);
                  sendInput({ type: "move", x, y });
                }}
                onMouseDown={(e) => {
                  e.currentTarget.focus();
                  const { x, y } = getNormCoords(e);
                  sendInput({ type: "mousedown", x, y, button: e.button });
                }}
                onMouseUp={(e) => {
                  const { x, y } = getNormCoords(e);
                  sendInput({ type: "mouseup", x, y, button: e.button });
                }}
                onDoubleClick={(e) => {
                  const { x, y } = getNormCoords(e);
                  sendInput({ type: "dblclick", x, y });
                }}
                onWheel={(e) => {
                  const { x, y } = getNormCoords(e);
                  sendInput({ type: "scroll", x, y, dy: e.deltaY });
                }}
                onKeyDown={(e) => {
                  if (!controlEnabled) return;
                  e.preventDefault();
                  sendInput({ type: "keydown", key: e.key });
                }}
                onKeyUp={(e) => {
                  if (!controlEnabled) return;
                  e.preventDefault();
                  sendInput({ type: "keyup", key: e.key });
                }}
                className="max-w-full max-h-[72vh] w-auto h-auto cursor-crosshair focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          )}
          <p className="text-[11px] text-slate-400">
            Click inside the screen area to focus keyboard &amp; mouse input. The remote laptop user is notified that an authorized session is active.
          </p>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {onlineDevices.map((d) => (
          <div
            key={d.id}
            className="rounded-xl border border-slate-800 bg-[#10141d] p-4 flex items-center justify-between"
          >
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
