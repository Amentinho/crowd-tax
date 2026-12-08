"""Local copy of the deployment: python webapp/dev.py, then http://localhost:8777"""
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api import action, check, paid, wallet  # noqa: E402

ROUTES = {"/api/check": check.handler, "/api/action": action.handler, "/api/paid": paid.handler,
          "/api/wallet": wallet.handler}


class Router(SimpleHTTPRequestHandler):
    def route(self):
        cls = ROUTES.get(self.path.split("?")[0])
        method = "do_" + self.command
        if cls is None:
            return super().do_GET() if self.command == "GET" else self.send_error(404)
        if not hasattr(cls, method):
            return self.send_error(405)
        self.__class__ = type("Routed", (cls,), {})
        getattr(self, method)()

    do_GET = do_POST = do_OPTIONS = route


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8777"))
    ThreadingHTTPServer(("127.0.0.1", port), partial(Router, directory=str(ROOT / "web"))).serve_forever()
