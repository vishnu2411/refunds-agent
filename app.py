"""Local demo web boundary. The browser carries an opaque session ID only."""

import json
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Lock

from flask import Flask, abort, g, redirect, render_template, request
from werkzeug.security import check_password_hash

from refunds.chat import Chat, money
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


def create_app(directory: Path = Path("instance"), faults=None) -> Flask:
    app = Flask(__name__)
    cloud = bool(os.getenv("K_SERVICE"))
    hosts = ["localhost", "127.0.0.1"]
    if cloud:
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=0, x_proto=1)
        hosts.append(".run.app")
    app.config.update(MAX_CONTENT_LENGTH=8192, TRUSTED_HOSTS=hosts)
    records = json.loads(SEED.read_text(encoding="utf-8"))["customers"]
    customers = {c["id"]: c["name"] for c in records}
    emails = {c["email"].casefold(): c["id"] for c in records}
    hashes = json.loads(SEED.with_name("demo_hashes.json").read_text())
    app.jinja_env.filters["money"] = money
    seed = directory / "orders.json"
    chat = Chat(
        load_orders(seed if seed.exists() else SEED), Payments(directory, faults)
    )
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
            "SELECT * FROM sessions WHERE id=?",
            (request.cookies.get("sid"),),
        ).fetchone()
        if g.session and not g.session["id"].startswith("auth-"):
            g.session = None
        if request.endpoint not in {"index", "login"} and (
            not g.session or not g.session["customer"]
        ):
            if request.method == "GET":
                return redirect("/")
            abort(403)
        if request.method == "POST":
            token = (
                request.headers.get("X-CSRF-Token")
                if request.is_json
                else request.form.get("csrf")
            )
            if not g.session or token != g.session["csrf"]:
                abort(403)
            if request.headers.get(
                "Origin", request.host_url.rstrip("/")
            ) != request.host_url.rstrip("/"):
                abort(403)
            if request.endpoint in {"turn", "new_chat"} and (
                not request.is_json or not isinstance(request.get_json(), dict)
            ):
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
            response.set_cookie(
                "sid", g.new_sid, httponly=True, secure=cloud, samesite="Strict"
            )
        return response

    def start(customer_id=""):
        g.new_sid = "auth-" + secrets.token_urlsafe()
        with g.db:
            if g.session:
                if not g.db.execute(
                    "DELETE FROM sessions WHERE id=?", (g.session["id"],)
                ).rowcount:
                    abort(403)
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

    def page(view, **context):
        return render_template(
            "index.html",
            view=view,
            in_chat=view == "chat",
            name=customers.get(g.session["customer"]),
            csrf=g.session["csrf"],
            conversation=g.session["conversation"],
            **context,
        )

    @app.get("/")
    def index():
        if not g.session:
            start()
        if not g.session["customer"]:
            return page("login")
        owned = [
            o for o in chat.orders.values() if o.customer_id == g.session["customer"]
        ]
        active = g.db.execute(
            "SELECT 1 FROM turns WHERE conversation=? LIMIT 1",
            (g.session["conversation"],),
        ).fetchone()
        return page("orders", orders=owned, active=active)

    @app.post("/login")
    def login():
        if g.session["customer"]:
            abort(409)
        owner = emails.get(request.form.get("email", "").strip().casefold())
        digest = hashes.get(owner)
        valid = check_password_hash(
            digest or next(iter(hashes.values())), request.form.get("password", "")
        )
        if not digest or not valid:
            return page("login", error="Email or password was incorrect."), 401
        start(owner)
        return redirect("/", 303)

    @app.post("/logout")
    def logout():
        with lock:
            start()
        return redirect("/", 303)

    def owned_order(order_id):
        order = chat.orders.get(order_id)
        if not order or order.customer_id != g.session["customer"]:
            abort(404)
        return order

    @app.get("/orders/<order_id>")
    def details(order_id):
        order = owned_order(order_id)
        return page("details", order=order, refunded=chat.payments.refunded_skus(order))

    @app.post("/orders/<order_id>/refund")
    def refund(order_id):
        order = owned_order(order_id)
        sku = request.form.get("sku")
        if not any(item.sku == sku for item in order.items):
            abort(400)
        with lock:
            start(order.customer_id)
            process(
                g.session,
                {
                    "text": order.id,
                    "turn_id": secrets.token_hex(16),
                    "selected_sku": sku,
                },
            )
        return redirect("/support", 303)

    @app.get("/support")
    def support():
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
        return page(
            "chat",
            history=history,
            orders=[
                o.id
                for o in chat.orders.values()
                if o.customer_id == g.session["customer"]
            ],
        )

    @app.post("/new-chat")
    def new_chat():
        if request.json:
            abort(400)
        with lock:
            start(g.session["customer"])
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
        with lock:
            session = g.db.execute(
                "SELECT * FROM sessions WHERE id=?",
                (request.cookies.get("sid"),),
            ).fetchone()
            if not session or not session["customer"]:
                abort(403)
            return process(session, data)

    def process(session, data):
        payload = json.dumps(data, sort_keys=True)
        text, tid = data["text"], data["turn_id"]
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
            session["customer"],
            state,
            text.strip(),
            data.get("quote_id"),
            selected_sku=data.get("selected_sku"),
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
    ).run()
