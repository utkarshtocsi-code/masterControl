import { useEffect, useRef, useState } from "react";
import {
  Cpu,
  Expand,
  ExternalLink,
  FolderOpen,
  Maximize2,
  Minimize2,
  Monitor,
  MousePointer,
  PhoneOff,
  Play,
  Search,
} from "lucide-react";
import { apiFetch, getApiBase, getTokens, refreshAccessToken } from "../api/client";
import { NavKey } from "../components/Sidebar";
import { Device, RemoteSession } from "../types/nexus";

type QualityPreset = "hd" | "balanced" | "fast";

const QUALITY_PRESETS: Record<QualityPreset, { label: string; max_width: number; quality: number }> = {
  balanced: { label: "Smooth Crisp (1440p)", max_width: 1440, quality: 72 },
  hd: { label: "HD Ultra (1080p+)", max_width: 1920, quality: 82 },
  fast: { label: "Low Bandwidth", max_width: 1024, quality: 55 },
};

export function RemoteDesktopPage({
  devices,
  onNavigate,
}: {
  devices: Device[];
  onNavigate?: (nav: NavKey) => void;
}) {
  const laptopDevices = devices.filter(
    (d) => d.registration_status === "approved" && d.os_name.toLowerCase() !== "android"
  );

  const [search, setSearch] = useState("");
  const [sessions, setSessions] = useState<RemoteSession[]>([]);
  const [activeSession, setActiveSession] = useState<{
    session_uid: string;
    device_id: number;
    device_name: string;
    engine: string;
    session_url: string;
  } | null>(null);
  const [controlEnabled, setControlEnabled] = useState(true);
  const [theatreMode, setTheatreMode] = useState(false);
  const [qualityPreset, setQualityPreset] = useState<QualityPreset>("balanced");
  const [fps, setFps] = useState(0);
  const [streamStatus, setStreamStatus] = useState("Idle");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [autoState, setAutoState] = useState<Record<number, boolean>>({});
  const pausedThisVisitRef = useRef(false);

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
    const next: Record<number, boolean> = {};
    laptopDevices.forEach((d) => {
      next[d.id] = Boolean(d.auto_remote_enabled);
    });
    setAutoState(next);

    if (pausedThisVisitRef.current || busy) return;
    if (activeSession) {
      const currentDev = laptopDevices.find((d) => d.id === activeSession.device_id);
      if (currentDev && currentDev.status !== "online") {
        setActiveSession(null);
      }
      return;
    }

    const autoTarget = laptopDevices.find(
      (d) => d.status === "online" && d.auto_remote_enabled
    );
    if (autoTarget) {
      handleSwitchOrStart(autoTarget);
    }
  }, [devices]);

  useEffect(() => {
    if (!activeSession || activeSession.engine === "meshcentral") return;

    let cancelled = false;
    let ws: WebSocket | null = null;

    const openStream = async () => {
      let { access } = getTokens();
      if (!access) {
        await refreshAccessToken();
        access = getTokens().access;
      }
      if (cancelled || !access) return;

      const base = getApiBase() || window.location.origin;
      const wsUrl = `${base.replace(/^http/, "ws")}/ws/remote/${activeSession.session_uid}?token=${encodeURIComponent(
        access
      )}`;

      setStreamStatus("Connecting to live stream...");
      ws = new WebSocket(wsUrl);
      ws.binaryType = "blob";
      wsRef.current = ws;

      ws.onopen = () => {
        setStreamStatus("Live Stream Active");
        ws?.send(JSON.stringify({ type: "quality", ...QUALITY_PRESETS[qualityPreset] }));
      };
      ws.onclose = () => {
        if (!cancelled) setStreamStatus("Disconnected");
      };
      ws.onerror = () => {
        if (!cancelled) setStreamStatus("Stream error");
      };

      ws.onmessage = async (ev) => {
        try {
          if (ev.data instanceof Blob) {
            try {
              const bitmap = await createImageBitmap(ev.data);
              const canvas = canvasRef.current;
              if (canvas) {
                if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
                  canvas.width = bitmap.width;
                  canvas.height = bitmap.height;
                }
                canvas.getContext("2d")?.drawImage(bitmap, 0, 0);
                frameCountRef.current += 1;
              }
              bitmap.close();
            } catch {
              const url = URL.createObjectURL(ev.data);
              const img = new Image();
              img.onload = () => {
                const canvas = canvasRef.current;
                if (canvas) {
                  if (canvas.width !== img.width || canvas.height !== img.height) {
                    canvas.width = img.width;
                    canvas.height = img.height;
                  }
                  canvas.getContext("2d")?.drawImage(img, 0, 0);
                  frameCountRef.current += 1;
                }
                URL.revokeObjectURL(url);
              };
              img.src = url;
            }
            return;
          }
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
          // ignore
        }
      };
    };

    const fpsTimer = setInterval(() => {
      const currentFps = frameCountRef.current;
      setFps(currentFps);
      frameCountRef.current = 0;
      if (currentFps === 0 && ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "request_keyframe" }));
      }
    }, 1000);

    openStream();

    return () => {
      cancelled = true;
      clearInterval(fpsTimer);
      ws?.close();
      wsRef.current = null;
    };
  }, [activeSession]);

  const sendInput = (payload: Record<string, unknown>) => {
    if (!controlEnabled || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify(payload));
  };

  const handleQualityChange = (presetKey: QualityPreset) => {
    setQualityPreset(presetKey);
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "quality", ...QUALITY_PRESETS[presetKey] }));
    }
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

  const handleSwitchOrStart = async (device: Device) => {
    if (device.status !== "online") return;
    if (activeSession?.device_id === device.id) return;

    pausedThisVisitRef.current = false;
    setBusy(true);
    setError("");
    try {
      if (activeSession) {
        await apiFetch(`/api/v1/remote/sessions/${activeSession.session_uid}/end`, {
          method: "POST",
        }).catch(() => {});
      }
      const res = await apiFetch<{
        session_uid: string;
        engine: string;
        session_url: string;
        meshcentral_enabled: boolean;
      }>(`/api/v1/remote/${device.id}/start`, { method: "POST" });
      await loadData();
      setAutoState((prev) => ({ ...prev, [device.id]: true }));
      setActiveSession({
        session_uid: res.session_uid,
        device_id: device.id,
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

  const toggleAutoConnect = async (device: Device) => {
    const nextVal = !(autoState[device.id] ?? device.auto_remote_enabled);
    setAutoState((prev) => ({ ...prev, [device.id]: nextVal }));
    try {
      await apiFetch(`/api/v1/devices/${device.id}`, {
        method: "PATCH",
        body: JSON.stringify({ auto_remote_enabled: nextVal }),
      });
    } catch (e) {
      setAutoState((prev) => ({ ...prev, [device.id]: !nextVal }));
      setError(e instanceof Error ? e.message : "Failed to update Auto-Connect");
    }
  };

  const handleEnd = async (sessionUid: string) => {
    pausedThisVisitRef.current = true;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/remote/sessions/${sessionUid}/end`, { method: "POST" });
      if (activeSession?.session_uid === sessionUid) {
        setActiveSession(null);
        setTheatreMode(false);
      }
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

  const filteredDevices = laptopDevices.filter(
    (d) =>
      !search ||
      d.name.toLowerCase().includes(search.toLowerCase()) ||
      d.hostname.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* 1-Click Multi-Laptop Switcher Bar */}
      {laptopDevices.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-[#10141d] p-3 flex flex-wrap items-center gap-2">
          <div className="relative min-w-[180px]">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Find laptop..."
              className="w-full rounded-lg border border-slate-800 bg-slate-950 pl-8 pr-2.5 py-1.5 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div className="h-5 w-px bg-slate-800 hidden sm:block" />
          <div className="flex flex-wrap items-center gap-1.5 flex-1">
            {filteredDevices.map((d) => {
              const isSelected = activeSession?.device_id === d.id;
              const isOnline = d.status === "online";
              return (
                <button
                  key={d.id}
                  disabled={!isOnline || busy}
                  onClick={() => handleSwitchOrStart(d)}
                  className={`inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors border ${
                    isSelected
                      ? "border-blue-500 bg-blue-600/20 text-blue-300"
                      : isOnline
                      ? "border-slate-700 bg-slate-900 text-slate-200 hover:border-slate-600"
                      : "border-slate-800/60 bg-slate-950/60 text-slate-500 cursor-not-allowed"
                  }`}
                >
                  <span
                    className={`h-2 w-2 rounded-full ${
                      isOnline ? "bg-emerald-400" : "bg-slate-600"
                    }`}
                  />
                  {d.name}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {activeSession && (
        <div
          ref={containerRef}
          className={
            theatreMode
              ? "fixed inset-0 z-50 bg-[#05070c] p-3 flex flex-col gap-2"
              : "rounded-xl border border-emerald-500/30 bg-[#0b0f17] p-4 space-y-3"
          }
        >
          <div className="flex flex-wrap items-center justify-between gap-2 shrink-0">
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

            <div className="flex flex-wrap items-center gap-2">
              {onNavigate && !theatreMode && (
                <>
                  <button
                    onClick={() => onNavigate("files")}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
                  >
                    <FolderOpen className="h-3.5 w-3.5" /> Files
                  </button>
                  <button
                    onClick={() => onNavigate("tasks")}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
                  >
                    <Cpu className="h-3.5 w-3.5" /> Tasks
                  </button>
                </>
              )}
              {activeSession.engine !== "meshcentral" && (
                <>
                  <select
                    value={qualityPreset}
                    onChange={(e) => handleQualityChange(e.target.value as QualityPreset)}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200"
                  >
                    {Object.entries(QUALITY_PRESETS).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v.label}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => setControlEnabled((c) => !c)}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                      controlEnabled ? "bg-blue-600 text-white" : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    <MousePointer className="h-3.5 w-3.5" />
                    {controlEnabled ? "Control: ON" : "View Only"}
                  </button>
                  <button
                    onClick={() => setTheatreMode((t) => !t)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
                  >
                    {theatreMode ? (
                      <>
                        <Minimize2 className="h-3.5 w-3.5" /> Exit Expand
                      </>
                    ) : (
                      <>
                        <Expand className="h-3.5 w-3.5" /> Expand Window
                      </>
                    )}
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
              className="w-full h-[640px] rounded-lg border border-slate-800 bg-black"
            />
          ) : (
            <div
              className={`rounded-lg border border-slate-800 bg-black flex items-center justify-center overflow-hidden ${
                theatreMode ? "flex-1" : "w-full"
              }`}
            >
              <canvas
                ref={canvasRef}
                tabIndex={0}
                onContextMenu={(e) => e.preventDefault()}
                onMouseMove={(e) => {
                  const now = performance.now();
                  if (now - lastMoveRef.current < 16) return;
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
                className={`w-full h-auto object-contain cursor-crosshair focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                  theatreMode ? "max-h-[calc(100vh-76px)]" : "max-h-[82vh]"
                }`}
              />
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filteredDevices.map((d) => (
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
                {d.latest_metric && d.status === "online" && (
                  <span className="ml-2 text-slate-400">
                    CPU {d.latest_metric.cpu_percent}% · RAM {d.latest_metric.ram_percent}%
                  </span>
                )}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => toggleAutoConnect(d)}
                className={`rounded-lg px-2.5 py-1.5 text-[11px] font-medium border ${
                  autoState[d.id]
                    ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                    : "border-slate-700 bg-slate-900 text-slate-400"
                }`}
                title="Automatically resume live view whenever this laptop comes online"
              >
                Auto: {autoState[d.id] ? "ON" : "OFF"}
              </button>
              <button
                disabled={d.status !== "online" || busy}
                onClick={() => handleSwitchOrStart(d)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-40"
              >
                <Play className="h-3.5 w-3.5" /> Connect
              </button>
            </div>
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
