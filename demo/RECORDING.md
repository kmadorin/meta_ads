# Demo backup recording procedure

Goal: 90-second screencast that exactly matches `demo/script.md` beats 1–12.
Captured AT EVENT after the third successful live rehearsal, so the
recording is known-good.

## Capture (macOS native, no extra software)

Option A — `screencapture -v` (preferred; produces .mov, convert to .mp4):

```bash
# Start capture, full screen, save to ~/Desktop/cr-backup.mov
screencapture -v -V 100 -T 0 ~/Desktop/cr-backup.mov
# In another terminal, run the demo: bash agent/run.sh (then run the script)
# Stop with Ctrl+C in the recording terminal.

# Convert .mov -> .mp4
ffmpeg -i ~/Desktop/cr-backup.mov -c:v libx264 -preset fast -crf 22 \
  -movflags +faststart demo/backup.mp4
```

Option B — QuickTime Screen Recording (no terminal needed):

1. QuickTime Player → File → New Screen Recording (Cmd+Ctrl+N).
2. Select recording area = entire dashboard monitor.
3. Click Record. Run the demo end-to-end.
4. Click stop in menu bar.
5. File → Export As → 1080p → save as `demo/backup.mp4`.

## Verification (must pass before demo)

```bash
test -s demo/backup.mp4 || { echo "FAIL: backup.mp4 empty"; exit 1; }
ffprobe -v error -show_entries format=duration -of csv=p=0 demo/backup.mp4
# expect: 80–100
open -a QuickTime\ Player demo/backup.mp4
```

## Pre-demo cue

QuickTime open with `demo/backup.mp4` loaded, paused at frame 0, window
positioned on second monitor. Cmd+Tab + space = instant playback.

## Why we ship an empty placeholder

The repo commits a 0-byte `demo/backup.mp4` so the file slot is reserved
in version control. Replace it AT EVENT after rehearsal #3 lands clean
on the live stack. Do NOT pre-record before the event — hackathon rule.
