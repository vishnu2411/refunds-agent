"""Local demo web boundary. The browser carries an opaque session ID only."""

import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock

from flask import Flask, abort, g, render_template, request

from refunds.chat import Chat
from refunds.payments import Payments
from refunds.policy import SEED, load_orders

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, csrf TEXT, customer TEXT, conversation TEXT UNIQUE, state TEXT
);
CREATE TABLE IF NOT EXISTS turns (
    conversation TEXT, turn TEXT, payload TEXT, response TEXT,
    created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(conversation,turn)
);
"""


def create_app(
    directory: Path = Path("instance"), faults=None, *, customer_id: str = "CU-1"
) -> Flask:
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=8192, TRUSTED_HOSTS=["localhost", "127.0.0.1"])
    customers = {c["id"]: c["name"] for c in json.loads(SEED.read_text())["customers"]}
    if customer_id not in customers:
        raise ValueError("Unknown DEMO_CUSTOMER_ID")
    chat = Chat(load_orders(), Payments(directory, faults))
    chat.payments.recover()
    path = directory / "chat.db"
    with closing(sqlite3.connect(path)) as db:
        db.executescript(SCHEMA)
    # Single-process demo. Commit incoming evidence before external effects.
    lock = Lock()

    @app.before_request
    def open_session():
        g.db = sqlite3.connect(path)
        g.db.row_factory = sqlite3.Row
        g.session = g.db.execute(
            "SELECT * FROM sessions WHERE id=? AND customer=?",
            (request.cookies.get("sid"), customer_id),
        ).fetchone()
        if request.method == "POST":
            if (
                not g.session
                or request.headers.get("X-CSRF-Token") != g.session["csrf"]
            ):
                abort(403)
            if request.headers.get(
                "Origin", request.host_url.rstrip("/")
            ) != request.host_url.rstrip("/"):
                abort(403)
            if not isinstance(request.get_json(), dict):
                abort(400)

    @app.teardown_request
    def close_session(error):
        if "db" in g:
            g.db.close()

    @app.after_request
    def protect(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        if "new_sid" in g:
            response.set_cookie("sid", g.new_sid, httponly=True, samesite="Strict")
        return response

    def start():
        g.new_sid = secrets.token_urlsafe()
        with g.db:
            if g.session:
                g.db.execute("DELETE FROM sessions WHERE id=?", (g.session["id"],))
            g.db.execute(
                "INSERT INTO sessions VALUES(?,?,?,?,?)",
                (
                    g.new_sid,
                    secrets.token_urlsafe(),
                    customer_id,
                    secrets.token_hex(12),
                    "{}",
                ),
            )
        g.session = g.db.execute(
            "SELECT * FROM sessions WHERE id=?", (g.new_sid,)
        ).fetchone()

    @app.get("/")
    @app.get("/support")
    def index():
        if not g.session:
            start()
        history = []
        for row in g.db.execute(
            "SELECT payload,response FROM turns WHERE conversation=? AND response IS NOT NULL ORDER BY rowid",
            (g.session["conversation"],),
        ):
            history.append(
                dict(
                    text=json.loads(row["payload"])["text"],
                    **json.loads(row["response"]),
                )
            )
        return render_template(
            "index.html",
            name=customers[customer_id],
            in_chat=request.path == "/support",
            orders=[
                order.id
                for order in chat.orders.values()
                if order.customer_id == customer_id
            ],
            conversation=g.session["conversation"],
            csrf=g.session["csrf"],
            history=history,
        )

    @app.post("/new-chat")
    def new_chat():
        if request.json:
            abort(400)
        with lock:
            start()
        return {"ok": True}

    @app.post("/chat")
    def turn():
        data = request.json
        if set(data) - {"text", "turn_id", "quote_id"}:
            abort(400)
        text, tid = data.get("text"), data.get("turn_id")
        if (
            not all(isinstance(v, str) and v.strip() for v in (text, tid))
            or len(text) > 1000
            or len(tid) > 100
        ):
            abort(400)
        payload = json.dumps(data, sort_keys=True)
        with lock:
            session = g.db.execute(
                "SELECT * FROM sessions WHERE id=? AND customer=?",
                (request.cookies.get("sid"), customer_id),
            ).fetchone()
            if not session or not session["customer"]:
                abort(403)
            cid = session["conversation"]
            previous = g.db.execute(
                "SELECT * FROM turns WHERE conversation=? AND turn=?", (cid, tid)
            ).fetchone()
            if previous:
                if previous["payload"] != payload:
                    abort(409)
                if previous["response"]:
                    return json.loads(previous["response"])
            else:
                with g.db:
                    g.db.execute(
                        "INSERT INTO turns(conversation,turn,payload) VALUES(?,?,?)",
                        (cid, tid, payload),
                    )
            state = json.loads(session["state"])
            result = chat.respond(
                session["customer"], state, text.strip(), data.get("quote_id")
            )
            result["conversation"] = cid
            with g.db:
                g.db.execute(
                    "UPDATE sessions SET state=? WHERE id=?",
                    (json.dumps(state), session["id"]),
                )
                g.db.execute(
                    "UPDATE turns SET response=? WHERE conversation=? AND turn=?",
                    (json.dumps(result), cid, tid),
                )
            return result

    return app


if __name__ == "__main__":
    script = os.getenv("DEMO_FAULTS")
    create_app(
        faults=script.split(",") if script else None,
        customer_id=os.getenv("DEMO_CUSTOMER_ID", "CU-1"),
    ).run()
