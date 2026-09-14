"""Launch Orbit. Open http://127.0.0.1:8000 once it says it is running."""

import argparse
import uvicorn

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--reload", action="store_true", help="restart on file changes")
    args = parser.parse_args()

    print(f"\n  Orbit -> http://{args.host}:{args.port}\n")
    uvicorn.run("app.server:app", host=args.host, port=args.port, reload=args.reload)
