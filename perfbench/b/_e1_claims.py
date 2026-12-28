"""--patch=_e1_claims: scans of model folders that a finder claimed in the server's first moment, before the finders were taken off, never run.
Without this their folder reads as "pending" for ever."""


def patch(srv, code):
    from pixlstash.tasks import model_folder_scan_task as t
    with t._scans_lock: print("claims dropped:", {k: v.status.value for k, v in t._scans.items()}, flush=True); t._scans.clear()
