# Run it

```sh
docker build -t exposure-stage-1 .
docker run -d -p 8080:8080 -e PORT=8080 exposure-stage-1
```

Then: `curl -s http://127.0.0.1:8080/health` → `{"status": "ok"}`.

The service serves on the `PORT` environment variable (default 8080) and stores its
state in `state.json` next to `app.py`, which persists across a restart of the
container.

No manual setup, no outbound network at run time. Stdlib only.
