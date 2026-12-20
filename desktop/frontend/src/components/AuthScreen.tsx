import { FormEvent, useEffect, useState } from "react";
import { KeyRound, Lock, Server, ShieldCheck } from "lucide-react";
import { apiFetch, getApiBase, saveTokens, setApiBase } from "../api/client";

interface AuthScreenProps {
  onAuthenticated: () => void;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [needsSetup, setNeedsSetup] = useState<boolean | null>(null);
  const [serverUrl, setServerUrl] = useState(getApiBase() || "");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [mfaRequired, setMfaRequired] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const checkSetup = async () => {
    try {
      const res = await apiFetch<{ needs_setup: boolean }>("/api/v1/auth/setup-status");
      setNeedsSetup(res.needs_setup);
      setError("");
    } catch (err) {
      setNeedsSetup(false);
      setError(err instanceof Error ? err.message : "Unable to reach NEXUS Server");
    }
  };

  useEffect(() => {
    checkSetup();
  }, []);

  const handleServerSave = () => {
    setApiBase(serverUrl.trim());
    checkSetup();
  };

  const handleSetup = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await apiFetch("/api/v1/auth/setup", {
        method: "POST",
        body: JSON.stringify({
          username,
          email,
          full_name: fullName,
          password,
        }),
      });
      // Automatically log in after initial setup
      const tokens = await apiFetch<{ access_token: string; refresh_token: string }>(
        "/api/v1/auth/login",
        {
          method: "POST",
          body: JSON.stringify({ username, password }),
        }
      );
      saveTokens(tokens.access_token, tokens.refresh_token);
      onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Setup failed");
    } finally {
      setLoading(false);
    }
  };

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const tokens = await apiFetch<{ access_token: string; refresh_token: string }>(
        "/api/v1/auth/login",
        {
          method: "POST",
          body: JSON.stringify({
            username,
            password,
            totp_code: mfaRequired ? totpCode : undefined,
          }),
        }
      );
      saveTokens(tokens.access_token, tokens.refresh_token);
      onAuthenticated();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Login failed";
      if (msg === "MFA_REQUIRED") {
        setMfaRequired(true);
        setError("Enter the 6-digit code from your authenticator app.");
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 px-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900/90 p-8 shadow-2xl">
        <div className="flex items-center gap-3 mb-6">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600/20 border border-blue-500/30 text-blue-400">
            <ShieldCheck className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white">NEXUS ADMIN</h1>
            <p className="text-xs text-slate-400">
              {needsSetup ? "Initial Super-Admin Setup" : "Centralized Device Management Console"}
            </p>
          </div>
        </div>

        <div className="mb-5 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
          <label className="flex items-center gap-1.5 text-xs font-medium text-slate-400 mb-1.5">
            <Server className="h-3.5 w-3.5" /> Management Server URL (leave blank for local proxy)
          </label>
          <div className="flex gap-2">
            <input
              type="text"
              value={serverUrl}
              onChange={(e) => setServerUrl(e.target.value)}
              placeholder="http://127.0.0.1:8443"
              className="flex-1 rounded-md border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
            />
            <button
              type="button"
              onClick={handleServerSave}
              className="rounded-md bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-700"
            >
              Connect
            </button>
          </div>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
            {error}
          </div>
        )}

        {needsSetup === null ? (
          <p className="text-center text-sm text-slate-400 py-8">Connecting to server...</p>
        ) : needsSetup ? (
          <form onSubmit={handleSetup} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Username</label>
              <input
                required
                minLength={3}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="nexus_admin"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Email</label>
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@company.com"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Full Name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="IT Administrator"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">
                Password (min 10 characters)
              </label>
              <input
                required
                minLength={10}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-blue-600 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              {loading ? "Creating Account..." : "Create Super-Admin Account"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Username</label>
              <input
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-300 mb-1">Password</label>
              <input
                required
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            {mfaRequired && (
              <div>
                <label className="flex items-center gap-1.5 text-xs font-medium text-blue-300 mb-1">
                  <KeyRound className="h-3.5 w-3.5" /> Authenticator TOTP Code
                </label>
                <input
                  required
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="123456"
                  className="w-full rounded-lg border border-blue-500/50 bg-slate-950 px-3 py-2 text-sm tracking-widest text-white focus:border-blue-400 focus:outline-none"
                />
              </div>
            )}
            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
            >
              <Lock className="h-4 w-4" />
              {loading ? "Authenticating..." : "Sign In"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
