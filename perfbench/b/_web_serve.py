"""The product's server in its own process, as one.py --serve does it, but without the background tasks that its finders
hand out before they are taken off (one of them puts pictures without a file in the Scrapheap): CODE LIB PORT [--keep=NAME ...]
[--patch=NAME ...] (b/NAME.py: patch(srv, code) runs before the first request)."""
import contextlib, faulthandler, importlib, logging, os, signal, sys

code, lib, port = sys.argv[1:4]; keep = [f[7:] for f in sys.argv[4:] if f.startswith("--keep=")]; patches = [f[8:] for f in sys.argv[4:] if f.startswith("--patch=")]
sys.argv = ["one.py", "--none", code, lib]; here = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(here), here]
import _b, one, uvicorn  # noqa: E401, E402

logging.disable(logging.INFO); faulthandler.register(signal.SIGUSR1)  # _web.node asks for the stacks when a script fails
with _b.server(one.Ctx({}), keep) as (srv, _), contextlib.suppress(KeyboardInterrupt):
    for p in patches: importlib.import_module(p).patch(srv, code)
    uvicorn.Server(uvicorn.Config(srv.api, host="127.0.0.1", port=int(port), log_level="warning")).run()
