import sqlite3, json, datetime
from flask import Flask, render_template, request, redirect, g
from core import analyze

app = Flask(__name__)
DB = "briefready.db"
SAMPLE = """Client: I need an online shopping website where customers can view products and place orders.
Developer: Should I include online payment?
Client: Cash on delivery is enough for now.
Developer: Okay, I will include cash on delivery.
Client: Sounds good.
Client: Can we add UPI payment too?
Developer: Yes, I can implement it."""

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.execute("CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, created TEXT, conversation TEXT, result TEXT)")
    return g.db

@app.teardown_appcontext
def close(_):
    d = g.pop("db", None)
    if d: d.close()

@app.route("/")
def index():
    runs = db().execute("SELECT id, created FROM runs ORDER BY id DESC LIMIT 10").fetchall()
    return render_template("index.html", text=SAMPLE, runs=runs, res=None)

@app.route("/analyze", methods=["POST"])
def run():
    text = request.form.get("conversation", "")
    res = analyze(text, redact_on=bool(request.form.get("redact")))
    d = db(); cur = d.execute("INSERT INTO runs(created, conversation, result) VALUES(?,?,?)",
                              (datetime.datetime.now().isoformat(timespec="seconds"), text, json.dumps(res)))
    d.commit()
    return redirect(f"/run/{cur.lastrowid}")

@app.route("/run/<int:i>")
def show(i):
    row = db().execute("SELECT conversation, result FROM runs WHERE id=?", (i,)).fetchone()
    if not row: return redirect("/")
    runs = db().execute("SELECT id, created FROM runs ORDER BY id DESC LIMIT 10").fetchall()
    return render_template("index.html", text=row[0], runs=runs, res=json.loads(row[1]))

@app.route("/delete", methods=["POST"])
def delete():
    db().execute("DELETE FROM runs"); db().commit()
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)
