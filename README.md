# DVD Rip Helper
Some scripts and programs (not yet fullly implemented, of course) to manage my DVD ripping libraries and stuff. Currently building up to include automating DVD ripping and transcoding the ripped sources into modern codecs for smaller and better quality.

## sync_movies_gui.py
A Python script to sync scratch files and archived video files into a backup drive or a NAS space connected via SAMBA. Tcl/Tk GUI based quick sync program that relies on `rsync`. Make sure you have `rsync` (preferably > 3.0) installed on your system.

### Prerequisites
- **Python 3** (3.10+ recommended for `|` type hint syntax)
- **Tkinter (Tcl/Tk)** for the GUI
- **rsync** (preferably > 3.0)

### Linux
Most package managers already provide `rsync` > 3.0. On Debian/Ubuntu/Linux Mint, you can install the prerequisites with:
```bash
sudo apt update
sudo apt install -y python3 python3-tk rsync
```

On Fedora:
```bash
sudo dnf install -y python3 python3-tkinter rsync
```

### macOS
macOS ships with an older `rsync` (or `openrsync`) by default. You can install a modern `rsync` (3.x) via [Homebrew](https://brew.sh/):
```bash
brew install rsync python-tk
```