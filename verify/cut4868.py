"""Times and stills of the test's clips, for the ffmpeg in use."""

import subprocess
import sys

import cv2
import numpy as np

sys.path.insert(0, ".")
sys.path.insert(0, "tests")
import test_video_derivatives as T
from pixlstash.utils.image_processing import ffmpeg_utils as F

exe = F.ffmpeg_executable()
line = subprocess.run([exe, "-version"], capture_output=True, text=True).stdout
print("P", line.splitlines()[0])
seek_offset = F._seek_offset
MPEG4 = ["-c:v", "mpeg4", "-q:v", "2", "-bf", "1", "-g", "4"]
SOUND = ["-f", "lavfi", "-i", "sine=r=8000:d=3"]
ROWS = {
    "sound-first.mkv": ([], ["-itsoffset", "1"], SOUND),
    "sound-first.mp4": (MPEG4, ["-itsoffset", "1"], SOUND),
    "cut.mkv": (MPEG4, [], ["-bsf:v", "noise=drop='lt(n,4)'"]),
}
for clip, (codec, before, after) in ROWS.items():
    ramp, _ = T._toned_ramp(f"ramp-{clip}", *codec)
    cmd = [exe, "-y", "-loglevel", "error", *before, "-i", ramp, *after]
    subprocess.run([*cmd, "-c:v", "copy", clip], check=True)
    toned = T._toned_frames(clip)
    cap = cv2.VideoCapture(clip)
    times = []
    while cap.grab():
        times.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000)
    first = F._first_frame(clip)[1]
    print(
        f"P {clip} frames {len(times)}/{len(toned)}",
        f"opencv {[round(t, 3) for t in times[:3]]} ffmpeg {first}",
        f"offset {seek_offset(clip):.3f}",
    )
    for name, shift in (("now", seek_offset), ("F alone", lambda *_: first)):
        F._seek_offset = shift
        stills = F.tone_mapped_stills(clip, [times[0], times[1]], 64, 32) or []
        print(f"P   {name}: first two stills are frames", [
            next((i for i, t in enumerate(toned) if np.array_equal(t, s)), -1)
            for s in stills
        ])
    F._seek_offset = seek_offset
    listing = subprocess.run([exe, "-i", clip], capture_output=True, text=True).stderr
    for text in listing.splitlines():
        if "Duration" in text or "Stream #" in text:
            print("P   ", text.strip())
