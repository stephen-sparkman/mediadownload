# Media Downloader

A Mac app for saving video and audio from YouTube, Vimeo, TikTok, SoundCloud, Bandcamp and many other sites. Paste a link, pick a download type, press Download.

This is a personal project written in Python. It uses [yt-dlp](https://github.com/yt-dlp/yt-dlp) to do the downloading.

**Current version:** [1.2.4 (draft)](mediadownloader-v1.2.4.zip)

## Features

- **Four tabs:** Video, Audio, YouTube, and List for several links at once
- **Playlists and channels:** counts the videos and asks before it starts
- **Skips repeats:** remembers what you've already saved to a folder
- **MP3s with details:** adds the title, artist and cover art when the site has them
- **Cancel anytime:** keeps finished files and cleans up partial ones
- **Built-in help:** explains every download type and file type in plain words

### Download types

| Type | What you get | Tabs |
|---|---|---|
| **Basic** | Video, up to 1080p | Video, YouTube, List |
| **Quick** | Video, up to 720p. On the Audio tab, the site's original audio | All |
| **Audio Only** | MP3 | All |
| **Best** | The highest quality the site offers | Video, YouTube, List |
| **Playlist** | Every video in a playlist | YouTube |
| **Channel** | Every video on a channel | YouTube |
| **Thumbnail** | The video's preview picture | YouTube |

## Get started

You need a Mac with Python 3.10 or newer, from [python.org](https://www.python.org/downloads/).

1. Download [mediadownloader-v1.2.4.zip](mediadownloader-v1.2.4.zip) and unzip it.
2. Open Terminal, type `cd ` with a space after it, drag the unzipped folder in, and press Return.
3. Run:

```
python3 build_app.py
```

This takes a few minutes. It makes the app, tests it, and puts **Media Downloader** in your Applications folder. After that, just double-click it. yt-dlp, ffmpeg and Deno are built in, so there's nothing else to install.

The Mac app is new in 1.2.4 and still being tested. If the build doesn't work for you, you can run it as a script instead.

<details>
<summary><b>Run it as a script</b></summary>

You also need [Homebrew](https://brew.sh). From inside the unzipped folder:

```
brew install deno ffmpeg
python3 -m pip install -U customtkinter "yt-dlp[default]"
python3 main.py
```

</details>

## Version history

Older versions are in the [#Version History](%23Version%20History) folder.

| Version | What changed |
|---|---|
| [1.2.4](mediadownloader-v1.2.4.zip) | A Mac app you can double-click, with its own icon and everything built in |
| [1.2.3](%23Version%20History/mediadownloader-v1.2.3.zip) | A message when a download hits 100% but the file is still being saved |
| [1.2.2](%23Version%20History/mediadownloader-v1.2.2.zip) | Fixed "Please enter a URL!" showing up with a link already in the box |
| [1.2.1](%23Version%20History/mediadownloader-v1.2.1.zip) | Split one 2,177-line script into separate files |
| [1.2.0](%23Version%20History/mediadownloader-v1.2.0.py) | The starting point for this repository, with all four tabs |

## What's next

- A notification when a long download finishes
- A phone version that sends links to your Mac

## Problems?

[Open an issue](https://github.com/stephen-sparkman/mediadownload/issues) and say what you were trying to do and what happened.

Private, login-only and copy-protected content won't download. Please only download things you have the right to save.
