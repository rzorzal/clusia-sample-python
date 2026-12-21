"""Run the API: python -m app"""

import os
import signal
import threading

from . import db
from .server import make_server


def main():
    port = int(os.environ.get("PORT", "8080"))
    db_path = os.environ.get("DATABASE_PATH", "posts.db")
    server = make_server("0.0.0.0", port, db_path)

    if os.environ.get("SEED_DEMO_DATA", "1") == "1":
        with db.session(db_path) as conn:
            if db.seed(conn):
                print("seeded demo posts and comments", flush=True)

    def stop(signum, _frame):
        print(f"signal {signum} received, shutting down", flush=True)
        # shutdown() waits for serve_forever() to return, so it cannot run on this thread.
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    print(f"posts API listening on :{server.server_address[1]}", flush=True)
    server.serve_forever()
    server.server_close()  # waits for in-flight requests
    print("bye", flush=True)


if __name__ == "__main__":
    main()
