"""--patch=_xgrid_captions: the event that a finished caption run sends, without a caption model.

b/xgrid.mjs puts a list of picture ids in the file "captions" of the library folder. This thread then tells the server
what DescriptionTask's end tells it: vault.notify(CHANGED_DESCRIPTIONS, [ids]), from a thread that is not the event loop's.
"""
import json, os, sys, threading, time


def patch(srv, code):
    from pixlstash.event_types import EventType
    asked = os.path.join(sys.argv[3], "captions")  # argv is ["one.py", "--none", code, lib] here
    if os.path.exists(asked): os.unlink(asked)

    def loop():
        while True:
            time.sleep(.01)
            if not os.path.exists(asked): continue
            with open(asked) as f: ids = json.load(f)
            os.unlink(asked)
            srv.vault.notify(EventType.CHANGED_DESCRIPTIONS, ids)

    threading.Thread(target=loop, daemon=True, name="bench-captions").start()
