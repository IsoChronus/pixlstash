"""Candidate clips whose first shown frame is not at 0 in OpenCV."""

import os
import shutil
import subprocess
import sys

import cv2
import numpy as np

sys.path.insert(0, ".")
sys.path.insert(0, "tests")
import test_video_derivatives as T
from pixlstash.utils.image_processing import ffmpeg_utils as F

X26 = "keyint=4:min-keyint=4:bframes=1:b-adapt=0:scenecut=0:open-gop=1"
CODECS = {
    "mpeg4": ["-c:v", "mpeg4", "-q:v", "2", "-bf", "1", "-g", "4"],
    "x264": ["-c:v", "libx264", "-x264-params", X26],
    "x265": ["-c:v", "libx265", "-x265-params", X26 + ":ctu=16:log-level=none"],
}
PINNED = os.path.abspath("pinned/ffmpeg")
seek_offset = F._seek_offset


def which(toned, stills):
    return [
        next((i for i, t in enumerate(toned) if np.array_equal(t, s)), -1)
        for s in (stills if stills is not None else [])
    ]


for drop, codec in [(d, c) for d in (4, 5) for c in CODECS]:
    args = CODECS[codec]
    for exe in (shutil.which("ffmpeg"), PINNED):
        build = "pinned" if exe == PINNED else "runner"
        encoder = exe if codec.startswith("mpeg") else shutil.which("ffmpeg")
        for ext in ("mkv", "mp4"):
            row = f"P drop {drop} {codec:6} {build} {ext}"
            try:
                os.environ[F.FFMPEG_ENV] = encoder
                ramp, whole = T._toned_ramp(f"ramp.{ext}", *args)
                os.environ[F.FFMPEG_ENV] = exe
                clip = f"cut.{ext}"
                subprocess.run(
                    [exe, "-y", "-loglevel", "error", "-i", ramp]
                    + ["-bsf:v", f"noise=drop='lt(n,{drop})'", "-c:v", "copy", clip],
                    check=True,
                )
                toned = T._toned_frames(clip)
                cap = cv2.VideoCapture(clip)
                times = []
                while cap.grab():
                    times.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000)
                first = F._first_frame(clip)[1]
                F._seek_offset = seek_offset
                new = which(toned, F.tone_mapped_stills(clip, times, 64, 32))
                F._seek_offset = lambda *_: first
                broken = which(toned, F.tone_mapped_stills(clip, times, 64, 32))
                F._seek_offset = seek_offset
                print(
                    row,
                    f"frames {len(times)}/{len(toned)}",
                    f"starts at source {which(whole, toned[:1])}",
                    f"opencv {[round(t, 3) for t in times[:3]]} ffmpeg {first}",
                    f"offset {seek_offset(clip):.3f}",
                    "right" if new == list(range(len(times))) else f"WRONG {new}",
                    f"| without opencv's time: {broken[:4]}",
                    flush=True,
                )
            except Exception as exc:
                print(row, "failed", repr(exc)[:300], flush=True)
