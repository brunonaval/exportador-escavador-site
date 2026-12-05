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
            self.connection.close()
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
