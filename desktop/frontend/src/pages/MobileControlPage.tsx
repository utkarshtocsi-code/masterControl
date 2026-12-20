import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  Circle,
  Maximize2,
  MousePointer,
  PhoneOff,
  Play,
  Send,
  Smartphone,
  Square,
} from "lucide-react";
import { apiFetch, getApiBase, getTokens } from "../api/client";
import { Device } from "../types/nexus";

type QualityPreset = "hd" | "balanced" | "fast";

const QUALITY_PRESETS: Record<QualityPreset, { label: string; max_width: number; quality: number }> = {
  hd: { label: "HD Crisp", max_width: 1080, quality: 82 },
  balanced: { label: "Balanced", max_width: 800, quality: 70 },
  fast: { label: "Low Data", max_width: 540, quality: 55 },
};

export function MobileControlPage({ devices }: { devices: Device[] }) {
  const mobileDevices = devices.filter(
    (d) => d.os_name.toLowerCase() === "android" && d.registration_status === "approved"
  );

  const [activeSession, setActiveSession] = useState<{
    session_uid: string;
    device_id: number;
    device_name: string;
  } | null>(null);
  const [controlEnabled, setControlEnabled] = useState(true);
  const [qualityPreset, setQualityPreset] = useState<QualityPreset>("hd");
  const [fps, setFps] = useState(0);
  const [streamStatus, setStreamStatus] = useState("Idle");
  const [textInput, setTextInput] = useState("");
  const [autoState, setAutoState] = useState<Record<number, boolean>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const frameCountRef = useRef<number>(0);
  const dragStartRef = useRef<{ x: number; y: number; t: number } | null>(null);
  const pausedThisVisitRef = useRef(false);

  useEffect(() => {
    const next: Record<number, boolean> = {};
    mobileDevices.forEach((d) => {
      next[d.id] = Boolean(d.auto_remote_enabled);
    });
    setAutoState(next);

    if (pausedThisVisitRef.current || busy) return;
    if (activeSession) {
      const cur = mobileDevices.find((d) => d.id === activeSession.device_id);
      if (cur && cur.status !== "online") {
        setActiveSession(null);
      }
      return;
    }

    const autoTarget = mobileDevices.find(
      (d) => d.status === "online" && d.auto_remote_enabled
    );
    if (autoTarget) {
      handleStart(autoTarget);
    }
  }, [devices]);

  useEffect(() => {
    if (!activeSession) return;
    const { access } = getTokens();
    const base = getApiBase() || window.location.origin;
    const wsUrl = `${base.replace(/^http/, "ws")}/ws/remote/${activeSession.session_uid}?token=${encodeURIComponent(
      access || ""
    )}`;

    setStreamStatus("Connecting to mobile stream...");
    const ws = new WebSocket(wsUrl);
    ws.binaryType = "blob";
    wsRef.current = ws;

    const fpsTimer = setInterval(() => {
      setFps(frameCountRef.current);
      frameCountRef.current = 0;
    }, 1000);

    ws.onopen = () => {
      setStreamStatus("Live Mobile Stream Active");
      ws.send(JSON.stringify({ type: "quality", ...QUALITY_PRESETS[qualityPreset] }));
    };
    ws.onclose = () => setStreamStatus("Disconnected");
    ws.onerror = () => setStreamStatus("Stream error");

    ws.onmessage = async (ev) => {
      try {
        if (ev.data instanceof Blob) {
          const bitmap = await createImageBitmap(ev.data);
          const canvas = canvasRef.current;
          if (canvas) {
            if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
              canvas.width = bitmap.width;
              canvas.height = bitmap.height;
            }
            const ctx = canvas.getContext("2d");
            ctx?.drawImage(bitmap, 0, 0);
            frameCountRef.current += 1;
          }
          bitmap.close();
        }
      } catch {
        // ignore
      }
    };

    return () => {
      clearInterval(fpsTimer);
      ws.close();
      wsRef.current = null;
    };
  }, [activeSession]);

  const sendEvent = (payload: Record<string, unknown>) => {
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
    pausedThisVisitRef.current = false;
    setBusy(true);
    setError("");
    try {
      const res = await apiFetch<{ session_uid: string }>(`/api/v1/remote/${device.id}/start`, {
        method: "POST",
      });
      setAutoState((prev) => ({ ...prev, [device.id]: true }));
      setActiveSession({
        session_uid: res.session_uid,
        device_id: device.id,
        device_name: device.name,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not connect to mobile device");
    } finally {
      setBusy(false);
    }
  };

  const handleEnd = async (sessionUid: string) => {
    pausedThisVisitRef.current = true;
    setBusy(true);
    try {
      await apiFetch(`/api/v1/remote/sessions/${sessionUid}/end`, { method: "POST" });
      setActiveSession(null);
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
    } catch {
      setAutoState((prev) => ({ ...prev, [device.id]: !nextVal }));
    }
  };

  const handleSendText = () => {
    if (!textInput.trim()) return;
    sendEvent({ type: "android_text", text: textInput });
    setTextInput("");
  };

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
          className="rounded-xl border border-emerald-500/30 bg-[#0b0f17] p-4 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-400 animate-pulse" />
              <span className="text-sm font-semibold text-emerald-300">
                {activeSession.device_name} — {streamStatus}
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
                {fps} FPS
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <select
                value={qualityPreset}
                onChange={(e) => {
                  const k = e.target.value as QualityPreset;
                  setQualityPreset(k);
                  if (wsRef.current?.readyState === WebSocket.OPEN) {
                    wsRef.current.send(JSON.stringify({ type: "quality", ...QUALITY_PRESETS[k] }));
                  }
                }}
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
                {controlEnabled ? "Touch: ON" : "Observe Only"}
              </button>
              <button
                onClick={() => containerRef.current?.requestFullscreen?.()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
              >
                <Maximize2 className="h-3.5 w-3.5" /> Fullscreen
              </button>
              <button
                onClick={() => handleEnd(activeSession.session_uid)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-500"
              >
                <PhoneOff className="h-3.5 w-3.5" /> Disconnect
              </button>
            </div>
          </div>

          <div className="flex flex-col items-center gap-3">
            <div className="rounded-2xl border-4 border-slate-800 bg-black p-1 shadow-2xl">
              <canvas
                ref={canvasRef}
                onMouseDown={(e) => {
                  const pos = getNormCoords(e);
                  dragStartRef.current = { ...pos, t: performance.now() };
                }}
                onMouseUp={(e) => {
                  const end = getNormCoords(e);
                  const start = dragStartRef.current;
                  dragStartRef.current = null;
                  if (!start) return;
                  const dist = Math.hypot(end.x - start.x, end.y - start.y);
                  if (dist < 0.015) {
                    sendEvent({ type: "android_tap", x: end.x, y: end.y });
                  } else {
                    const duration = Math.max(80, Math.min(800, Math.round(performance.now() - start.t)));
                    sendEvent({
                      type: "android_swipe",
                      x1: start.x,
                      y1: start.y,
                      x2: end.x,
                      y2: end.y,
                      duration_ms: duration,
                    });
                  }
                }}
                onWheel={(e) => {
                  const pos = getNormCoords(e);
                  const dy = e.deltaY > 0 ? -0.18 : 0.18;
                  sendEvent({
                    type: "android_swipe",
                    x1: pos.x,
                    y1: pos.y,
                    x2: pos.x,
                    y2: Math.max(0.05, Math.min(0.95, pos.y + dy)),
                    duration_ms: 220,
                  });
                }}
                className="max-h-[70vh] w-auto h-auto rounded-xl cursor-pointer"
              />
            </div>

            <div className="flex items-center gap-3">
              <button
                onClick={() => sendEvent({ type: "android_nav", action: "back" })}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                <ArrowLeft className="h-3.5 w-3.5" /> Back
              </button>
              <button
                onClick={() => sendEvent({ type: "android_nav", action: "home" })}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                <Circle className="h-3.5 w-3.5" /> Home
              </button>
              <button
                onClick={() => sendEvent({ type: "android_nav", action: "recents" })}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-4 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
              >
                <Square className="h-3.5 w-3.5" /> Recents
              </button>
            </div>

            <div className="flex w-full max-w-md gap-2">
              <input
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSendText()}
                placeholder="Type text to send to focused input on phone..."
                className="flex-1 rounded-lg border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-white"
              />
              <button
                onClick={handleSendText}
                className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500"
              >
                <Send className="h-3.5 w-3.5" /> Send
              </button>
            </div>
          </div>
        </div>
      )}

      {mobileDevices.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-[#10141d] p-10 text-center space-y-2">
          <Smartphone className="mx-auto h-10 w-10 text-blue-400" />
          <div className="text-sm font-semibold text-white">No Approved Android Phones or Tablets Yet</div>
          <p className="text-xs text-slate-400 max-w-lg mx-auto">
            Download <code>NexusAndroidAgent.apk</code> on your phone or tablet, enter your server URL and enrollment code, and approve it in <strong>All Devices</strong>.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {mobileDevices.map((d) => (
            <div
              key={d.id}
              className="rounded-xl border border-slate-800 bg-[#10141d] p-4 flex items-center justify-between"
            >
              <div>
                <div className="flex items-center gap-2">
                  <Smartphone className="h-4 w-4 text-blue-400" />
                  <span className="text-sm font-semibold text-white">{d.name}</span>
                </div>
                <div className="text-xs text-slate-400 mt-1">
                  Android {d.os_version} ·{" "}
                  <span className={d.status === "online" ? "text-emerald-400" : "text-slate-500"}>
                    {d.status}
                  </span>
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
                >
                  Auto: {autoState[d.id] ? "ON" : "OFF"}
                </button>
                <button
                  disabled={d.status !== "online" || busy}
                  onClick={() => handleStart(d)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-40"
                >
                  <Play className="h-3.5 w-3.5" /> Observe
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
