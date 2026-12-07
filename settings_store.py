"""Persistent user settings (controller, folders, joystick keys) stored in an INI file."""

import os
import sys
from configparser import ConfigParser
from pathlib import Path


APP_NAME = "Atari ST Compilation Disks Player"
APP_VERSION = "1.6.1"
FOLDER_NAMES = ("floppies", "hatari", "screenshots", "tos")
# Hatari key names (SDL) for the keyboard-emulated joystick.
JOYSTICK_ACTIONS = (("kUp", "Up"), ("kDown", "Down"), ("kLeft", "Left"), ("kRight", "Right"), ("kFire", "Fire"))
DEFAULT_JOYSTICK_KEYS = {"kUp": "Up", "kDown": "Down", "kLeft": "Left", "kRight": "Right", "kFire": "Space"}


def settings_file_path():
    """Return the per-user settings.ini path for the current platform."""
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path.home() / ".config"
    return root / APP_NAME / "settings.ini"


class SettingsStore:
    """Reads and writes the application settings file."""
    def __init__(self, path):
        """Create a store backed by the INI file at `path`; call `load` to read it."""
        self.path = Path(path)
        self.config = ConfigParser()

    def load(self):
        """Read the file and return `(controller, folders)`, using defaults for missing values.

        Folder values are empty strings when the default location should be used.
        """
        self.config.read(self.path, encoding="utf-8")
        controller = self.config.get("controller", "selected_controller", fallback="keyboard")
        folders = {
            name: self.config.get("folders", name, fallback="") for name in FOLDER_NAMES
        }
        return controller, folders

    def load_keys(self):
        """Return the keyboard-joystick key names (Hatari/SDL names) keyed by action, with defaults filled in."""
        return {
            action: self.config.get("keys", action, fallback=default) or default
            for action, default in DEFAULT_JOYSTICK_KEYS.items()
        }

    def get_update_setting(self, key, default=None):
        """A saved update-check value (check_updates, last_update_check, skipped_version) or `default`."""
        if not self.config.sections():
            self.config.read(self.path, encoding="utf-8")
        value = self.config.get("updates", key, fallback=None)
        if value is None:
            return default
        if key == "check_updates":
            return value.strip().lower() not in ("false", "0", "no", "off")
        if key == "last_update_check":
            try:
                return float(value)
            except ValueError:
                return default
        return value

    def put_update_setting(self, key, value):
        """Remember an update-check value and write the settings file."""
        if not self.config.sections():
            self.config.read(self.path, encoding="utf-8")
        if not self.config.has_section("updates"):
            self.config.add_section("updates")
        self.config.set("updates", key, str(value))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as settings:
            self.config.write(settings)

    def load_screenscraper(self):
        """Return `(user, password)` of the ScreenScraper account; game details are on when both are set."""
        section = self.config["screenscraper"] if self.config.has_section("screenscraper") else {}
        return section.get("user", ""), section.get("password", "")

    def save_screenscraper(self, user, password):
        """Stage the ScreenScraper account (stored as plain text); call `save` afterwards to write the file."""
        self.config["screenscraper"] = {"user": user, "password": password}

    def save_keys(self, keys):
        """Stage `keys` for saving; only keys that differ from the defaults are stored.

        Call `save` afterwards to write the file.
        """
        self.config["keys"] = {
            action: keys[action] for action in DEFAULT_JOYSTICK_KEYS
            if keys[action] != DEFAULT_JOYSTICK_KEYS[action]
        }

    def save(self, controller, folders):
        """Write the selected controller, custom folders and staged keys to the settings file."""
        self.config["controller"] = {"selected_controller": controller}
        self.config.remove_section("emulator")
        self.config["folders"] = {name: folders.get(name, "") for name in FOLDER_NAMES}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as settings:
            self.config.write(settings)
