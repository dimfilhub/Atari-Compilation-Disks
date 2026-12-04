"""The app's dialogs: SuperGAU import, help, About and Settings. Each takes the main window as `app`."""

import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import theme
from settings_store import APP_NAME, APP_VERSION, DEFAULT_JOYSTICK_KEYS, JOYSTICK_ACTIONS
from supergau_iso import import_iso, scan_iso


SHORTCUT_NAME = "Cmd" if sys.platform == "darwin" else "Ctrl"
FOLDER_LABELS = (("floppies", "Floppies:"), ("hatari", "Hatari:"), ("screenshots", "Menu screenshots:"))
KEY_NAMES = {
    "space": "Space", "control_l": "Left Ctrl", "control_r": "Right Ctrl",
    "shift_l": "Left Shift", "shift_r": "Right Shift", "alt_l": "Left Alt", "alt_r": "Right Alt",
    "return": "Return", "tab": "Tab", "backspace": "Backspace", "up": "Up", "down": "Down",
    "left": "Left", "right": "Right", "insert": "Insert", "delete": "Delete", "home": "Home",
    "end": "End", "prior": "PageUp", "next": "PageDown",
}
CREDIT_TEXT = (
    "Atari ST Compilation Disk Browser and Player (new enhanced version)\n"
    "@Dimfil 2026\n"
    "Thanks to members of all groups who made all this possible!"
)
HELP_TEXT = (
    "Before first use you need to install:\n\n"
    "1. Hatari emulator (https://hatari.tuxfamily.org)\n"
    "    macOS: install it in /Applications or with 'brew install hatari',\n"
    "    and make sure the 'hatari' command is in your PATH.\n"
    "    Windows: place the Hatari executable in data/hatari.\n\n"
    "2. Optional: your own Atari ST TOS ROM image (not included,\n"
    "    it is copyrighted). Hatari's built-in EmuTOS is used by\n"
    "    default; pick your TOS in Options > Settings.\n\n"
    "Then pick a team and a disk, and start it with Hatari.\n\n"
    f"{SHORTCUT_NAME}+F  Search for a game, disk or team\n"
    f"{SHORTCUT_NAME}+S  Start the selected disk\n"
    f"{SHORTCUT_NAME}+Q  Quit\n"
    "Esc     Clear the search\n\n"
    "Options > Controller  Choose keyboard or joystick control\n"
    "Options > Import SuperGAU Collection from ISO  Add the SuperGAU games and demos\n"
    "Options > Settings  Set the TOS image, disk folders and joystick keys"
)


def sdl_key_name(event):
    """Translate a Tk key event to a Hatari/SDL key name, or None if unsupported."""
    keysym = event.keysym
    if keysym.casefold() in KEY_NAMES:
        return KEY_NAMES[keysym.casefold()]
    if keysym.startswith("KP_") and keysym[3:].isdigit():
        return f"Keypad {keysym[3:]}"
    if len(keysym) == 1 and keysym.isalnum():
        return keysym.upper()
    if len(keysym) > 1 and keysym[0] == "F" and keysym[1:].isdigit():
        return keysym
    return None


def import_supergau_iso(app):
    """Open the modal SuperGAU import window.

    Choosing an ISO checks it and shows how many games and demos it holds; Import then copies the
    chosen disks with a progress bar, reports the result, closes the window and refreshes the list.
    """
    window = tk.Toplevel(app)
    window.title("Import SuperGAU Collection")
    window.configure(background=theme.CASE)
    window.transient(app)
    window.resizable(False, False)
    window.grab_set()

    iso_frame = ttk.LabelFrame(window, text="SuperGAU ISO", padding=10)
    iso_frame.pack(fill="x", padx=10, pady=10)
    iso_var = tk.StringVar(window)
    iso_entry = ttk.Entry(iso_frame, textvariable=iso_var, width=60)
    iso_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))
    browse_button = ttk.Button(iso_frame, text="Browse...")
    browse_button.grid(row=0, column=1)
    status_label = tk.Label(
        iso_frame, text="Select the SuperGAU ISO file.", anchor="w", justify="left", wraplength=480,
        background=theme.CASE, font=app.fonts["body"],
    )
    status_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
    iso_frame.columnconfigure(0, weight=1)

    choice_frame = ttk.LabelFrame(window, text="Import", padding=10)
    choice_frame.pack(fill="x", padx=10, pady=(0, 10))
    games_var, demos_var = tk.BooleanVar(window, value=True), tk.BooleanVar(window, value=True)
    games_check = ttk.Checkbutton(choice_frame, text="Games", variable=games_var, state="disabled")
    demos_check = ttk.Checkbutton(choice_frame, text="Demos", variable=demos_var, state="disabled")
    games_check.pack(anchor="w")
    demos_check.pack(anchor="w")
    ttk.Label(choice_frame, text=f"Into: {app.folders['floppies']}").pack(anchor="w", pady=(6, 0))

    progress_frame = ttk.LabelFrame(window, text="Progress", padding=10)
    progress_frame.pack(fill="x", padx=10, pady=(0, 10))
    progress_bar = ttk.Progressbar(progress_frame, length=300, maximum=1)
    progress_bar.pack(fill="x")
    progress_label = ttk.Label(progress_frame, text="Not started.")
    progress_label.pack(anchor="w", pady=(4, 0))

    buttons = ttk.Frame(window)
    buttons.pack(fill="x", padx=10, pady=(0, 10))
    cancel_button = ttk.Button(buttons, text="Cancel", command=window.destroy)
    cancel_button.pack(side="right")
    import_button = ttk.Button(buttons, text="Import", state="disabled")
    import_button.pack(side="right", padx=(0, 5))

    state = {"counts": None, "checked": None, "scan_id": 0, "busy": False, "check_after": None}

    def show_status(text, error=False):
        status_label.configure(text=text, fg=theme.RED if error else theme.INK)

    def update_import_button(*_args):
        chosen = (games_var.get() and state["counts"]["game"]) or (demos_var.get() and state["counts"]["demo"]) \
            if state["counts"] else False
        import_button.configure(state="normal" if chosen and not state["busy"] else "disabled")

    def set_counts(counts):
        state["counts"] = counts
        for check, kind, label in ((games_check, "game", "Games"), (demos_check, "demo", "Demos")):
            check.configure(
                text=f"{label} ({counts[kind]} disks)" if counts else label,
                state="normal" if counts and counts[kind] else "disabled",
            )
        update_import_button()

    def start_check(_event=None):
        """Check the entered ISO in a thread and show the number of games and demos it holds."""
        path_text = iso_var.get().strip()
        if path_text == state["checked"] or state["busy"]:
            return
        state["checked"] = path_text
        state["scan_id"] += 1
        scan_id = state["scan_id"]
        set_counts(None)
        progress_label.configure(text="Not started.")
        progress_bar.configure(value=0)
        if not path_text:
            show_status("Select the SuperGAU ISO file.")
            return
        path = Path(path_text).expanduser()
        if not path.is_file():
            show_status("File not found.", error=True)
            return
        show_status("Checking the ISO...")
        result = {}

        def scan():
            try:
                result["counts"] = scan_iso(path)
            except (OSError, ValueError) as error:
                result["error"] = error

        scanner = threading.Thread(target=scan, daemon=True)
        scanner.start()

        def finish_check():
            if not window.winfo_exists() or scan_id != state["scan_id"]:
                return
            if scanner.is_alive():
                window.after(100, finish_check)
            elif "error" in result:
                show_status(str(result["error"]), error=True)
            else:
                counts = result["counts"]
                show_status(f"Valid SuperGAU ISO: {counts['game']} games and {counts['demo']} demos can be imported.")
                set_counts(counts)

        finish_check()

    def schedule_check(*_args):
        """Check the path shortly after typing stops."""
        if state["check_after"]:
            window.after_cancel(state["check_after"])
        state["check_after"] = window.after(500, start_check)

    def browse():
        chosen = filedialog.askopenfilename(
            parent=window, title="Select the SuperGAU ISO",
            filetypes=(("ISO images", "*.iso"), ("All files", "*")),
        )
        if chosen:
            iso_var.set(str(Path(chosen)))
            start_check()

    def run_import():
        """Copy the chosen disks in a thread, driving the progress bar from the window's own timer."""
        kinds = tuple(
            kind for kind, var in (("game", games_var), ("demo", demos_var))
            if var.get() and state["counts"][kind]
        )
        if not kinds:
            return
        state["busy"] = True
        for widget in (iso_entry, browse_button, games_check, demos_check, import_button, cancel_button):
            widget.configure(state="disabled")
        window.protocol("WM_DELETE_WINDOW", lambda: None)
        progress = {"done": 0, "total": sum(state["counts"][kind] for kind in kinds)}
        result = {}
        progress_bar.configure(maximum=progress["total"], value=0)

        def work():
            try:
                result["value"] = import_iso(
                    iso_var.get().strip(), app.folders["floppies"], app.supergau_catalogue_path,
                    lambda done, total: progress.update(done=done, total=total), kinds,
                )
            except (OSError, ValueError) as error:
                result["error"] = error

        worker = threading.Thread(target=work, daemon=True)
        worker.start()

        def poll():
            progress_bar.configure(maximum=progress["total"], value=progress["done"])
            progress_label.configure(text=f"Importing... {progress['done']} / {progress['total']}")
            if worker.is_alive():
                window.after(100, poll)
                return
            if "error" in result:
                messagebox.showerror("Import SuperGAU Collection", f"Import failed:\n{result['error']}", parent=window)
                state["busy"] = False
                window.protocol("WM_DELETE_WINDOW", window.destroy)
                for widget in (iso_entry, browse_button, cancel_button):
                    widget.configure(state="normal")
                set_counts(state["counts"])
                progress_label.configure(text="Import failed.")
                return
            copied, skipped = result["value"]
            messagebox.showinfo(
                "Import SuperGAU Collection",
                f"Import completed: {copied} disks copied, {skipped} were already present.",
                parent=window,
            )
            window.destroy()
            app._use_folders(app.folders)
            app._reload_disks()

        poll()

    browse_button.configure(command=browse)
    import_button.configure(command=run_import)
    iso_var.trace_add("write", schedule_check)
    games_var.trace_add("write", update_import_button)
    demos_var.trace_add("write", update_import_button)
    iso_entry.bind("<Return>", start_check)
    window.protocol("WM_DELETE_WINDOW", window.destroy)


def open_help(app):
    """Show the modal How to Use dialog."""
    window = tk.Toplevel(app)
    window.title(f"{APP_NAME} Help")
    window.transient(app)
    window.resizable(False, False)
    window.grab_set()

    window.configure(background=theme.CASE)
    tk.Label(
        window, text=HELP_TEXT, background=theme.CASE, foreground=theme.INK, font=app.fonts["body"], justify="left",
    ).pack(padx=20, pady=(15, 5))
    ttk.Button(window, text="OK", command=window.destroy).pack(pady=(5, 15))
    window.bind("<Return>", lambda _event: window.destroy())
    window.bind("<Escape>", lambda _event: window.destroy())


def open_about(app):
    """Show the modal About dialog."""
    window = tk.Toplevel(app)
    window.title(f"About {APP_NAME}")
    window.transient(app)
    window.resizable(False, False)
    window.grab_set()

    window.configure(background=theme.CASE)
    tk.Label(
        window, text=APP_NAME, background=theme.CASE, foreground=theme.INK,
        font=app.fonts["strong"],
    ).pack(padx=20, pady=(15, 5))
    tk.Label(
        window, text=f"Version {APP_VERSION}", background=theme.CASE, foreground=theme.INK, font=app.fonts["body"],
    ).pack(padx=20)
    tk.Label(
        window, text=CREDIT_TEXT, background=theme.CASE, foreground=theme.INK, font=app.fonts["body"], justify="center",
    ).pack(padx=20, pady=5)
    ttk.Button(window, text="OK", command=window.destroy).pack(pady=(5, 15))
    window.bind("<Return>", lambda _event: window.destroy())
    window.bind("<Escape>", lambda _event: window.destroy())


def open_settings(app):
    """Open the modal Settings dialog (folders and keyboard-joystick keys) and save on confirmation."""
    window = tk.Toplevel(app)
    window.title("Settings")
    window.configure(background=theme.CASE)
    window.transient(app)
    window.resizable(False, False)
    window.grab_set()

    controller_frame = ttk.LabelFrame(window, text="Controller", padding=10)
    controller_frame.pack(fill="x", padx=10, pady=10)
    controller_var = tk.StringVar(window, value=app.controller_choice.get())
    for label, value in (("Keyboard", "keyboard"), ("Joystick", "joystick")):
        ttk.Radiobutton(
            controller_frame, text=label, variable=controller_var, value=value,
        ).pack(side="left", padx=(0, 15))

    folder_frame = ttk.LabelFrame(window, text="Folders", padding=10)
    folder_frame.pack(fill="x", padx=10, pady=(0, 10))
    configured = app._configured_folders()
    folder_vars = {}
    for row, (name, label) in enumerate(FOLDER_LABELS):
        folder_vars[name] = tk.StringVar(window, value=str(configured[name]))
        ttk.Label(folder_frame, text=label).grid(row=row, column=0, sticky="w", pady=2)
        ttk.Entry(folder_frame, textvariable=folder_vars[name], width=50).grid(
            row=row, column=1, sticky="ew", padx=5, pady=2,
        )
        ttk.Button(
            folder_frame, text="Browse...",
            command=lambda n=name: browse(n),
        ).grid(row=row, column=2, pady=2)
        ttk.Button(
            folder_frame, text="Default",
            command=lambda n=name: folder_vars[n].set(str(app.default_folders[n])),
        ).grid(row=row, column=3, padx=(5, 0), pady=2)
    folder_frame.columnconfigure(1, weight=1)

    def browse(name):
        """Pick a folder and store it in the matching entry."""
        chosen = filedialog.askdirectory(
            parent=window, title=f"Select {name} folder",
            initialdir=Path(folder_vars[name].get()), mustexist=False,
        )
        if chosen:
            folder_vars[name].set(str(Path(chosen)))

    tos_frame = ttk.LabelFrame(window, text="TOS", padding=10)
    tos_frame.pack(fill="x", padx=10, pady=(0, 10), before=folder_frame)
    custom_tos = app._configured_folders()["tos"]
    tos_mode_var = tk.StringVar(window, value="custom" if custom_tos else "emutos")
    tos_path_var = tk.StringVar(window, value=str(custom_tos or ""))
    ttk.Radiobutton(
        tos_frame, text="EmuTOS (built into Hatari)", variable=tos_mode_var, value="emutos",
    ).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Radiobutton(
        tos_frame, text="My own TOS image:", variable=tos_mode_var, value="custom",
    ).grid(row=1, column=0, sticky="w", pady=(4, 0))
    ttk.Entry(tos_frame, textvariable=tos_path_var, width=40).grid(
        row=1, column=1, sticky="ew", padx=5, pady=(4, 0),
    )

    def browse_tos():
        """Pick a TOS image file and switch to the custom TOS option."""
        current = Path(tos_path_var.get()) if tos_path_var.get() else app.roms_directory
        chosen = filedialog.askopenfilename(
            parent=window, title="Select TOS image",
            initialdir=current if current.is_dir() else current.parent,
            filetypes=(("TOS images", "*.img *.rom *.bin"), ("All files", "*.*")),
        )
        if chosen:
            tos_path_var.set(str(Path(chosen)))
            tos_mode_var.set("custom")

    ttk.Button(tos_frame, text="Browse...", command=browse_tos).grid(row=1, column=2, pady=(4, 0))
    tos_frame.columnconfigure(1, weight=1)

    key_frame = ttk.LabelFrame(window, text="Keyboard joystick keys (Hatari)", padding=10)
    key_frame.pack(fill="x", padx=10, pady=(0, 10), before=folder_frame)
    key_vars = {}
    capturing = {}

    def stop_capture():
        """Cancel an in-progress key capture and restore its button label."""
        if capturing:
            window.unbind("<KeyPress>", capturing.pop("binding"))
            capturing.pop("button").configure(text="Set...")

    def capture(action, button):
        """Wait for the next key press and assign it to the joystick `action`."""
        stop_capture()
        button.configure(text="Press a key")
        window.focus_set()

        def on_key(event):
            """Store the pressed key if it can be mapped to a Hatari key name."""
            name = sdl_key_name(event)
            if name:
                key_vars[action].set(name)
            stop_capture()
            return "break"

        capturing["button"] = button
        capturing["binding"] = window.bind("<KeyPress>", on_key)

    for row, (action, label) in enumerate(JOYSTICK_ACTIONS):
        key_vars[action] = tk.StringVar(window, value=app.joystick_keys[action])
        ttk.Label(key_frame, text=label + ":").grid(row=row, column=0, sticky="w", pady=2)
        ttk.Entry(key_frame, textvariable=key_vars[action], width=14, state="readonly").grid(
            row=row, column=1, padx=5, pady=2,
        )
        button = ttk.Button(key_frame, text="Set...")
        button.configure(command=lambda a=action, b=button: capture(a, b))
        button.grid(row=row, column=2, pady=2)
    ttk.Button(
        key_frame, text="Defaults",
        command=lambda: [var.set(DEFAULT_JOYSTICK_KEYS[a]) for a, var in key_vars.items()],
    ).grid(row=len(JOYSTICK_ACTIONS), column=0, columnspan=3, sticky="e", pady=(5, 0))

    buttons = ttk.Frame(window)
    buttons.pack(fill="x", padx=10, pady=(0, 10))
    ttk.Button(buttons, text="Cancel", command=window.destroy).pack(side="right")

    def save_settings():
        """Validate folders, optionally create them, apply and persist the settings, then close the dialog."""
        new_folders = {
            name: Path(var.get().strip() or app.default_folders[name]).expanduser()
            for name, var in folder_vars.items()
        }
        tos_text = tos_path_var.get().strip()
        if tos_mode_var.get() == "custom" and not tos_text:
            messagebox.showerror("TOS image", "Select a TOS image or choose EmuTOS.", parent=window)
            return
        tos_path = Path(tos_text).expanduser() if tos_mode_var.get() == "custom" else None
        missing = [f"{name}: {path}" for name, path in new_folders.items() if not path.is_dir()]
        if missing and messagebox.askyesno(
            "Create folders?",
            "These folders do not exist:\n\n" + "\n".join(missing) + "\n\nCreate them?",
            parent=window,
        ):
            try:
                for path in new_folders.values():
                    path.mkdir(parents=True, exist_ok=True)
            except OSError as error:
                messagebox.showerror("Could not create folder", str(error), parent=window)
                return
        previous = dict(app.custom_folders)
        app.custom_folders = {
            name: "" if path == app.default_folders[name] else str(path)
            for name, path in new_folders.items()
        }
        app.custom_folders["tos"] = str(tos_path) if tos_path else ""
        new_folders["tos"] = tos_path
        previous_keys = dict(app.joystick_keys)
        previous_controller = app.controller_choice.get()
        app.controller_choice.set(controller_var.get())
        app.joystick_keys = {action: var.get() for action, var in key_vars.items()}
        try:
            app._use_folders(new_folders)
            app._reload_disks()
            app.settings.save_keys(app.joystick_keys)
            app.settings.save(
                app.controller_choice.get(), app.custom_folders,
            )
        except OSError as error:
            app.custom_folders = previous
            app.joystick_keys = previous_keys
            app.controller_choice.set(previous_controller)
            messagebox.showerror("Could not save settings", str(error), parent=window)
            return
        window.destroy()

    ttk.Button(buttons, text="Save", command=save_settings).pack(side="right", padx=(0, 5))
    window.protocol("WM_DELETE_WINDOW", window.destroy)
