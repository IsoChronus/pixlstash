"""--patch=_xrating_events: the event that a finished text-recognition batch sends, without the model.

b/xrating.mjs puts a list of picture ids in the file "text-read" of the library folder. This thread then tells the server
what OcrTask's end tells it (vault.py, "OcrTask"), from a thread that is not the event loop's.
"""
import json, os, sys, threading, time


def patch(srv, code):
    from pixlstash.event_types import EventType
    asked = os.path.join(sys.argv[3], "text-read")  # argv is ["one.py", "--none", code, lib] here
    if os.path.exists(asked): os.unlink(asked)

    def loop():
        while True:
            time.sleep(.01)
            if not os.path.exists(asked): continue
            with open(asked) as f: ids = json.load(f)
            os.unlink(asked)
            srv.vault.notify(EventType.CHANGED_PICTURES, {"picture_ids": ids, "change_kind": "updated", "fields": ["ocr_text"]})

    threading.Thread(target=loop, daemon=True, name="bench-text").start()
