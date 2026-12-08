#!/bin/sh
# mux picture + synthesised sound; duration comes from the shared timeline
set -e
cd "$(dirname "$0")"
D=$(python3 -c "import timeline as T; print(f'{T.DUR:.4f}')")
GAIN=${GAIN:-8.1dB}
ffmpeg -y -loglevel error -i out/video_noaudio.mp4 -i out/audio.wav -map 0:v -map 1:a -c:v copy \
  -af "volume=$GAIN,alimiter=limit=0.70:attack=1:release=80:level=disabled,atrim=0:$D" \
  -c:a aac -b:a 192k -ar 48000 -t "$D" -movflags +faststart out/balloon_never_pops_full_9x16.mp4
ffmpeg -hide_banner -nostats -i out/balloon_never_pops_full_9x16.mp4 -af ebur128=peak=true -f null - 2>&1 | grep -A12 Summary | grep -E "I:|LRA:|Peak:"
