
import tkinter as tk
from tkinter import ttk, messagebox
import threading
import subprocess
import queue
import json
import uuid
import secrets
from pathlib import Path

from validator322 import validate, reference_plan

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv/Scripts/python.exe"
ROUTER = ROOT / "reports/training320/router.json"


class SimVLA:

    def __init__(self, root):

        self.root = root
        self.root.title("SimVLA 32.4 | AI Robotics Control")
        self.root.geometry("1250x820")
        self.root.configure(bg="#101923")

        self.messages = queue.Queue()
        self.engine = None
        self.plan = None
        self.raw = None
        self.validated_command = None
        self.proc = None
        self.folder = None
        self.loading = False
        self.photo = None
        self.last_frame = None

        tk.Label(
            root, text="SimVLA / AI Robotics Control",
            font=("Segoe UI", 24, "bold"),
            bg="#101923", fg="white"
        ).pack(pady=15)

        self.status = tk.StringVar(value="Loading trained AI model...")

        tk.Label(
            root, textvariable=self.status,
            font=("Segoe UI", 13),
            fg="#67dfb6", bg="#101923"
        ).pack()

        panel = tk.Frame(root, bg="#172737", padx=15, pady=12)
        panel.pack(fill="x", padx=20, pady=12)

        tk.Label(
            panel, text="Factory instruction",
            bg="#172737", fg="white"
        ).pack(anchor="w")

        self.command = tk.Entry(panel, font=("Segoe UI", 14))
        self.command.pack(fill="x", pady=8)
        self.command.insert(0, "sort 4 parts on 2 arms")

        buttons = tk.Frame(panel, bg="#172737")
        buttons.pack(fill="x")

        self.analyze_btn = ttk.Button(
            buttons, text="Generate and validate plan",
            command=self.analyze, state="disabled"
        )
        self.analyze_btn.pack(side="left", padx=5)

        self.run_btn = ttk.Button(
            buttons, text="Run simulation",
            command=self.run, state="disabled"
        )
        self.run_btn.pack(side="left", padx=5)

        self.stop_btn = ttk.Button(
            buttons, text="Stop simulation",
            command=self.stop, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=5)

        self.gui = tk.BooleanVar(value=True)

        ttk.Checkbutton(
            buttons, text="Open PyBullet window",
            variable=self.gui
        ).pack(side="left", padx=10)

        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=20, pady=10)

        camera_tab = tk.Frame(tabs, bg="#101923")
        plan_tab = tk.Frame(tabs)
        log_tab = tk.Frame(tabs)

        tabs.add(camera_tab, text="Robot camera")
        tabs.add(plan_tab, text="AI task plan")
        tabs.add(log_tab, text="Execution log")

        self.tabs = tabs

        self.camera = tk.Label(
            camera_tab, text="Waiting for robot simulation",
            bg="#101923", fg="white"
        )
        self.camera.pack(fill="both", expand=True)

        self.preview = tk.Text(
            plan_tab, bg="#172737", fg="white",
            font=("Consolas", 12)
        )
        self.preview.pack(fill="both", expand=True)

        self.log = tk.Text(
            log_tab, bg="#101923", fg="#67dfb6",
            font=("Consolas", 11)
        )
        self.log.pack(fill="both", expand=True)

        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.loading = True
        threading.Thread(
            target=self.load_model, daemon=True
        ).start()

        self.poll()

    def load_model(self):

        try:
            import robot323
            self.messages.put(("ready", robot323))
        except Exception as error:
            self.messages.put(("error", str(error)))

    def analyze(self):

        if self.loading or self.proc or self.engine is None:
            return

        command = self.command.get().strip()

        self.plan = None
        self.run_btn.config(state="disabled")
        self.preview.delete("1.0", "end")
        self.tabs.select(1)

        try:
            reference_plan(command)
        except ValueError as error:
            self.status.set("COMMAND REJECTED")
            self.preview.insert("end", str(error))
            return

        self.loading = True
        self.analyze_btn.config(state="disabled")
        self.status.set("AI is generating a task plan...")

        def worker():
            try:
                raw = self.engine.generate_plan(command)
                self.messages.put(("plan", (command, raw)))
            except Exception as error:
                self.messages.put(("error", str(error)))

        threading.Thread(target=worker, daemon=True).start()

    def run(self):

        if self.plan is None or self.proc or self.loading:
            return

        current = self.command.get().strip()

        if current != self.validated_command:
            messagebox.showwarning(
                "Command changed",
                "Generate and validate the new command first."
            )
            self.run_btn.config(state="disabled")
            return

        accepted, reason = validate(current, self.raw)

        if not accepted:
            self.status.set("EXECUTION BLOCKED: " + reason)
            return

        if not ROUTER.is_file():
            messagebox.showerror("Error", "Router model not found")
            return

        p = self.plan

        command = (
            f"sort {p['parts']} parts on {p['robots']} arms"
        )

        command += " with cart" if p["cart"] else " without cart"

        if not messagebox.askyesno(
            "Confirm simulation", command
        ):
            return

        self.folder = (
            ROOT / "reports/training320/gui324"
            / uuid.uuid4().hex[:12]
        )
        self.folder.mkdir(parents=True)

        seed = 2000000000 + secrets.randbelow(100000000)

        args = [
            str(PYTHON),
            "-u",
            str(ROOT / "training320.py"),
            "collect", str(self.folder),
            "--command", command,
            "--seeds", "1",
            "--start-seed", str(seed),
            "--model", str(ROUTER),
            "--stop", str(self.folder / "stop.request")
        ]

        if self.gui.get():
            args.append("--gui")

        try:
            with open(self.folder / "execution.log", "wb") as f:
                self.proc = subprocess.Popen(
                    args, cwd=ROOT,
                    stdout=f, stderr=subprocess.STDOUT
                )
        except OSError as error:
            messagebox.showerror("Launch error", str(error))
            return

        self.status.set("SIMULATION RUNNING")
        self.run_btn.config(state="disabled")
        self.analyze_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.tabs.select(0)

    def stop(self):

        if self.proc and self.folder:
            (self.folder / "stop.request").touch()
            self.status.set("STOP REQUESTED")
            self.stop_btn.config(state="disabled")

    def poll(self):

        while not self.messages.empty():

            kind, payload = self.messages.get()
            self.loading = False

            if kind == "ready":
                self.engine = payload
                self.status.set("AI MODEL READY")

            elif kind == "plan":

                command, raw = payload
                accepted, reason = validate(command, raw)

                self.preview.delete("1.0", "end")
                self.preview.insert("end", raw)
                self.preview.insert("end", "\n\n" + reason)

                if accepted:
                    self.plan = json.loads(raw)
                    self.raw = raw
                    self.validated_command = command
                    self.run_btn.config(state="normal")
                    self.status.set("VALIDATED - READY")
                else:
                    self.status.set("PLAN REJECTED")

            elif kind == "error":
                self.status.set("ERROR: " + payload)

            if self.engine:
                self.analyze_btn.config(state="normal")

        if self.folder:

            log_path = self.folder / "execution.log"

            if log_path.exists():
                with log_path.open("rb") as f:
                    f.seek(max(0, log_path.stat().st_size - 20000))
                    text = f.read().decode("utf-8", errors="replace")

                if text != getattr(self, "last_log", None):
                    self.last_log = text
                    self.log.delete("1.0", "end")
                    self.log.insert("end", text)
                    self.log.see("end")

            frames = list(self.folder.rglob("camera.png"))

            if frames:
                try:
                    frame = max(
                        frames, key=lambda p: p.stat().st_mtime_ns
                    )

                    identity = (frame, frame.stat().st_mtime_ns)

                    if identity != self.last_frame:
                        self.photo = tk.PhotoImage(file=str(frame))
                        self.camera.config(image=self.photo, text="")
                        self.last_frame = identity

                except (OSError, tk.TclError):
                    pass

        if self.proc:

            code = self.proc.poll()

            if code is not None:

                self.proc = None
                self.stop_btn.config(state="disabled")
                self.analyze_btn.config(state="normal")

                self.status.set(
                    "SIMULATION COMPLETED" if code == 0
                    else "STOPPED OR FAILED - CHECK LOG"
                )

                self.tabs.select(2)

        self.root.after(700, self.poll)

    def close(self):

        if self.proc:
            self.stop()
            messagebox.showinfo(
                "Stopping",
                "Wait for simulation to stop before closing."
            )
            return

        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    SimVLA(root)
    root.mainloop()
