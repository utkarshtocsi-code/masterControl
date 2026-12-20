"""GUI Setup & Enrollment Wizard for NEXUS Device Agent."""

import os
import socket
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Optional

from communication.client import enroll_and_wait
from core.startup import enable_startup
from security.storage import AgentStorage

DEFAULT_SERVER_URL = os.environ.get("NEXUS_DEFAULT_SERVER_URL", "https://nexus-admin-server-c5ae.onrender.com")


def launch_setup_wizard(
    storage: AgentStorage,
    on_enrolled: Optional[Callable[[], None]] = None,
) -> None:
    root = tk.Tk()
    root.title("NEXUS Device Agent — Authorized Setup")
    root.geometry("580x640")
    root.minsize(520, 580)
    root.resizable(True, True)
    root.configure(bg="#0b0f17")

    style = ttk.Style()
    style.theme_use("clam")

    fg = "#e2e8f0"
    muted = "#94a3b8"
    bg = "#0b0f17"
    card = "#111827"

    header = tk.Frame(root, bg=bg, padx=24, pady=18)
    header.pack(fill="x")
    tk.Label(
        header,
        text="NEXUS Device Agent Setup",
        font=("Segoe UI", 16, "bold"),
        fg="#ffffff",
        bg=bg,
    ).pack(anchor="w")
    tk.Label(
        header,
        text="Explicitly enroll this Windows laptop with your NEXUS ADMIN server.",
        font=("Segoe UI", 9),
        fg=muted,
        bg=bg,
    ).pack(anchor="w", pady=(2, 0))

    consent_box = tk.Frame(root, bg=card, padx=14, pady=10, highlightbackground="#1e293b", highlightthickness=1)
    consent_box.pack(fill="x", padx=24, pady=(0, 14))
    tk.Label(
        consent_box,
        text="Transparency & Consent Notice:\n"
        "• This agent is visible in your System Tray and Windows Startup Apps.\n"
        "• Only administrator-approved actions (telemetry, permitted folder files, software, power) are allowed.\n"
        "• You can deregister and uninstall anytime from the System Tray.",
        font=("Segoe UI", 9),
        fg="#cbd5e1",
        bg=card,
        justify="left",
    ).pack(anchor="w")

    form = tk.Frame(root, bg=bg, padx=24)
    form.pack(fill="x")

    def add_field(label: str, default: str = "", show: str = "") -> tk.Entry:
        tk.Label(form, text=label, font=("Segoe UI", 9, "bold"), fg=fg, bg=bg).pack(anchor="w", pady=(6, 2))
        ent = tk.Entry(
            form,
            font=("Segoe UI", 10),
            bg="#0f172a",
            fg="#ffffff",
            insertbackground="#ffffff",
            relief="flat",
            highlightbackground="#334155",
            highlightthickness=1,
            show=show,
        )
        ent.insert(0, default)
        ent.pack(fill="x", ipady=5)
        return ent

    ent_server = add_field("Management Server URL (HTTPS)", DEFAULT_SERVER_URL)
    ent_code = add_field("Organization Enrollment Code (if required by your Admin)", "", show="*")
    ent_name = add_field("Device Name", socket.gethostname())

    tk.Label(form, text="Permitted File Manager Folder", font=("Segoe UI", 9, "bold"), fg=fg, bg=bg).pack(anchor="w", pady=(6, 2))
    path_row = tk.Frame(form, bg=bg)
    path_row.pack(fill="x")
    default_pub = os.environ.get("PUBLIC", r"C:\Users\Public")
    ent_path = tk.Entry(
        path_row,
        font=("Segoe UI", 10),
        bg="#0f172a",
        fg="#ffffff",
        insertbackground="#ffffff",
        relief="flat",
        highlightbackground="#334155",
        highlightthickness=1,
    )
    ent_path.insert(0, default_pub)
    ent_path.pack(side="left", fill="x", expand=True, ipady=5)

    def browse_folder() -> None:
        chosen = filedialog.askdirectory(initialdir=ent_path.get() or default_pub)
        if chosen:
            ent_path.delete(0, tk.END)
            ent_path.insert(0, chosen)

    tk.Button(
        path_row,
        text="Browse",
        command=browse_folder,
        bg="#1e293b",
        fg="#e2e8f0",
        relief="flat",
        padx=10,
        pady=4,
    ).pack(side="left", padx=(6, 0))

    startup_var = tk.BooleanVar(value=True)
    tk.Checkbutton(
        form,
        text="Run NEXUS Device Agent automatically on Windows Startup (visible in Startup Apps)",
        variable=startup_var,
        font=("Segoe UI", 9),
        fg="#93c5fd",
        bg=bg,
        selectcolor="#0f172a",
        activebackground=bg,
        activeforeground="#93c5fd",
    ).pack(anchor="w", pady=(12, 6))

    status_var = tk.StringVar(value="Ready to enroll.")
    btn_enroll = tk.Button(
        root,
        text="Enroll & Request Admin Approval",
        font=("Segoe UI", 10, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        activebackground="#1d4ed8",
        activeforeground="#ffffff",
        relief="flat",
        cursor="hand2",
        padx=16,
        pady=10,
    )
    btn_enroll.pack(side="bottom", fill="x", padx=24, pady=(4, 18))

    tk.Label(
        root,
        textvariable=status_var,
        font=("Segoe UI", 9),
        fg="#38bdf8",
        bg=bg,
        wraplength=500,
        justify="left",
    ).pack(side="bottom", anchor="w", padx=24, pady=(4, 4))

    def start_enroll() -> None:
        server = ent_server.get().strip()
        code = ent_code.get().strip()
        name = ent_name.get().strip() or socket.gethostname()
        allowed = ent_path.get().strip() or default_pub

        if not server.startswith(("http://", "https://")):
            messagebox.showerror("Invalid URL", "Server URL must start with https:// or http://")
            return

        btn_enroll.config(state="disabled")
        status_var.set("Contacting management server...")

        def worker() -> None:
            try:
                enroll_and_wait(
                    storage=storage,
                    server_url=server,
                    device_name=name,
                    allowed_paths=[allowed],
                    enrollment_code=code,
                    verify_tls=True,
                    status_callback=lambda m: root.after(0, status_var.set, m),
                )
                if startup_var.get():
                    enable_startup()
                root.after(0, finish_success)
            except Exception as exc:
                root.after(0, finish_error, str(exc))

        def finish_success() -> None:
            messagebox.showinfo(
                "NEXUS Device Agent",
                "Device approved and enrolled! NEXUS Agent will now run in the System Tray.",
            )
            root.destroy()
            if on_enrolled:
                on_enrolled()

        def finish_error(err: str) -> None:
            status_var.set(f"Error: {err}")
            btn_enroll.config(state="normal")

        threading.Thread(target=worker, daemon=True).start()

    btn_enroll.config(command=start_enroll)
    root.bind("<Return>", lambda _e: start_enroll())
    root.mainloop()
