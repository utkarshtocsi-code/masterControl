import { FormEvent, useEffect, useState } from "react";
import { KeyRound, ShieldCheck, UserPlus } from "lucide-react";
import { apiFetch } from "../api/client";
import { AdminProfile } from "../types/nexus";

export function SecurityCenterPage({
  profile,
  onProfileUpdated,
}: {
  profile: AdminProfile;
  onProfileUpdated: () => void;
}) {
  const [mfaSecret, setMfaSecret] = useState("");
  const [mfaUri, setMfaUri] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [disablePassword, setDisablePassword] = useState("");
  const [admins, setAdmins] = useState<AdminProfile[]>([]);
  const [newUser, setNewUser] = useState({
    username: "",
    email: "",
    full_name: "",
    password: "",
    role_name: "operator",
  });
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const canManageSecurity =
    profile.role === "super_admin" || profile.permissions.includes("security:manage");

  useEffect(() => {
    if (canManageSecurity) {
      apiFetch<AdminProfile[]>("/api/v1/auth/admins")
        .then(setAdmins)
        .catch(() => {});
    }
  }, [canManageSecurity]);

  const startMfaEnroll = async () => {
    setError("");
    const res = await apiFetch<{ secret: string; provisioning_uri: string }>(
      "/api/v1/auth/mfa/enroll",
      { method: "POST" }
    );
    setMfaSecret(res.secret);
    setMfaUri(res.provisioning_uri);
  };

  const verifyMfa = async () => {
    setError("");
    try {
      await apiFetch("/api/v1/auth/mfa/verify", {
        method: "POST",
        body: JSON.stringify({ code: totpCode }),
      });
      setMfaSecret("");
      setTotpCode("");
      setMsg("Multi-Factor Authentication enabled.");
      onProfileUpdated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Invalid code");
    }
  };

  const disableMfa = async () => {
    setError("");
    try {
      await apiFetch("/api/v1/auth/mfa/disable", {
        method: "POST",
        body: JSON.stringify({ password: disablePassword, code: totpCode }),
      });
      setDisablePassword("");
      setTotpCode("");
      setMsg("MFA disabled.");
      onProfileUpdated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to disable MFA");
    }
  };

  const handleCreateAdmin = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      await apiFetch("/api/v1/auth/admins", {
        method: "POST",
        body: JSON.stringify(newUser),
      });
      setNewUser({ username: "", email: "", full_name: "", password: "", role_name: "operator" });
      setMsg("Administrator account created.");
      const list = await apiFetch<AdminProfile[]>("/api/v1/auth/admins");
      setAdmins(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create admin");
    }
  };

  return (
    <div className="space-y-6">
      {msg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-300">
          {msg}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-white">Multi-Factor Authentication (TOTP)</h3>
          </div>
          <span
            className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
              profile.mfa_enabled
                ? "bg-emerald-500/15 text-emerald-400"
                : "bg-amber-500/15 text-amber-400"
            }`}
          >
            {profile.mfa_enabled ? "Enabled" : "Not Enabled"}
          </span>
        </div>

        {!profile.mfa_enabled ? (
          mfaSecret ? (
            <div className="space-y-3 text-xs">
              <p className="text-slate-300">
                Add this secret key to Google Authenticator, Authy, or 1Password:
              </p>
              <div className="rounded-lg bg-slate-950 p-3 font-mono text-blue-300 select-all">
                {mfaSecret}
              </div>
              <div className="text-[11px] text-slate-500 break-all">URI: {mfaUri}</div>
              <div className="flex gap-2">
                <input
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="Enter 6-digit code"
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
                <button
                  onClick={verifyMfa}
                  className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white"
                >
                  Verify & Activate
                </button>
              </div>
            </div>
          ) : (
            <button
              onClick={startMfaEnroll}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
            >
              Set Up TOTP MFA
            </button>
          )
        ) : (
          <div className="flex flex-wrap gap-2">
            <input
              type="password"
              value={disablePassword}
              onChange={(e) => setDisablePassword(e.target.value)}
              placeholder="Current password"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <input
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              placeholder="Current TOTP code"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
            />
            <button
              onClick={disableMfa}
              className="rounded-lg bg-rose-600/20 px-3 py-1.5 text-xs font-semibold text-rose-300 hover:bg-rose-600/30"
            >
              Disable MFA
            </button>
          </div>
        )}
      </div>

      {canManageSecurity && (
        <div className="rounded-xl border border-slate-800 bg-[#10141d] p-5 space-y-5">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">Role-Based Access & Administrators</h3>
          </div>

          <form onSubmit={handleCreateAdmin} className="grid grid-cols-1 md:grid-cols-5 gap-2.5">
            <input
              required
              value={newUser.username}
              onChange={(e) => setNewUser({ ...newUser, username: e.target.value })}
              placeholder="Username"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
            <input
              required
              type="email"
              value={newUser.email}
              onChange={(e) => setNewUser({ ...newUser, email: e.target.value })}
              placeholder="Email"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
            <input
              required
              minLength={10}
              type="password"
              value={newUser.password}
              onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
              placeholder="Password (10+ chars)"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            />
            <select
              value={newUser.role_name}
              onChange={(e) => setNewUser({ ...newUser, role_name: e.target.value })}
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
            >
              <option value="operator">Operator</option>
              <option value="admin">Admin</option>
              <option value="viewer">Viewer</option>
              <option value="super_admin">Super Admin</option>
            </select>
            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white hover:bg-blue-500"
            >
              <UserPlus className="h-3.5 w-3.5" /> Add User
            </button>
          </form>

          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2">Username</th>
                <th className="py-2">Email</th>
                <th className="py-2">Role</th>
                <th className="py-2">MFA</th>
                <th className="py-2">Last Login</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {admins.map((a) => (
                <tr key={a.id} className="text-slate-300">
                  <td className="py-2 font-medium">{a.username}</td>
                  <td className="py-2 text-slate-400">{a.email}</td>
                  <td className="py-2 font-mono text-blue-300">{a.role}</td>
                  <td className="py-2">{a.mfa_enabled ? "Enabled" : "Off"}</td>
                  <td className="py-2 text-slate-400">
                    {a.last_login_at ? new Date(a.last_login_at).toLocaleString() : "Never"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
