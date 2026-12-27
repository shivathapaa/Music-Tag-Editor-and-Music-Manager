#!/usr/bin/env bash
# Regenerate the tiny, silent, tag-free audio fixtures used by the test-suite.
# Requires an ffmpeg build with libmp3lame, libvorbis and libopus.
set -euo pipefail
cd "$(dirname "$0")/../tests/fixtures"

gen() {  # gen <output> <seconds> <ffmpeg codec args...>
  local out="$1" secs="$2"; shift 2
  ffmpeg -hide_banner -loglevel error -y \
    -f lavfi -i "anullsrc=r=44100:cl=mono" -t "$secs" \
    -map_metadata -1 -fflags +bitexact -flags:a +bitexact "$@" "$out"
}

gen silence.mp3       1    -c:a libmp3lame -b:a 32k
gen silence.m4a       1    -c:a aac -b:a 32k
gen silence_alac.m4a  1    -c:a alac
gen silence.flac      1    -c:a flac
gen silence.ogg       1    -c:a libvorbis -q:a 0
gen silence.opus      1    -c:a libopus -b:a 16k
gen silence.wav       0.25 -c:a pcm_s16le
gen silence.aiff      0.25 -c:a pcm_s16be
gen silence.wma       1    -c:a wmav2 -b:a 32k
gen silence.wv        1    -c:a wavpack
ls -l
