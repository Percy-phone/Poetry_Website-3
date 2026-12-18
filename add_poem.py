import html
import http.server
import json
import os
import re
import socketserver
import subprocess
import webbrowser

PORT = 8000
HOST = "127.0.0.1"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HTML_FILE = os.path.join(BASE_DIR, "index.html")

PUBLISHED_MARKER = "<!-- PUBLISHED POEMS GO HERE -->"
DRAFTS_MARKER = "<!-- DRAFT POEMS GO HERE -->"
ABOUT_START = "<!-- ABOUT CONTENT GOES HERE -->"
ABOUT_END = "<!-- END ABOUT CONTENT -->"

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
]


class PoetryHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        raw_data = self.rfile.read(content_length)

        try:
            data = json.loads(raw_data.decode("utf-8"))
            if self.path == "/api/add-poem":
                self._handle_add_poem(data)
            elif self.path == "/api/update-about":
                self._handle_update_about(data)
            else:
                self.send_error(404)
        except subprocess.CalledProcessError as e:
            err_detail = e.stderr.decode("utf-8", errors="ignore").strip() if e.stderr else str(e)
            self._send_json(500, {"error": f"Saved locally, but git failed: {err_detail}"})
        except Exception as e:
            self._send_json(500, {"error": str(e)})

    def _handle_add_poem(self, data):
        section = data.get("section", "drafts").strip()
        raw_title = data.get("title", "").strip()
        raw_date = data.get("date", "").strip()
        raw_body = data.get("body", "").strip()
        should_push = bool(data.get("push", False))

        if not raw_title or not raw_body:
            self._send_json(400, {"error": "Title and poem body are required."})
            return

        title = html.escape(raw_title)
        date_str = html.escape(raw_date)
        body = html.escape(raw_body)

        year_match = re.search(r"\b(20\d{2})\b", raw_date)
        year_attr = year_match.group(1) if year_match else "2026"
        month_attr = next((m for m in MONTHS if m in raw_date), "January")

        with open(HTML_FILE, "r", encoding="utf-8") as f:
            content = f.read()

        if section == "published":
            marker = PUBLISHED_MARKER
            new_article = (
                f"{marker}\n"
                f"                    <article class=\"poem published-poem\" data-year=\"{year_attr}\" data-month=\"{month_attr}\">\n"
                f"                        <h2 class=\"poem-title\">{title}</h2>\n"
                f"                        <span class=\"poem-date\">{date_str}</span>\n"
                f"                        <p class=\"poem-body\">{body}</p>\n"
                f"                    </article>"
            )
        else:
            marker = DRAFTS_MARKER
            new_article = (
                f"{marker}\n"
                f"                    <article class=\"poem draft-poem\" data-year=\"{year_attr}\" data-month=\"{month_attr}\">\n"
                f"                        <h2 class=\"poem-title\">{title}</h2>\n"
                f"                        <span class=\"poem-date\">{date_str}</span>\n"
                f"                        <p class=\"poem-body\">{body}</p>\n"
                f"                        <div class=\"torn-paper-divider\" aria-hidden=\"true\"></div>\n"
                f"                    </article>"
            )

        if marker not in content:
            self._send_json(500, {"error": f"Marker '{marker}' not found in index.html."})
            return

        updated_content = content.replace(marker, new_article, 1)
        with open(HTML_FILE, "w", encoding="utf-8") as f:
            f.write(updated_content)

        msg = f"Saved to {section.capitalize()}!"
        if should_push:
            self._git_push(f"Add {section} poem: {raw_title}")
            msg = f"Saved to {section.capitalize()} & pushed to GitHub!"

        self._send_json(200, {"message": msg})

    def _handle_update_about(self, data):
        raw_about = data.get("aboutText", "").strip()
        should_push = bool(data.get("push", False))

        if not raw_about:
            self._send_json(400, {"error": "About text cannot be empty."})
            return

        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", raw_about) if p.strip()]
        paragraphs_html = "\n                    ".join(
            f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in paragraphs
        )

        with open(HTML_FILE, "r", encoding="utf-8") as f:
            content = f.read()

        pattern = re.compile(
            rf"{re.escape(ABOUT_START)}.*?{re.escape(ABOUT_END)}",
            re.DOTALL,
        )
        if not pattern.search(content):
            self._send_json(500, {"error": "About markers not found in index.html."})
            return

        replacement = f"{ABOUT_START}\n                    {paragraphs_html}\n                    {ABOUT_END}"
        updated_content = pattern.sub(replacement, content, count=1)

        with open(HTML_FILE, "w", encoding="utf-8") as f:
            f.write(updated_content)

        msg = "About section updated!"
        if should_push:
            self._git_push("Update About section")
            msg = "About section updated & pushed to GitHub!"

        self._send_json(200, {"message": msg})

    def _git_push(self, commit_msg):
        subprocess.run(["git", "add", "index.html", "style.css", "add_poem.py"], cwd=BASE_DIR, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", commit_msg], cwd=BASE_DIR, check=True, capture_output=True)
        subprocess.run(["git", "push"], cwd=BASE_DIR, check=True, capture_output=True)

    def _send_json(self, status_code, payload):
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((HOST, PORT), PoetryHandler) as httpd:
        url = f"http://{HOST}:{PORT}"
        print(f"Pray for Poetry local editor running at {url}")
        print("Press Ctrl+C in this terminal when you're done writing.")
        webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer stopped.")
