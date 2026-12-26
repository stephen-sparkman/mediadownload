import customtkinter as ctk
import math
import os
import re
import sys
import shutil
import signal
import tempfile
import time
import threading
import subprocess
import json
import filecmp
import platform
import webbrowser
from datetime import date
from urllib.parse import quote, urlparse
from tkinter import filedialog, messagebox

# Warn when yt-dlp is older than this (its version number is its release date)
MAX_YTDLP_AGE_DAYS = 60

APP_NAME = "Media Downloader"
APP_VERSION = "17"  # shown in support reports

# Support reports open as a new issue here. The repo has to be public for others to use it.
GITHUB_REPO = "https://github.com/stephen-sparkman/ytwebscrapers"

# GitHub refuses very long links, so long logs get cut to fit
MAX_REPORT_LINK = 6000

# The tabs. Each one sets which download types the dropdown offers.
# To add a tab, add an entry here.
MODES = {
    "Video": {
        "types": ["Basic", "Quick", "Audio Only", "Best"],
        "hint": "Vimeo, TikTok, Twitch, Reddit and other video sites",
        "placeholder": "https://vimeo.com/...",
    },
    "Audio": {
        "types": ["Audio Only", "Quick"],
        # Quick means something different here, so it gets its own line under the dropdown
        "short": {"Quick": "The site's original audio, with no MP3 conversion. Fastest."},
        "hint": "SoundCloud, Bandcamp and other audio sites",
        "placeholder": "https://soundcloud.com/...",
    },
    "YouTube": {
        "types": ["Basic", "Quick", "Audio Only", "Best", "Playlist", "Channel", "Thumbnail"],
        "hint": "YouTube videos, playlists and channels",
        "placeholder": "https://www.youtube.com/watch?v=...",
    },
    "List": {
        "types": ["Basic", "Quick", "Audio Only", "Best"],
        "hint": "Several links at once, from any mix of sites",
        "placeholder": "",
        "short": {
            "Basic": "Every link as a video, up to 1080p.",
            "Quick": "Every link as a video, up to 720p. Smaller files, faster downloads.",
            "Audio Only": "Just the sound from every link, saved as MP3s.",
            "Best": "Every link as a video, at the sharpest quality available.",
        },
    },
}
DEFAULT_MODE = "Video"  # the tab the app opens on

# Plain-language explanations. "short" and "warning" show under
# the dropdown, the rest on the help page. Warnings are red unless "warning_color" is set.
TYPE_INFO = {
    "Basic": {
        "short": "One video, up to 1080p, in a format that plays almost anywhere.",
        "get": "1080p video download",
        "details": "Downloads just the video you linked to, in up to 1080p. If the link is also "
                   "part of a playlist, the rest of the playlist is skipped.",
        "tip": "Not sure what to pick? Pick this one.",
    },
    "Quick": {
        "short": "One video, up to 720p. Smaller file, faster download.",
        "get": "Fastest download",
        "details": "You get the video in up to 720p. The Audio tab is different: there, you get the "
                   "site's original audio, without converting it to MP3.",
        "tip": "To keep it fast, audio doesn't get the title, artist and cover art added.",
    },
    "Audio Only": {
        "short": "Just the sound, saved as an MP3. Good for music and podcasts.",
        "get": "MP3 download",
        "details": "Saves the sound as an MP3 with its title, artist and cover art when the site "
                   "has them. An album or playlist link saves every track.",
        "tip": "Without ffmpeg installed, you get the site's own audio format instead of MP3.",
    },
    "Best": {
        "short": "One video at the sharpest quality available. Bigger file.",
        "warning": "This download may be long and be an unexpected file type: see Help",
        "warning_color": "caution",
        "get": "Large video file download",
        "details": "Gets the highest quality picture and sound the site offers, including 4K. It "
                   "takes longer and uses more space.",
        "tip": "You usually get an MP4, but it can be another type, like WebM. If it won't play in "
               "QuickTime, use VLC or pick Basic instead.",
    },
    "Playlist": {
        "short": "Every video in a playlist, each as its own file.",
        "warning": "Warning: this could be a massive download.",
        "get": "Full playlist download",
        "details": "Paste a playlist link and it downloads every video in it, in up to 1080p. "
                   "It counts the videos and asks you before it starts.",
        "tip": "Playlist links have \"list=\" in them.",
    },
    "Channel": {
        "short": "Every video on a channel, each as its own file.",
        "warning": "Warning: this could be a massive download.",
        "get": "Full channel download",
        "details": "Paste a channel's link and it downloads everything on it, in up to 1080p. Big channels have "
                   "hundreds of videos and can fill up your drive. It counts the videos and "
                   "asks you before it starts.",
        "tip": "To stop partway, press Cancel. Finished videos are kept.",
    },
    "Thumbnail": {
        "short": "Just the video's preview picture, at the largest size.",
        "get": "Picture download",
        "details": "Saves the picture you see before you play a video. The video itself isn't "
                   "downloaded.",
        "tip": "Works with a link to one video, not a playlist or channel.",
    },
}

# (download type, what you usually get, what else it can be). These follow from the
# format options in download(), so update them together.
FILE_TYPES = [
    ("Basic", "MP4", "WebM or MKV, if the site has no MP4"),
    ("Quick (video)", "MP4", "WebM or MKV, if the site has no MP4"),
    ("Quick (audio)", "M4A", "MP3, WebM or Opus, whichever the site uses"),
    ("Audio Only", "MP3", "M4A, WebM or Opus, only if ffmpeg isn't installed"),
    ("Best", "MP4", "WebM, if that's the only version the site has"),
    ("Playlist", "MP4", "WebM or MKV, decided video by video"),
    ("Channel", "MP4", "WebM or MKV, decided video by video"),
    ("Thumbnail", "JPG", "WebP, only if ffmpeg isn't installed"),
]
FILE_TYPES_NOTE = ("Now and then a site only offers something else, like MOV. "
                   "You get that file as it is.")

# What opens each file type
FILE_PLAYERS = [
    ("MP4", "Video. Plays almost anywhere, but some Best downloads need VLC."),
    ("WebM, MKV", "Video. Use VLC, since QuickTime won't open them."),
    ("MOV", "Video. Opens in QuickTime."),
    ("MP3, M4A", "Audio. Plays in Apple Music and most other apps."),
    ("Opus", "Audio. Use VLC."),
    ("JPG, WebP", "Picture. Opens in Preview."),
]

HELP_HINT = "What everything does"

# (heading, [(name, explanation), ...])
HELP_SECTIONS = [
    ("Which tab do I use?", [
        ("Video", "Videos from anywhere else, like Vimeo, TikTok, Twitch or Reddit."),
        ("Audio", "Music and podcasts from sites like SoundCloud and Bandcamp."),
        ("YouTube", "Anything from YouTube."),
        ("List", "Several links at once. Put one on each line, from any mix of sites. If one "
                 "fails, the rest keep going. YouTube playlists and channels are skipped, since "
                 "they can be huge."),
    ]),
    ("What do the buttons do?", [
        ("Download", "Saves what you linked to into the \"Save to\" folder."),
        ("Cancel", "Stops the download. It takes the place of Test Link while something is "
                   "downloading. Files that already finished are kept."),
        ("Test Link", "Checks that a link works without downloading it."),
        ("Retry Unfinished", "On the List tab, tries the links that failed or were cancelled again."),
        ("Change Folder", "Picks where your files get saved."),
        ("Show in Finder", "Opens the folder with your last download. Shows up after one finishes."),
        ("Update yt-dlp", "Gets the latest yt-dlp. Only shows when yours is missing or old."),
    ]),
    ("What are yt-dlp, ffmpeg and Deno?", [
        ("yt-dlp", "The free tool that does the downloading. Sites change often, so an old "
                   "copy stops working."),
        ("ffmpeg", "A free tool that converts and joins media files. It makes the MP3s, and it "
                   "joins picture and sound into one video."),
        ("Deno", "A free tool that runs the code YouTube uses on its pages. yt-dlp needs it to "
                 "download from YouTube. Other sites don't need it."),
        ("If one is missing", "The Status box shows what to type in Terminal to install it."),
    ]),
    ("If a download fails", [
        ("Check the link", "Open it in your browser. It should go to the video or track itself, "
                           "not a search page."),
        ("Private or paid", "Anything that has authentication protection will not download "
                            "(login protection)."),
    ]),
]

STATUS_HELP = [
    ("What it is", "A running log of everything the app does."),
    ("Checks", "Before each download, it makes sure yt-dlp, Deno and ffmpeg are ready."),
    ("Percentages", "How much of the current file is done. It can reach 100% twice for one "
                    "video, because picture and sound often download separately."),
    ("Errors", "If something goes wrong, look for the red line that starts with ERROR. "
               "That's the reason."),
]

# What the colors in the Status box mean
COLOR_HELP = [
    ("info", "White", "What the app is doing right now"),
    ("good", "Blue", "It worked"),
    ("issue", "Red", "Something needs attention"),
]

# Remembers what has been downloaded, so repeats are skipped
SETTINGS_FILE = os.path.expanduser("~/.media_downloader_settings.json")  # folder, tab and types
HISTORY_FILE = os.path.expanduser("~/.media_downloader_history.json")

# "Artist - Title [id]". tidy_filename() drops the [id] afterwards unless it's needed.
# The title is capped because Macs refuse very long filenames.
FILENAME_TEMPLATE = "%(artist,uploader,channel&{} - |)s%(title).150B [%(id)s].%(ext)s"

# Added after the id, like "Title [id best].mp4", so different versions of the same video
# never share a name
VERSION_LABELS = {"quick": " quick", "best": " best", "original audio": " original"}

# MP4 if the site has it, otherwise the best it offers
VIDEO_FORMAT = ("bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]"
                "/bestvideo+bestaudio/best")

# Which version to pick when a site has several. "res:1080" means the best one up to 1080p,
# or the closest above that if there's nothing smaller. It also works for vertical videos.
# H.264 and AAC come next because newer formats don't play on every Mac.
BASIC_QUALITY = "res:1080,vcodec:h264,fps,acodec:aac"
QUICK_QUALITY = "res:720,fps:30,vcodec:h264,acodec:aac"

# Quick on the Audio tab: the original file, choosing one Apple Music can play if there is one
ORIGINAL_AUDIO = "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio/best"

# Quick downloads several pieces at once, on sites that split files up
QUICK_CONNECTIONS = "4"

# Without ffmpeg, picture and sound can't be joined, so only files that already have both work
NO_FFMPEG_FORMAT = "best[ext=mp4]/best"

# Song details for MP3s: title, artist and cover art, with the art cropped to a square
SONG_DETAILS = ["--embed-metadata", "--replace-in-metadata", "artist,uploader,channel", " - Topic$", ""]
COVER_ART = ["--embed-thumbnail", "--convert-thumbnails", "jpg", "--ppa",
             "ThumbnailsConvertor+ffmpeg_o:-c:v mjpeg -vf crop=\"'min(iw,ih)':'min(iw,ih)'\""]

# Status colors: white = what's happening, blue = good, red = a problem,
# yellow = worth knowing first
STATUS_COLORS = {
    "info": "#FFFFFF",
    "good": "#4DA3FF",
    "issue": "#FF6B6B",
    "caution": "#FFD54A",
}

# Where Deno, ffmpeg and yt-dlp usually live on a Mac. Apps started from an editor
# or by double-clicking often don't get these on their PATH.
EXTRA_TOOL_DIRS = [
    os.path.expanduser("~/.deno/bin"),
    "/opt/homebrew/bin",
    "/usr/local/bin",
]


def add_tool_dirs_to_path():
    """Add the usual tool folders to the end of PATH if they're missing"""
    parts = os.environ.get("PATH", "").split(os.pathsep)
    for folder in EXTRA_TOOL_DIRS:
        if os.path.isdir(folder) and folder not in parts:
            parts.append(folder)
    os.environ["PATH"] = os.pathsep.join(parts)


def ytdlp_age_days(version):
    """Days since this yt-dlp version came out, or None if it can't be read"""
    try:
        year, month, day = (int(n) for n in version.split(".")[:3])
        return (date.today() - date(year, month, day)).days
    except ValueError:
        return None


def load_settings():
    """Settings from last time. Empty if there are none or the file is damaged."""
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            settings = json.load(f)
        return settings if isinstance(settings, dict) else {}
    except (OSError, ValueError):
        return {}


def load_history():
    """Files downloaded so far: {path: {"id": ..., "kind": ...}}"""
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            history = json.load(f)
        return history if isinstance(history, dict) else {}
    except (OSError, ValueError):
        return {}


def save_history(history):
    """Save the history, leaving out files that were moved or deleted"""
    history = {path: item for path, item in history.items() if os.path.exists(path)}
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2)


def tidy_filename(path):
    """Rename "Artist - Title [id].mp3" to "Artist - Title.mp3" and return the new path.
    
    The [id] stays if that name is taken, so nothing is ever overwritten.
    """
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    clean = re.sub(r" \[[^\[\]]*\]$", "", stem)
    
    # YouTube calls music channels "Artist - Topic"
    clean = re.sub(r"^(.+?) - Topic - ", r"\1 - ", clean)
    
    # Many titles already start with the artist, so don't say it twice
    artist, _, title = clean.partition(" - ")
    if title.lower().startswith(artist.lower() + " - "):
        clean = title
    
    new_path = os.path.join(folder, clean + ext)
    if not clean or new_path == path or os.path.exists(new_path):
        return path
    os.rename(path, new_path)
    return new_path


def is_youtube_url(url):
    """True for youtube.com and youtu.be links"""
    host = urlparse(url if "://" in url else "https://" + url).hostname or ""
    return host in ("youtube.com", "youtu.be") or host.endswith(".youtube.com")


def is_youtube_collection(url):
    """True for links to a whole YouTube playlist or channel, rather than one video"""
    if not is_youtube_url(url):
        return False
    path = urlparse(url if "://" in url else "https://" + url).path
    return path.startswith(("/playlist", "/channel/", "/c/", "/user/", "/@"))


def find_links(text):
    """Pull the links out of pasted text.
    
    Returns (links without repeats, number of lines that had no link).
    """
    links, unusable = [], 0
    for line in text.splitlines():
        # Split links that were pasted together with commas
        words = re.sub(r"[,;]+(?=https?://)", " ", line).split()
        found = [w for w in (word.strip("<>()[]\"',;") for word in words)
                 if re.match(r"https?://[^/\s]+\.\S+", w)]
        if not found and len(words) == 1 and re.match(r"[\w-]+(\.[\w-]+)+/\S", words[0]):
            found = ["https://" + words[0].strip(",;")]  # pasted without the https://
        if words and not found:
            unusable += 1
        links += [link for link in found if link not in links]
    return list(dict.fromkeys(links)), unusable


def shorten(text, length=60):
    return text if len(text) <= length else text[:length - 3].rstrip() + "..."


UNKNOWN_ERROR = "yt-dlp reported an error."


def known_ids(history, kind, folder):
    """IDs of the files of one kind that are already in a folder"""
    return {item["id"] for path, item in history.items()
            if item["kind"] == kind and os.path.dirname(path) == folder and os.path.exists(path)}


def describe_length(seconds, exact):
    """Turn seconds into "about 3 hours", or "at least 3 hours" if some lengths are unknown"""
    if seconds < 60:
        return ""
    if seconds < 90 * 60:
        amount, unit = round(seconds / 60), "minute"
    else:
        amount, unit = round(seconds / 3600), "hour"
    return f"{'about' if exact else 'at least'} {amount:,} {unit}{'' if amount == 1 else 's'}"


class BouncyFrame(ctk.CTkScrollableFrame):
    """A scrollable page that stretches past its ends and springs back (rubber-banding).
    
    The normal one moves in 8 pixel steps on a Mac, which makes it jitter at the bottom.
    """
    MAX_STRETCH = 80    # furthest it goes past the end, in pixels
    RESISTANCE = 0.35   # lower feels stiffer
    GLIDE = 0.045       # seconds. How softly the page follows your fingers. Lower is tighter.
    SPRING = 0.09       # seconds. How softly it springs back. Lower is snappier.
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._shown = 0.0       # where the page is right now
        self._target = 0.0      # where it's heading, always within the page
        self._pull = 0.0        # how far past the end it's being pulled
        self._let_go = False    # springing back, so ignore leftover trackpad momentum
        self._moving = False
        self._direction = 0
        self._peak = 0.0        # fastest push in this gesture
        self._last_push = 0.0
        self._last_size = 0.0
        self._last_frame = 0.0
        self._parent_canvas.configure(confine=False, yscrollincrement=1,
                                      yscrollcommand=self._move_scrollbar)
        self._scrollbar.configure(command=self._scrollbar_used)
        self._parent_canvas.bind("<Configure>", self._stay_in_range, add="+")
        self.bind("<Configure>", self._stay_in_range, add="+")
    
    def _limit(self):
        """The scroll position of the bottom of the page"""
        return max(self.winfo_height() - self._parent_canvas.winfo_height(), 0)
    
    def _go_to(self, position):
        self._parent_canvas.yview_moveto(position / max(self.winfo_height(), 1))
    
    def _move_scrollbar(self, first, last):
        self._scrollbar.set(max(float(first), 0.0), min(float(last), 1.0))
    
    def _scrollbar_used(self, action, amount, *_):
        if action == "moveto":
            self._jump_to(float(amount) * self.winfo_height())
        else:
            self.scroll_by(int(amount) * 8)
    
    def _jump_to(self, position):
        """Go straight there, with no animation"""
        self._pull = 0.0
        self._shown = self._target = min(max(position, 0), self._limit())
        self._go_to(self._shown)
    
    def _stay_in_range(self, event=None):
        """After a resize, don't leave the page scrolled past its end"""
        if self._moving:
            self._target = min(self._target, self._limit())
        elif not 0 <= self._parent_canvas.canvasy(0) <= self._limit():
            self._jump_to(self._parent_canvas.canvasy(0))
    
    def _mouse_wheel_all(self, event):
        if not str(event.widget).startswith(str(self._parent_canvas)):
            return
        if sys.platform == "darwin":
            self.scroll_by(-event.delta * 8)
        elif sys.platform.startswith("win"):
            self.scroll_by(-event.delta / 2)
        else:
            self.scroll_by(-30 if event.num == 4 else 30)
    
    def scroll_by(self, pixels):
        """Scroll, stretching if it goes past either end.
        
        After you let go, a trackpad keeps sending smaller and smaller pushes (momentum).
        Those must not fight the spring back, or the page shakes.
        """
        limit = self._limit()
        if limit == 0 or not pixels:
            return  # everything fits
        
        now = time.perf_counter()
        direction = 1 if pixels > 0 else -1
        if now - self._last_push > 0.15 or direction != self._direction:
            # A new gesture
            self._peak = 0.0
            self._let_go = False
            self._pull = 0.0
        self._last_push = now
        self._direction = direction
        self._last_size = abs(pixels)
        self._peak = max(self._peak, self._last_size)
        
        if not self._moving:
            self._shown = self._target = min(max(self._parent_canvas.canvasy(0), 0), limit)
        
        wanted = self._target + pixels
        self._target = min(max(wanted, 0), limit)
        past = wanted - self._target
        if past and not self._let_go:
            room = 1 - abs(self._pull) / self.MAX_STRETCH
            pull = self._pull + past * self.RESISTANCE * room
            self._pull = min(max(pull, -self.MAX_STRETCH), self.MAX_STRETCH)
        
        if not self._moving:
            self._moving = True
            self._last_frame = now
            self.after(8, self._next_frame)
    
    def _next_frame(self):
        now = time.perf_counter()
        elapsed = min(now - self._last_frame, 0.05)
        self._last_frame = now
        
        # Let go once the pushes stop or fade
        if self._pull and (now - self._last_push > 0.06 or self._last_size < self._peak / 2):
            self._pull = 0.0
            self._let_go = True
        
        goal = self._target + self._pull
        softness = self.SPRING if self._let_go else self.GLIDE
        self._shown += (goal - self._shown) * (1 - math.exp(-elapsed / softness))
        
        if abs(goal - self._shown) < 0.5 and not self._pull:
            self._shown = goal
            self._moving = False
        else:
            self.after(8, self._next_frame)
        self._go_to(round(self._shown))


class DownloaderGUI:
    def __init__(self):
        # Set appearance mode and color theme
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        
        # Create main window/?'pp
        self.root = ctk.CTk()
        self.root.title(APP_NAME)
        # Fit smaller screens. Below this size the page scrolls.
        height = min(820, self.root.winfo_screenheight() - 120)
        self.root.geometry(f"700x{height}")
        self.root.minsize(480, 360)
        
        # Default download path
        self.download_path = os.path.join(os.path.expanduser("~"), "Downloads")
        
        # Current tab, and the download type last picked on each one
        self.mode = DEFAULT_MODE
        self.last_type = {name: mode["types"][0] for name, mode in MODES.items()}
        self.restore_settings()
        
        # The running yt-dlp, and whether Cancel was pressed
        self.process = None
        self.cancel_requested = threading.Event()
        
        self.downloading = False
        
        # The List tab: one dictionary per link, and the row that's downloading now
        self.jobs = []
        self.current_job = None
        self.editing_list = True  # False while the results are showing instead of the link box
        self.page_ready = False
        
        # Results of the last setup check
        self.setup_problems = None
        self.deno_missing = False
        self.offer_update = False
        self.ytdlp_version = None
        self.ffmpeg_found = None
        
        # Create UI elements
        self.create_widgets()
        
        # Check the setup once the window is up, in the background
        self.root.after(100, self.start_setup_check)
        
    def restore_settings(self):
        """Go back to the folder, tab and download types from last time"""
        settings = load_settings()
        folder = settings.get("folder")
        if isinstance(folder, str) and os.path.isdir(folder):
            self.download_path = folder
        if settings.get("tab") in MODES:
            self.mode = settings["tab"]
        types = settings.get("types")
        if isinstance(types, dict):
            # What the types were called before version 16
            old_names = {"Single Video": "Basic", "Best Quality": "Best"}
            for name, mode in MODES.items():
                picked = old_names.get(types.get(name), types.get(name))
                if picked in mode["types"]:
                    self.last_type[name] = picked
    
    def save_settings(self):
        """Remember the folder, tab and download types for next time"""
        self.last_type[self.mode] = self.download_type.get()
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump({"folder": self.download_path, "tab": self.mode,
                           "types": self.last_type}, f, indent=2)
        except OSError:
            pass  # not worth interrupting anyone over
    
    def start_setup_check(self):
        """Check yt-dlp, Deno and ffmpeg without freezing the window"""
        self.update_button("disabled", "Checking setup...")
        threading.Thread(target=self.run_setup_check, daemon=True).start()
    
    def run_setup_check(self):
        """Run the check at launch, then unlock the Download button"""
        try:
            self.check_setup(for_youtube=self.mode in ("YouTube", "List"))
        finally:
            self.update_button("normal", "Download")
    
    def get_ytdlp_version(self):
        """Return the yt-dlp version, or None if it isn't installed"""
        try:
            result = subprocess.run(['yt-dlp', '--version'],
                                  capture_output=True, text=True, timeout=30)
        except FileNotFoundError:
            return None
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "yt-dlp didn't start")
        return result.stdout.strip()
    
    def check_setup(self, allow_install=True, for_youtube=True):
        """Check everything a download needs and report what's missing.
        
        Runs at launch and before every download, whatever the type.
        Deno only matters for YouTube, so it's just a note for other sites.
        Returns True if yt-dlp works, since nothing can download without it.
        """
        problems = []
        offer_update = False
        ytdlp_works = False
        self.root.after(0, self.show_checking)
        
        # yt-dlp: installed and recent
        self.log_status("Checking yt-dlp...")
        try:
            version = self.get_ytdlp_version()
            if version is None and allow_install:
                self.log_status("yt-dlp not found. Installing...", "issue")
                self.update_button("disabled", "Installing yt-dlp...")
                self.install_ytdlp()
                version = self.get_ytdlp_version()
            
            if version is None:
                self.log_status("yt-dlp not found", "issue")
                problems.append("yt-dlp is missing")
                offer_update = True
            else:
                ytdlp_works = True
                self.ytdlp_version = version
                age = ytdlp_age_days(version)
                if age is not None and age > MAX_YTDLP_AGE_DAYS:
                    self.log_status(f"yt-dlp {version} is {age} days old. Downloads may fail.", "issue")
                    problems.append(f"yt-dlp is {age} days old")
                    offer_update = True
                else:
                    self.log_status(f"yt-dlp {version}", "good")
        except Exception as e:
            self.log_status(f"Could not check yt-dlp: {e}", "issue")
            problems.append("couldn't check yt-dlp")
            offer_update = True
        
        # Deno: yt-dlp needs it for YouTube
        self.log_status("Checking Deno...")
        deno_missing = shutil.which("deno") is None
        if not deno_missing:
            self.log_status("Deno found", "good")
        elif for_youtube:
            self.log_status("Deno not found. YouTube downloads may fail.", "issue")
            self.log_status("   To install: brew install deno", "issue")
            self.log_status("   Then restart this app.", "issue")
        else:
            self.log_status("Deno not found. That's fine, only YouTube needs it.")
        
        # ffmpeg: needed for MP3s and for joining video with audio
        self.log_status("Checking ffmpeg...")
        self.ffmpeg_found = self.check_ffmpeg()
        if self.ffmpeg_found:
            self.log_status("ffmpeg found", "good")
        else:
            self.log_status("ffmpeg not found. No MP3s, and video quality may be limited.", "issue")
            self.log_status("   To install: brew install ffmpeg", "issue")
            problems.append("ffmpeg is missing")
        
        self.root.after(0, self.show_setup_result, problems, deno_missing, offer_update)
        return ytdlp_works
    
    def show_checking(self):
        """Show that a check is running"""
        self.setup_label.configure(text="Checking setup...", text_color=STATUS_COLORS["info"])
    
    def show_setup_result(self, problems, deno_missing, offer_update):
        """Keep the results of a check and show them"""
        self.setup_problems = problems
        self.deno_missing = deno_missing
        self.offer_update = offer_update
        self.refresh_setup_label()
    
    def refresh_setup_label(self):
        """Update the setup line for the current tab, and show or hide the Update button"""
        if self.setup_problems is None:
            return  # first check hasn't finished
        
        problems = list(self.setup_problems)
        if self.deno_missing and self.mode in ("YouTube", "List"):
            problems.append("Deno is missing")
        
        if problems:
            self.setup_label.configure(text=", ".join(problems), text_color=STATUS_COLORS["issue"])
        else:
            self.setup_label.configure(text="Ready to download", text_color=STATUS_COLORS["good"])
        
        if self.offer_update:
            self.update_ytdlp_button.pack(side="left", padx=5)
        else:
            self.update_ytdlp_button.pack_forget()
        self.fit_main_page()
    
    def start_ytdlp_update(self):
        """Update yt-dlp in the background"""
        self.update_button("disabled", "Updating yt-dlp...")
        threading.Thread(target=self.update_ytdlp, daemon=True).start()
    
    def update_ytdlp(self):
        """Update yt-dlp, then check the setup again"""
        try:
            before = self.get_ytdlp_version()
        except Exception:
            before = None
        try:
            if self.install_ytdlp() and before and self.get_ytdlp_version() == before:
                self.log_status(f"The app is still using yt-dlp {before}, from:", "issue")
                self.log_status(f"   {shutil.which('yt-dlp')}", "issue")
                self.log_status("   If that's a Homebrew copy, run: brew upgrade yt-dlp", "issue")
            self.check_setup(allow_install=False, for_youtube=self.mode in ("YouTube", "List"))
        except Exception as e:
            self.log_status(f"Update check failed: {e}", "issue")
        finally:
            self.update_button("normal", "Download")
    
    def install_ytdlp(self):
        """Install or update yt-dlp using pip. Returns True if pip succeeded."""
        try:
            self.log_status("Getting the latest yt-dlp via pip...")
            subprocess.run([sys.executable, '-m', 'pip', 'install', '-U', 'yt-dlp[default]'],
                         check=True, capture_output=True, text=True)
            self.log_status("pip finished", "good")
            return True
        except Exception as e:
            detail = (getattr(e, "stderr", None) or str(e)).strip()
            self.log_status(f"Couldn't install yt-dlp:\n{detail}", "issue")
            self.show_error("Couldn't install yt-dlp. The reason is in the status log.\n\n"
                            "To install it yourself:\n"
                            'python3 -m pip install -U "yt-dlp[default]"')
            return False
        
    def create_widgets(self):
        # Title
        title_label = ctk.CTkLabel(
            self.root, 
            text=APP_NAME, 
            font=ctk.CTkFont(size=28, weight="bold")
        )
        title_label.pack(pady=(15, 10))
        
        # Help button in the top left corner. It turns into Back on the help page.
        self.help_button = ctk.CTkButton(
            self.root,
            text="Help",
            command=self.show_help,
            width=70,
            height=30,
            font=ctk.CTkFont(size=13),
            fg_color="gray40",
            hover_color="gray30"
        )
        self.help_button.place(x=15, y=15)
        
        # Tabs
        self.mode_tabs = ctk.CTkSegmentedButton(
            self.root,
            values=list(MODES),
            command=self.switch_mode,
            font=ctk.CTkFont(size=14, weight="bold"),
            width=420,
            height=34,
            dynamic_resizing=False
        )
        self.mode_tabs.pack(pady=(0, 2))
        self.mode_tabs.set(self.mode)
        
        self.mode_hint = ctk.CTkLabel(
            self.root,
            text=MODES[self.mode]["hint"],
            font=ctk.CTkFont(size=12),
            text_color="gray"
        )
        self.mode_hint.pack()
        
        # Main frame
        main_frame = BouncyFrame(self.root)
        main_frame.pack(pady=(5, 10), padx=40, fill="both", expand=True)
        self.main_frame = main_frame
        self.help_frame = None  # these are built the first time they're opened
        self.support_frame = None
        
        # Setup status, with an Update button that only shows when needed
        setup_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        setup_frame.pack(pady=5)
        
        self.setup_label = ctk.CTkLabel(
            setup_frame,
            text="Checking setup...",
            font=ctk.CTkFont(size=12),
            text_color=STATUS_COLORS["info"]
        )
        self.setup_label.pack(side="left", padx=5)
        
        self.update_ytdlp_button = ctk.CTkButton(
            setup_frame,
            text="Update yt-dlp",
            command=self.start_ytdlp_update,
            width=110,
            height=24,
            font=ctk.CTkFont(size=11)
        )
        
        # Download type selection
        type_label = ctk.CTkLabel(
            main_frame, 
            text="Select Download Type:", 
            font=ctk.CTkFont(size=14)
        )
        type_label.pack(pady=(10, 5))
        
        self.download_type = ctk.CTkOptionMenu(
            main_frame,
            values=MODES[self.mode]["types"],
            font=ctk.CTkFont(size=13),
            width=300,
            command=self.pick_type
        )
        self.download_type.pack(pady=5)
        self.download_type.set(self.last_type[self.mode])
        
        self.type_info_label = ctk.CTkLabel(
            main_frame,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="gray70"
        )
        self.type_info_label.pack()
        
        self.type_warning_label = ctk.CTkLabel(
            main_frame,
            text="",
            height=18,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=STATUS_COLORS["issue"]
        )
        self.type_warning_label.pack()
        self.show_type_info(self.download_type.get())
        
        # URL input
        self.url_label = ctk.CTkLabel(
            main_frame, 
            text="Enter URL:", 
            font=ctk.CTkFont(size=14)
        )
        self.url_label.pack(pady=(4, 5))
        
        self.url_entry = ctk.CTkEntry(
            main_frame, 
            placeholder_text=MODES[self.mode]["placeholder"],
            height=40,
            font=ctk.CTkFont(size=13)
        )
        self.url_entry.pack(pady=5, padx=40, fill="x")
        
        # The List tab swaps the URL box for this
        self.list_area = ctk.CTkFrame(main_frame, fg_color="transparent")
        self.list_text = ctk.CTkTextbox(self.list_area, height=120, wrap="none", border_width=2,
                                        font=ctk.CTkFont(size=13))
        self.list_text.pack(fill="x")
        self.list_text.bind("<MouseWheel>", lambda event: self.scroll_box(self.list_text, event))
        self.list_text.bind("<<Modified>>", self.count_links)
        self.list_count = ctk.CTkLabel(self.list_area, text="No links yet", height=20,
                                       font=ctk.CTkFont(size=12), text_color="gray70")
        self.edit_button = ctk.CTkButton(self.list_area, text="Edit Links", command=self.edit_list,
                                         font=ctk.CTkFont(size=12), width=100, height=28,
                                         fg_color="gray40", hover_color="gray30")
        
        # Output folder selection
        folder_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        folder_frame.pack(pady=15)
        
        self.folder_label = ctk.CTkLabel(
            folder_frame, 
            text=f"Save to: {self.download_path}",
            font=ctk.CTkFont(size=11),
            text_color="gray"
        )
        self.folder_label.pack(side="left", padx=5)
        
        folder_button = ctk.CTkButton(
            folder_frame,
            text="Change Folder",
            command=self.select_folder,
            width=120,
            height=28,
            font=ctk.CTkFont(size=11)
        )
        folder_button.pack(side="left", padx=5)
        
        # Download button
        self.download_button = ctk.CTkButton(
            main_frame,
            text="Download",
            command=self.start_download,
            font=ctk.CTkFont(size=16, weight="bold"),
            height=50,
            width=250,
            corner_radius=10
        )
        self.download_button.pack(pady=(10, 14))
        
        # Test Link, swapped for Cancel while something is downloading
        button_slot = ctk.CTkFrame(main_frame, fg_color="transparent")
        button_slot.pack(pady=5)
        
        self.cancel_button = ctk.CTkButton(
            button_slot,
            text="Cancel",
            command=self.cancel_download,
            font=ctk.CTkFont(size=12, weight="bold"),
            height=30,
            width=150,
            fg_color="#B23B3B",
            hover_color="#8F2F2F"
        )
        
        self.test_button = ctk.CTkButton(
            button_slot,
            text="Test Link",
            command=self.start_link_test,
            font=ctk.CTkFont(size=12),
            height=30,
            width=150,
            fg_color="gray40",
            hover_color="gray30"
        )
        self.test_button.pack(side="left")
        
        # Takes the place of Test Link on the List tab when something didn't finish
        self.retry_button = ctk.CTkButton(
            button_slot,
            text="Retry Unfinished",
            command=self.retry_list,
            font=ctk.CTkFont(size=12, weight="bold"),
            height=30,
            width=150
        )
        
        # Shows up beside Test Link after a download
        self.last_saved = None
        self.finder_button = ctk.CTkButton(
            button_slot,
            text="Show in Finder" if sys.platform == "darwin" else "Show in Folder",
            command=self.show_in_finder,
            font=ctk.CTkFont(size=12),
            height=30,
            width=150
        )
        
        # Progress bar
        self.progress_bar = ctk.CTkProgressBar(main_frame)
        self.progress_bar.pack(pady=10, padx=40, fill="x")
        self.progress_bar.set(0)
        
        # One row per link on the List tab
        self.rows_frame = ctk.CTkFrame(main_frame, fg_color="gray22", corner_radius=8)
        self.rows_frame.grid_columnconfigure(1, weight=1)
        
        # Status text box
        self.status_label = status_label = ctk.CTkLabel(
            main_frame, 
            text="Status:", 
            font=ctk.CTkFont(size=12)
        )
        status_label.pack(pady=(10, 5))
        
        self.status_text = ctk.CTkTextbox(
            main_frame, 
            height=150,  # the smallest it gets. It grows with the window.
            font=ctk.CTkFont(size=11)
        )
        self.status_text.pack(pady=5, padx=40, fill="both", expand=True)
        # Scrolling over the log moves the log, not the whole page
        self.status_text.bind("<MouseWheel>", lambda event: self.scroll_box(self.status_text, event))
        
        self.show_link_box()
        self.page_ready = True
        
        # Refit the page whenever the window is resized. CTkScrollableFrame has no
        # public way to do this, so it uses the canvas inside it.
        main_frame._parent_canvas.bind("<Configure>", self.fit_main_page, add="+")
        for kind, color in STATUS_COLORS.items():
            self.status_text.tag_config(kind, foreground=color)
        # Read-only, but clicking still lets you select and copy
        self.status_text.configure(state="disabled")
        self.status_text.bind("<Button-1>", lambda event: self.status_text.focus_set())
        
    def fit_main_page(self, event=None):
        """Fill the window when there's room, and scroll when there isn't"""
        if not self.page_ready:
            return  # still being built
        canvas = self.main_frame._parent_canvas
        scaling = ctk.ScalingTracker.get_widget_scaling(self.root)
        
        # Wrap text that would run past the edges
        width = canvas.winfo_width() / scaling
        for label, reserved in ((self.type_info_label, 30), (self.type_warning_label, 30),
                                (self.setup_label, 160), (self.folder_label, 170)):
            label.configure(wraplength=max(int(width - reserved), 100))
        for job in self.jobs:
            job["title_label"].configure(wraplength=max(int(width - 290), 100))
        self.main_frame.update_idletasks()
        
        needed = self.main_frame.winfo_reqheight()
        available = canvas.winfo_height()
        canvas.itemconfigure(self.main_frame._create_window_id, height=max(needed, available))
        if needed > available:
            self.main_frame._scrollbar.grid()
        else:
            self.main_frame._scrollbar.grid_remove()
            canvas.yview_moveto(0)
    
    def fit_help_page(self, event=None):
        """Wrap the help text to the width of the window"""
        scaling = ctk.ScalingTracker.get_widget_scaling(self.root)
        width = self.help_frame._parent_canvas.winfo_width() / scaling
        for label, reserved in self.help_labels:
            label.configure(wraplength=max(int(width - reserved), 100))
    
    @staticmethod
    def scroll_box(box, event):
        """Scroll a text box, unless it all fits, in which case scroll the page"""
        if box.yview() == (0.0, 1.0):
            return None
        step = -event.delta if sys.platform == "darwin" else -event.delta // 120
        box._textbox.yview_scroll(step, "units")
        return "break"
    
    def switch_mode(self, name):
        """Switch tabs: swap the dropdown options, hint and example URL"""
        self.show_download_page(name)
        if name == self.mode:
            return
        self.last_type[self.mode] = self.download_type.get()
        self.mode = name
        self.download_type.configure(values=MODES[name]["types"])
        self.download_type.set(self.last_type[name])
        self.show_type_info(self.last_type[name])
        self.url_entry.configure(placeholder_text=MODES[name]["placeholder"])
        self.show_link_box()
        self.show_cancel_button(self.downloading)
        self.refresh_setup_label()
        self.save_settings()
    
    def show_link_box(self):
        """Show the big box and the rows on the List tab, and the one-line box on the others"""
        self.url_entry.pack_forget()
        self.list_area.pack_forget()
        self.rows_frame.pack_forget()
        if self.mode == "List":
            self.list_area.pack(after=self.url_label, pady=5, padx=40, fill="x")
            for widget in (self.list_text, self.list_count, self.edit_button):
                widget.pack_forget()
            if self.editing_list:
                self.url_label.configure(text="Paste your links, one per line:")
                self.list_text.pack(fill="x")
                self.list_count.pack(pady=(4, 0))
            else:
                # Hide the box so the results fit on screen
                self.url_label.configure(
                    text=f"{len(self.jobs)} link{'' if len(self.jobs) == 1 else 's'} in this list")
                self.edit_button.pack()
                self.rows_frame.pack(before=self.status_label, pady=(5, 0), padx=40, fill="x")
        else:
            self.url_label.configure(text="Enter URL:")
            self.url_entry.pack(after=self.url_label, pady=5, padx=40, fill="x")
        self.root.after_idle(self.fit_main_page)
    
    def edit_list(self):
        """Go back to the link box"""
        self.editing_list = True
        self.show_link_box()
        self.show_cancel_button(self.downloading)
    
    def count_links(self, event=None):
        """Say how many links are in the box as it changes"""
        self.list_text.edit_modified(False)
        links, unusable = find_links(self.list_text.get("1.0", "end"))
        text = f"{len(links)} link{'' if len(links) == 1 else 's'}" if links else "No links yet"
        if unusable:
            text += f" ({unusable} line{' has' if unusable == 1 else 's have'} no link)"
        self.list_count.configure(text=text)
    
    def pick_type(self, download_type):
        """A download type was picked from the dropdown"""
        self.show_type_info(download_type)
        self.save_settings()
    
    def show_type_info(self, download_type):
        """Explain the picked download type under the dropdown"""
        info = TYPE_INFO[download_type]
        short = MODES[self.mode].get("short", {}).get(download_type, info["short"])
        self.type_info_label.configure(text=short)
        self.type_warning_label.configure(
            text=info.get("warning", ""),
            text_color=STATUS_COLORS[info.get("warning_color", "issue")]
        )
        self.root.after_idle(self.fit_main_page)
    
    def open_page(self, page, hint, back):
        """Show one page: the download, help or support page"""
        for frame in (self.main_frame, self.help_frame, self.support_frame):
            if frame is not None and frame is not page:
                frame.pack_forget()
        page.pack(pady=(5, 10), padx=40, fill="both", expand=True)
        self.mode_hint.configure(text=hint)
        if back is None:
            self.help_button.configure(text="Help", command=self.show_help)
        else:
            self.help_button.configure(text="Back", command=back)
            # No tab is highlighted here, so clicking any of them opens it
            self.mode_tabs.set("")
    
    def show_download_page(self, name):
        """Show the download page with the hint for a tab"""
        self.open_page(self.main_frame, MODES[name]["hint"], back=None)
    
    def go_back(self):
        """Back button on the help page: return to the tab that was open before"""
        self.mode_tabs.set(self.mode)
        self.show_download_page(self.mode)
    
    def show_help(self):
        if self.help_frame is None:
            self.build_help()
        self.open_page(self.help_frame, HELP_HINT, back=self.go_back)
    
    def show_support(self):
        if self.support_frame is None:
            self.build_support()
        self.update_details()
        self.open_page(self.support_frame, "Tell me what went wrong", back=self.show_help)
        self.support_text.focus_set()
    
    def build_help(self):
        """Build the help page from the text at the top of this file"""
        self.help_frame = BouncyFrame(self.root)
        self.help_labels = []  # (label, width taken up by everything beside it)
        self.help_frame._parent_canvas.bind("<Configure>", self.fit_help_page, add="+")
        
        def heading(text):
            ctk.CTkLabel(self.help_frame, text=text, anchor="w",
                         font=ctk.CTkFont(size=17, weight="bold")
                         ).pack(fill="x", padx=10, pady=(14, 4))
        
        def card():
            frame = ctk.CTkFrame(self.help_frame, fg_color="gray22", corner_radius=8)
            frame.pack(fill="x", padx=10, pady=4)
            return frame
        
        def text_line(parent, text, color="gray85", size=13, pady=0):
            label = ctk.CTkLabel(parent, text=text, anchor="w", justify="left", wraplength=530,
                                 font=ctk.CTkFont(size=size), text_color=color)
            label.pack(fill="x", padx=14, pady=pady)
            self.help_labels.append((label, 60))
        
        heading("What do the download types mean?")
        for name, info in TYPE_INFO.items():
            frame = card()
            top = ctk.CTkFrame(frame, fg_color="transparent")
            top.pack(fill="x", padx=14, pady=(10, 2))
            ctk.CTkLabel(top, text=name, font=ctk.CTkFont(size=15, weight="bold")).pack(side="left")
            ctk.CTkLabel(top, text=info["get"], font=ctk.CTkFont(size=12),
                         text_color=STATUS_COLORS["good"]).pack(side="right")
            text_line(frame, info["details"])
            text_line(frame, "Tip: " + info["tip"], color="gray65", size=12, pady=(2, 0))
            tabs = [tab for tab, mode in MODES.items() if name in mode["types"]]
            text_line(frame, "Found on: " + ", ".join(tabs), color="gray65", size=12, pady=(0, 8))
        
        def cell(frame, text, row, column, color="gray85", bold=False, width=0, wrap=None):
            label = ctk.CTkLabel(frame, text=text, anchor="w", justify="left", width=width, height=20,
                                 font=ctk.CTkFont(size=13, weight="bold" if bold else "normal"),
                                 text_color=color)
            label.grid(row=row, column=column, sticky="nw", padx=(14 if column == 0 else 0, 8), pady=5)
            if wrap:
                self.help_labels.append((label, wrap))
        
        def rows(items):
            frame = card()
            frame.grid_columnconfigure(1, weight=1)
            for row, (name, text, color) in enumerate(items):
                cell(frame, name, row, 0, color=color, bold=True, width=150)
                cell(frame, text, row, 1, wrap=215)
        
        heading("What file types will I get?")
        table = card()
        table.grid_columnconfigure(2, weight=1)
        for column, title in enumerate(("Download type", "Usually", "Can also be")):
            cell(table, title, 0, column, color="gray65")
        for row, (name, usual, other) in enumerate(FILE_TYPES, start=1):
            cell(table, name, row, 0, color="white", bold=True, width=125)
            cell(table, usual, row, 1, color=STATUS_COLORS["good"], bold=True, width=70)
            cell(table, other, row, 2, wrap=270)
        text_line(self.help_frame, FILE_TYPES_NOTE, color="gray65", size=12, pady=(2, 0))
        
        heading("What opens each file type?")
        rows([(name, text, "white") for name, text in FILE_PLAYERS])
        
        for title, items in HELP_SECTIONS:
            heading(title)
            rows([(name, text, "white") for name, text in items])
        
        heading("What is the Status box?")
        rows([(name, text, "white") for name, text in STATUS_HELP])
        
        heading("What do the status colors mean?")
        rows([(name, text, STATUS_COLORS[kind]) for kind, name, text in COLOR_HELP])
        
        heading("Still stuck?")
        frame = card()
        text_line(frame, "Write a report about what went wrong.", pady=(10, 0))
        ctk.CTkButton(frame, text="Get Support", command=self.show_support, width=150, height=32,
                      font=ctk.CTkFont(size=13, weight="bold")
                      ).pack(anchor="w", padx=14, pady=(8, 12))
    
    def build_support(self):
        """Build the page for writing a support report"""
        page = self.support_frame = BouncyFrame(self.root)
        labels = []
        
        def line(text, size=13, color="gray85", bold=False, pady=(0, 4)):
            label = ctk.CTkLabel(page, text=text, anchor="w", justify="left", text_color=color,
                                 font=ctk.CTkFont(size=size, weight="bold" if bold else "normal"))
            label.pack(fill="x", padx=14, pady=pady)
            labels.append(label)
        
        line("What happened?", size=17, bold=True, color="white", pady=(14, 2))
        line("Say what you were trying to do and what went wrong.")
        self.support_text = ctk.CTkTextbox(page, height=150, wrap="word", border_width=2,
                                           font=ctk.CTkFont(size=13))
        self.support_text.pack(fill="x", padx=14, pady=(2, 10))
        
        self.include_details = ctk.CTkCheckBox(
            page, text="Include the technical details below", font=ctk.CTkFont(size=13))
        self.include_details.select()
        self.include_details.pack(anchor="w", padx=14, pady=(4, 6))
        self.details_text = ctk.CTkTextbox(page, height=150, font=ctk.CTkFont(size=11),
                                           text_color="gray70", state="disabled")
        self.details_text.pack(fill="x", padx=14)
        for box in (self.support_text, self.details_text):
            box.bind("<MouseWheel>", lambda event, box=box: self.scroll_box(box, event))
        
        line("Reports are posted on GitHub, where anyone can read them. The details include the "
             "link you tried, so uncheck the box if that's private.",
             color=STATUS_COLORS["caution"], size=12, pady=(10, 2))
        line("You need a free GitHub account. Nothing is posted until you press the submit "
             "button on GitHub.", color="gray65", size=12, pady=(0, 8))
        
        buttons = ctk.CTkFrame(page, fg_color="transparent")
        buttons.pack(anchor="w", padx=14, pady=(2, 14))
        ctk.CTkButton(buttons, text="Continue on GitHub", command=self.send_report, width=180,
                      height=36, font=ctk.CTkFont(size=13, weight="bold")).pack(side="left")
        self.copy_button = ctk.CTkButton(
            buttons, text="Copy Report", command=self.copy_report, width=120, height=36,
            font=ctk.CTkFont(size=13), fg_color="gray40", hover_color="gray30")
        self.copy_button.pack(side="left", padx=(10, 0))
        
        def fit(event=None):
            scaling = ctk.ScalingTracker.get_widget_scaling(self.root)
            for label in labels:
                label.configure(wraplength=max(int(page._parent_canvas.winfo_width() / scaling - 40), 100))
        page._parent_canvas.bind("<Configure>", fit, add="+")
    
    def update_details(self):
        """Show exactly what the technical details will say"""
        self.details_text.configure(state="normal")
        self.details_text.delete("1.0", "end")
        self.details_text.insert("1.0", self.technical_details())
        self.details_text.configure(state="disabled")
    
    def written_report(self):
        """What the person wrote, or None (with a reminder) if they haven't yet"""
        message = self.support_text.get("1.0", "end").strip()
        if not message:
            messagebox.showwarning("Nothing written yet", "Please say what went wrong first.")
            return None
        return message
    
    def details_wanted(self):
        return self.details_text.get("1.0", "end").strip() if self.include_details.get() else ""
    
    @staticmethod
    def format_report(message, details):
        return f"{message}\n\n### Technical details\n```\n{details}\n```" if details else message
    
    @classmethod
    def report_link(cls, message, details):
        """A link to a new GitHub issue with the report filled in, cut to a safe length"""
        title = message.splitlines()[0]
        title = title if len(title) <= 70 else title[:67].rstrip() + "..."
        
        def link(message, details):
            return (f"{GITHUB_REPO}/issues/new?title={quote(title, safe='')}"
                    f"&body={quote(cls.format_report(message, details), safe='')}")
        
        # Drop the oldest log lines first. The error is usually at the end.
        head, _, log = details.partition("Status box:\n")
        lines = log.splitlines()
        while lines and len(link(message, details)) > MAX_REPORT_LINK:
            lines.pop(0)
            details = head + "Status box (end only):\n" + "\n".join(lines)
        if len(link(message, details)) > MAX_REPORT_LINK:
            details = ""
        while len(link(message, details)) > MAX_REPORT_LINK:
            message = message[:int(len(message) * 0.9)].rstrip() + "..."
        return link(message, details)
    
    def send_report(self):
        """Open GitHub with the report filled in"""
        message = self.written_report()
        if message:
            webbrowser.open(self.report_link(message, self.details_wanted()))
    
    def copy_report(self):
        """Copy the report, for anyone without a GitHub account"""
        message = self.written_report()
        if message:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.format_report(message, self.details_wanted()))
            self.copy_button.configure(text="Copied")
            self.root.after(2000, lambda: self.copy_button.configure(text="Copy Report"))
    
    def technical_details(self):
        """Everything needed to work out what went wrong, as text"""
        def found(value):
            return "not checked yet" if value is None else "found" if value else "missing"
        
        mac = platform.mac_ver()[0]
        # Progress lines are just noise here
        log = [line for line in self.status_text.get("1.0", "end").strip().splitlines()
               if not ("[download]" in line and "% of" in line)]
        report = "\n".join([
            f"{APP_NAME} {APP_VERSION}",
            f"System: {'macOS ' + mac if mac else platform.platform()} ({platform.machine()})",
            f"Python {platform.python_version()}, Tk {self.root.tk.call('info', 'patchlevel')}, "
            f"customtkinter {ctk.__version__}",
            f"yt-dlp: {self.ytdlp_version or 'not found'}",
            f"Deno: {found(shutil.which('deno') is not None)}",
            f"ffmpeg: {found(self.ffmpeg_found)}",
            f"Tab: {self.mode}, type: {self.download_type.get()}",
            "",
            "Status box:",
            *(log[-150:] or ["(empty)"]),
        ])
        # Leave the person's name out of folder paths
        return report.replace(os.path.expanduser("~"), "~")
    
    def select_folder(self):
        """Open folder selection dialog"""
        folder = filedialog.askdirectory(initialdir=self.download_path)
        if folder:
            self.download_path = folder
            self.folder_label.configure(text=f"Save to: {self.download_path}")
            self.fit_main_page()
            self.save_settings()
            self.log_status(f"Output folder changed to: {self.download_path}")
    
    def log_status(self, message, kind="info"):
        """Add message to status text box (thread-safe). kind is a STATUS_COLORS key."""
        self.root.after(0, self._log_status_ui, message, kind)
    
    def _log_status_ui(self, message, kind):
        """Internal method to update UI from main thread"""
        self.status_text.configure(state="normal")
        self.status_text.insert("end", message + "\n", kind)
        self.status_text.configure(state="disabled")
        self.status_text.see("end")
    
    def clear_status(self):
        """Clear status text box"""
        self.status_text.configure(state="normal")
        self.status_text.delete("1.0", "end")
        self.status_text.configure(state="disabled")
    
    def update_progress(self, value):
        """Update progress bar (thread-safe). On a list, the bar covers the whole list."""
        job = self.current_job
        if job:
            self.set_job(job, "Downloading", f"{value:.0%}")
            value = (job["position"] + value) / job["out_of"]
        self.root.after(0, self.progress_bar.set, value)
    
    def update_button(self, state, text):
        """Update download button (thread-safe)"""
        def apply():
            self.download_button.configure(state=state, text=text)
            # Never update yt-dlp while it's in use
            self.update_ytdlp_button.configure(state=state)
            self.test_button.configure(state=state)
            self.retry_button.configure(state=state)
        self.root.after(0, apply)
    
    def show_success(self, message):
        """Show success message (thread-safe)"""
        self.root.after(0, lambda: messagebox.showinfo("Success", message))
    
    def show_error(self, message):
        """Show error message (thread-safe)"""
        self.root.after(0, lambda: messagebox.showerror("Download Error", message))
    
    def start_link_test(self):
        """Test the link in the background"""
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Invalid Input", "Please enter a URL to test!")
            return
        self.update_button("disabled", "Testing link...")
        self.clear_status()
        threading.Thread(target=self.test_link, args=(url,), daemon=True).start()
    
    def test_link(self, url):
        """See if yt-dlp can read a link, without downloading it"""
        self.log_status(f"Testing: {url}")
        try:
            # --playlist-items 1 keeps playlists and albums quick
            result = subprocess.run(
                ['yt-dlp', '--dump-json', '--no-playlist', '--playlist-items', '1', url],
                capture_output=True, text=True, timeout=60)
            
            if result.returncode == 0 and result.stdout.strip():
                info = json.loads(result.stdout.splitlines()[0])
                self.log_status("This link works", "good")
                self.log_status(f"Site: {info.get('extractor_key', 'N/A')}")
                self.log_status(f"Title: {info.get('title', 'N/A')}")
                if info.get('duration'):
                    minutes, seconds = divmod(int(info['duration']), 60)
                    self.log_status(f"Length: {minutes}:{seconds:02d}")
            else:
                errors = [l for l in result.stderr.splitlines() if l.startswith('ERROR:')]
                self.log_status("This link didn't work", "issue")
                self.log_status(self.explain_error(errors) if errors
                                else "yt-dlp found nothing to download there.", "issue")
        except subprocess.TimeoutExpired:
            self.log_status("The test took over a minute, so it was stopped.", "issue")
        except FileNotFoundError:
            self.log_status("yt-dlp not found. Restart the app to install it.", "issue")
        except Exception as e:
            self.log_status(f"Test failed: {e}", "issue")
        finally:
            self.update_button("normal", "Download")
    
    def show_cancel_button(self, downloading):
        """Show Cancel during a download, and the other buttons the rest of the time"""
        if downloading != self.downloading:
            self.cancel_button.configure(state="normal", text="Cancel")
            self.edit_button.configure(state="disabled" if downloading else "normal")
        self.downloading = downloading
        
        for button in (self.cancel_button, self.test_button, self.retry_button, self.finder_button):
            button.pack_forget()
        if downloading:
            self.cancel_button.pack()
            return
        if self.mode != "List":
            self.test_button.pack(side="left", padx=5)
        elif self.unfinished_jobs() and not self.editing_list:
            self.retry_button.pack(side="left", padx=5)
        if self.last_saved:
            self.finder_button.pack(side="left", padx=5)
    
    def show_in_finder(self):
        """Open the folder with the last download selected"""
        path = self.last_saved
        folder = os.path.dirname(path) if not os.path.isdir(path) else path
        if sys.platform == "darwin":
            # -R selects the file. If it was moved since, just open the folder.
            subprocess.Popen(["open", "-R", path] if os.path.isfile(path) else ["open", folder])
        elif sys.platform.startswith("win"):
            os.startfile(folder)
        else:
            subprocess.Popen(["xdg-open", folder])
    
    def cancel_download(self):
        """Cancel button: stop the current download"""
        self.cancel_requested.set()
        self.cancel_button.configure(state="disabled", text="Cancelling...")
        self.log_status("\nCancelling...")
        threading.Thread(target=self.stop_process, daemon=True).start()
    
    def stop_process(self):
        """Stop yt-dlp and anything it started, like ffmpeg. Asks nicely first."""
        process = self.process
        if process is None:
            return
        for sig, wait in ((signal.SIGINT, 3), (signal.SIGTERM, 3), (signal.SIGKILL, 3)):
            try:
                os.killpg(process.pid, sig)
                process.wait(timeout=wait)
                return
            except (ProcessLookupError, PermissionError):
                return  # already finished
            except subprocess.TimeoutExpired:
                continue
    
    def check_ffmpeg(self):
        """Check if ffmpeg is installed"""
        try:
            subprocess.run(['ffmpeg', '-version'], 
                         capture_output=True, timeout=5)
            return True
        except:
            return False
    
    def start_download(self):
        """Start download in separate thread"""
        if self.mode == "List":
            self.start_list()
            return
        url = self.url_entry.get().strip()
        
        if not url:
            messagebox.showwarning("Invalid Input", "Please enter a URL!")
            return
        
        # Disable download button during download
        self.update_button("disabled", "Checking setup...")
        self.progress_bar.set(0)
        self.clear_status()
        
        self.cancel_requested.clear()
        self.last_saved = None
        self.show_cancel_button(True)
        
        # Read the tab and type now, so switching tabs mid-download changes nothing
        for_youtube = self.mode == "YouTube" or is_youtube_url(url)
        
        # Start download in separate thread to prevent UI freezing
        download_thread = threading.Thread(target=self.download,
                                           args=(url, self.download_type.get(), for_youtube,
                                                 self.mode == "Audio"), daemon=True)
        download_thread.start()
    
    def run_ytdlp_command(self, url, options, hidden_options=()):
        """Run yt-dlp command and capture output. hidden_options aren't shown in the log."""
        cmd = ['yt-dlp'] + options + list(hidden_options) + [url]
        self.already_have = 0
        self.last_errors = []  # ERROR lines from this run only
        
        self.log_status(f"Command: yt-dlp {' '.join(options)}\n")
        
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,  # one stream, so neither pipe can fill up and hang
                text=True,
                bufsize=1,
                universal_newlines=True,
                start_new_session=True  # so Cancel can stop yt-dlp and its helpers together
            )
            self.process = process
            if self.cancel_requested.is_set():
                self.stop_process()  # cancelled just before it started
            
            # Read output line by line
            while True:
                output = process.stdout.readline()
                if output == '' and process.poll() is not None:
                    break
                if output and not self.cancel_requested.is_set():
                    line = output.strip()
                    if line.startswith("[info] Writing '%("):
                        continue  # our own bookkeeping, see run_and_name_files()
                    is_error = line.startswith('ERROR:')
                    self.log_status(line, "issue" if is_error else "info")
                    if is_error:
                        self.last_errors.append(line)
                    
                    if 'has already been' in line and ('recorded in' in line or 'downloaded' in line):
                        self.already_have += 1
                    
                    # Update progress based on yt-dlp output
                    if '[download]' in line and '%' in line:
                        try:
                            # Extract percentage
                            percent_str = line.split('%')[0].split()[-1]
                            percent = float(percent_str) / 100
                            self.update_progress(percent)
                        except:
                            pass
            
            returncode = process.wait()
            
            if returncode == 0:
                self.update_progress(1.0)
                return True
            elif self.cancel_requested.is_set():
                return False
            else:
                self.log_status(f"\nyt-dlp exited with code {returncode}", "issue")
                return False
                
        except FileNotFoundError:
            self.log_status("yt-dlp not found! Installing now...", "issue")
            self.install_ytdlp()
            return False
        except Exception as e:
            self.log_status(f"Error running yt-dlp: {e}", "issue")
            import traceback
            self.log_status(traceback.format_exc(), "issue")
            return False
        finally:
            self.process = None
    
    @staticmethod
    def explain_error(errors):
        """Turn yt-dlp's own ERROR lines into a popup message"""
        if not errors:
            return "Download failed. Check the status log for details."
        detail = "\n".join(errors[-3:])
        text = detail.lower()
        
        if "confirm your age" in text or "age-restricted" in text:
            hint = "The site has age-restricted this, so it needs a signed-in account."
        elif "http error 404" in text:
            hint = "That page doesn't exist. Check the link."
        elif "unsupported url" in text:
            hint = "yt-dlp doesn't support this link. Make sure it goes to the video or track itself."
        elif "drm" in text:
            hint = "This is copy-protected (DRM), so it can't be downloaded."
        elif "not a bot" in text:
            hint = "The site is limiting requests from your connection. This isn't an age restriction. Wait a while and try again."
        elif "not available" in text and "format" in text or "no video formats" in text or "403" in text:
            hint = "yt-dlp couldn't get a usable format. Update yt-dlp. For YouTube, also check that Deno is installed."
        elif "unavailable" in text or "not available" in text or "private video" in text:
            hint = "The video is private, deleted or blocked in your region."
        elif "--cookies" in text or "login required" in text or "log in" in text:
            hint = "This needs a signed-in account, which the app doesn't support yet."
        else:
            hint = UNKNOWN_ERROR
        return f"{hint}\n\n{detail}"
    
    def ask(self, title, question):
        """Ask a yes/no question from a background thread and wait for the answer"""
        answers = []
        answered = threading.Event()
        
        def show():
            try:
                answers.append(messagebox.askyesno(title, question))
            finally:
                answered.set()
        
        self.root.after(0, show)
        answered.wait()
        return bool(answers and answers[0])
    
    def list_videos(self, url, playlist_option):
        """List a playlist or channel without downloading it.
        
        Returns {id: length in seconds, or None if unknown}. Empty if it failed.
        """
        self.last_errors = []
        videos = {}
        try:
            process = subprocess.Popen(
                ['yt-dlp', '--flat-playlist', playlist_option, '--print',
                 'VIDEO\t%(ie_key,extractor_key)s\t%(id)s\t%(duration)s', url],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                start_new_session=True)
            self.process = process
            if self.cancel_requested.is_set():
                self.stop_process()
            
            for line in process.stdout:
                line = line.strip()
                if line.startswith("VIDEO\t"):
                    _, site, video_id, length = line.split("\t")
                    try:
                        length = float(length)
                    except ValueError:
                        length = None
                    videos[f"{site.lower()} {video_id}"] = length
                elif line.startswith("ERROR:") and not self.cancel_requested.is_set():
                    self.last_errors.append(line)
                    self.log_status(line, "issue")
            process.wait()
        finally:
            self.process = None
        return videos
    
    def confirm_size(self, url, download_type, playlist_option):
        """Count the videos in a playlist or channel and ask before downloading them.
        
        Returns True to go ahead.
        """
        name = download_type.lower()
        self.update_button("disabled", "Counting videos...")
        self.log_status(f"Counting the videos in this {name}. Big ones can take a minute...")
        videos = self.list_videos(url, playlist_option)
        
        if self.cancel_requested.is_set():
            self.log_status("\nDownload cancelled.")
            return False
        if not videos:
            self.log_status(f"\nCouldn't find any videos in this {name}.", "issue")
            self.show_error(self.explain_error(self.last_errors) if self.last_errors
                            else f"There are no videos at that link. Check that it goes to a {name}.")
            return False
        
        total = len(videos)
        new = [v for v in videos if v not in known_ids(load_history(), "video", self.download_path)]
        self.log_status(f"{total:,} video{'' if total == 1 else 's'} found", "good")
        if not new:
            self.last_saved = self.download_path
            self.log_status("\nNothing new to download. You already have all of them.", "good")
            self.show_success("You already have " + ("this video." if total == 1
                                                     else f"all {total:,} of these videos."))
            return False
        if len(new) == 1:
            return True  # nothing massive about one video
        
        lengths = [videos[v] for v in new]
        length = describe_length(sum(l for l in lengths if l), all(l is not None for l in lengths))
        if len(new) == total:
            question = f"This {name} has {total:,} videos"
            question += f", {length} in total.\n\n" if length else ".\n\n"
            question += "Download all of them?"
        else:
            question = f"This {name} has {total:,} videos. You already have {total - len(new):,}.\n\n"
            question += f"Download the other {len(new):,}" + (f" ({length})?" if length else "?")
        
        if self.ask(f"Download {download_type}", question):
            return True
        self.log_status("\nDownload cancelled.")
        return False
    
    def run_and_name_files(self, url, options, kind):
        """Run yt-dlp, skipping repeats, then tidy the filenames.
        
        kind is "video", "quick", "best", "audio" or "original audio". Each is remembered
        separately, so having the MP3 doesn't block the video.
        Returns (success, list of saved files).
        """
        history = load_history()
        
        # Unfinished files stay in a hidden folder that's deleted at the end, so cancelling
        # doesn't leave pieces behind. It's inside the download folder so moves are instant.
        with tempfile.TemporaryDirectory(prefix=".media_downloader_", dir=self.download_path,
                                         ignore_cleanup_errors=True) as work:
            # Tell yt-dlp what this folder already has
            archive = os.path.join(work, "archive.txt")
            with open(archive, "w", encoding="utf-8") as f:
                for known in known_ids(history, kind, self.download_path):
                    f.write(known + "\n")
            
            # yt-dlp writes one line here for each finished file
            finished = os.path.join(work, "finished.txt")
            template = FILENAME_TEMPLATE.replace("%(id)s", "%(id)s" + VERSION_LABELS.get(kind, ""))
            success = self.run_ytdlp_command(url, options, [
                '-o', template,
                '-P', f'temp:{work}',
                '--download-archive', archive,
                '--print-to-file', 'after_move:%(.{extractor_key,id,filepath})j', finished,
            ])
            
            saved = []
            if os.path.exists(finished):
                with open(finished, encoding="utf-8") as f:
                    for line in f:
                        item = json.loads(line)
                        if not os.path.exists(item["filepath"]):
                            continue
                        path = tidy_filename(item["filepath"])
                        saved.append(path)
                        # Plain file links ("Generic") don't have real IDs to go by
                        if item["extractor_key"] != "Generic":
                            history[path] = {
                                "id": f"{item['extractor_key'].lower()} {item['id']}",
                                "kind": kind,
                            }
        
        if saved:
            try:
                save_history(history)
            except OSError as e:
                self.log_status(f"Couldn't save the download history: {e}", "issue")
        return success, saved
    
    def save_thumbnail(self, url, options):
        """Download a video's thumbnail. Returns (success, list of saved files)."""
        with tempfile.TemporaryDirectory(prefix=".media_downloader_", dir=self.download_path,
                                         ignore_cleanup_errors=True) as work:
            success = self.run_ytdlp_command(url, options, ['-P', work])
            if self.cancel_requested.is_set():
                return False, []
            saved = []
            for name in sorted(os.listdir(work)):
                picture = tidy_filename(os.path.join(work, name))
                # Use the short name, or the one with the ID if a different picture has it
                for final_name in (os.path.basename(picture), name):
                    final = os.path.join(self.download_path, final_name)
                    if not os.path.exists(final):
                        os.rename(picture, final)
                        saved.append(final)
                        break
                    if filecmp.cmp(picture, final, shallow=False):
                        self.already_have += 1
                        break
        return success, saved
    
    def fetch(self, url, download_type, audio_tab, playlist_option):
        """Download one link as the given type. Returns (success, list of saved files)."""
        # Common options
        base_options = [
            '-P', self.download_path,
            '--no-mtime',  # Don't use Last-modified header
            playlist_option,
        ]
        
        # The setup check just looked for ffmpeg
        video_format = VIDEO_FORMAT if self.ffmpeg_found else NO_FFMPEG_FORMAT
        best_format = 'bestvideo+bestaudio/best' if self.ffmpeg_found else NO_FFMPEG_FORMAT
        quick_audio = download_type == "Quick" and audio_tab
        if (not self.ffmpeg_found and not quick_audio
                and download_type not in ("Audio Only", "Thumbnail")):
            self.log_status("No ffmpeg, so this will be lower quality. "
                            "For full quality: brew install ffmpeg", "issue")
        
        if download_type == "Basic":
            options = base_options + [
                '-f', video_format,
                '-S', BASIC_QUALITY,
            ]
            self.log_status("Downloading video (up to 1080p)...")
        
        elif quick_audio:
            options = base_options + [
                '-f', ORIGINAL_AUDIO,
                '-N', QUICK_CONNECTIONS,
            ]
            self.log_status("Quick download: original audio...")
        
        elif download_type == "Quick":
            options = base_options + [
                '-f', video_format,
                '-S', QUICK_QUALITY,
                '-N', QUICK_CONNECTIONS,
            ]
            self.log_status("Quick download: video (up to 720p)...")
        
        elif download_type == "Thumbnail":
            options = [
                '-o', FILENAME_TEMPLATE,
                '-o', 'pl_thumbnail:',  # only the video's picture, not the playlist's
                playlist_option,
                '--playlist-items', '1',
                '--skip-download',
                '--ignore-no-formats-error',
                '--write-thumbnail',
            ]
            if self.ffmpeg_found:
                options += ['--convert-thumbnails', 'jpg']
            self.log_status("Downloading thumbnail...")
        
        elif download_type == "Playlist":
            options = base_options + [
                '-f', video_format,
                '-S', BASIC_QUALITY,
            ]
            self.log_status("Downloading playlist...")
        
        elif download_type == "Channel":
            options = base_options + [
                '-f', video_format,
                '-S', BASIC_QUALITY,
            ]
            self.log_status("Downloading channel videos...")
        
        elif download_type == "Audio Only":
            if self.ffmpeg_found:
                options = base_options + [
                    '-x',  # Extract audio
                    '--audio-format', 'mp3',  # Convert to mp3
                    '--audio-quality', '0',  # Best quality
                ] + SONG_DETAILS
                self.log_status("Downloading audio (will convert to MP3)...")
            else:
                options = base_options + [
                    '-f', 'bestaudio/best',  # Just download best audio (no conversion)
                ]
                self.log_status("Downloading audio (no ffmpeg - saving as original format)...")
                self.log_status("Install ffmpeg to get MP3 conversion: brew install ffmpeg", "issue")
        
        elif download_type == "Best":
            options = base_options + [
                '-f', best_format,  # Best video + best audio
                '--merge-output-format', 'mp4',  # Merge into mp4
            ]
            self.log_status("Downloading best quality...")
        
        # Run download
        kind = {"Audio Only": "audio", "Best": "best", "Quick": "quick"}.get(download_type, "video")
        if quick_audio:
            kind = "original audio"
        art = COVER_ART if download_type == "Audio Only" and self.ffmpeg_found else []
        if download_type == "Thumbnail":
            success, saved = self.save_thumbnail(url, options)
        else:
            success, saved = self.run_and_name_files(url, options + art, kind)
        if art and any("ostprocessing" in error for error in self.last_errors):
            # Don't lose a song over a broken picture
            self.log_status("\nTrying again without the cover art...")
            success, more = self.run_and_name_files(url, options, kind)
            saved += more
        return success, saved
    
    def start_list(self):
        """Start downloading everything in the List tab's box"""
        links, unusable = find_links(self.list_text.get("1.0", "end"))
        if not links:
            messagebox.showwarning("No links", "Paste at least one link first, one per line.")
            return
        
        for child in self.rows_frame.winfo_children():
            child.destroy()
        self.jobs = [self.add_row(number, link) for number, link in enumerate(links)]
        self.editing_list = False
        self.show_link_box()
        self.run_jobs(self.jobs)
        if unusable:
            self.log_status(f"Skipped {unusable} line{'' if unusable == 1 else 's'} with no link")
    
    def add_row(self, number, link):
        """Add a row for one link and return its job"""
        ctk.CTkLabel(self.rows_frame, text=f"{number + 1}", width=24, height=20, anchor="e",
                     font=ctk.CTkFont(size=12), text_color="gray60"
                     ).grid(row=number, column=0, sticky="ne", padx=(10, 8), pady=4)
        title = ctk.CTkLabel(self.rows_frame, height=20, anchor="w", justify="left",
                             text=shorten(re.sub(r"^https?://(www\.)?", "", link)),
                             font=ctk.CTkFont(size=12), text_color="gray85")
        title.grid(row=number, column=1, sticky="nw", pady=4)
        status = ctk.CTkLabel(self.rows_frame, text="Waiting", width=130, height=20, anchor="e",
                              font=ctk.CTkFont(size=12, weight="bold"), text_color="gray60")
        status.grid(row=number, column=2, sticky="ne", padx=(8, 12), pady=4)
        return {"link": link, "state": "Waiting", "title_label": title, "status_label": status}
    
    def set_job(self, job, state, note="", title=None):
        """Update one row (thread-safe)"""
        job["state"] = state
        color = {"Done": STATUS_COLORS["good"], "Already have it": STATUS_COLORS["good"],
                 "Failed": STATUS_COLORS["issue"], "Skipped": STATUS_COLORS["caution"],
                 "Downloading": STATUS_COLORS["info"]}.get(state, "gray60")
        
        def apply():
            job["status_label"].configure(text=f"{state} {note}".strip(), text_color=color)
            if title is not None:
                job["title_label"].configure(text=title)
                self.fit_main_page()  # the text may wrap differently now
        self.root.after(0, apply)
    
    def unfinished_jobs(self):
        return [job for job in self.jobs if job["state"] in ("Failed", "Cancelled")]
    
    def retry_list(self):
        """Try the links that failed or were cancelled again"""
        self.run_jobs(self.unfinished_jobs())
    
    def run_jobs(self, jobs):
        """Download some of the list in the background"""
        self.update_button("disabled", "Checking setup...")
        self.progress_bar.set(0)
        self.clear_status()
        self.cancel_requested.clear()
        self.last_saved = None
        for job in jobs:
            self.set_job(job, "Waiting", title=shorten(re.sub(r"^https?://(www\.)?", "", job["link"])))
        self.show_cancel_button(True)
        threading.Thread(target=self.download_list, args=(list(jobs), self.download_type.get()),
                         daemon=True).start()
    
    def download_list(self, jobs, download_type):
        """Download links one after another. One failing doesn't stop the rest."""
        saved_files = 0
        try:
            if not self.check_setup(for_youtube=any(is_youtube_url(job["link"]) for job in jobs)):
                self.log_status("\nDownload stopped: yt-dlp isn't working.", "issue")
                for job in jobs:
                    self.set_job(job, "Failed")
                self.show_error("yt-dlp isn't working, so nothing can download yet.\n\n"
                                "The status log shows what went wrong.")
                return
            
            for position, job in enumerate(jobs):
                if self.cancel_requested.is_set():
                    break
                self.update_button("disabled", f"Downloading {position + 1} of {len(jobs)}...")
                self.log_status(f"\nLink {position + 1} of {len(jobs)}: {job['link']}")
                saved_files += self.download_job(job, position, len(jobs), download_type)
            
            for job in jobs:
                if job["state"] in ("Waiting", "Downloading"):
                    self.set_job(job, "Cancelled")
            self.finish_list(jobs, saved_files)
        except Exception as e:
            self.log_status(f"\nError: {e}", "issue")
            for job in jobs:
                if job["state"] in ("Waiting", "Downloading"):
                    self.set_job(job, "Failed")
            self.show_error(f"An error occurred:\n{e}")
        finally:
            self.current_job = None
            self.update_button("normal", "Download")
            self.root.after(0, self.show_cancel_button, False)
    
    def download_job(self, job, position, out_of, download_type):
        """Download one link from the list. Returns how many files it saved."""
        link = job["link"]
        if is_youtube_collection(link):
            self.log_status("Skipped: it's a whole playlist or channel", "caution")
            self.set_job(job, "Skipped", title=f"{shorten(link)}\nPlaylists and channels go on the YouTube tab")
            return 0
        
        job["position"], job["out_of"] = position, out_of
        self.current_job = job
        self.set_job(job, "Downloading")
        try:
            success, saved = self.fetch(link, download_type, False, "--no-playlist")
            reason = self.short_reason(self.last_errors)
        except Exception as e:
            success, saved, reason = False, [], str(e)
            self.log_status(f"Error: {e}", "issue")
        finally:
            self.current_job = None
        
        name = None
        if saved:
            self.last_saved = saved[-1]
            name = shorten(os.path.basename(saved[0]), 90)
            if len(saved) > 1:
                name += f"\nand {len(saved) - 1} more"
            for path in saved:
                self.log_status(f"Saved {os.path.basename(path)}", "good")
        
        if success and saved:
            self.set_job(job, "Done", title=name)
        elif success and self.already_have:
            self.last_saved = self.last_saved or self.download_path
            self.set_job(job, "Already have it")
        elif self.cancel_requested.is_set():
            self.set_job(job, "Cancelled")
        else:
            if success:
                reason = "There was nothing to download at that link."
            self.set_job(job, "Failed", title=f"{shorten(link)}\n{reason}")
        return len(saved)
    
    @classmethod
    def short_reason(cls, errors):
        """One line saying why a link failed"""
        reason = cls.explain_error(errors).splitlines()[0]
        if errors and reason == UNKNOWN_ERROR:
            # Use yt-dlp's own words, without the "ERROR: [site] id:" in front
            reason = shorten(re.sub(r"^ERROR:\s*(\[[^\]]*\]\s*)?([\w-]+:\s)?", "", errors[-1]), 120)
        return reason
    
    def finish_list(self, jobs, saved_files):
        """Sum up how the list went"""
        count = lambda *states: sum(job["state"] in states for job in jobs)
        parts = []
        if saved_files or not count("Already have it", "Skipped", "Failed"):
            parts.append(f"Saved {saved_files} file{'' if saved_files == 1 else 's'}.")
        if count("Already have it"):
            parts.append(f"You already had {count('Already have it')}.")
        if count("Skipped"):
            parts.append(f"Skipped {count('Skipped')}.")
        if count("Failed"):
            parts.append(f"{count('Failed')} failed.")
        
        if self.cancel_requested.is_set() and count("Cancelled"):
            self.log_status(f"\nList cancelled. {' '.join(parts)}")
            self.update_progress(0)
            return
        self.update_progress(1.0)
        self.log_status(f"\nList finished. {' '.join(parts)}", "issue" if count("Failed") else "good")
        if count("Failed"):
            parts[-1] += "\n\nPress Retry Unfinished to try again."
        self.root.after(0, lambda: messagebox.showinfo("List finished", " ".join(parts)))
    
    def download(self, url, download_type, for_youtube, audio_tab):
        """Handle download based on selected type"""
        try:
            # Same check for every download type
            if not self.check_setup(for_youtube=for_youtube):
                self.log_status("\nDownload stopped: yt-dlp isn't working.", "issue")
                self.show_error("yt-dlp isn't working, so nothing can download yet.\n\n"
                                "The status log shows what went wrong.")
                self.update_button("normal", "Download")
                return
            
            if self.cancel_requested.is_set():
                self.log_status("Download cancelled.")
                self.update_button("normal", "Download")
                return
            
            self.log_status("")
            playlist_option = '--yes-playlist' if download_type == "Playlist" else '--no-playlist'
            if download_type in ("Playlist", "Channel"):
                if not self.confirm_size(url, download_type, playlist_option):
                    self.update_button("normal", "Download")
                    return
                self.log_status("")
            self.update_button("disabled", "Downloading...")
            
            success, saved = self.fetch(url, download_type, audio_tab, playlist_option)
            
            if saved:
                self.last_saved = saved[-1]
                self.log_status(f"\nSaved to {self.download_path}:", "good")
                for path in saved:
                    self.log_status(f"   {os.path.basename(path)}", "good")
            
            if self.cancel_requested.is_set() and not success:
                kept = f" Kept {len(saved)} finished." if saved else ""
                self.log_status(f"\nDownload cancelled.{kept}")
                self.update_progress(0)
            elif success and saved:
                files = "1 file" if len(saved) == 1 else f"{len(saved)} files"
                message = f"Saved {files}."
                if self.already_have:
                    message += f" You already had {self.already_have}."
                self.show_success(message)
            elif success and self.already_have:
                self.last_saved = self.download_path
                self.log_status("\nNothing new to download. You already have this.", "good")
                self.show_success("You already have this in your downloads.")
            elif success:
                self.log_status("\nyt-dlp finished, but there was nothing to save.", "issue")
                self.show_error("That video doesn't have a thumbnail." if download_type == "Thumbnail"
                                else "There was nothing to download at that link.")
            else:
                self.log_status("\nDownload failed!" if not (saved or self.already_have)
                                else "\nSome of the downloads failed.", "issue")
                self.show_error(self.explain_error(self.last_errors))
            
            # Re-enable download button
            self.update_button("normal", "Download")
                
        except Exception as e:
            error_msg = f"An error occurred:\n{str(e)}"
            self.log_status(f"\nError: {str(e)}", "issue")
            self.show_error(error_msg)
            self.update_button("normal", "Download")
            self.update_progress(0)
        finally:
            self.root.after(0, self.show_cancel_button, False)
    
    def run(self):
        """Start the GUI application"""
        if sys.platform == "darwin":
            # Make Cmd+Q close the window normally, so the cleanup below runs
            self.root.createcommand("::tk::mac::Quit", self.root.destroy)
        try:
            self.root.mainloop()
        finally:
            # Don't leave a download running after the app closes
            self.cancel_requested.set()
            self.stop_process()


if __name__ == "__main__":
    add_tool_dirs_to_path()
    app = DownloaderGUI()
    app.run()