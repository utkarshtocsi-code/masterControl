import { useEffect, useState } from "react";
import {
  Download,
  File,
  Folder,
  FolderPlus,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { apiFetch, formatBytes, getApiBase, getTokens } from "../api/client";
import { ConfirmModal } from "../components/ConfirmModal";
import { Device } from "../types/nexus";

interface FileEntry {
  name: string;
  path: string;
  is_dir: boolean;
  size: number;
  modified_at: number;
}

export function FileManagerPage({ devices }: { devices: Device[] }) {
  const onlineDevices = devices.filter((d) => d.status === "online");
  const [deviceId, setDeviceId] = useState<number>(onlineDevices[0]?.id ?? 0);
  const [roots, setRoots] = useState<string[]>([]);
  const [currentPath, setCurrentPath] = useState("");
  const [entries, setEntries] = useState<FileEntry[]>([]);
  const [newFolderName, setNewFolderName] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<FileEntry | null>(null);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!deviceId && onlineDevices.length > 0) {
      setDeviceId(onlineDevices[0].id);
    }
  }, [onlineDevices, deviceId]);

  const loadDirectory = async (path?: string) => {
    if (!deviceId) return;
    setLoading(true);
    setError("");
    try {
      const q = path ? `?path=${encodeURIComponent(path)}` : "";
      const res = await apiFetch<{ path: string; entries: FileEntry[] }>(
        `/api/v1/files/${deviceId}/list${q}`
      );
      setCurrentPath(res.path);
      setEntries(res.entries);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to list directory");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!deviceId) return;
    apiFetch<{ roots: string[] }>(`/api/v1/files/${deviceId}/roots`)
      .then((r) => {
        setRoots(r.roots);
        if (r.roots[0]) loadDirectory(r.roots[0]);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Unable to load permitted roots"));
  }, [deviceId]);

  const handleMkdir = async () => {
    if (!newFolderName.trim() || !currentPath) return;
    const sep = currentPath.includes("\\") ? "\\" : "/";
    const full = `${currentPath.replace(/[\\/]+$/, "")}${sep}${newFolderName.trim()}`;
    try {
      await apiFetch(`/api/v1/files/${deviceId}/mkdir`, {
        method: "POST",
        body: JSON.stringify({ path: full }),
      });
      setNewFolderName("");
      loadDirectory(currentPath);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Create folder failed");
    }
  };

  const handleDownload = async (entry: FileEntry) => {
    const { access } = getTokens();
    setStatusMsg(`Downloading ${entry.name}...`);
    try {
      const resp = await fetch(
        `${getApiBase()}/api/v1/files/${deviceId}/download?path=${encodeURIComponent(entry.path)}`,
        { headers: { Authorization: `Bearer ${access}` } }
      );
      if (!resp.ok) throw new Error("Download failed");
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = entry.name;
      a.click();
      URL.revokeObjectURL(url);
      setStatusMsg(`Downloaded ${entry.name}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Download failed");
    }
  };

  const handleUpload = async (file: File | undefined) => {
    if (!file || !currentPath) return;
    const sep = currentPath.includes("\\") ? "\\" : "/";
    const remotePath = `${currentPath.replace(/[\\/]+$/, "")}${sep}${file.name}`;
    const form = new FormData();
    form.append("remote_path", remotePath);
    form.append("file", file);
    setStatusMsg(`Uploading ${file.name}...`);
    try {
      await apiFetch(`/api/v1/files/${deviceId}/upload`, { method: "POST", body: form });
      setStatusMsg(`Uploaded ${file.name}`);
      loadDirectory(currentPath);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await apiFetch(`/api/v1/files/${deviceId}/delete`, {
        method: "POST",
        body: JSON.stringify({ path: deleteTarget.path }),
      });
      setDeleteTarget(null);
      loadDirectory(currentPath);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Delete failed");
    }
  };

  if (onlineDevices.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-10 text-center text-sm text-slate-400">
        No online devices available for file management.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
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
          {roots.map((r) => (
            <button
              key={r}
              onClick={() => loadDirectory(r)}
              className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800"
            >
              Root: {r}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2">
          <input
            value={newFolderName}
            onChange={(e) => setNewFolderName(e.target.value)}
            placeholder="New folder name"
            className="rounded-lg border border-slate-800 bg-[#10141d] px-3 py-1.5 text-xs text-slate-200"
          />
          <button
            onClick={handleMkdir}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700"
          >
            <FolderPlus className="h-3.5 w-3.5" /> New Folder
          </button>
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500">
            <Upload className="h-3.5 w-3.5" /> Upload
            <input
              type="file"
              className="hidden"
              onChange={(e) => handleUpload(e.target.files?.[0])}
            />
          </label>
          <button
            onClick={() => loadDirectory(currentPath)}
            className="rounded-lg border border-slate-800 p-1.5 text-slate-300 hover:bg-slate-800"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}
      {statusMsg && (
        <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 px-4 py-2 text-xs text-blue-300">
          {statusMsg}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-[#10141d] overflow-hidden">
        <div className="border-b border-slate-800 px-4 py-2.5 text-xs font-mono text-slate-400">
          Path: {currentPath || "—"}
        </div>
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-slate-800 text-slate-400">
              <th className="p-3">Name</th>
              <th className="p-3">Size</th>
              <th className="p-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {entries.map((entry) => (
              <tr key={entry.path} className="hover:bg-slate-800/30">
                <td className="p-3">
                  {entry.is_dir ? (
                    <button
                      onClick={() => loadDirectory(entry.path)}
                      className="inline-flex items-center gap-2 font-medium text-blue-300 hover:underline"
                    >
                      <Folder className="h-4 w-4 text-amber-400" />
                      {entry.name}
                    </button>
                  ) : (
                    <span className="inline-flex items-center gap-2 text-slate-200">
                      <File className="h-4 w-4 text-slate-400" />
                      {entry.name}
                    </span>
                  )}
                </td>
                <td className="p-3 text-slate-400">
                  {entry.is_dir ? "Folder" : formatBytes(entry.size)}
                </td>
                <td className="p-3 text-right space-x-2">
                  {!entry.is_dir && (
                    <button
                      onClick={() => handleDownload(entry)}
                      className="rounded p-1 text-slate-300 hover:bg-slate-800"
                      title="Download"
                    >
                      <Download className="h-4 w-4" />
                    </button>
                  )}
                  <button
                    onClick={() => setDeleteTarget(entry)}
                    className="rounded p-1 text-rose-400 hover:bg-rose-500/15"
                    title="Delete"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ConfirmModal
        open={!!deleteTarget}
        danger
        title="Delete Remote Item"
        description={`Permanently delete "${deleteTarget?.path}"? This cannot be undone.`}
        confirmLabel="Delete"
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
