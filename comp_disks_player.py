"""Atari ST Compilation Disks Player: browse teams and disks, search, and start a disk in the emulator."""

import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import dialogs
import theme
from disk_library import DiskLibrary
from emulator_launcher import EmulatorLauncher
from folder_import import HASHES_NAME
from update_check import UpdateChecker
from supergau_iso import CATALOGUE_NAME, pretty
from hatari_defaults import DEFAULT_HATARI_CONFIG
import screenscraper
from settings_store import (
    APP_NAME, APP_VERSION, DEFAULT_JOYSTICK_KEYS, FOLDER_NAMES, SettingsStore, settings_file_path,
)


try:
    from PIL import Image, ImageTk
except ImportError:  # screenshots are then shown at their original size
    Image = ImageTk = None

PREVIEW_SIZE = (320, 225)  # one ST screen; doubled on large displays
DOUBLE_PREVIEW_MIN = (1500, 900)  # window width and height from which the preview is doubled
SEARCH_DELAY_MS = 200
SEARCH_HINT = "Search games, disks or teams"
# Group rows of the search results; catalogue disk names never start with a colon.
OWNED_GROUP, OTHER_GROUP = ":owned", ":other"
SHORTCUT_MODIFIER = "Command" if sys.platform == "darwin" else "Control"


def disk_label(disk_name, team):
    """Return the part of a disk name that tells disks of one team apart, usually its number."""
    short = re.sub(r"^.*?\bDisk\s+", "", disk_name)
    if short == disk_name and disk_name.startswith(team + " "):
        short = disk_name[len(team) + 1:]
    return short


def shorten(name, width, measure):
    """Fit `name` into `width` pixels by cutting before " Disk ", so the disk number stays visible."""
    if measure(name) <= width:
        return name
    head, separator, number = name.rpartition(" Disk ")
    if not separator:
        head, number = name, ""
    tail = "…" + separator + number
    while head and measure(head.rstrip() + tail) > width:
        head = head[:-1]
    return head.rstrip() + tail


def game_titles(games):
    """Split a catalogue game list into titles, softening the ones written in capitals."""
    titles = [title.strip() for title in games.split(",") if title.strip()]
    # `pretty` keeps small words lower case, so a title's last word ("Super Hang On") is capitalised again.
    return [soften(title) if title.isupper() else title for title in titles]


def soften(title):
    """Title-case a title written in capitals, keeping joined roman numerals ("I+II") upper case."""
    text = re.sub(r"\S+$", lambda word: word[0][0].upper() + word[0][1:], pretty(title))
    return re.sub(r"(?<=\+)(ii|iii|iv)\b", lambda numeral: numeral[0].upper(), text, flags=re.I)


def joystick_summary(controller, keys):
    """Describe the current controls in a few words."""
    if controller != "keyboard":
        return "Joystick"
    directions = [keys[action] for action in ("kUp", "kDown", "kLeft", "kRight")]
    moves = "arrows" if directions == ["Up", "Down", "Left", "Right"] else " ".join(directions)
    return f"Keyboard: {moves}, fire {keys['kFire']}"


def application_directory():
    """Return the folder holding the app (the executable's folder when frozen), used to find `data`."""
    if getattr(sys, "frozen", False):
        folder = Path(sys.executable).resolve().parent
        if sys.platform == "darwin" and folder.parent.name == "Contents":
            return folder.parents[2]  # the folder that contains the .app bundle
        return folder
    return Path(__file__).resolve().parent


class CompilationDisksPlayer(tk.Tk):
    """Main window: teams, their disks, and the selected disk's menu screen, games and Start button."""
    def __init__(self):
        """Load settings, set up the library and launcher, and build the window."""
        super().__init__()
        self.app_directory = application_directory()
        self.default_data_directory = self.app_directory / "data"
        self.preview_image = None
        self.preview_scale = 1
        self.default_folders = {
            "floppies": self.default_data_directory / "floppies",
            "hatari": self.default_data_directory / "hatari",
            "screenshots": self.default_data_directory / "menu_screenshots",
        }
        self.roms_directory = self.default_data_directory / "roms"
        self._create_default_folders()
        resource_directory = Path(getattr(sys, "_MEIPASS", self.app_directory))
        self.catalogue_path = resource_directory / "CompDisks.json"
        self.logo_path = resource_directory / "no_screenshot.png"
        self.hashes_path = resource_directory / HASHES_NAME
        self.supergau_catalogue_path = self.default_data_directory / CATALOGUE_NAME
        self.settings = SettingsStore(settings_file_path())
        self.controller_choice = tk.StringVar(self)
        self.search_text = tk.StringVar(self)
        self.search_after_id = None
        self.custom_folders = {name: "" for name in FOLDER_NAMES}
        self.joystick_keys = dict(DEFAULT_JOYSTICK_KEYS)
        self.available = {}  # owned disks: name -> games
        self.team_disks = {}  # team folder -> names of its owned disks
        self.selected_disk = None
        self._load_settings()
        self._use_folders(self._configured_folders())
        self.configure_scraper()
        self.game_request = 0  # tells a late ScreenScraper answer that the user has moved on

        self.fonts = theme.fonts(self)
        theme.apply(self, self.fonts)
        self._configure_window()
        self._build_interface()
        self.updater = UpdateChecker(self, APP_NAME, APP_VERSION, self.settings.get_update_setting,
                                     self.settings.put_update_setting, background=theme.CASE)
        self._build_menu()
        self.controller_choice.trace_add("write", lambda *_: self._show_controls())
        self.updater.check_at_startup()
        self._reload_disks()

    def _create_default_folders(self):
        """Create the default `data` folders (floppies, hatari, roms) and the default Hatari config if missing."""
        for directory in (
            self.default_folders["floppies"],
            self.default_folders["hatari"],
            self.default_folders["screenshots"],
            self.roms_directory,
        ):
            try:
                directory.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        config_path = self.default_folders["hatari"] / "atari_keys"
        if not config_path.exists():
            try:
                config_path.write_text(DEFAULT_HATARI_CONFIG, encoding="utf-8", newline="\n")
            except OSError:
                pass

    def _configure_window(self):
        """Set the title, icon, size, background and close handlers."""
        if sys.platform == "darwin":
            self.tk.call("tk", "appname", APP_NAME)
            self.createcommand("tk::mac::Quit", self._close)  # Cmd+Q saves the settings too
        self.title(APP_NAME)
        self.configure(background=theme.CASE)
        self.minsize(940, 580)
        try:
            from PIL import Image, ImageTk
            icon_path = Path(getattr(sys, "_MEIPASS", self.app_directory)) / "images" / "icon.png"
            with Image.open(icon_path) as image:
                self.window_icon = ImageTk.PhotoImage(image.resize((256, 256), Image.LANCZOS))
            self.iconphoto(True, self.window_icon)
        except (OSError, tk.TclError, ImportError):
            pass  # a missing icon is not worth stopping for
        self._maximise()
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _maximise(self):
        """Start maximised, falling back to the full screen size where the platform has no zoomed state."""
        try:
            if sys.platform.startswith("linux"):
                self.attributes("-zoomed", True)
            else:
                self.state("zoomed")
        except tk.TclError:
            self.geometry(f"{self.winfo_screenwidth()}x{self.winfo_screenheight()}+0+0")

    def _build_interface(self):
        """Lay out the search bar, the status line and the three panes."""
        self._build_top_bar()
        self.status_label = ttk.Label(self, padding=(10, 4))
        self.status_label.pack(side="bottom", fill="x")
        body = ttk.Frame(self, padding=(8, 0))
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        self._build_team_list(body)
        self._build_disk_list(body)
        self._build_details(body)
        # The body is resized with the window, including when it starts maximised.
        body.bind("<Configure>", self._fit_preview)

    def _build_top_bar(self):
        """Build the search box (which searches as you type), the controls summary and Settings."""
        bar = ttk.Frame(self, padding=8)
        bar.pack(side="top", fill="x")
        ttk.Button(bar, text="Settings", command=self._open_settings).pack(side="right", fill="y")
        # Shows the current controls and switches between keyboard and joystick; the keys are set in Settings.
        self.controls_button = ttk.Menubutton(bar)
        controls_menu = tk.Menu(self.controls_button, tearoff=False)
        self._add_controller_choices(controls_menu)
        self.controls_button.configure(menu=controls_menu)
        self.controls_button.pack(side="right", fill="y", padx=8)
        self.search_entry = ttk.Entry(bar, textvariable=self.search_text, font=self.fonts["body"], style="Search.TEntry")
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_hint = tk.Label(
            self.search_entry, text=SEARCH_HINT, background=theme.PAPER, foreground=theme.MUTED,
            font=self.fonts["body"], cursor="xterm",
        )
        self.search_hint.place(x=8, rely=0.5, anchor="w")
        self.search_hint.bind("<Button-1>", lambda _event: self.search_entry.focus_set())
        self.search_entry.bind("<Return>", self._search_and_enter_results)
        self.search_entry.bind("<Down>", self._search_and_enter_results)
        self.search_entry.bind("<Escape>", lambda _event: self._clear_and_focus_search())
        self.search_text.trace_add("write", self._schedule_search)

    def _panel(self, parent, column, **options):
        """Return a white, black-bordered panel in `column` of the body."""
        panel = tk.Frame(
            parent, background=theme.PAPER, highlightthickness=1,
            highlightbackground=theme.INK, highlightcolor=theme.INK, **options,
        )
        panel.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0))
        return panel

    def _scrolled_tree(self, panel, **options):
        """Return a Treeview with a vertical scrollbar filling `panel`; the border turns green on focus."""
        tree = ttk.Treeview(panel, selectmode="browse", **options)
        scrollbar = ttk.Scrollbar(panel, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        for event, colour in (("<FocusIn>", theme.GREEN), ("<FocusOut>", theme.INK)):
            tree.bind(event, lambda _event, c=colour: panel.configure(highlightbackground=c, highlightcolor=c))
        return tree

    def _build_team_list(self, parent):
        """Build the list of teams that have disks in the collection."""
        self.team_tree = self._scrolled_tree(self._panel(parent, 0), columns=("team", "count"), show="headings")
        self.team_tree.heading("team", text="Team", anchor="w")
        self.team_tree.heading("count", text="Disks", anchor="e")
        self.team_tree.column("count", width=self.fonts["body"].measure("00000") + 12, stretch=False, anchor="e")
        self.team_tree.bind("<<TreeviewSelect>>", self._select_team)

    def _build_disk_list(self, parent):
        """Build the disk list, which shows one team's disks or the search results."""
        self.disk_tree = self._scrolled_tree(self._panel(parent, 1), columns=("games",), show="tree headings")
        self.disk_tree.heading("#0", text="Disk", anchor="w")
        self.disk_tree.heading("games", text="Games", anchor="w")
        self.disk_tree.column("games", width=200, minwidth=100, stretch=True)
        self.disk_tree.tag_configure("missing", foreground=theme.MUTED)
        self.disk_tree.tag_configure("group", font=self.fonts["strong"])
        self.disk_tree.bind("<<TreeviewSelect>>", self._select_disk_row)
        self.disk_tree.bind("<Double-1>", self._activate_disk_row)
        self.disk_tree.bind("<Return>", self._play_selected_disk)
        # Shown over the list when there is nothing to list.
        self.empty_label = tk.Label(
            self.disk_tree, background=theme.PAPER, foreground=theme.MUTED, font=self.fonts["body"],
            wraplength=360, justify="center",
        )

    def _build_details(self, parent):
        """Build the pane for the selected disk: menu screen, name, games one per line and Start disk."""
        panel = self._panel(parent, 2, width=PREVIEW_SIZE[0] + 2)
        panel.grid_propagate(False)
        self.details_panel = panel
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(2, weight=1)
        self.preview_frame = tk.Frame(panel, width=PREVIEW_SIZE[0], height=PREVIEW_SIZE[1], background="black")
        self.preview_frame.pack_propagate(False)
        self.preview_frame.grid(row=0, column=0, columnspan=2)
        self.preview_label = tk.Label(self.preview_frame, background="black", borderwidth=0)
        self.preview_label.pack(expand=True)
        self.disk_title = tk.Label(
            panel, background=theme.PAPER, foreground=theme.INK, font=self.fonts["title"], anchor="w",
            justify="left", wraplength=PREVIEW_SIZE[0] - 20,
        )
        self.disk_title.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(10, 6))
        self.games_text = tk.Text(
            panel, background=theme.PAPER, foreground=theme.INK, font=self.fonts["body"], wrap="word",
            borderwidth=0, highlightthickness=0, padx=10, height=1, width=1, spacing1=2, state="disabled",
        )
        text = self.games_text
        text.tag_configure("game", underline=False)
        text.tag_configure("back", foreground=theme.GREEN, underline=True)
        text.tag_configure("name", font=self.fonts["strong"])
        text.tag_configure("credit", foreground=theme.MUTED)
        text.tag_bind("game", "<Button-1>", lambda event: self._show_game(self._game_at(event)))
        text.tag_bind("game", "<Enter>", lambda _event: text.configure(cursor="hand2"))
        text.tag_bind("game", "<Leave>", lambda _event: text.configure(cursor=""))
        text.tag_bind("back", "<Button-1>", lambda _event: self._show_details(self.selected_disk))
        text.tag_bind("back", "<Enter>", lambda _event: text.configure(cursor="hand2"))
        text.tag_bind("back", "<Leave>", lambda _event: text.configure(cursor=""))
        scrollbar = ttk.Scrollbar(panel, orient=tk.VERTICAL, command=self.games_text.yview)
        self.games_text.configure(yscrollcommand=scrollbar.set)
        self.games_text.grid(row=2, column=0, sticky="nsew")
        scrollbar.grid(row=2, column=1, sticky="ns")
        self.start_button = ttk.Button(
            panel, text="Start disk", style="Start.TButton", command=self._play_selected_disk,
        )
        self.start_button.grid(row=3, column=0, columnspan=2, sticky="ew", padx=10, pady=10)
        self.start_button.bind("<Return>", self._play_selected_disk)

    def _build_menu(self):
        """Create the Game, Options and Help menus and the search and start shortcuts."""
        menu_bar = tk.Menu(self, name="menubar")
        if sys.platform == "darwin":
            application_menu = tk.Menu(menu_bar, name="apple", tearoff=False)
            menu_bar.add_cascade(label=APP_NAME, menu=application_menu)

        game_menu = tk.Menu(menu_bar, tearoff=False)
        shortcut = "Command" if sys.platform == "darwin" else "Ctrl"
        game_menu.add_command(
            label="Search", command=self._clear_and_focus_search, accelerator=f"{shortcut}+F",
        )
        game_menu.add_command(
            label="Start Selected Disk", command=self._play_selected_disk, accelerator=f"{shortcut}+S",
        )
        if sys.platform != "darwin":  # macOS has Quit in the application menu
            game_menu.add_separator()
            game_menu.add_command(label="Quit", command=self._close, accelerator="Ctrl+Q")
        menu_bar.add_cascade(label="Game", menu=game_menu)

        options_menu = tk.Menu(menu_bar, tearoff=False)
        controller_menu = tk.Menu(options_menu, tearoff=False)
        self._add_controller_choices(controller_menu)
        options_menu.add_cascade(label="Controller", menu=controller_menu)

        options_menu.add_separator()
        options_menu.add_command(
            label="Import Disks from Folder...", command=lambda: dialogs.import_disks_folder(self),
        )
        options_menu.add_command(
            label="Import SuperGAU Collection from ISO...", command=lambda: dialogs.import_supergau_iso(self),
        )
        options_menu.add_command(label="Settings...", command=self._open_settings)
        menu_bar.add_cascade(label="Options", menu=options_menu)

        help_menu = tk.Menu(menu_bar, name="help", tearoff=False)
        help_menu.add_command(label="How to Use...", command=lambda: dialogs.open_help(self))
        help_menu.add_command(label="About...", command=lambda: dialogs.open_about(self))
        self.updater.add_menu_items(help_menu)
        menu_bar.add_cascade(label="Help", menu=help_menu)
        # macOS: the app-menu "About" item calls this command instead of the bare system panel
        self.createcommand("tkAboutDialog", lambda: dialogs.open_about(self))

        self.configure(menu=menu_bar)
        self.bind_all(f"<{SHORTCUT_MODIFIER}-f>", lambda _event: self._shortcut(self._clear_and_focus_search))
        self.bind_all(f"<{SHORTCUT_MODIFIER}-s>", lambda _event: self._shortcut(self._play_selected_disk))
        if sys.platform != "darwin":  # macOS handles Cmd+Q itself, through tk::mac::Quit
            self.bind_all("<Control-q>", lambda _event: self._shortcut(self._close))

    def _add_controller_choices(self, menu):
        """Add the Keyboard and Joystick choices to `menu`."""
        for label, value in (("Keyboard", "keyboard"), ("Joystick", "joystick")):
            menu.add_radiobutton(label=label, variable=self.controller_choice, value=value)

    def _shortcut(self, action):
        """Run a main-window shortcut, unless a modal dialog is open."""
        if self.grab_current() is None:
            action()

    def _open_settings(self):
        """Open the Settings dialog."""
        dialogs.open_settings(self)

    def _show_controls(self):
        """Show the current controller and keys on the top bar."""
        self.controls_button.configure(text=joystick_summary(self.controller_choice.get(), self.joystick_keys))

    def _load_settings(self):
        """Load the saved controller, folders and joystick keys into the window state."""
        controller, folders = self.settings.load()
        self.controller_choice.set(controller)
        self.custom_folders = folders
        self.joystick_keys = self.settings.load_keys()

    def configure_scraper(self):
        """(Re)create the ScreenScraper client from the saved account.

        `self.scraper` is None unless the user entered an account and the app has a developer login.
        """
        user, password = self.settings.load_screenscraper()
        self.metadata_directory = settings_file_path().parent / "metadata"  # always writable, unlike a downloaded app's folder
        dev = screenscraper.dev_credentials(self.catalogue_path.parent)
        self.scraper_available = dev is not None
        self.scraper = screenscraper.ScreenScraper(
            self.metadata_directory, dev, user, password) if dev and user and password else None
        if self.selected_disk is not None:
            self._show_details(self.selected_disk)

    def run_in_background(self, work, done):
        """Run `work()` on a thread and call `done(result, error)` on the Tk thread; error is the exception it raised."""
        outcome = []

        def run():
            try:
                outcome.append((work(), None))
            except Exception as error:  # a thread that dies silently would leave "Looking up..." on screen forever
                outcome.append((None, error))

        def poll():
            if outcome:
                done(*outcome[0])
            else:
                self.after(100, poll)

        threading.Thread(target=run, daemon=True).start()
        poll()

    def _configured_folders(self):
        """Return the folder for each setting, falling back to the defaults under `data`.

        The "tos" entry is the custom TOS image path, or None to use Hatari's built-in EmuTOS.
        """
        folders = {
            name: Path(self.custom_folders[name]).expanduser() if self.custom_folders[name]
            else self.default_folders[name]
            for name in self.default_folders
        }
        folders["tos"] = Path(self.custom_folders["tos"]).expanduser() if self.custom_folders["tos"] else None
        return folders

    def _use_folders(self, folders):
        """Make `folders` current by recreating the disk library and emulator launcher."""
        self.folders = dict(folders)
        self.screenshots_directory = folders["screenshots"]
        self.library = DiskLibrary(folders["floppies"], self.catalogue_path, [self.supergau_catalogue_path])
        self.emulator_launcher = EmulatorLauncher(
            folders["hatari"], folders["tos"],
        )
        self.emulator_launcher.joystick_keys = dict(self.joystick_keys)

    def _reload_disks(self):
        """Read the collection from the current folders and show it from the first team."""
        self.available = self.library.available_disks()
        self.team_disks = {}
        for disk_name in self.available:
            self.team_disks.setdefault(self.library.disk_teams[disk_name], []).append(disk_name)
        self.team_tree.delete(*self.team_tree.get_children())
        widest = self.fonts["strong"].measure("Team")
        for folder, display_name in self.library.teams():
            if folder in self.team_disks:
                widest = max(widest, self.fonts["body"].measure(display_name))
                self.team_tree.insert("", "end", iid=folder, values=(display_name, len(self.team_disks[folder])))
        self.team_tree.column("team", width=min(widest + 20, 260), stretch=False)
        self._show_controls()
        self.search_text.set("")
        self._show_first_team()

    def _show_first_team(self):
        """Select the first team, or explain how to add disks when there are none."""
        teams = self.team_tree.get_children()
        if teams:
            self.team_tree.selection_set(teams[0])
            self.team_tree.focus(teams[0])
            self._show_team(teams[0])
        else:
            self._clear_disk_list()
            self._show_empty(
                f"No disk images found in\n{self.folders['floppies']}\n\n"
                "Add them there, one folder per team, or choose another folder in Settings."
            )
            self.status_label.configure(text="No disks in your collection")

    def _clear_disk_list(self):
        """Empty the disk list and the details pane."""
        self.disk_tree.delete(*self.disk_tree.get_children())
        self.empty_label.place_forget()
        self._show_details(None)

    def _show_empty(self, message):
        """Show `message` in place of an empty disk list."""
        self.empty_label.configure(text=message)
        self.empty_label.place(relx=0.5, rely=0.4, anchor="center")

    def _set_label_width(self, labels, limit=None):
        """Make the disk column as wide as its longest label, up to `limit` pixels; return the width."""
        body, strong = self.fonts["body"], self.fonts["strong"]
        width = max([strong.measure("Disk"), *(body.measure(label) for label in labels)]) + 44
        if limit:
            width = min(width, limit)
        self.disk_tree.column("#0", width=width, minwidth=60, stretch=False)
        return width

    def _show_team(self, folder):
        """List the owned disks of one team."""
        self._clear_disk_list()
        team = self.library.team_names[folder]
        labels = [disk_label(name, team) for name in self.team_disks[folder]]
        self._set_label_width(labels)
        for label, disk_name in zip(labels, self.team_disks[folder]):
            self.disk_tree.insert(
                "", "end", iid=disk_name, text=label, values=(", ".join(game_titles(self.available[disk_name])),),
            )
        self.disk_tree.yview_moveto(0)
        teams = len(self.team_disks)
        self.status_label.configure(
            text=f"{len(self.available):,} disks from {teams} {'team' if teams == 1 else 'teams'}"
        )

    def _select_team(self, _event=None):
        """Show the clicked team's disks, leaving any search."""
        selected = self.team_tree.selection()
        if not selected:
            return
        if self.search_text.get():
            self._cancel_scheduled_search()
            self.search_text.set("")
            self._cancel_scheduled_search()
            self.search_hint.place(x=8, rely=0.5, anchor="w")
        self._show_team(selected[0])

    def _selected_row_disk(self):
        """Return the disk name of the selected row, or None for a group row or no selection."""
        selected = self.disk_tree.selection()
        return selected[0] if selected and selected[0] not in (OWNED_GROUP, OTHER_GROUP) else None

    def _select_disk_row(self, _event=None):
        """Show the details of the selected disk."""
        self._show_details(self._selected_row_disk())

    def _activate_disk_row(self, event):
        """Start the disk that was double-clicked; headings, groups and blank space do nothing."""
        row = self.disk_tree.identify_row(event.y)
        if row and row == self._selected_row_disk():
            self._play_selected_disk()

    def _show_details(self, disk_name):
        """Show the menu screen, name and games of `disk_name`; the splash screen when it is None."""
        self.selected_disk = disk_name
        self.game_request += 1
        details = self.library.catalogue.get(disk_name) if disk_name else None
        owned = disk_name in self.available
        self._show_screenshot(details)
        self.disk_title.configure(text=disk_name or "")
        self.games_text.configure(state="normal")
        self.games_text.delete("1.0", "end")
        if details:
            for number, title in enumerate(game_titles(details["Games"])):
                self.games_text.insert("end", ("\n" if number else "") + title, ("game",) if self.scraper else ())
        else:
            self.games_text.insert("end", "Choose a disk to see its games.")
        self.games_text.configure(state="disabled")
        self.start_button.configure(
            text="Not in your collection" if details and not owned else "Start disk",
            state="normal" if details and owned else "disabled",
        )

    def _game_at(self, event):
        """The game title on the line under the mouse in the games list."""
        return self.games_text.get(f"@{event.x},{event.y} linestart", f"@{event.x},{event.y} lineend")

    def _show_game(self, title):
        """Show what ScreenScraper knows about `title`, fetching it in the background the first time."""
        self.game_request += 1
        token = self.game_request
        known = self.scraper.cached(title)
        if known is not None:
            self._render_game(title, known)
            return
        self._render_game(title, None, "Looking up on ScreenScraper...")

        def done(details, error):
            if token == self.game_request:  # the user may have moved on meanwhile
                self._render_game(title, details, str(error) if error else None)

        self.run_in_background(lambda: self.scraper.lookup(title), done)

    def _render_game(self, title, details, message=None):
        """Replace the games list with the details of one game (or `message`), keeping a link back."""
        text = self.games_text
        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("end", "\u2039 Back to games\n\n", ("back",))
        text.insert("end", (details or {}).get("title") or title, ("name",))
        if details:
            facts = [details.get("year"), details.get("genre")]
            people = [f"{label}: {details[key]}" for label, key in (("Developer", "developer"), ("Publisher", "publisher"))
                      if details.get(key)]
            extras = [f"Players: {details['players']}" if details.get("players") else "",
                      f"Rating: {details['rating']}/20" if details.get("rating") else ""]
            for line in (" \u00b7 ".join(filter(None, facts)), "\n".join(people), " \u00b7 ".join(filter(None, extras)),
                         details.get("synopsis")):
                if line:
                    text.insert("end", "\n" + line)
            text.insert("end", "\n\nData from ScreenScraper", ("credit",))
            picture = self._load_image(self.scraper.directory / details["image"], self._preview_size()) \
                if details.get("image") else None
            if picture:
                self.preview_image = picture
                self.preview_label.configure(image=picture)
        text.insert("end", "\n" + (message or ("" if details else "No details found on ScreenScraper.")))
        text.configure(state="disabled")
        text.yview_moveto(0)

    def _preview_size(self):
        """The preview area in pixels, doubled on large displays."""
        return PREVIEW_SIZE[0] * self.preview_scale, PREVIEW_SIZE[1] * self.preview_scale

    def _show_screenshot(self, details):
        """Show the disk's menu screenshot, or the splash screen if there is none."""
        filename = details.get("Screenshot") if details else None
        size = self._preview_size()
        self.preview_image = self._load_image(self.screenshots_directory / filename, size) if filename else None
        if self.preview_image is None:
            self.preview_image = self._load_image(self.logo_path, size)
        self.preview_label.configure(image=self.preview_image or "")

    @staticmethod
    def _load_image(path, size):
        """Return the image file at `path`, fitted to `size`, as a Tk image, or None.

        Small images are enlarged by whole multiples without smoothing, so pixel art stays sharp.
        """
        try:
            if Image is None:
                return tk.PhotoImage(file=str(path))
            with Image.open(path) as picture:
                picture = picture.convert("RGB")
                factor = min(size[0] // picture.width, size[1] // picture.height)
                if factor > 1:
                    picture = picture.resize((picture.width * factor, picture.height * factor), Image.NEAREST)
                else:
                    picture.thumbnail(size, Image.LANCZOS)
                return ImageTk.PhotoImage(picture)
        except (OSError, tk.TclError):
            return None

    def _fit_preview(self, _event=None):
        """Double the preview on large windows."""
        large = self.winfo_width() >= DOUBLE_PREVIEW_MIN[0] and self.winfo_height() >= DOUBLE_PREVIEW_MIN[1]
        scale = 2 if large else 1
        if scale == self.preview_scale:
            return
        self.preview_scale = scale
        width, height = PREVIEW_SIZE[0] * scale, PREVIEW_SIZE[1] * scale
        self.details_panel.configure(width=width + 2)
        self.preview_frame.configure(width=width, height=height)
        self.disk_title.configure(wraplength=width - 20)
        self._show_screenshot(self.library.catalogue.get(self.selected_disk))

    def _play_selected_disk(self, _event=None):
        """Start the selected disk, if it is one you own."""
        if self.selected_disk in self.available:
            self._play_disk(self.selected_disk)

    def _play_disk(self, disk_name):
        """Check the disk and TOS image exist, then run the emulator, reporting any error."""
        floppy_path = self.library.disk_path(disk_name)
        if floppy_path is None:
            messagebox.showerror("No game selected", "The selected item is not a disk.")
            return
        if not floppy_path.is_file():
            messagebox.showerror("Disk not found", f"The disk image could not be found:\n{floppy_path}")
            return
        if self.folders["tos"] is not None and not self.folders["tos"].is_file():
            messagebox.showerror(
                "TOS image not found",
                f"Select another TOS image or EmuTOS in Options > Settings.\n{self.folders['tos']}",
            )
            return
        try:
            self.emulator_launcher.launch(
                self.controller_choice.get(), floppy_path,
            )
        except (OSError, RuntimeError) as error:
            messagebox.showerror("Error loading game", str(error))

    def _cancel_scheduled_search(self):
        """Drop a search that is waiting for typing to stop."""
        if self.search_after_id is not None:
            self.after_cancel(self.search_after_id)
            self.search_after_id = None

    def _schedule_search(self, *_args):
        """Debounce typing: (re)schedule a search after a short delay, and show the hint in an empty box."""
        if self.search_text.get():
            self.search_hint.place_forget()
        else:
            self.search_hint.place(x=8, rely=0.5, anchor="w")
        self._cancel_scheduled_search()
        self.search_after_id = self.after(SEARCH_DELAY_MS, self._search_as_you_type)

    def _search_as_you_type(self):
        """Run the scheduled search, or go back to the team list when the query is empty."""
        self.search_after_id = None
        if self.search_text.get().strip():
            self._search()
        elif not self.team_tree.selection():
            self._show_first_team()

    def _search(self):
        """List matching disks, those in your collection first, then the rest of the catalogue."""
        self._cancel_scheduled_search()
        query = self.search_text.get().strip()
        if not query:
            return
        self.team_tree.selection_remove(self.team_tree.selection())
        self._clear_disk_list()
        collection, catalogue = self.library.search(query)
        owned = {disk_name for disk_name, _games in collection}
        others = [result for result in catalogue if result[0] not in owned]
        groups = (
            (OWNED_GROUP, "In your collection", collection, ()),
            (OTHER_GROUP, "Not in your collection", others, ("missing",)),
        )
        # Long disk names must not squeeze out the games, but the group headings have to fit.
        self.update_idletasks()
        headings = self.fonts["strong"].measure("Not in your collection (0000)") + 24
        limit = max(headings, self.disk_tree.winfo_width() * 2 // 5)
        names = [name for name, _games in catalogue]
        width = self._set_label_width(names + ["Not in your collection (0000)"], limit)
        term = query.casefold()
        for group, title, results, tags in groups:
            if not results:
                continue
            self.disk_tree.insert("", "end", iid=group, text=f"{title} ({len(results)})", open=True, tags=("group",))
            for disk_name, games in results:
                # The games that matched come first, so they are visible without opening the disk.
                titles = sorted(game_titles(games), key=lambda title: term not in title.casefold())
                self.disk_tree.insert(
                    group, "end", iid=disk_name, text=shorten(disk_name, width - 44, self.fonts["body"].measure),
                    values=(", ".join(titles),), tags=tags,
                )
        if not catalogue:
            self._show_empty(f'Nothing matches "{query}".\n\nTry part of a game, disk or team name.')
        self.status_label.configure(text=f"{len(collection):,} in your collection, {len(others):,} not")

    def _search_and_enter_results(self, _event=None):
        """Search now and move the keyboard to the first matching disk."""
        if self.search_text.get().strip():
            self._search()
        for row in self.disk_tree.get_children():
            first = self.disk_tree.get_children(row)[0] if row in (OWNED_GROUP, OTHER_GROUP) else row
            self.disk_tree.selection_set(first)
            self.disk_tree.focus(first)
            self.disk_tree.see(first)
            self.disk_tree.focus_set()
            break
        return "break"

    def _clear_and_focus_search(self):
        """Empty the search box and move keyboard focus to it."""
        self.search_text.set("")
        self.search_entry.focus_set()

    def _close(self):
        """Delete temporary floppy images, save settings and close the window."""
        for image in (self.default_data_directory / "floppy.st", self.default_data_directory / "floppy.msa"):
            if image.exists():
                image.unlink()
        self.settings.save(
            self.controller_choice.get(), self.custom_folders,
        )
        self.destroy()


def main():
    """Enable DPI awareness on Windows and run the application."""
    if sys.platform == "win32":
        try:
            from ctypes import windll
            # noinspection PyUnresolvedReferences
            windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, ImportError, OSError):
            pass
    CompilationDisksPlayer().mainloop()


if __name__ == "__main__":
    main()
