import {
  Activity,
  Cpu,
  FolderOpen,
  HelpCircle,
  Laptop,
  LayoutDashboard,
  Layers,
  ListChecks,
  Monitor,
  Package,
  Power,
  ScrollText,
  Settings,
  Shield,
  Smartphone,
  Wrench,
} from "lucide-react";

export type NavKey =
  | "overview"
  | "devices"
  | "remote"
  | "mobile"
  | "files"
  | "monitoring"
  | "software-inventory"
  | "software-management"
  | "tasks"
  | "power"
  | "groups"
  | "logs"
  | "security"
  | "settings"
  | "help";

export const NAV_ITEMS: { key: NavKey; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "devices", label: "All Devices", icon: Laptop },
  { key: "remote", label: "Remote Desktop", icon: Monitor },
  { key: "mobile", label: "Mobile & Tablet", icon: Smartphone },
  { key: "files", label: "File Manager", icon: FolderOpen },
  { key: "monitoring", label: "System Monitoring", icon: Activity },
  { key: "software-inventory", label: "Software Inventory", icon: Package },
  { key: "software-management", label: "Software Management", icon: Wrench },
  { key: "tasks", label: "Task Manager", icon: Cpu },
  { key: "power", label: "Power Management", icon: Power },
  { key: "groups", label: "Device Groups", icon: Layers },
  { key: "logs", label: "Activity Logs", icon: ScrollText },
  { key: "security", label: "Security Center", icon: Shield },
  { key: "settings", label: "Settings", icon: Settings },
  { key: "help", label: "Help & Support", icon: HelpCircle },
];

interface SidebarProps {
  active: NavKey;
  onSelect: (key: NavKey) => void;
  pendingCount: number;
}

export function Sidebar({ active, onSelect, pendingCount }: SidebarProps) {
  return (
    <aside className="w-64 shrink-0 border-r border-slate-200 dark:border-slate-800/80 bg-white dark:bg-[#0c0f17] flex flex-col">
      <div className="h-16 px-5 flex items-center gap-3 border-b border-slate-200 dark:border-slate-800/80">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
          <ListChecks className="h-5 w-5" />
        </div>
        <div>
          <div className="text-sm font-bold tracking-wide text-slate-900 dark:text-white">
            NEXUS ADMIN
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400">
            Endpoint Control Plane
          </div>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = active === item.key;
          return (
            <button
              key={item.key}
              onClick={() => onSelect(item.key)}
              className={`w-full flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                isActive
                  ? "bg-blue-600/15 text-blue-600 dark:text-blue-400 border border-blue-500/20"
                  : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/60 hover:text-slate-900 dark:hover:text-slate-200"
              }`}
            >
              <span className="flex items-center gap-2.5">
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </span>
              {item.key === "devices" && pendingCount > 0 && (
                <span className="rounded-full bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-400">
                  {pendingCount}
                </span>
              )}
            </button>
          );
        })}
      </nav>
    </aside>
  );
}
