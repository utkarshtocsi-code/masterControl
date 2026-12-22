import { useCallback, useEffect, useState } from "react";
import { Bell, LogOut, Moon, RefreshCw, Sun } from "lucide-react";
import { apiFetch, clearTokens, getApiBase, getTokens } from "./api/client";
import { AuthScreen } from "./components/AuthScreen";
import { NAV_ITEMS, NavKey, Sidebar } from "./components/Sidebar";
import { ActivityLogsPage } from "./pages/ActivityLogsPage";
import { DevicesPage } from "./pages/DevicesPage";
import { FileManagerPage } from "./pages/FileManagerPage";
import { GroupsPage } from "./pages/GroupsPage";
import { HelpPage } from "./pages/HelpPage";
import { MobileControlPage } from "./pages/MobileControlPage";
import { MonitoringPage } from "./pages/MonitoringPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PowerManagementPage } from "./pages/PowerManagementPage";
import { RemoteDesktopPage } from "./pages/RemoteDesktopPage";
import { SecurityCenterPage } from "./pages/SecurityCenterPage";
import { SettingsPage } from "./pages/SettingsPage";
import { SoftwarePage } from "./pages/SoftwarePage";
import { TaskManagerPage } from "./pages/TaskManagerPage";
import { AdminProfile, DashboardOverview, Device, NotificationItem } from "./types/nexus";

export function App() {
  const [profile, setProfile] = useState<AdminProfile | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activeNav, setActiveNav] = useState<NavKey>("overview");
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [devices, setDevices] = useState<Device[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.classList.toggle("dark", next === "dark");
  };

  const loadProfile = useCallback(async () => {
    const { access } = getTokens();
    if (!access) {
      setProfile(null);
      setCheckingAuth(false);
      return;
    }
    try {
      const me = await apiFetch<AdminProfile>("/api/v1/auth/me");
      setProfile(me);
    } catch {
      clearTokens();
      setProfile(null);
    } finally {
      setCheckingAuth(false);
    }
  }, []);

  const loadDashboardData = useCallback(async () => {
    if (!profile) return;
    try {
      const [ov, devs, notifs] = await Promise.all([
        apiFetch<DashboardOverview>("/api/v1/monitoring/overview"),
        apiFetch<Device[]>("/api/v1/devices"),
        apiFetch<NotificationItem[]>("/api/v1/notifications"),
      ]);
      setOverview(ov);
      setDevices(devs);
      setNotifications(notifs);
    } catch {
      // handled gracefully
    }
  }, [profile]);

  useEffect(() => {
    loadProfile();
    const onExpired = () => setProfile(null);
    window.addEventListener("nexus-auth-expired", onExpired);
    return () => window.removeEventListener("nexus-auth-expired", onExpired);
  }, [loadProfile]);

  useEffect(() => {
    if (!profile) return;
    loadDashboardData();
    const timer = setInterval(loadDashboardData, 15000);

    let ws: WebSocket | null = null;
    let closedByCleanup = false;
    const connectWs = () => {
      if (closedByCleanup) return;
      const { access } = getTokens();
      if (!access) return;
      const base = getApiBase() || window.location.origin;
      const wsUrl = `${base.replace(/^http/, "ws")}/ws/admin?token=${encodeURIComponent(access)}`;
      try {
        ws = new WebSocket(wsUrl);
        ws.onmessage = () => loadDashboardData();
        ws.onclose = () => {
          if (!closedByCleanup) {
            setTimeout(connectWs, 5000);
          }
        };
      } catch {
        // fallback to polling
      }
    };
    connectWs();

    return () => {
      closedByCleanup = true;
      clearInterval(timer);
      ws?.close();
    };
  }, [profile, loadDashboardData]);

  const handleLogout = async () => {
    const { refresh } = getTokens();
    try {
      if (refresh) {
        await apiFetch("/api/v1/auth/logout", {
          method: "POST",
          body: JSON.stringify({ refresh_token: refresh }),
        });
      }
    } catch {
      // ignore
    }
    clearTokens();
    setProfile(null);
  };

  const markAllRead = async () => {
    await apiFetch("/api/v1/notifications/read-all", { method: "POST" });
    loadDashboardData();
  };

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-400 text-sm">
        Initializing NEXUS ADMIN...
      </div>
    );
  }

  if (!profile) {
    return <AuthScreen onAuthenticated={loadProfile} />;
  }

  const unreadCount = notifications.filter((n) => !n.is_read).length;
  const pendingCount = devices.filter((d) => d.registration_status === "pending").length;
  const currentTitle = NAV_ITEMS.find((n) => n.key === activeNav)?.label ?? "Overview";

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 dark:bg-[#090b10] text-slate-900 dark:text-slate-100">
      <Sidebar active={activeNav} onSelect={setActiveNav} pendingCount={pendingCount} />

      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-16 shrink-0 border-b border-slate-200 dark:border-slate-800/80 bg-white dark:bg-[#0c0f17] px-6 flex items-center justify-between">
          <h1 className="text-base font-semibold text-slate-900 dark:text-white">{currentTitle}</h1>

          <div className="flex items-center gap-3">
            <button
              onClick={loadDashboardData}
              title="Refresh data"
              className="rounded-lg p-2 text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
            >
              <RefreshCw className="h-4 w-4" />
            </button>

            <button
              onClick={toggleTheme}
              title="Toggle theme"
              className="rounded-lg p-2 text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-lg p-2 text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-0.5 -right-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-rose-500 text-[10px] font-bold text-white">
                    {unreadCount > 9 ? "9+" : unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-800 bg-slate-900 shadow-2xl z-40 overflow-hidden">
                  <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
                    <span className="text-xs font-semibold text-white">Notifications</span>
                    <button onClick={markAllRead} className="text-[11px] text-blue-400 hover:underline">
                      Mark all read
                    </button>
                  </div>
                  <div className="max-h-72 overflow-y-auto divide-y divide-slate-800/60">
                    {notifications.length === 0 ? (
                      <div className="p-4 text-xs text-slate-500 text-center">No notifications</div>
                    ) : (
                      notifications.slice(0, 15).map((n) => (
                        <div key={n.id} className={`p-3 text-xs ${n.is_read ? "opacity-60" : "bg-blue-500/5"}`}>
                          <div className="font-semibold text-slate-200">{n.title}</div>
                          <div className="text-slate-400 mt-0.5">{n.message}</div>
                          <div className="text-[10px] text-slate-500 mt-1">
                            {new Date(n.created_at).toLocaleString()}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="h-6 w-px bg-slate-800" />

            <div className="text-right hidden sm:block">
              <div className="text-xs font-semibold text-slate-200">{profile.username}</div>
              <div className="text-[10px] uppercase tracking-wider text-blue-400">{profile.role}</div>
            </div>

            <button
              onClick={handleLogout}
              title="Sign out"
              className="rounded-lg p-2 text-slate-400 hover:bg-rose-500/15 hover:text-rose-400"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-6">
          {activeNav === "overview" && (
            <OverviewPage
              overview={overview}
              devices={devices}
              onNavigateDevices={() => setActiveNav("devices")}
            />
          )}
          {activeNav === "devices" && <DevicesPage devices={devices} onRefresh={loadDashboardData} />}
          {activeNav === "remote" && (
            <RemoteDesktopPage devices={devices} onNavigate={setActiveNav} />
          )}
          {activeNav === "mobile" && <MobileControlPage devices={devices} />}
          {activeNav === "files" && <FileManagerPage devices={devices} />}
          {activeNav === "monitoring" && <MonitoringPage devices={devices} />}
          {activeNav === "software-inventory" && <SoftwarePage devices={devices} mode="inventory" />}
          {activeNav === "software-management" && <SoftwarePage devices={devices} mode="management" />}
          {activeNav === "tasks" && <TaskManagerPage devices={devices} />}
          {activeNav === "power" && <PowerManagementPage devices={devices} />}
          {activeNav === "groups" && <GroupsPage devices={devices} onRefreshDevices={loadDashboardData} />}
          {activeNav === "logs" && <ActivityLogsPage />}
          {activeNav === "security" && (
            <SecurityCenterPage profile={profile} onProfileUpdated={loadProfile} />
          )}
          {activeNav === "settings" && (
            <SettingsPage profile={profile} theme={theme} onToggleTheme={toggleTheme} />
          )}
          {activeNav === "help" && <HelpPage />}
        </main>
      </div>
    </div>
  );
}

export default App;
