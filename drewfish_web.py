# drewfish_web.py - browser UI for drewfish.py
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import chess
import drewfish as bot

HOST, PORT = "127.0.0.1", 8000
lock = threading.Lock()  # the search pushes/pops on the shared board
human = chess.WHITE
progress = {"done": 0, "total": 0}

def set_progress(done, total):
    global progress
    progress = {"done": done, "total": total}

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Drewfish</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; display: flex; align-items: center; justify-content: center;
         background: #1e1f22; color: #eee; font-family: system-ui, sans-serif; }
  main { display: flex; flex-wrap: wrap; gap: 24px; padding: 16px; justify-content: center; }
  #board { --s: min(11vw, 11vh, 80px); display: grid; grid-template-columns: repeat(8, var(--s));
           grid-auto-rows: var(--s); align-self: start; }
  .sq { position: relative; display: flex; align-items: center; justify-content: center;
        font-size: calc(var(--s) * .75); cursor: pointer; user-select: none; }
  .light { background: #ecd9b9; }
  .dark  { background: #ae8a68; }
  .last  { box-shadow: inset 0 0 0 100px rgba(255, 230, 0, .35); }
  .sel   { box-shadow: inset 0 0 0 100px rgba(40, 160, 80, .55); }
  .check { background: #e05252; }
  .hint::after { content: ""; position: absolute; width: 26%; height: 26%; border-radius: 50%;
                 background: rgba(20, 90, 40, .55); }
  .hint.capture::after { width: 92%; height: 92%; background: none; border: 4px solid rgba(20, 90, 40, .6); }
  .pw { color: #fff; text-shadow: 0 0 2px #000, 0 0 2px #000, 0 0 3px #000; }
  .pb { color: #111; }
  aside { width: 240px; display: flex; flex-direction: column; gap: 10px; }
  h1 { margin: 0; font-size: 1.6rem; }
  #status { font-weight: 600; min-height: 1.4em; }
  button, select { padding: 8px 10px; border-radius: 6px; border: 1px solid #555;
                   background: #34363b; color: #eee; font-size: .95rem; cursor: pointer; }
  button:disabled { opacity: .4; cursor: default; }
  #moves { margin: 0; max-height: 260px; overflow-y: auto; font-family: monospace; }
  dialog { background: #2b2d31; border: 1px solid #555; border-radius: 8px; }
  dialog button { font-size: 2.2rem; }
</style>
</head>
<body>
<main>
  <div id="board"></div>
  <aside>
    <h1>Drewfish</h1>
    <h4>ELO: 9999</h4>
    <div>"No son, we have Stockfish at home."</div>
    <div id="status">Loading…</div>
    <div id="progress"></div>
    <div id="eval"></div>
    <button class="ctl" id="newW">New game as White</button>
    <button class="ctl" id="newB">New game as Black</button>
    <button class="ctl" id="undo">Undo</button>
    <label>Search depth
      <select id="depth">
        <option value="3">3 (fast)</option>
        <option value="4">4</option>
        <option value="5" selected>5 (strong)</option>
      </select>
    </label>
    <ol id="moves"></ol>
  </aside>
</main>
<dialog id="promo"><div id="promoChoices"></div></dialog>

<script>
const GLYPHS = {p: "♟", n: "♞", b: "♝", r: "♜", q: "♛", k: "♚"};
const $ = id => document.getElementById(id);
let S = null, selected = null, busy = false, evalText = "";

async function api(path, body) {
  const opts = body === undefined ? {} : {method: "POST", body: JSON.stringify(body)};
  const res = await fetch(path, opts);
  if (!res.ok) throw new Error(res.status);
  return res.json();
}

function update(data) {
  S = data;
  if (data.score !== null) {
    const s = data.score;
    evalText = Math.abs(s) > 900000
      ? "Eval: forced mate for " + (s > 0 ? "White" : "Black")
      : "Eval: " + (s > 0 ? "+" : "") + (s / 100).toFixed(2);
  }
}

// send a request, then let the engine move if it's its turn
async function run(path, body) {
  busy = true; selected = null; render();
  try {
    update(await api(path, body));
    while (!S.result && S.turn !== S.human) {
      render();
      const search = api("/api/engine", {depth: Number($("depth").value)});
      const timer = setInterval(async () => {
        const p = await api("/api/progress");
        if (busy && p.total) $("progress").textContent = `Drewfish is thinking... ${p.done}/${p.total}`;
      }, 200);
      try {
        update(await search);
      } finally {
        clearInterval(timer);
        $("progress").textContent = "";
      }
    }
    busy = false; render();
  } catch (e) {
    busy = false;
    $("status").hidden = false;
    $("status").textContent = "Something broke. Check the terminal, then reload.";
  }
}

function pieces(fen) {
  const map = {};
  fen.split(" ")[0].split("/").forEach((row, i) => {
    let file = 0;
    for (const c of row) {
      if (c >= "1" && c <= "8") file += Number(c);
      else map["abcdefgh"[file++] + (8 - i)] = c;
    }
  });
  return map;
}

function render() {
  document.querySelectorAll(".ctl").forEach(b => b.disabled = busy);
  if (!S) return;
  const at = pieces(S.fen), whiteSide = S.human === "w";
  const targets = selected ? S.legal.filter(m => m.startsWith(selected)).map(m => m.slice(2, 4)) : [];
  $("board").innerHTML = "";

  for (let r = 0; r < 8; r++) {
    for (let f = 0; f < 8; f++) {
      const file = whiteSide ? f : 7 - f;
      const rank = whiteSide ? 8 - r : r + 1;
      const name = "abcdefgh"[file] + rank;
      const el = document.createElement("div");
      el.className = "sq " + ((file + rank) % 2 ? "dark" : "light");
      if (S.last && (name === S.last.slice(0, 2) || name === S.last.slice(2, 4))) el.classList.add("last");
      if (name === selected) el.classList.add("sel");
      if (name === S.check) el.classList.add("check");
      if (targets.includes(name)) el.classList.add("hint");
      const p = at[name];
      if (p) {
        if (targets.includes(name)) el.classList.add("capture");
        const span = document.createElement("span");
        span.className = p === p.toUpperCase() ? "pw" : "pb";
        span.textContent = GLYPHS[p.toLowerCase()] + "\uFE0E";
        el.appendChild(span);
      }
      el.onclick = () => clickSquare(name);
      $("board").appendChild(el);
    }
  }
  
  const myTurn = !busy && S.turn === S.human;
  $("status").hidden = !S.result && !myTurn;
  $("status").textContent = S.result || (myTurn ? "Your move" : "");

  $("moves").innerHTML = "";
  for (let i = 0; i < S.history.length; i += 2) {
    const li = document.createElement("li");
    li.textContent = S.history[i] + "  " + (S.history[i + 1] || "");
    $("moves").appendChild(li);
  }
  $("moves").scrollTop = $("moves").scrollHeight;
}

function clickSquare(name) {
  if (busy || S.result || S.turn !== S.human) return;
  const matches = selected ? S.legal.filter(m => m.startsWith(selected + name)) : [];
  if (matches.length > 1) return askPromotion(matches[0].slice(0, 4));
  if (matches.length === 1) return run("/api/move", {uci: matches[0]});
  selected = S.legal.some(m => m.startsWith(name)) ? name : null;
  render();
}

function askPromotion(base) {
  $("promoChoices").innerHTML = "";
  for (const p of "qrbn") {
    const b = document.createElement("button");
    b.textContent = GLYPHS[p] + "\uFE0E";
    b.onclick = () => { $("promo").close(); run("/api/move", {uci: base + p}); };
    $("promoChoices").appendChild(b);
  }
  $("promo").showModal();
}

$("newW").onclick = () => { evalText = ""; run("/api/new", {color: "w"}); };
$("newB").onclick = () => { evalText = ""; run("/api/new", {color: "b"}); };
$("undo").onclick = () => { evalText = ""; run("/api/undo", {}); };
run("/api/state");
</script>
</body>
</html>
"""


def state(score=None):
    board = bot.board
    replay = board.root()
    history = []
    for m in board.move_stack:
        history.append(replay.san(m))
        replay.push(m)

    outcome = board.outcome()
    result = None
    if outcome:
        reason = outcome.termination.name.replace("_", " ").lower()
        if outcome.winner is None:
            result = f"Draw ({reason})"
        else:
            result = ("White" if outcome.winner else "Black") + f" wins ({reason})"

    return {
        "fen": board.fen(),
        "turn": "w" if board.turn else "b",
        "human": "w" if human else "b",
        "legal": [] if outcome else [m.uci() for m in board.legal_moves],
        "last": board.peek().uci() if board.move_stack else None,
        "check": chess.square_name(board.king(board.turn)) if board.is_check() else None,
        "history": history,
        "result": result,
        "score": score,
    }


class Handler(BaseHTTPRequestHandler):
    def send(self, body, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, data):
        self.send(json.dumps(data).encode(), "application/json")

    def do_GET(self):
        if self.path == "/":
            self.send(PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            with lock:
                data = state()
            self.send_json(data)
        elif self.path == "/api/progress":
            self.send_json(progress)
        else:
            self.send_error(404)

    def do_POST(self):
        global human
        length = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(length) or b"{}")
        score = None

        with lock:
            board = bot.board
            if self.path == "/api/new":
                human = req.get("color") != "b"
                board.set_fen(bot.alt_board)
            elif self.path == "/api/move":
                try:
                    m = chess.Move.from_uci(req.get("uci", ""))
                except ValueError:
                    m = None
                if m and board.turn == human and m in board.legal_moves:
                    board.push(m)
            elif self.path == "/api/engine":
                if board.turn != human and not board.is_game_over():
                    depth = max(1, min(6, int(req.get("depth", 5))))
                    set_progress(0, board.legal_moves.count())
                    best, score, _, _ = bot.calculate(depth, None, False, False, set_progress)
                    board.push(best)
            elif self.path == "/api/undo":
                while board.move_stack:
                    board.pop()
                    if board.turn == human:
                        break
            else:
                self.send_error(404)
                return
            data = state(score)

        self.send_json(data)

    def log_message(self, *args):
        pass  # keep the terminal clean for the engine's progress counter


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print("Drewfish running at", url, "(Ctrl+C to quit)")
    webbrowser.open(url)
    server.serve_forever()