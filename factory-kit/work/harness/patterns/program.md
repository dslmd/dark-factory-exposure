# Pattern: a command-line tool or a local HTTP service

Use this when the deliverable is a program: a command people run, or a service on this machine that
answers HTTP requests (perhaps with a small page). It is the shortest path to a program that does
exactly what the request says, fails the way the request says, and keeps its data where the request says.
Below, `<tool>`, `<folder>`, `<resource>`, `<field>` and `<code>` stand for the names in your request.

## Contract first (SPEC.md)

The request is the contract: whoever checks the result uses its exact words. Before any code, copy into
SPEC.md (under Deliverable, "Interface"), word for word:

- every command with its arguments, options and standard input, or every endpoint (method and path);
- what each one gives back: standard output, or the response body with every `<field>`, its type and format;
- every exit code or HTTP status code, and the error shape (the exact message line or JSON body);
- how it is started or run (`<folder>/start.sh`, `<tool> <args>`), the port, where its data lives;
- every rule about order, limits, sizes, text encoding and what must survive a restart.

Never rename, reorder or "improve" any of it: `<field>` stays `<field>`, `<code>` stays `<code>`. Where the
request is silent, write an assumption (what tools like it usually do) and go on. Write at least one
acceptance criterion per command or endpoint, each with the exact input, the exact expected output and
the code; the request's own examples are criteria exactly as they stand.

Where things go: a path in the request counts from the workspace folder, so the request's `<folder>/` is
`<folder>/` there, not `jobs/<slug>/<folder>/` (from the job folder it is `../../<folder>/`). If the request
names no place, use `jobs/<slug>/dist/`. Keep the data exactly where the request says, and nowhere else.

## Build order

After every step run `harness/bin/df-check <slug>` (a builder on one item: `df-check <slug> Wn`).

1. Walking skeleton: the start command from the request works end to end for one simple case. The tool
   prints one right answer; the service starts, answers one endpoint with the right status and body, and
   stops when it is told to.
2. The commands or endpoints, one at a time, the request's own examples first.
3. Every error case the request lists, with its exact code and shape.
4. Persistence (a service): stop it, start it again, the data is still there.
5. Edge cases (below), then the rest: help text, clearer messages, the small page if the request asks for one.

## A command-line tool

- The command has exactly the name and place the request gives, is executable (`chmod +x`) and starts with
  a line such as `#!/usr/bin/env python3`. It finds its own files relative to itself, never to the current folder.
- Standard output carries the result and nothing else; every message and error goes to standard error.
  Exit 0 on success, otherwise exactly the request's codes (when it gives none: 1 bad input, 2 wrong usage).
- It never waits for input that will not come: it reads standard input only when the request says so.
- Same input, same output: a fixed order, a fixed number format, one final newline, no debug lines.
- Text is UTF-8 in and out. In a Python pattern, `[0-9]` means ASCII digits; `\d` also matches other scripts' digits.

## A local HTTP service

- The start command is exactly the one the request names (for example `<folder>/start.sh`), and a script must be
  executable (`chmod +x`). It runs the server in the foreground and ends with `exec`, e.g.
  `cd "$(dirname "$0")" && exec python3 server.py`.
- Address and port exactly as the request says: bind 127.0.0.1 unless it says otherwise; take the port from
  where the request puts it (an argument, a variable or a fixed number).
- Standard library only, unless SPEC.md allows packages: Python `http.server.ThreadingHTTPServer` with a
  `BaseHTTPRequestHandler`, or Node's `http.createServer`.
- Every answer has the request's status code, a `Content-Type` (`application/json; charset=utf-8` for JSON),
  a `Content-Length` that counts the encoded bytes, and exactly the request's body shape.
- Route on the path alone: `self.path` also holds the query (`/<resource>?<param>=x`). Match each route's pattern
  against the whole of `urllib.parse.urlsplit(self.path).path` with `pattern.fullmatch(...)` (or a pattern
  anchored with `^...$`), never `re.match` or `startswith` on `self.path`. Read query parameters with
  `urllib.parse.parse_qs(urlsplit(self.path).query)`: a list of values per name. A path part is still
  %-encoded: `urllib.parse.unquote()` it before use.
- Read a request body by its length: `self.rfile.read(int(self.headers.get('Content-Length') or 0))`. A bare
  `rfile.read()` waits forever.
- Bad input (a body that is not JSON, a missing `<field>` or one of the wrong type, an unknown path or id)
  gets the request's error code and shape. Catch every exception in the handler and answer the error shape:
  never a stack trace or a closed connection. When the request names no codes: 400 bad input, 404 unknown
  path or id, 405 wrong method, 500 anything else.
- Persistence: keep the data in the file or folder the request names; create it when missing (missing means
  empty) and load it at start. Write after every change: a temporary file in the same folder, then rename it
  over the old one (`os.replace`), so a stop at any moment never leaves half a file. When you finish, the data
  file or folder holds nothing from your own tries: delete what they left (the check block below runs a copy,
  so the checks leave nothing there).
- Requests can arrive at the same time: guard shared data with one lock.
- A page the request asks for is served by the same server; plain HTML, CSS and JavaScript, no CDNs.
- Never start the service in the foreground of your own shell: that command never returns. Start and stop it
  from check.sh (below), or in the background and stop it by its process id when you are done.

## Splitting the work (Architect)

- W1 (one builder) is the skeleton: the start command, the server or the argument parsing, the shared helpers
  (the one function that answers the error shape, the storage functions) and ONE command or endpoint end to
  end. W1 also writes the route (or command) table, so later items add their own module and never edit W1's files:

  ```python
  # app.py (W1): the route table. A part module adds its own routes when it is imported.
  import importlib
  import re
  from urllib.parse import parse_qs, urlsplit

  ROUTES = []                                   # (method, compiled path pattern, handler)


  def route(method, pattern):                   # used by parts: @route('GET', r'/<resource>/([0-9]+)')
      def add(handler):
          ROUTES.append((method, re.compile(pattern), handler))
          return handler
      return add


  def find(method, target):                     # target: the handler's self.path, query and all
      """-> (handler, path groups, query, 0), or (None, (), query, 404 or 405) when no route fits."""
      url = urlsplit(target)
      query = parse_qs(url.query)               # '?<param>=a&<param>=b' -> {'<param>': ['a', 'b']}
      status = 404                              # no route has this path
      for m, pattern, handler in ROUTES:
          match = pattern.fullmatch(url.path)   # the whole path: '/<resource>/7x' does not match ([0-9]+)
          if match and m == method:
              return handler, match.groups(), query, 0
          if match:
              status = 405                      # the path exists, not with this method
      return None, (), query, status


  def load_parts(names):                        # every part PLAN.md plans; a part not written yet is skipped
      for name in names:
          try:
              importlib.import_module(name)
          except ModuleNotFoundError as e:
              if not e.name or (e.name != name and not name.startswith(e.name + '.')):
                  raise                         # a part that exists but is broken must fail loudly
  ```

  The server file (W1) calls `app.load_parts(['parts.<resource>', ...])` with every planned part before it
  serves; for each request, `handler, groups, query, status = app.find(self.command, self.path)`, and when
  `handler` is None it answers the error shape with that status. A part is a module such as
  `parts/<resource>.py` that starts with `from app import route`. Keep `ROUTES` in `app.py`, never in the file
  you run: that file is loaded as `__main__`, so a part importing it would get a second, empty copy.
- Later items: one `<resource>` or one command each, in its own module, using only what Interfaces promises.
- Interfaces in PLAN.md fix: the route or command table, every handler's name and arguments, the storage
  functions and the data file, the error helper, the JSON shape of every `<resource>`, the port.
- A small tool (one command, under about 150 lines) is ONE item: two builders in one function only collide.
  `harness/examples/durations/` shows such a job.

## check.sh for a program

One `check` line per criterion, Must and Nice alike, each comparing exact output, never "it printed something".
- A tool: `harness/examples/durations/check.sh` is a finished example. Its `outputs` helper runs the command
  with empty standard input and a time limit (`limit`: it runs the command in its own process group and kills
  that whole group, so nothing the command started outlives the check) and compares the exit code, stdout and
  stderr exactly.
- A service: the block below copies `<folder>` to a temporary folder and starts the copy with the request's
  start command, network blocked, in its own process group, so `stop` ends it and everything it started; what
  it writes stays in `$TMP/app`. Fill in `<folder>` and how the port is passed (here: the `PORT` variable).
  Call `start` and `stop` in the main script, never inside `check`: check runs its command in a subshell,
  which forgets `SERVER`.

  ```bash
  WS=../..                                    # the workspace folder: the request's <folder>/ is $WS/<folder>/
  HB=$(cd "$H" && pwd)                        # harness/bin as an absolute path: the service starts in its own folder
  TMP=$(mktemp -d "${TMPDIR:-/tmp}/check.XXXXXX")
  cp -R "$WS/<folder>" "$TMP/app"             # run a fresh copy: no check run leaves its data in the deliverable
  PORT=$(python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
  start() {  # start the copy as the request says, network blocked, in its own process group; wait until it answers
    (cd "$TMP/app" && export PORT && exec perl -e 'setpgrp(0, 0); exec { $ARGV[0] } @ARGV' "$HB/df-offline" ./start.sh) >>"$TMP/server.log" 2>&1 &
    SERVER=$!
    for i in $(seq 50); do
      kill -0 "$SERVER" 2>/dev/null || break   # it exited: no need to wait
      curl -s -m 2 -o /dev/null "http://127.0.0.1:$PORT/" && return 0; sleep 0.2
    done
    echo "no answer on port $PORT:"; tail -n 20 "$TMP/server.log"; return 1
  }
  stop() {  # TERM to its whole process group, KILL after 2 s
    [ -n "${SERVER:-}" ] || return 0
    kill -TERM -- -"$SERVER" 2>/dev/null
    for i in $(seq 10); do kill -0 -- -"$SERVER" 2>/dev/null || break; sleep 0.2; done
    kill -KILL -- -"$SERVER" 2>/dev/null; wait "$SERVER" 2>/dev/null; SERVER=; return 0
  }
  trap 'stop; rm -rf "$TMP"' EXIT              # the service never outlives the suite
  req() {  # req METHOD PATH [BODY]: prints the status code, then the body
    rm -f "$TMP/body"                          # a request that gets no answer must not show the previous body
    curl -s -m 10 -o "$TMP/body" -w '%{http_code}\n' -X "$1" -H 'Content-Type: application/json' ${3:+--data-binary "$3"} "http://127.0.0.1:$PORT$2"
    cat "$TMP/body" 2>/dev/null
  }
  answers() {  # answers STATUS 'TEST' METHOD PATH [BODY]: the status, and a Python test on the parsed body b ('-': none)
    local want=$1 test=$2; shift 2
    local status; status=$(req "$@" | head -n 1)
    [ "$status" = "$want" ] || { echo "$1 $2: want status $want, got $status: $(head -c 300 "$TMP/body" 2>/dev/null)"; return 1; }
    [ "$test" = - ] || python3 -c 'import json, sys; b = json.load(open(sys.argv[1], encoding="utf-8")); sys.exit(0 if eval(sys.argv[2]) else 1)' "$TMP/body" "$test" ||
      { echo "$1 $2: the body fails $test: $(head -c 300 "$TMP/body")"; return 1; }
  }

  start                                        # in the main shell
  check AC1 "starts and answers"               curl -s -m 5 -o /dev/null "http://127.0.0.1:$PORT/"
  check AC2 "creates a <resource>"             answers <code> "b['<field>'] == 'x'" POST /<resource> '{"<field>": "x"}'
  check AC3 "bad JSON: the error shape"        answers <code> "set(b) == {'<error field>'}" POST /<resource> '{not json'
  stop; start                                  # a restart: what must persist is still there
  check AC4 "survives a restart"               answers <code> "b['<field>'] == 'x'" GET /<resource>/<id>
  stop
  ```

- Offline: `harness/bin/df-offline <command>` blocks outbound network (localhost still works); the block
  above starts the service under it. Inside another sandbox df-offline cannot block anything: it says so on
  stderr and runs the command as it is.
- A page served by the service: with the service started, `$H/web-check "http://127.0.0.1:$PORT/<page>" --out $RUN/<ac>`.

## Edge cases (each one a check)

- Empty: no arguments, empty standard input, an empty body or list, an empty string where text is expected.
- Bad: a wrong type, a missing or extra `<field>`, invalid JSON, an unknown command, option, path or id, a
  negative or zero number, text that is too long.
- Non-ASCII: accents, CJK, emoji go in and come out unchanged; count characters, not bytes, where the request
  counts length.
- Large: many items, a long line, a big body: still right, and within seconds.
- Twice: the same request twice, two restarts in a row.

## Use it like the person will

Before you call it done, use it exactly as the request describes, from the workspace folder: the request's own
commands or requests, then a mistake a person makes (a typo, a missing argument). Read what it prints: would
the person understand it? Stop every process you started, and delete the data your tries left behind.
