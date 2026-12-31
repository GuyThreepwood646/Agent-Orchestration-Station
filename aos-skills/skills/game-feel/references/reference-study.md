# Studying a reference clip
Turns "make it feel like X" into times and sizes. You fetch the clip yourself; the owner is not asked to.

## Rules
- Study only. The video and its frames never go into the game, the repository or a report. Keep them in `.aos-scratch/feel/` (git-ignored) and delete the video when measured.
- Download only the few seconds around the moment, never a whole video.
- What you write down is your own measurement and description, plus the link and time range.

## Find the moment
The item, or an earlier research report, names links and time ranges. Without them, a session with web search finds 3 to 5 clips of the action (raw gameplay, 60 fps if possible, no slow motion or edits over the moment) and writes each link with its time range.

## Fetch the seconds
`yt-dlp` is in AOS's own Python environment, or on PATH. From this skill's folder the environment is `../../../.venv/Scripts/python.exe` (Linux and macOS: `../../../.venv/bin/python`); run it as `python -m yt_dlp`. If your copy of the skill sits inside the project, use the one on PATH.

```
yt-dlp --download-sections "*00:41-00:45" -S "res:720,fps" -o .aos-scratch/feel/clip1.%(ext)s <link>
```

Use a range of about 2 to 6 seconds.

**When the site blocks the download** and your session has a browser: play the clip, pause just before the moment, step frame by frame (`,` and `.` on many players) and screenshot each step. Say in the section that these timings are less exact: a player can skip or repeat frames, and you may not know the true frame rate. Without a browser, do not work around the block: name the clip in your report as not measured.

## Extract frames
Read the frame rate first, then write every frame at that rate:

```
ffprobe -v error -select_streams v:0 -show_entries stream=avg_frame_rate -of csv=p=0 .aos-scratch/feel/clip1.mp4
ffmpeg -i .aos-scratch/feel/clip1.mp4 .aos-scratch/feel/clip1_%04d.png
```

Time of frame n = (n - 1) / fps. A tile of many frames (`look sheet --frames ...`) finds the moments; open single frames to decide them. A clip uploaded at 30 fps cannot show anything shorter than 0.033 s; say so.

## Measure, per clip
Take the contact frame as time 0. Before it is negative.

| Measure | What to record |
| --- | --- |
| Announcement | when the first readable sign starts, and what it is |
| Contact frame | the frame the two things touch (time 0) |
| Stall | how long the things involved hold, and whether the rest keeps moving |
| Break | when the target gives way, bends or launches |
| Brightest frame | its time, and the bright core's size against the character's height |
| Lingering | what stays (smoke, marks, debris) and for how long |
| Camera | shake, kick, zoom: direction, size, how long |

Also note how far the attacker and target travel, in character heights, and any sound beats you can place. Sizes in character or screen heights survive a resolution change; pixels do not.

Then delete the video (`rm .aos-scratch/feel/clip1.mp4`).

## Write the targets
One section per action or effect in `docs/feel/targets.md`, named for it ("## Dash", "## Sword heavy hit"), so briefs can point at it. Claim that file in your item. Format:

```
## Sword heavy hit

Sources: <link> 00:41-00:45 (60 fps, downloaded); <link> 01:12-01:15 (30 fps)

| Beat | Target (s from contact) | Notes |
| --- | --- | --- |
| Announcement | -0.30 | weapon drawn back, glint |
| Contact | 0.00 | |
| Stall | 0.00 to 0.08 | attacker and target only |
| Break | 0.08 | target launched along the swing |
| Brightest | 0.02 | core about 0.6 of character height |
| Lingering | to 0.90 | dust, fades |
| Camera | 0.00 to 0.15 | short kick down and right |

Take: the long stall against the fast swing.
Ignore: the screen-wide flash; our camera is closer.
```

Where clips disagree, give one target and say which clip it follows and why. Where nothing was measured, write "not measured", never a guess presented as a number.
