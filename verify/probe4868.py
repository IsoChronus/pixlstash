"""Which frame each still of an HDR clip is, for clips that start in odd ways."""

import subprocess
import sys

import cv2
import numpy as np

sys.path.insert(0, ".")
from pixlstash.utils.image_processing import ffmpeg_utils as F

TO_PQ = (
    "format=gbrpf32le,setparams=color_trc=bt709:color_primaries=bt709:"
    "colorspace=gbr:range=pc,zscale=t=linear:npl=203,"
    "zscale=p=bt2020:t=smpte2084:m=bt2020nc:r=tv:npl=203,format=yuv420p10le"
)
TAGS = "-color_trc smpte2084 -color_primaries bt2020 -colorspace bt2020nc"
TAGS = [*TAGS.split(), "-color_range", "tv"]
SOUND = ["-f", "lavfi", "-i", "sine=r=8000:d=3"]
X265 = "keyint=10:min-keyint=10:bframes=3:b-adapt=0:scenecut=0:log-level=none"


def ff(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", *args], check=True)


def ramp(rate, name, *codec):
    source = (
        f"nullsrc=s=64x64:r={rate}:d={40 / rate},"
        "geq=r='10+5*N':g='200-4*N':b='40+5*N'"
    )
    ff("-f", "lavfi", "-i", source, "-vf", TO_PQ, *codec, *TAGS, name)


CODECS = {
    "mpeg4-bf1": ["-c:v", "mpeg4", "-bf", "1", "-g", "5", "-q:v", "2"],
    "mpeg4-bf2": ["-c:v", "mpeg4", "-bf", "2", "-g", "5", "-q:v", "2"],
    "x265-open": ["-c:v", "libx265", "-x265-params", f"open-gop=1:{X265}"],
    "x265-closed": ["-c:v", "libx265", "-x265-params", f"open-gop=0:{X265}"],
}
ROWS = {
    "late": ([], ["-output_ts_offset", "10"]),
    "sound": (["-itsoffset", "1"], SOUND),
    "cut": (["-ss", "0.43"], []),
    "cutsound": (["-ss", "0.43"], SOUND),
}
for rate in (10, 30):
    for codec, args in CODECS.items():
        ramp(rate, "ramp.mp4", *args)
        for row, (before, after) in ROWS.items():
            for ext in ("mp4", "mkv"):
                clip = f"{row}.{ext}"
                ff(*before, "-i", "ramp.mp4", *after, "-c:v", "copy", clip)
                raw = subprocess.run(
                    ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", clip]
                    + ["-map", "0:v", "-vf", F._TONE_MAP, "-fps_mode", "passthrough"]
                    + ["-f", "rawvideo", "-"],
                    capture_output=True,
                    check=True,
                ).stdout
                toned = np.frombuffer(raw, np.uint8).reshape(-1, 64, 64, 3)
                cap = cv2.VideoCapture(clip)
                times = []
                while cap.grab():
                    times.append(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000)
                stills = F.tone_mapped_stills(clip, times, 64, 64) or []
                got = [
                    next((i for i, t in enumerate(toned) if np.array_equal(t, s)), -1)
                    for s in stills
                ]
                off = [(n, g) for n, g in enumerate(got) if n != g]
                filtered = sum(1 for _ in F.tone_mapped_frames(clip, 64, 64))
                print(
                    f"P {rate} fps {codec:12} {clip:13}",
                    F.hdr_transfer(clip),
                    f"first {times[0]:.3f}" if times else "no frames",
                    f"offset {F._seek_offset(clip):.4f}"
                    if hasattr(F, "_seek_offset")
                    else "old code",
                    f"frames {len(times)}/{len(toned)}/{filtered}",
                    f"stills {len(got)}",
                    f"{len(off)} wrong {off[:4]}" if off else "all right",
                    flush=True,
                )
