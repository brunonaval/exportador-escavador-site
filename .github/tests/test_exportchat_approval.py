"""Exercise a real cross-origin form POST and 303 in Chromium, using local fixtures."""
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs
from playwright.sync_api import sync_playwright, expect

SOURCE = Path("exportchat-login/index.html").read_text()
SERVICE = "https://nrievrmmrlxrfnftscos.supabase.co"
TOKEN = "a-synthetic-test-token-123456"
posts = []
state = "approved"

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = SOURCE.replace(SERVICE, api).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=UTF-8")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        posts.append(parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode()))
        if state == "lost":
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            self.wfile.write(b"partial")
            self.close_connection = True
            return
        self.send_response(303)
        self.send_header("Location", site + "/?state=" + state)
        self.end_headers()

def serve():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    return server

front, back = serve(), serve()
site = "http://127.0.0.1:" + str(front.server_port)
api = "http://localhost:" + str(back.server_port)

try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_BIN") or None)
        context = browser.new_context(viewport={"width": 360, "height": 680})
        page = context.new_page()
        page.on("pageerror", lambda e: print("Page error:", e, flush=True))
        def start():
            print("Testing:", state, flush=True)
            page.goto(site + "/#token=" + TOKEN)
            expect(page.get_by_role("button")).to_be_visible()
            assert TOKEN not in page.url

        expected = {"approved":"Sign-in confirmed", "consumed":"This link has already been used",
                    "expired":"This link has expired", "inactive":"We couldn’t find Pro access",
                    "invalid":"Open the link in your email", "method":"We couldn’t confirm your sign-in",
                    "error":"We couldn’t confirm your sign-in"}
        for state, heading in expected.items():
            start()
            before = len(posts)
            page.evaluate("""() => { const f=document.querySelector('form'); f.requestSubmit(); f.requestSubmit(); }""")
            expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
            assert len(posts) == before + 1 and posts[-1] == {"token":[TOKEN]}
            assert len(context.pages) == 1
            page.reload()
            expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()

        state = "lost"
        start()
        before = len(posts)
        context.set_offline(True)
        page.get_by_role("button").click()
        expect(page.get_by_role("status")).to_contain_text("offline")
        assert len(posts) == before
        context.set_offline(False)
        page.get_by_role("button").click()
        expect(page.get_by_role("button", name="Confirming…")).to_be_disabled()
        expect(page.get_by_role("heading", name="Check your ExportChat tab")).to_be_visible(timeout=20000)
        assert len(posts) == before + 1
        page.goto("about:blank")
        page.goto(site + "/")
        expect(page.get_by_role("heading", name="Open the link in your email")).to_be_visible()
        browser.close()
        print("Passed confirmation, repeat clicks, refresh, seven server results, offline, lost response and missing token.")
finally:
    front.shutdown()
    back.shutdown()

# On main, check the hosted HTML and its real framing headers. Only the approval
# POST is intercepted; no token or request is sent to the licensing service.
if os.environ.get("CHECK_PUBLISHED_PAGE") == "1":
    import time
    import urllib.request
    live = "https://brunonaval.github.io/exportador-escavador-site/exportchat-login/"
    response_url = live + "?state=approved"
    deadline = time.monotonic() + 300
    while True:
        try:
            with urllib.request.urlopen(live + "?version=" + os.environ["GITHUB_SHA"] + "&check=" + str(int(time.time())), timeout=12) as response:
                if response.read().decode().strip() == SOURCE.strip():
                    break
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise AssertionError("GitHub Pages has not served the tested version yet")
        time.sleep(5)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_BIN") or None)
        page = browser.new_page()
        sent = []
        def respond(route):
            assert route.request.method == "POST"
            assert parse_qs(route.request.post_data) == {"token": [TOKEN]}
            sent.append(True)
            route.fulfill(status=303, headers={"Location":response_url}, body="")
        page.route(SERVICE + "/**", respond)
        page.goto(live + "?check=" + os.environ["GITHUB_SHA"] + "#token=" + TOKEN)
        page.get_by_role("button", name="Confirm my sign-in").click()
        expect(page.get_by_role("heading", name="Sign-in confirmed")).to_be_visible(timeout=12000)
        assert sent == [True]
        browser.close()
        print("Public confirmation page and same-tab return verified; licensing POST simulated.")
