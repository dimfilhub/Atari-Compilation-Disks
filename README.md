# Atari ST Compilation Disks Player

Atari ST Compilation Disks Player is a desktop browser and player for the classic Atari ST compilation disks released by the cracking and compilation teams of the scene: 285 teams and over 4,500 disks. It lists your collection of floppy images team by team, searches both your collection and the full catalogue of supported releases (`CompDisks.json`), and launches any disk in the [Hatari](https://hatari.tuxfamily.org/) emulator with one click.

The app does not ship the disk images. You supply your own collection, and the app finds it in the `data/floppies` folder.

## What the app does

- **Browse by team**: the window has three panes: teams, the selected team's disks, and the selected disk. The teams are Automation, Pompey Pirates, Flame of Finland, Medway Boys, Superior, D-Bug and 279 others (Evil Force, The Replicants and many more). Only teams for which you have a folder and disks are listed.
- **Disk details**: the right pane shows the disk's menu screenshot, its name, its games one per line and the **Start disk** button. The images are looked up by the `Screenshot` key of the disk in `CompDisks.json`, in `data/menu_screenshots` (not shipped; copy the screenshots there). Without a matching file a splash screen is shown. The screenshot is doubled in size on large windows.
- **Search**: type in the box at the top to search game titles, disk names and team names. Matches replace the disk list, in two groups: *In your collection* and *Not in your collection* (the rest of the catalogue, shown in grey). The games that matched are listed first.
- **Import**: add disks from any folder, even if their file names differ (see *Importing disks from a folder*).
- **Start disk**: extracts the disk image if needed and starts Hatari as an Atari ST 1040 (1 MB of RAM) with Hatari's built-in EmuTOS (or your own TOS image, if selected in Settings). It runs fullscreen on a TV monitor, with the disk loaded in drive A.
- **Settings**: choose the controller (keyboard or joystick), the joystick keys, and the floppies, Hatari, menu screenshots and TOS locations.

## Screenshots

**Main window at start-up**

![Main window at start-up](images/screenshots/screenshot-1.jpg)

**A disk selected, with its menu screen and games**

![Pompey Pirates Disk 2 selected](images/screenshots/screenshot-2.jpg)

**Searching for a game**

![Search results for a game](images/screenshots/screenshot-3.jpg)

**Game details from ScreenScraper**

![Details of a game shown after clicking its title](images/screenshots/screenshot-7.jpg)

**Importing disks from a folder**

![Import window listing what it found](images/screenshots/screenshot-6.jpg)

**Settings**

![Settings window](images/screenshots/screenshot-4.jpg)

**About**

![About window](images/screenshots/screenshot-5.jpg)

## Using the app

- **Browse**: select a team, then a disk.
- **Search**: type a game, disk or team name in the search box. Press Enter or the Down arrow to move to the first result, and Esc to clear the search. Selecting a team also leaves the search.
- **Launching a disk**: select it and click **Start disk**, double-click it or press Enter. Hatari must be installed (see *Requirements*) and the floppy image must be in your collection.
- **Shortcuts**: Ctrl+F (Cmd+F on macOS) goes to the search box, Ctrl+S (Cmd+S) starts the selected disk and Ctrl+Q (Cmd+Q) quits.
- **Help**: **Help > How to Use...** shows a short summary of the setup steps and shortcuts.
- **Controls**: the menu beside the search box shows the current controller and keys, and switches between keyboard and joystick. Change the keys in **Settings**.
- **Multiple disks**: some games use two or more disks, noted as (A), (B) and so on. Most of them do not support a second drive, so swap the floppy image yourself from the emulator's GUI (F12).

### Emulator keys

- **F12**: enter the emulator's GUI
- **Q**: quit the emulator
- **Esc**: toggle fullscreen/windowed mode
- **Cmd+C** (Mac) or **AltGr+C** (Windows, Linux): cold reset
- **Cmd+R** (Mac) or **AltGr+R** (Windows, Linux): warm reset

The joystick is emulated with the cursor keys for movement and Space for Fire. You can change them in Settings.

## Requirements

- Python 3.11 or later with Tk (the standard `tkinter`)
- [Hatari](https://hatari.tuxfamily.org/) to run the disks.
  - **macOS**: install it in `/Applications`, or with `brew install hatari`, and make sure the `hatari` command is in your `PATH`.
  - **Windows**: place the Hatari executable in `data/hatari`.
  - **Linux**: install it with your package manager, or put it in `data/hatari`.
- On Linux, Tk and `venv` are often separate packages, for example `sudo apt install python3-venv python3-tk` or `sudo dnf install python3-tkinter`.
- Optionally, your own TOS image selected in Settings. By default Hatari's built-in EmuTOS is used; the repository does not include an Atari TOS, because it is copyrighted. TOS 1.04 is recommended for the best compatibility. The `data/hatari/atari_keys` Hatari config is included.

Run the app with the start script for your system. It creates a `.venv` virtual environment, installs `requirements.txt` when it has changed, and starts the app:

- **macOS**: double-click `start_macos.command`
- **Windows**: double-click `start_windows.bat` (it offers to install Python with winget if it is missing)
- **Linux**: run `./start_linux.sh` (or double-click it and choose "Run")

Or start it yourself, after installing the requirements:

```sh
python3 -m pip install -r requirements.txt   # python on Windows
python3 comp_disks_player.py     # macOS, Linux (Terminal)
python comp_disks_player.py      # Windows (Command Prompt)
```

## Populating the folders

The quickest way to add disks is [Import Disks from Folder](#importing-disks-from-a-folder). To arrange them by hand, follow this section.

The `data` folder sits next to the app (on macOS, next to the `.app` bundle), and the app creates its sub-folders at start-up if they are missing. It finds your disks under `data/floppies`, in one sub-folder per team:

```
data/
├── floppies/
│   ├── Automation/
│   ├── D_Bug/
│   ├── Flame_of_Finland/
│   ├── Medway_Boys/
│   ├── Pompey_Pirates/
│   ├── Superior/
│   └── ...             one folder per other team
├── hatari/             atari_keys (and the Hatari executable on Windows)
├── menu_screenshots/   menu screenshots (optional)
└── roms/               your own TOS image (optional)
```

Each team has its own sub-folder, named exactly as the `Folder` key of its entries in `CompDisks.json` (for example `Pompey_Pirates` or `Evil_Force`). The folder name is the team name with spaces and punctuation replaced by underscores. Folder names are case-sensitive, and a disk is only listed when its team folder exists. Create only the folders you need.

The player recognises the filenames listed in the `File` key of each `CompDisks.json` entry, including `.ST` and `.MSA` images. Matching is not case-sensitive. `data/CompDisksNaming.csv` lists, for every disk of every team, the team, the folder name, the disk name and the file name to use, including the full `Folder/File` path. For a few disks the `File` value is a `.zip` name, because the image inside the ZIP has a different name. Most collections available online already have correct names. If an image is stored as a same-named `.zip`, it is found too. A ZIP should contain one `.ST` or `.MSA` image (a matching image name is preferred if there are several).

If you have no disks yet, a good place to start is <https://archive.org/details/atari-st-collection-1997-cdr-alien-pompey-pirates>. Other good places to download menu disks are:

- [Atari Legend](https://www.atarilegend.com)
- <https://www.exxosforum.co.uk/atari/games/index.htm>
- <http://www.homecomputerworld.com/automationsite1.html>

## Settings

Open **Settings** from the main window (or **Options > Settings...**). Everything is saved in a per-user `settings.ini` file, so you can edit it by hand if needed. You will find it here:

- **macOS**: `~/Library/Application Support/Atari ST Compilation Disks Player/`
- **Windows**: `%APPDATA%\Atari ST Compilation Disks Player\`
- **Linux**: `~/.config/Atari ST Compilation Disks Player/`

| Setting | What it does |
| --- | --- |
| **Controller** | *Keyboard* maps a joystick onto keys. *Joystick* uses a real gamepad or joystick in Hatari. |
| **Keyboard joystick keys** | Choose the keys for Up, Down, Left, Right and Fire. Click **Set...** and press a key. Defaults: arrow keys and Space. **Defaults** resets them. Your `atari_keys` file is never modified: a changed copy is used at launch. |
| **Floppies** | The folder that holds your disk images (default `data/floppies`). |
| **Hatari** | The folder that holds Hatari (default `data/hatari`). On macOS and Linux Hatari is looked up here first (`hatari` or a `Hatari.app`), then in `PATH` and the usual install folders. `atari_keys` is optional; built-in defaults are used if it is missing. |
| **Menu screenshots** | The folder that holds the menu screenshots (default `data/menu_screenshots`). |
| **TOS** | *EmuTOS* (default, built into Hatari) or *My own TOS image*: pick a TOS ROM file. |

## Importing disks from a folder

If your disks have other names, or sit in a mixed folder, use **Options > Import Disks from Folder...**.

1. Click **Browse...** and choose the folder, or type it and press Return. The app searches it and its sub-folders for `.MSA`, `.ST` and `.ZIP` files and lists them. Nothing is copied yet.
2. Check the list. To fix a file that is unrecognised or matched wrongly, select it, search for the right disk and click **Assign**.
3. Click **Import**. The button shows how many disks it will copy.

The app copies the disks into their team folders under names it knows. It leaves your original files unchanged and never overwrites a disk you already have.

| Status | Meaning |
| --- | --- |
| New (content) | Recognised by its content, using the checksums in `disk_hashes.json`. |
| New (name) | Recognised by its file name only, so check it. |
| New (by you) | You assigned it. |
| Already owned | Already in your collection. |
| Duplicate | Another file in the list is going to be that disk. |
| Not recognised, Unreadable | Listed first. These are not copied. |

Another dump of the same disk can have different content, so some disks may not be recognised. **Save list...** writes those files and their checksums to a CSV file that you can attach to a GitHub issue.

To rebuild the checksums from a correctly named collection, run `python3 folder_import.py <floppies folder>`.

## Importing the SuperGAU collection

Use **Options > Import SuperGAU Collection from ISO...**, then browse for the *SuperGAU ARCHIVE-CD* ISO image. The app checks that it is the right ISO and shows how many games and demos it holds (this needs `pycdlib`, installed from `requirements.txt`). Choose games, demos or both and click **Import**. A progress bar shows the copy into your floppies folder, skipping identical existing files. The catalogue is saved as `data/SuperGAU.json`, which is merged with `CompDisks.json` at start-up. When the import completes, the window closes and the *SuperGAU Games* and *SuperGAU Demos* teams appear in the team list. `CompDisks.json` itself is not modified.

## Building a standalone app

```sh
pip install -r requirements.txt
python build.py
```

This builds an executable with PyInstaller into `dist/` for the OS you run it on, with `data/roms` copied next to it. After a successful build, move the executable to the main project directory.

### Downloads and first launch (code signing)

Each GitHub release has a build for Windows, macOS and Linux, produced by the GitHub Actions workflow in `.github/workflows/build.yml` whenever a release is published. Unzip the archive and keep the `data/` folder next to the app. Hatari is not bundled: install it, or put it in `data/hatari`.

The builds are not code signed. Signing needs a paid Apple Developer account (macOS) or a code-signing certificate (Windows), which this hobby project does not have. Your OS will therefore warn you the first time. The app is safe to run if you downloaded it from this repository's releases; the steps below get past the warning:

- **macOS**: the app is ad-hoc signed only, so Gatekeeper says it "cannot be opened because the developer cannot be verified" (or that it is damaged). Right-click (or Control-click) `AtariCompDisksPlayer.app` and choose **Open**, then click **Open** in the dialog. You only need to do this once. If macOS still refuses, open **System Settings → Privacy & Security** and click **Open Anyway**, or run `xattr -dr com.apple.quarantine AtariCompDisksPlayer.app` in Terminal.
- **Windows**: SmartScreen shows "Windows protected your PC". Click **More info**, then **Run anyway**. If the zip was blocked, right-click it, choose **Properties** and tick **Unblock** before extracting.
- **Linux**: make the file executable if needed (`chmod +x AtariCompDisksPlayer`) and run it from a terminal or your file manager. Python and Tk are not needed, but the binary is built on Ubuntu 22.04, so very old distributions may lack a compatible glibc.

The macOS build is for Apple Silicon (arm64) Macs. On an Intel Mac, run from source or build it yourself with `python build.py`.

## Updates

The app can tell you when a newer release is published on [GitHub](https://github.com/dimfilhub/Atari-Compilation-Disks/releases). Once a day, a few seconds after it starts, it asks GitHub for the latest release and, if that is newer than yours, shows a window with **Open download page**, **Skip this version** and **Later**. Nothing is shown when you are up to date or offline.

- **Help > Check for Updates…** checks right away and always answers (a skipped version is shown again here).
- **Help > Check for updates at startup** switches the automatic check off; the choice is kept.
- Only an ordinary request for the project's public releases page is sent, with no personal data. Nothing is downloaded or installed; you update by getting the new version yourself.

## Credits

- Thanks to the members of all the teams who made these compilations possible.
- The original disk catalogue comes from [www.stonish.net](https://www.stonish.net), which is now part of [Atari Legend](https://www.atarilegend.com).
- The database behind the extra teams' disk and game lists, and the screenshots, come from [Atari Legend](https://www.atarilegend.com).
- The Atari TOS ROM and the disk images are not part of this project and remain the property of their respective owners.

I hope you find it useful. If needed, please open an issue on GitHub.

## License

The code is released under the [MIT License](LICENSE). The Atari TOS ROM and the disk images are not covered by it.

Have fun...!!!

If Atari ST Compilation Disks Player is useful to you, you can support its development on [Ko-fi](https://ko-fi.com/dimfil).

## Game details from ScreenScraper

Release builds can fetch game details from [ScreenScraper](https://www.screenscraper.fr). Enter your free ScreenScraper account under **Settings > Game details** (**Test login** checks it) and the titles in the games list become clickable. A click shows the game's year, genre, developer, publisher, players, rating, synopsis and a picture. Without an account the feature stays off, and your account gives you your own daily quota.

Each game is looked up once and saved in a `metadata` folder next to your settings file, so it works offline afterwards. Your password is saved as plain text in the settings file. Game data and pictures belong to ScreenScraper and its contributors.

To build with access yourself, set `SCREENSCRAPER_DEVID` and `SCREENSCRAPER_DEVPASSWORD` (repository secrets on GitHub) before running `build.py`.
