import os
import sqlite3
from datetime import date, datetime
from contextlib import closing
from functools import wraps
from flask import Flask, request, redirect, url_for, render_template_string, flash, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-key-12345")

# ===== DATABASE SETUP: Postgres on Render, SQLite on Laptop =====
DATABASE_URL = os.environ.get("DATABASE_URL", "")
USE_POSTGRES = DATABASE_URL.startswith("postgres")
if USE_POSTGRES and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

DB_FILE = "ca_office.db"
ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASS = os.environ.get("ADMIN_PASS", "admin123")

def db():
    if USE_POSTGRES:
        import psycopg2
        import psycopg2.extras
        con = psycopg2.connect(DATABASE_URL)
        con.cursor_factory = psycopg2.extras.RealDictCursor
        return con
    else:
        con = sqlite3.connect(DB_FILE)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        return con

def q(sql):
    # Convert ? -> %s for Postgres
    return sql.replace("?", "%s") if USE_POSTGRES else sql

def ph(n):
    return ",".join(["%s"]*n) if USE_POSTGRES else ",".join(["?"]*n)

def initialize():
    auto = "SERIAL PRIMARY KEY" if USE_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
    with closing(db()) as con:
        cur = con.cursor()
        cur.executescript if not USE_POSTGRES else None
        tables = [
            f"""CREATE TABLE IF NOT EXISTS clients (id {auto}, name TEXT NOT NULL, mobile TEXT, email TEXT, pan TEXT, gstin TEXT, service TEXT)""",
            f"""CREATE TABLE IF NOT EXISTS invoices (id {auto}, invoice_no TEXT UNIQUE, client_id INTEGER, invoice_date TEXT, amount REAL, gst REAL DEFAULT 0, FOREIGN KEY(client_id) REFERENCES clients(id))""",
            f"""CREATE TABLE IF NOT EXISTS payments (id {auto}, invoice_id INTEGER, amount REAL, payment_date TEXT, mode TEXT, FOREIGN KEY(invoice_id) REFERENCES invoices(id))""",
            f"""CREATE TABLE IF NOT EXISTS staff (id {auto}, name TEXT NOT NULL, mobile TEXT, designation TEXT, salary REAL)""",
            f"""CREATE TABLE IF NOT EXISTS tasks (id {auto}, title TEXT, client_id INTEGER, staff_id INTEGER, due_date TEXT, status TEXT DEFAULT 'Pending')""",
            f"""CREATE TABLE IF NOT EXISTS attendance (id {auto}, staff_id INTEGER, attendance_date TEXT, status TEXT, UNIQUE(staff_id, attendance_date))""",
            f"""CREATE TABLE IF NOT EXISTS compliance (id {auto}, title TEXT NOT NULL, client_id INTEGER, due_date TEXT, category TEXT, status TEXT DEFAULT 'Pending')""",
        ]
        for t in tables:
            cur.execute(t)
        con.commit()

# Create DB on start (for Render)
try:
    initialize()
except Exception as e:
    print("DB init error:", e)

# ===== LOGIN PROTECTION =====
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

@app.before_request
def check_login():
    allowed = ["login", "static"]
    if request.endpoint not in allowed and not session.get("logged_in"):
        if request.endpoint is not None and request.endpoint not in allowed:
            return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username", "")
        p = request.form.get("password", "")
        if u == ADMIN_USER and p == ADMIN_PASS:
            session["logged_in"] = True
            session["user"] = u
            return redirect(url_for("dashboard"))
        else:
            flash("Wrong username or password", "danger")
    return render_template_string("""
    <!DOCTYPE html><html><head><title>Login | CA Practice Pro</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>body{background:#14213d;display:flex;align-items:center;justify-content:center;height:100vh;font-family:'Segoe UI'} .card{width:380px;border-radius:16px;padding:30px} </style></head>
    <body><div class="card bg-white shadow">
    <div class="text-center mb-4"><div style="background:#d9a441;color:#14213d;font-weight:900;font-size:22px;border-radius:10px;padding:10px 15px;display:inline-block">CA</div>
    <h4 class="mt-3">CA PRACTICE PRO</h4><p class="text-secondary" style="font-size:13px">Chartered Accountant Office</p></div>
    {% with m=get_flashed_messages(with_categories=true) %}{% for c,msg in m %}<div class="alert alert-{{c}}">{{msg}}</div>{% endfor %}{% endwith %}
    <form method="POST"><label class="form-label">Username</label><input name="username" class="form-control mb-3" required>
    <label class="form-label">Password</label><input name="password" type="password" class="form-control mb-3" required>
    <button class="btn btn-dark w-100 py-2">Login</button></form>
    <p class="text-center text-secondary mt-3" style="font-size:12px">Default: admin / admin123<br>Change in Render Env Vars</p>
    </div></body></html>""")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

# ==========================================================
# COMMON DESIGN - SAME AS YOUR OLD APP
# ==========================================================
BASE = """<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} | CA Practice Pro</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
:root{--navy:#14213d;--navy-light:#20385e;--gold:#d9a441;--background:#f4f6fa;--text:#27364b}
body{background:var(--background);color:var(--text);font-family:'Segoe UI',sans-serif;margin:0}
.sidebar{background:var(--navy);min-height:100vh;width:250px;position:fixed;top:0;left:0;padding:25px 15px;color:white;z-index:1000}
.brand{display:flex;align-items:center;gap:12px;padding:5px 10px 25px;border-bottom:1px solid #34445e;margin-bottom:20px}
.brand-icon{background:var(--gold);color:var(--navy);font-weight:900;font-size:21px;border-radius:10px;padding:8px}
.brand small{color:#aab8ca;font-size:11px}.nav-label{color:#8193ad;font-size:10px;font-weight:bold;letter-spacing:1.5px;padding:15px 12px 6px}
.sidebar a{color:#d5dfec;text-decoration:none;padding:11px 13px;display:block;border-radius:8px;font-size:14px;margin-bottom:4px}
.sidebar a i{margin-right:10px;font-size:16px}.sidebar a:hover,.sidebar a.active{background:var(--navy-light);color:white}
.main{margin-left:250px;padding:25px 32px}.topbar{display:flex;align-items:center;justify-content:space-between;margin-bottom:25px;gap:15px}
.page-title{font-weight:750;color:var(--navy);font-size:25px}.subtitle{color:#8994a6;font-size:13px}
.profile{background:white;border-radius:30px;padding:8px 15px;box-shadow:0 2px 10px #14213d0b;font-size:13px}
.stat-card{background:white;border-radius:13px;padding:21px;border:1px solid #edf0f5;box-shadow:0 3px 15px #14213d08;height:100%}
.stat-icon{width:43px;height:43px;display:flex;align-items:center;justify-content:center;border-radius:11px;font-size:20px;margin-bottom:15px}
.stat-label{font-size:12px;color:#8994a6;margin-bottom:7px}.stat-value{font-size:23px;font-weight:750;color:var(--navy)}
.panel{background:white;border-radius:13px;border:1px solid #edf0f5;padding:22px;box-shadow:0 3px 15px #14213d08;margin-bottom:22px}
.panel-title{font-weight:700;color:var(--navy);font-size:16px;margin-bottom:18px}
.form-control,.form-select{border:1px solid #e2e7ef;padding:11px 12px;border-radius:8px;font-size:13px}
.form-label{font-size:12px;font-weight:650;color:#536176}
.btn-primary{background:var(--navy);border-color:var(--navy);padding:10px 18px;border-radius:8px}
.btn-primary:hover{background:var(--navy-light);border-color:var(--navy-light)}
.table{font-size:13px;vertical-align:middle}.table thead th{background:#f5f7fb;color:#64748b;font-size:11px;text-transform:uppercase;padding:14px;border-bottom:1px solid #e8edf4;white-space:nowrap}
.table td{padding:13px;color:#40516a}.table tbody tr:hover{background:#f9fbff}
.status{padding:5px 10px;border-radius:20px;font-size:11px;font-weight:650}
.status-pending{background:#fff1d6;color:#a66b00}.status-completed{background:#dff5e9;color:#17834e}.status-progress{background:#e2edff;color:#2862ad}.status-default{background:#edf0f5;color:#64748b}
.quick-link{text-decoration:none;color:var(--navy);background:#f7f9fc;padding:16px 10px;border-radius:10px;text-align:center;display:block;font-size:12px;font-weight:650;height:100%}
.quick-link:hover{background:#e9eff8;transform:translateY(-2px)}.quick-link i{display:block;font-size:23px;margin-bottom:8px}
.alert{font-size:13px}.mobile-menu{display:none}
@media(max-width:900px){.sidebar{width:220px;transform:translateX(-100%);transition:.3s}.sidebar.show{transform:translateX(0)}.main{margin-left:0;padding:18px}.mobile-menu{display:inline-block}.page-title{font-size:21px}}
</style></head><body>
<aside class="sidebar" id="sidebar"><div class="brand"><div class="brand-icon">CA</div><div><strong>CA PRACTICE PRO</strong><br><small>Chartered Accountant Office</small></div></div>
<div class="nav-label">MAIN MENU</div>
<a href="/" class="{{ 'active' if active == 'dashboard' else '' }}"><i class="bi bi-grid-1x2"></i> Dashboard</a>
<a href="/clients" class="{{ 'active' if active == 'clients' else '' }}"><i class="bi bi-people"></i> Clients</a>
<a href="/invoices" class="{{ 'active' if active == 'invoices' else '' }}"><i class="bi bi-receipt"></i> Invoices</a>
<a href="/payments" class="{{ 'active' if active == 'payments' else '' }}"><i class="bi bi-wallet2"></i> Payments</a>
<div class="nav-label">TAX & COMPLIANCE</div>
<a href="/compliance" class="{{ 'active' if active == 'compliance' else '' }}"><i class="bi bi-calendar-check"></i> Compliance Calendar</a>
<div class="nav-label">OFFICE MANAGEMENT</div>
<a href="/staff" class="{{ 'active' if active == 'staff' else '' }}"><i class="bi bi-person-badge"></i> Staff Management</a>
<a href="/tasks" class="{{ 'active' if active == 'tasks' else '' }}"><i class="bi bi-clipboard-check"></i> Work Allocation</a>
<a href="/attendance" class="{{ 'active' if active == 'attendance' else '' }}"><i class="bi bi-calendar2-week"></i> Attendance</a>
<div class="nav-label">SYSTEM</div>
<a href="/logout"><i class="bi bi-box-arrow-right"></i> Logout ({{ session.get('user','') }})</a>
</aside>
<main class="main"><div class="topbar"><div>
<button class="btn btn-light mobile-menu" onclick="document.getElementById('sidebar').classList.toggle('show')"><i class="bi bi-list"></i></button>
<div class="page-title">{{ title }}</div><div class="subtitle">Indian Chartered Accountant Practice Management</div></div>
<div class="profile"><i class="bi bi-person-circle me-2"></i> CA Office Administrator</div></div>
{% with messages = get_flashed_messages(with_categories=true) %}{% for category, message in messages %}
<div class="alert alert-{{ category }} alert-dismissible fade show">{{ message }}<button type="button" class="btn-close" data-bs-dismiss="alert"></button></div>{% endfor %}{% endwith %}
{{ content|safe }}<div class="text-center mt-4 mb-2 text-secondary" style="font-size:11px">CA Practice Pro | Office Management System</div></main>
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script></body></html>"""

def render_page(title, active, content, **kwargs):
    return render_template_string(BASE, title=title, active=active, content=content, **kwargs)

DASHBOARD = """<div class="row g-3 mb-4">{% for item in stats %}<div class="col-12 col-sm-6 col-xl-3"><div class="stat-card">
<div class="stat-icon" style="background:{{item.color}};color:{{item.text_color}}"><i class="bi {{item.icon}}"></i></div>
<div class="stat-label">{{item.label}}</div><div class="stat-value">{{item.value}}</div><div class="subtitle mt-2">{{item.note}}</div></div></div>{% endfor %}</div>
<div class="row g-3 mb-4"><div class="col-xl-8"><div class="panel"><div class="d-flex justify-content-between align-items-center"><div class="panel-title">Revenue Overview</div><span class="subtitle">Last 6 months</span></div><canvas id="revenueChart" height="105"></canvas></div></div>
<div class="col-xl-4"><div class="panel"><div class="panel-title">Work Overview</div><canvas id="taskChart" height="210"></canvas><div class="text-center subtitle mt-3">Current assignment status</div></div></div></div>
<div class="panel"><div class="panel-title">Quick Actions</div><div class="row g-3">
<div class="col-6 col-md-3"><a href="/clients" class="quick-link"><i class="bi bi-person-plus"></i>Add Client</a></div>
<div class="col-6 col-md-3"><a href="/invoices" class="quick-link"><i class="bi bi-file-earmark-plus"></i>Create Invoice</a></div>
<div class="col-6 col-md-3"><a href="/tasks" class="quick-link"><i class="bi bi-clipboard-plus"></i>Assign Work</a></div>
<div class="col-6 col-md-3"><a href="/compliance" class="quick-link"><i class="bi bi-calendar-plus"></i>Add Compliance</a></div></div></div>
<div class="row g-3"><div class="col-xl-7"><div class="panel"><div class="panel-title">Recent Work Assignments</div><div class="table-responsive"><table class="table"><thead><tr><th>Task</th><th>Client</th><th>Assigned Staff</th><th>Due Date</th><th>Status</th></tr></thead><tbody>
{% for t in tasks %}<tr><td>{{t.title}}</td><td>{{t.client or '-'}}</td><td>{{t.staff or '-'}}</td><td>{{t.due_date or '-'}}</td><td><span class="status {{status_class(t.status)}}">{{t.status}}</span></td></tr>
{% else %}<tr><td colspan="5" class="text-center text-secondary">No work assignments available.</td></tr>{% endfor %}</tbody></table></div></div></div>
<div class="col-xl-5"><div class="panel"><div class="panel-title">Upcoming Compliance</div>
{% for c in compliance %}<div class="d-flex justify-content-between align-items-center border-bottom py-3"><div><div class="fw-semibold" style="font-size:13px">{{c.title}}</div><div class="subtitle">{{c.client or 'General'}}</div></div><div class="text-end"><div class="fw-semibold" style="font-size:12px">{{c.due_date}}</div><span class="status status-pending">{{c.status}}</span></div></div>
{% else %}<p class="text-secondary">No upcoming compliance records.</p>{% endfor %}</div></div></div>
<script>
new Chart(document.getElementById('revenueChart'),{type:'line',data:{labels:{{months|tojson}},[STRIPPED] Received (₹)',data:{{revenue_data|tojson}},[STRIPPED]
new Chart(document.getElementById('taskChart'),{type:'doughnut',data:{labels:['Pending',[STRIPPED] Progress','Completed'],datasets:[{data:{{task_counts|tojson}},[STRIPPED]
</script>"""

def status_class(status):
    status = (status or "").lower()
    if status == "completed": return "status-completed"
    if status == "pending": return "status-pending"
    if status == "in progress": return "status-progress"
    return "status-default"

@app.route("/")
@login_required
def dashboard():
    with closing(db()) as con:
        cur = con.cursor()
        def one(sql, params=()):
            cur.execute(q(sql), params)
            r = cur.fetchone()
            return r[0] if r else 0
        def all_rows(sql, params=()):
            cur.execute(q(sql), params)
            return cur.fetchall()
        clients = one("SELECT COUNT(*) FROM clients")
        staff = one("SELECT COUNT(*) FROM staff")
        invoices = one("SELECT COUNT(*) FROM invoices")
        revenue = one("SELECT COALESCE(SUM(amount),0) FROM payments")
        outstanding = one("""SELECT COALESCE(SUM(i.amount + COALESCE(i.gst,0) - COALESCE(p.paid,0)),0) FROM invoices i LEFT JOIN (SELECT invoice_id, SUM(amount) AS paid FROM payments GROUP BY invoice_id) p ON p.invoice_id = i.id""")
        today_present = one("SELECT COUNT(*) FROM attendance WHERE attendance_date=? AND status='Present'", (date.today().isoformat(),))
        tasks = all_rows("""SELECT t.title, c.name AS client, s.name AS staff, t.due_date, t.status FROM tasks t LEFT JOIN clients c ON c.id=t.client_id LEFT JOIN staff s ON s.id=t.staff_id ORDER BY t.id DESC LIMIT 8""")
        compliance = all_rows("""SELECT co.title, co.due_date, co.status, c.name AS client FROM compliance co LEFT JOIN clients c ON c.id=co.client_id WHERE co.status!='Completed' ORDER BY co.due_date ASC LIMIT 6""")
        task_counts = [one("SELECT COUNT(*) FROM tasks WHERE status=?", (s,)) for s in ["Pending", "In Progress", "Completed"]]
        months, revenue_data = [], []
        today = date.today()
        for offset in range(5, -1, -1):
            mn = today.month - offset; yr = today.year
            while mn <= 0: mn += 12; yr -= 1
            ms = f"{yr}-{mn:02d}-01"; nm = f"{yr+1}-01-01" if mn == 12 else f"{yr}-{mn+1:02d}-01"
            total = one("SELECT COALESCE(SUM(amount),0) FROM payments WHERE payment_date >= ? AND payment_date < ?", (ms, nm))
            months.append(datetime(yr, mn, 1).strftime("%b %Y")); revenue_data.append(round(float(total or 0), 2))
    stats = [
        {"label":"Total Clients","value":clients,"icon":"bi-people","color":"#e5edff","text_color":"#3769ad","note":"Registered clients"},
        {"label":"Total Staff","value":staff,"icon":"bi-person-badge","color":"#f0eaff","text_color":"#7752b6","note":"Office employees"},
        {"label":"Total Invoices","value":invoices,"icon":"bi-receipt","color":"#fff1dc","text_color":"#c18424","note":"Invoices generated"},
        {"label":"Payments Received","value":f"₹{float(revenue):,.2f}","icon":"bi-wallet2","color":"#e1f5eb","text_color":"#26885b","note":"Total collections"},
        {"label":"Outstanding Fees","value":f"₹{float(outstanding):,.2f}","icon":"bi-cash-stack","color":"#ffebeb","text_color":"#c94f4f","note":"Unpaid invoice balances"},
        {"label":"Staff Present Today","value":today_present,"icon":"bi-calendar-check","color":"#e8f4ff","text_color":"#347fae","note":date.today().strftime("%d %B %Y")},
    ]
    content = render_template_string(DASHBOARD, stats=stats, tasks=tasks, compliance=compliance, months=months, revenue_data=revenue_data, task_counts=task_counts, status_class=status_class)
    return render_page("Practice Dashboard", "dashboard", content)

def get_options(table):
    allowed = {"clients":"SELECT id, name FROM clients ORDER BY name","staff":"SELECT id, name FROM staff ORDER BY name","invoices":"""SELECT invoices.id, invoices.invoice_no || ' - ' || clients.name AS name FROM invoices LEFT JOIN clients ON clients.id=invoices.client_id ORDER BY invoices.id DESC"""}
    if table not in allowed: return []
    with closing(db()) as con:
        cur = con.cursor(); cur.execute(allowed[table]); rows = cur.fetchall()
    return [(row["id"], row["name"]) for row in rows]

RECORDS = {
    "clients":{"title":"Client Management","table":"clients","columns":["id","name","mobile","email","pan","gstin","service"],"fields":[("name","Client Name","text",True),("mobile","Mobile Number","tel",False),("email","Email Address","email",False),("pan","PAN Number","text",False),("gstin","GSTIN","text",False),("service","Services (GST, ITR, Audit etc.)","text",False)]},
    "invoices":{"title":"Invoice Management","table":"invoices","columns":["id","invoice_no","client","invoice_date","amount","gst","balance"],"fields":[("invoice_no","Invoice Number","text",True),("client_id","Select Client","clients",True),("invoice_date","Invoice Date","date",True),("amount","Taxable Amount (₹)","number",True),("gst","GST Amount (₹)","number",False)]},
    "payments":{"title":"Payment Management","table":"payments","columns":["id","invoice_no","client","amount","payment_date","mode"],"fields":[("invoice_id","Select Invoice","invoices",True),("amount","Payment Amount (₹)","number",True),("payment_date","Payment Date","date",True),("mode","Payment Mode","payment_mode",True)]},
    "staff":{"title":"Staff Management","table":"staff","columns":["id","name","mobile","designation","salary"],"fields":[("name","Employee Name","text",True),("mobile","Mobile Number","tel",False),("designation","Designation","text",False),("salary","Monthly Salary (₹)","number",False)]},
    "tasks":{"title":"Work Allocation","table":"tasks","columns":["id","title","client","staff","due_date","status"],"fields":[("title","Work Description","text",True),("client_id","Select Client","clients",False),("staff_id","Assign Staff","staff",True),("due_date","Due Date","date",True),("status","Task Status","task_status",True)]},
    "attendance":{"title":"Staff Attendance","table":"attendance","columns":["id","staff","attendance_date","status"],"fields":[("staff_id","Select Staff","staff",True),("attendance_date","Attendance Date","date",True),("status","Attendance Status","attendance_status",True)]},
    "compliance":{"title":"Compliance Calendar","table":"compliance","columns":["id","title","client","due_date","category","status"],"fields":[("title","Compliance / Filing Name","text",True),("client_id","Select Client","clients",False),("due_date","Due Date","date",True),("category","Category","compliance_category",True),("status","Filing Status","task_status",True)]},
}

def get_record_rows(module):
    with closing(db()) as con:
        cur = con.cursor()
        queries = {
            "clients":"SELECT id,name,mobile,email,pan,gstin,service FROM clients ORDER BY id DESC",
            "invoices":"""SELECT i.id,i.invoice_no,c.name AS client,i.invoice_date,i.amount,i.gst,ROUND(i.amount + COALESCE(i.gst,0) - COALESCE(p.paid,0),2) AS balance FROM invoices i LEFT JOIN clients c ON c.id=i.client_id LEFT JOIN (SELECT invoice_id,SUM(amount) AS paid FROM payments GROUP BY invoice_id) p ON p.invoice_id=i.id ORDER BY i.id DESC""",
            "payments":"""SELECT p.id,i.invoice_no,c.name AS client,p.amount,p.payment_date,p.mode FROM payments p JOIN invoices i ON i.id=p.invoice_id LEFT JOIN clients c ON c.id=i.client_id ORDER BY p.id DESC""",
            "staff":"SELECT id,name,mobile,designation,salary FROM staff ORDER BY id DESC",
            "tasks":"""SELECT t.id,t.title,c.name AS client,s.name AS staff,t.due_date,t.status FROM tasks t LEFT JOIN clients c ON c.id=t.client_id LEFT JOIN staff s ON s.id=t.staff_id ORDER BY t.id DESC""",
            "attendance":"""SELECT a.id,s.name AS staff,a.attendance_date,a.status FROM attendance a JOIN staff s ON s.id=a.staff_id ORDER BY a.attendance_date DESC,a.id DESC""",
            "compliance":"""SELECT co.id,co.title,c.name AS client,co.due_date,co.category,co.status FROM compliance co LEFT JOIN clients c ON c.id=co.client_id ORDER BY co.due_date ASC""",
        }
        cur.execute(queries[module]); return cur.fetchall()

RECORD_TEMPLATE = """<div class="panel"><div class="d-flex justify-content-between align-items-center mb-3"><div><div class="panel-title mb-1">Add New Record</div><div class="subtitle">Enter the information below</div></div><i class="bi bi-plus-circle fs-3 text-secondary"></i></div>
<form method="POST" class="row g-3">{% for field in fields %}<div class="col-12 col-md-6 col-lg-4"><label class="form-label">{{field.label}} {% if field.required %}<span class="text-danger">*</span>{% endif %}</label>
{% if field.kind in ['clients','staff','invoices'] %}<select class="form-select" name="{{field.name}}" {% if field.required %}required{% endif %}><option value="">Select {{field.label}}</option>{% for value,label in field.options %}<option value="{{value}}">{{label}}</option>{% endfor %}</select>
{% elif field.kind in ['payment_mode','task_status','attendance_status','compliance_category'] %}<select class="form-select" name="{{field.name}}" {% if field.required %}required{% endif %}><option value="">Select {{field.label}}</option>{% for option in field.options %}<option value="{{option}}">{{option}}</option>{% endfor %}</select>
{% else %}<input class="form-control" name="{{field.name}}" type="{{field.kind}}" placeholder="{{field.label}}" {% if field.kind == 'number' %}step="0.01" min="0"{% endif %} {% if field.name in ['invoice_date','payment_date','attendance_date','due_date'] %}value="{{today}}"{% endif %} {% if field.required %}required{% endif %}>{% endif %}</div>{% endfor %}
<div class="col-12"><button type="submit" class="btn btn-primary"><i class="bi bi-save me-2"></i>Save Record</button></div></form></div>
<div class="panel"><div class="d-flex justify-content-between align-items-center mb-3"><div><div class="panel-title mb-1">All Records</div><div class="subtitle">{{rows|length}} records available</div></div><span class="badge bg-light text-dark">{{rows|length}} Total</span></div>
<div class="table-responsive"><table class="table table-hover"><thead><tr>{% for column in columns %}<th>{{column.replace('_',' ').title()}}</th>{% endfor %}</tr></thead><tbody>
{% for row in rows %}<tr>{% for column in columns %}<td>{% if column == 'status' %}<span class="status {{status_class(row[column])}}">{{row[column] or '-'}}</span>{% elif column in ['amount','gst','balance','salary'] %}{% if row[column] is not none %}₹{{"{:,.2f}".format(row[column]|float)}}{% else %}-{% endif %}{% else %}{{row[column] if row[column] is not none else '-'}}{% endif %}</td>{% endfor %}</tr>
{% else %}<tr><td colspan="{{columns|length}}" class="text-center text-secondary py-4"><i class="bi bi-inbox fs-3 d-block mb-2"></i>No records available yet.</td></tr>{% endfor %}</tbody></table></div></div>"""

def make_record_field(field):
    name, label, kind, required = field; options = []
    if kind in ["clients","staff","invoices"]: options = get_options(kind)
    elif kind == "payment_mode": options = ["UPI","NEFT","RTGS","IMPS","Cash","Cheque","Other"]
    elif kind == "task_status": options = ["Pending","In Progress","Completed"]
    elif kind == "attendance_status": options = ["Present","Absent","Leave","Half Day"]
    elif kind == "compliance_category": options = ["GST","Income Tax","TDS","Audit","ROC","Other"]
    return {"name":name,"label":label,"kind":kind,"required":required,"options":options}

def record_page(module):
    config = RECORDS[module]
    if request.method == "POST":
        fields = config["fields"]; columns = [f[0] for f in fields]; values = []
        for field in fields:
            name, label, kind, required = field
            value = request.form.get(name, "").strip()
            if required and not value:
                flash(f"{label} is required.", "danger"); return redirect(url_for(module))
            if kind == "number":
                try:
                    number = float(value or 0)
                    if number < 0: raise ValueError()
                    value = number
                except ValueError:
                    flash(f"Please enter a valid {label}.", "danger"); return redirect(url_for(module))
            elif kind in ["clients","staff","invoices"]:
                if value:
                    try: value = int(value)
                    except ValueError: flash(f"Invalid selection for {label}.", "danger"); return redirect(url_for(module))
                else: value = None
            elif kind in ["payment_mode","task_status","attendance_status","compliance_category"]:
                allowed = {"payment_mode":["UPI","NEFT","RTGS","IMPS","Cash","Cheque","Other"],"task_status":["Pending","In Progress","Completed"],"attendance_status":["Present","Absent","Leave","Half Day"],"compliance_category":["GST","Income Tax","TDS","Audit","ROC","Other"]}
                if value not in allowed[kind]: flash(f"Invalid selection for {label}.", "danger"); return redirect(url_for(module))
            values.append(value)
        try:
            with closing(db()) as con:
                cur = con.cursor()
                if module == "attendance":
                    if USE_POSTGRES:
                        cur.execute("""INSERT INTO attendance (staff_id,attendance_date,status) VALUES(%s,%s,%s) ON CONFLICT(staff_id,attendance_date) DO UPDATE SET status=EXCLUDED.status""", tuple(values))
                    else:
                        cur.execute("""INSERT INTO attendance (staff_id,attendance_date,status) VALUES(?,?,?) ON CONFLICT(staff_id,attendance_date) DO UPDATE SET status=excluded.status""", tuple(values))
                else:
                    sql = f"INSERT INTO {config['table']} ({','.join(columns)}) VALUES({ph(len(columns))})"
                    cur.execute(q(sql), tuple(values))
                con.commit()
            flash("Record saved successfully!", "success")
        except Exception as e:
            print("DB Error:", e)
            flash("Could not save record. Check duplicate entries.", "danger")
        return redirect(url_for(module))
    rows = get_record_rows(module)
    fields = [make_record_field(f) for f in config["fields"]]
    content = render_template_string(RECORD_TEMPLATE, fields=fields, rows=rows, columns=config["columns"], today=date.today().isoformat(), status_class=status_class)
    return render_page(config["title"], module, content)

@app.route("/clients", methods=["GET","POST"])
@login_required
def clients(): return record_page("clients")
@app.route("/invoices", methods=["GET","POST"])
@login_required
def invoices(): return record_page("invoices")
@app.route("/payments", methods=["GET","POST"])
@login_required
def payments(): return record_page("payments")
@app.route("/staff", methods=["GET","POST"])
@login_required
def staff(): return record_page("staff")
@app.route("/tasks", methods=["GET","POST"])
@login_required
def tasks(): return record_page("tasks")
@app.route("/attendance", methods=["GET","POST"])
@login_required
def attendance(): return record_page("attendance")
@app.route("/compliance", methods=["GET","POST"])
@login_required
def compliance(): return record_page("compliance")

@app.errorhandler(404)
def page_not_found(error):
    return render_page("Page Not Found", "", """<div class="panel text-center p-5"><h3>Page Not Found</h3><a href="/" class="btn btn-primary">Back to Dashboard</a></div>"""), 404
@app.errorhandler(500)
def server_error(error):
    return render_page("Server Error", "", """<div class="panel text-center p-5"><h3>Something went wrong</h3><a href="/" class="btn btn-primary">Back to Dashboard</a></div>"""), 500

if __name__ == "__main__":
    initialize()
    print("CA PRACTICE PRO - http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False)
    