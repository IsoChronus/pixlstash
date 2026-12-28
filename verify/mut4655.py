"""Put each moved read back on the writer thread, one at a time; the test must fail each time."""
import subprocess, sys
P = "pixlstash/utils/service/export_utils.py"
good = open(P).read()
SITES = ["in server.vault.db.run_immediate_read_task(fetch):",
         "run_immediate_read_task(\n                Picture.find,\n                id=picture_ids",
         "run_immediate_read_task(\n                    Picture.find,\n                    id=ordered_ids",
         "run_immediate_read_task(\n                fetch_detections",
         "run_immediate_read_task(\n                Picture.fetch_features",
         "run_immediate_read_task(get_set, set_id)"]
missed = []
for site in SITES:
    assert good.count(site) == 1, site
    open(P, "w").write(good.replace(site, site.replace("run_immediate_read_task", "run_task")))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "--force-cpu", "--fast-captions",
        "tests/test_path_containment.py::test_an_export_reads_nothing_on_the_writer_thread"], capture_output=True, text=True)
    print(repr(site[:70]), "failed as wanted" if r.returncode == 1 and "assert [" in r.stdout else "NOT CAUGHT", r.stdout.splitlines()[-1])
    if r.returncode != 1: missed.append(site)
open(P, "w").write(good)
sys.exit(bool(missed))
