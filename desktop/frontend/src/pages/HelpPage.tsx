import { HelpCircle, ShieldCheck, Terminal } from "lucide-react";

export function HelpPage() {
  return (
    <div className="space-y-6 max-w-4xl">
      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Terminal className="h-5 w-5 text-blue-400" />
          <h2 className="text-base font-semibold text-white">Enrolling a New Windows Laptop</h2>
        </div>
        <p className="text-xs text-slate-300 leading-relaxed">
          All managed devices must be explicitly enrolled by an owner or administrator. Install the NEXUS Device Agent on the target Windows 10/11 laptop and run:
        </p>
        <pre className="rounded-lg bg-slate-950 p-4 text-xs font-mono text-blue-300 overflow-x-auto">
{`python agent/main.py enroll --server https://YOUR_SERVER:8443 --name "Office-Laptop-01"
# Approve the device in NEXUS ADMIN -> All Devices
python agent/main.py run`}
        </pre>
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-6 space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-emerald-400" />
          <h2 className="text-base font-semibold text-white">Security & Transparency Guarantees</h2>
        </div>
        <ul className="list-disc pl-5 text-xs text-slate-300 space-y-1.5">
          <li>Every device requires explicit administrator approval before receiving credentials.</li>
          <li>Device tokens are encrypted at rest with Windows DPAPI and can be revoked anytime.</li>
          <li>File Manager is strictly jailed to administrator-configured root directories.</li>
          <li>Remote Desktop sessions notify the remote user and are recorded in immutable Audit Logs.</li>
          <li>Users or administrators can cleanly deregister and uninstall the agent via <code className="text-blue-300">python agent/main.py uninstall</code>.</li>
        </ul>
      </div>

      <div className="rounded-xl border border-slate-800 bg-[#10141d] p-6 space-y-2">
        <div className="flex items-center gap-2">
          <HelpCircle className="h-5 w-5 text-violet-400" />
          <h2 className="text-base font-semibold text-white">Documentation & Troubleshooting</h2>
        </div>
        <p className="text-xs text-slate-400">
          Refer to <code>docs/architecture.md</code>, <code>docs/installation.md</code>, <code>docs/user-guide.md</code>, and <code>docs/security.md</code> in the repository for full deployment and troubleshooting guides.
        </p>
      </div>
    </div>
  );
}
