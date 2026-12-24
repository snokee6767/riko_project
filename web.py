"""Type to Riko in the browser (for iPad + GitHub Codespaces). Run: python web.py"""
import json
import os
import threading
import time

from riko import llm, tts, viewer
from riko.config import ROOT, load_config

CHAT_BOX = """
<div id="chat" style="position:fixed;left:0;right:0;bottom:0;padding:10px;background:#fffd;color:#222;font:16px sans-serif">
  <div id="log" style="max-height:30vh;overflow:auto;white-space:pre-wrap"></div>
  <form id="f" style="display:flex;gap:8px;margin-top:8px">
    <input id="msg" autocomplete="off" placeholder="Say something..." style="flex:1;font-size:16px;padding:10px">
    <button style="font-size:16px;padding:10px 16px">Send</button>
  </form>
</div>
<script>
  const log = document.getElementById('log'), msg = document.getElementById('msg');
  function add(line) { log.append(line + '\\n'); log.scrollTop = log.scrollHeight; }
  document.getElementById('f').onsubmit = async (e) => {
    e.preventDefault();
    const text = msg.value.trim();
    if (!text) return;
    msg.value = '';
    const voice = document.getElementById('voice');
    if (!voice.src) voice.load();  // lets iPad Safari play sound later
    add('You: ' + text);
    try {
      const data = await (await fetch('/chat', { method: 'POST', body: JSON.stringify({ text }) })).json();
      add(data.reply ? 'Riko: ' + data.reply : 'Error: ' + data.error);
    } catch (err) { add('Error: ' + err.message); }
  };
</script>
"""

cfg = load_config()
cfg["tts"] = "fish"
voice_on = bool(os.getenv("FISH_API_KEY"))  # no Fish key = text only
lock = threading.Lock()  # one message at a time, so the history file stays intact


class Handler(viewer._Handler):
    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/index.html"):
            page = (ROOT / "client" / "index.html").read_text(encoding="utf-8")
            page = page.replace("</body>", CHAT_BOX + "</body>")
            return self._send(page.encode(), "text/html; charset=utf-8")
        return super().do_GET()

    def do_POST(self):
        if self.path != "/chat":
            return super().do_POST()
        try:
            text = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["text"]
            with lock:
                result = {"reply": llm.reply(text, cfg)}
                if voice_on:
                    try:
                        clip = tts.speak(result["reply"], cfg)
                        viewer._clips.put(f"audio/{clip.name}?v={time.time()}")
                    except Exception as e:  # keep the text reply if the voice fails
                        print(f"[voice error] {e}")
        except Exception as e:
            result = {"error": f"{type(e).__name__}: {e}"}
        self._send(json.dumps(result).encode(), "application/json")


llm.check(cfg)
viewer._Handler = Handler  # viewer.start() now serves our version
viewer.start(cfg)
print("Voice:", "Fish Audio" if voice_on else "off (no FISH_API_KEY)")
try:
    threading.Event().wait()
except KeyboardInterrupt:
    print("\nBye!")
