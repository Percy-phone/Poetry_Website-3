import html
import http.server
import json
import os
import socketserver
import subprocess
import webbrowser

PORT = 8000
HOST = "127.0.0.1"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HTML_FILE = os.path.join(BASE_DIR, "index.html")
MARKER = "<!-- POEMS GO HERE -->"


class PoetryHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def do_POST(self):
        if self.path != "/api/add-poem":
            self.send_error(404)
            return

        content_length = int(self.headers.get("Content-Length", 0))
        raw_data = self.rfile.read(content_length)

        try:
            data = json.loads(raw_data.decode("utf-8"))
            title = html.escape(data.get("title", "").strip())
            date_str = html.escape(data.get("date", "").strip())
            body = html.escape(data.get("body", "").strip())
            should_push = bool(data.get("push", False))

            if not title or not body:
                self._send_json(400, {"error": "Title and poem body are required."})
                return

            with open(HTML_FILE, "r", encoding="utf-8") as f:
                content = f.read()

            if MARKER not in content:
                self._send_json(500, {"error": f"Marker '{MARKER}' not found in index.html."})
                return

            new_article = (
                f"{MARKER}\n"
                f"                <article class=\"poem\">\n"
                f"                    <h2 class=\"poem-title\">{title}</h2>\n"
                f"                    <span class=\"poem-date\">{date_str}</span>\n"
                f"                    <p class=\"poem-body\">{body}</p>\n"
                f"                </article>"
            )

            updated_content = content.replace(MARKER, new_article, 1)
            with open(HTML_FILE, "w", encoding="utf-8") as f:
                f.write(updated_content)

            msg = "Saved to index.html!"
            if should_push:
                subprocess.run(["git", "add", "index.html"], cwd=BASE_DIR, check=True)
                subprocess.run(
                    ["git", "commit", "-m", f"Add poem: {data.get('title', '').strip()}"],
                    cwd=BASE_DIR,
                    check=True,
                )
                subprocess.run(["git", "push"], cwd=BASE_DIR, check=True)
                msg = "Saved and pushed to GitHub!"

            self._send_json(200, {"message": msg})
        except subprocess.CalledProcessError as e:
            self._send_json(500, {"error": f"Saved locally, but git failed: {e}"})
        except Exception as e:
            self._send_json(500, {"error": str(e)})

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
