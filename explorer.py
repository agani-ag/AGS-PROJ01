#!/usr/bin/env python3
"""
JK Traders - Supabase Data Explorer
-----------------------------------
A small, dependency-free (stdlib only) web app that connects to the Supabase
backend using credentials in .env, lists the tables, shows their data, and
renders charts.

Run:   python explorer.py
Open:  http://127.0.0.1:8777

Notes
- Uses only the Python standard library. Chart.js is loaded from a CDN in the
  browser (needs internet).
- Optional login: enter the app's email + password to authenticate. With a
  valid session, row-level-security-protected tables (products, expenses, ...)
  become readable as that owner. Without login, only tables with open policies
  are visible.
- Read-only: this app never writes, updates or deletes anything.
"""
import json
import os
import urllib.request
import urllib.error
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST, PORT = "127.0.0.1", 8777

# Candidate tables (from the APK analysis). The app probes each one.
CANDIDATE_TABLES = [
    "products", "sales", "stock_history", "purchases", "purchase_entries",
    "supplier_ledger", "stock", "branch_transfer", "packing_labour",
    "transportation", "expenses", "personal_expenditure", "settings",
    "saved_bills", "customers", "suppliers", "staff", "categories",
]


def load_env(path):
    env = {}
    p = Path(path)
    if not p.exists():
        return env
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


ENV = load_env(Path(__file__).resolve().parent / ".env")
SB_URL = ENV.get("SUPABASE_URL", "").rstrip("/")
SB_KEY = ENV.get("SUPABASE_PUBLISHABLE_KEY") or ENV.get("SUPABASE_ANON_KEY", "")
SB_USER = ENV.get("USERNAME", "")
SB_PASS = ENV.get("PASSWORD", "")

# Server-side cached session token (from auto-login with .env USERNAME/PASSWORD).
SERVER = {"token": None, "user": None}


def sb_request(method, path, token=None, body=None, extra_headers=None):
    """Call Supabase. Returns (status, headers_dict, parsed_json_or_text)."""
    url = f"{SB_URL}{path}"
    headers = {"apikey": SB_KEY, "Authorization": f"Bearer {token or SB_KEY}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            hdrs = dict(r.headers.items())
            try:
                return r.status, hdrs, json.loads(raw.decode("utf-8"))
            except Exception:
                return r.status, hdrs, raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            parsed = raw.decode("utf-8", "replace")
        return e.code, dict(e.headers.items()), parsed
    except Exception as e:
        return 0, {}, {"error": f"{type(e).__name__}: {e}"}


def discover_tables(token=None):
    out = []
    for t in CANDIDATE_TABLES:
        status, hdrs, _ = sb_request(
            "GET", f"/rest/v1/{t}?select=*&limit=1", token=token,
            extra_headers={"Prefer": "count=exact", "Range": "0-0"},
        )
        if status == 404:
            continue
        if status in (200, 206):
            cr = hdrs.get("Content-Range", "*/0")
            total = cr.split("/")[-1]
            total = int(total) if total.isdigit() else 0
            out.append({"name": t, "count": total, "status": status})
        elif status in (401, 403):
            out.append({"name": t, "count": None, "status": status})
    return out


def get_rows(table, token=None, limit=1000):
    status, _, data = sb_request(
        "GET", f"/rest/v1/{table}?select=*&limit={limit}", token=token)
    if status in (200, 206) and isinstance(data, list):
        return data
    return []


def login(email, password):
    status, _, data = sb_request(
        "POST", "/auth/v1/token?grant_type=password",
        body={"email": email, "password": password})
    if status == 200 and isinstance(data, dict) and data.get("access_token"):
        return {"ok": True, "access_token": data["access_token"],
                "user": data.get("user", {}).get("email", email)}
    msg = data.get("error_description") or data.get("msg") or data.get("error") \
        or f"Login failed (HTTP {status})"
    return {"ok": False, "error": msg}


def ensure_server_login():
    """Auto-login once using .env USERNAME/PASSWORD; cache token server-side."""
    if SERVER["token"] or not (SB_USER and SB_PASS):
        return SERVER
    r = login(SB_USER, SB_PASS)
    if r.get("ok"):
        SERVER["token"] = r["access_token"]
        SERVER["user"] = r["user"]
    else:
        SERVER["error"] = r.get("error")
    return SERVER


def build_charts(token=None):
    """Aggregate sales/stock/supplier data into chart-ready series."""
    sales = get_rows("sales", token=token, limit=5000)
    charts = {"has_sales": bool(sales)}

    by_day, by_pay, by_prod, by_cust = {}, {}, {}, {}
    total_amount = 0.0
    for s in sales:
        amt = float(s.get("total") or 0)
        total_amount += amt
        day = str(s.get("date") or "")[:10]
        if day:
            by_day[day] = by_day.get(day, 0) + amt
        pay = (s.get("payment_type") or "Unknown").strip() or "Unknown"
        by_pay[pay] = by_pay.get(pay, 0) + amt
        cust = (s.get("customer") or "Unknown").strip() or "Unknown"
        by_cust[cust] = by_cust.get(cust, 0) + amt
        for it in (s.get("items") or []):
            if isinstance(it, dict):
                nm = (it.get("name") or "?").strip()
                by_prod[nm] = by_prod.get(nm, 0) + float(it.get("total") or 0)

    def top(d, n=10):
        items = sorted(d.items(), key=lambda kv: kv[1], reverse=True)[:n]
        return {"labels": [k for k, _ in items], "values": [round(v, 2) for _, v in items]}

    days = sorted(by_day)
    charts["sales_count"] = len(sales)
    charts["sales_total"] = round(total_amount, 2)
    charts["date_range"] = f"{days[0]} \u2192 {days[-1]}" if days else "-"
    charts["daily"] = {"labels": days, "values": [round(by_day[d], 2) for d in days]}
    charts["payment"] = {"labels": list(by_pay), "values": [round(v, 2) for v in by_pay.values()]}
    charts["products"] = top(by_prod)
    charts["customers"] = top(by_cust)

    # Stock movements
    stock = get_rows("stock_history", token=token, limit=5000)
    add = sum(float(r.get("qty") or 0) for r in stock if str(r.get("type")).upper() == "ADD")
    rem = sum(float(r.get("qty") or 0) for r in stock if str(r.get("type")).upper() != "ADD")
    charts["stock"] = {"labels": ["Added", "Out/Sold"], "values": [add, rem], "count": len(stock)}

    # Supplier ledger: paid vs pending
    sl = get_rows("supplier_ledger", token=token, limit=5000)
    paid = sum(float(r.get("amount") or 0) - float(r.get("pending_amount") or 0) for r in sl)
    pending = sum(float(r.get("pending_amount") or 0) for r in sl)
    charts["supplier"] = {"labels": ["Paid", "Pending"],
                          "values": [round(paid, 2), round(pending, 2)], "count": len(sl)}
    return charts


# --------------------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, default=str)
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _token(self):
        # Prefer an explicit client token; else fall back to the auto-login token.
        return self.headers.get("X-SB-Token") or SERVER.get("token")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(u.query)
        if u.path == "/":
            return self._send(200, PAGE, "text/html")
        if u.path == "/api/config":
            return self._send(200, {"url": SB_URL, "key_set": bool(SB_KEY),
                                    "has_env_login": bool(SB_USER and SB_PASS),
                                    "key_preview": (SB_KEY[:22] + "...") if SB_KEY else ""})
        if u.path == "/api/autologin":
            s = ensure_server_login()
            if s.get("token"):
                return self._send(200, {"ok": True, "user": s.get("user")})
            return self._send(200, {"ok": False, "error": s.get("error", "no .env credentials")})
        if u.path == "/api/tables":
            return self._send(200, discover_tables(self._token()))
        if u.path == "/api/table":
            name = qs.get("name", [""])[0]
            if name not in CANDIDATE_TABLES:
                return self._send(400, {"error": "unknown table"})
            return self._send(200, get_rows(name, self._token()))
        if u.path == "/api/charts":
            return self._send(200, build_charts(self._token()))
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        if u.path == "/api/login":
            return self._send(200, login(body.get("email", ""), body.get("password", "")))
        return self._send(404, {"error": "not found"})


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>JK Traders — Data Explorer</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
  :root{--bg:#0f1115;--card:#171a21;--line:#262b35;--txt:#e6e8ec;--mut:#9aa3af;--accent:#7c5cff;--green:#2fbf71;--red:#ff5c6c;--amber:#ffb020;}
  *{box-sizing:border-box}
  body{margin:0;font-family:system-ui,Segoe UI,Roboto,"Noto Sans Tamil",sans-serif;background:var(--bg);color:var(--txt)}
  header{padding:16px 22px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:14px;flex-wrap:wrap}
  header h1{font-size:18px;margin:0}
  .pill{font-size:12px;color:var(--mut);background:var(--card);border:1px solid var(--line);padding:4px 10px;border-radius:999px}
  .wrap{padding:22px;max-width:1200px;margin:0 auto}
  .banner{background:#2a1416;border:1px solid #5a2630;color:#ffd7db;padding:12px 16px;border-radius:12px;margin-bottom:18px;font-size:14px}
  .banner b{color:#ff8a94}
  .grid{display:grid;gap:16px}
  .cards{grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}
  .card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px}
  .card h3{margin:0 0 6px;font-size:12px;color:var(--mut);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
  .card .big{font-size:26px;font-weight:700}
  .charts{grid-template-columns:repeat(auto-fit,minmax(340px,1fr));margin-top:16px}
  .chart-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;min-height:300px}
  .chart-card h3{margin:0 0 10px;font-size:14px}
  .tabs{display:flex;gap:8px;margin:18px 0}
  .tab{padding:8px 14px;border:1px solid var(--line);background:var(--card);border-radius:10px;cursor:pointer;color:var(--mut);font-size:14px}
  .tab.active{color:#fff;border-color:var(--accent);background:#20182f}
  .row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
  input,select,button{font:inherit}
  input{background:#0c0e12;border:1px solid var(--line);color:var(--txt);padding:9px 11px;border-radius:9px}
  button{background:var(--accent);border:none;color:#fff;padding:9px 16px;border-radius:9px;cursor:pointer}
  button.ghost{background:var(--card);border:1px solid var(--line);color:var(--txt)}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);white-space:nowrap;max-width:320px;overflow:hidden;text-overflow:ellipsis}
  th{color:var(--mut);position:sticky;top:0;background:var(--card)}
  .tablewrap{overflow:auto;max-height:70vh;border:1px solid var(--line);border-radius:12px}
  .tlist{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px}
  .chip{padding:7px 12px;border:1px solid var(--line);background:var(--card);border-radius:999px;cursor:pointer;font-size:13px}
  .chip.locked{opacity:.5}
  .chip .c{color:var(--accent);font-weight:700}
  .muted{color:var(--mut)}
  .hidden{display:none}
</style>
</head>
<body>
<header>
  <h1>JK&nbsp;Traders · Data Explorer</h1>
  <span class="pill" id="conn">connecting…</span>
  <span style="flex:1"></span>
  <div class="row">
    <input id="email" placeholder="email (optional login)" style="width:200px"/>
    <input id="password" type="password" placeholder="password" style="width:150px"/>
    <button id="loginBtn">Login</button>
    <span class="pill" id="who">not logged in</span>
  </div>
</header>
<div class="wrap">
  <div class="banner" id="secBanner">
    <b>Security check:</b> <span id="secText">checking which tables are readable without a login…</span>
  </div>

  <div class="tabs">
    <div class="tab active" data-t="overview">Overview</div>
    <div class="tab" data-t="tables">Tables &amp; Data</div>
  </div>

  <!-- OVERVIEW -->
  <section id="overview">
    <div class="grid cards">
      <div class="card"><h3>Sales records</h3><div class="big" id="kSalesN">—</div></div>
      <div class="card"><h3>Total sales value</h3><div class="big" id="kSalesV">—</div></div>
      <div class="card"><h3>Date range</h3><div class="big" id="kRange" style="font-size:15px">—</div></div>
      <div class="card"><h3>Stock moves</h3><div class="big" id="kStock">—</div></div>
    </div>
    <div class="grid charts">
      <div class="chart-card"><h3>Daily sales (₹)</h3><canvas id="cDaily"></canvas></div>
      <div class="chart-card"><h3>Payment type (₹)</h3><canvas id="cPay"></canvas></div>
      <div class="chart-card"><h3>Top products (₹)</h3><canvas id="cProd"></canvas></div>
      <div class="chart-card"><h3>Top customers (₹)</h3><canvas id="cCust"></canvas></div>
      <div class="chart-card"><h3>Stock: added vs out</h3><canvas id="cStock"></canvas></div>
      <div class="chart-card"><h3>Supplier: paid vs pending (₹)</h3><canvas id="cSup"></canvas></div>
    </div>
  </section>

  <!-- TABLES -->
  <section id="tables" class="hidden">
    <div class="tlist" id="tlist"></div>
    <div id="tableInfo" class="muted" style="margin-bottom:8px"></div>
    <div class="tablewrap"><table id="dataTable"><thead></thead><tbody></tbody></table></div>
  </section>
</div>

<script>
let TOKEN = null;
const charts = {};
const api = (p, opt={}) => fetch(p, {...opt, headers:{...(opt.headers||{}), ...(TOKEN?{'X-SB-Token':TOKEN}:{})}}).then(r=>r.json());
const fmt = n => '₹' + Number(n||0).toLocaleString('en-IN');

document.querySelectorAll('.tab').forEach(t=>t.onclick=()=>{
  document.querySelectorAll('.tab').forEach(x=>x.classList.remove('active'));
  t.classList.add('active');
  overview.classList.toggle('hidden', t.dataset.t!=='overview');
  tables.classList.toggle('hidden', t.dataset.t!=='tables');
});

async function boot(){
  const cfg = await api('/api/config');
  document.getElementById('conn').textContent = cfg.key_set ? ('connected · '+cfg.url.replace('https://','')) : 'no key in .env';
  if(cfg.has_env_login){
    const r = await api('/api/autologin');
    if(r.ok){ document.getElementById('who').textContent = 'auto-logged in: '+r.user;
      document.getElementById('email').value=''; }
    else { document.getElementById('who').textContent = 'auto-login failed'; }
  }
  await refresh();
}

async function refresh(){
  await loadTables();
  await loadCharts();
}

async function loadTables(){
  const tl = await api('/api/tables');
  // security banner: which tables readable w/o login
  if(!TOKEN){
    const open = tl.filter(t=>t.count!==null && t.count>0).map(t=>t.name);
    const sb = document.getElementById('secText');
    if(open.length){
      sb.innerHTML = 'these tables are readable <b>without any login</b> (row-level security is OFF on them): <b>'+open.join(', ')+'</b>. Anyone with the app\'s key can read this data. Fix the RLS policies on these tables.';
    } else {
      document.getElementById('secBanner').style.display='none';
    }
  } else {
    document.getElementById('secBanner').style.display='none';
  }
  const box = document.getElementById('tlist'); box.innerHTML='';
  tl.forEach(t=>{
    const c = document.createElement('div');
    const locked = t.count===null;
    c.className = 'chip'+(locked?' locked':'');
    c.innerHTML = t.name + ' · ' + (locked?'🔒 login needed':'<span class="c">'+t.count+'</span>');
    if(!locked) c.onclick = ()=>showTable(t.name);
    box.appendChild(c);
  });
}

async function showTable(name){
  const rows = await api('/api/table?name='+encodeURIComponent(name));
  document.getElementById('tableInfo').textContent = name+' — '+rows.length+' rows loaded';
  const cols = rows.length ? Object.keys(rows[0]) : [];
  const thead = document.querySelector('#dataTable thead');
  const tbody = document.querySelector('#dataTable tbody');
  thead.innerHTML = '<tr>'+cols.map(c=>'<th>'+c+'</th>').join('')+'</tr>';
  tbody.innerHTML = rows.map(r=>'<tr>'+cols.map(c=>{
    let v=r[c]; if(v && typeof v==='object') v=JSON.stringify(v);
    return '<td title="'+String(v??'').replace(/"/g,'&quot;')+'">'+(v??'')+'</td>';
  }).join('')+'</tr>').join('');
}

const palette = ['#7c5cff','#2fbf71','#ffb020','#ff5c6c','#29b6f6','#ab47bc','#26a69a','#ffa726','#8d6e63','#78909c'];
function draw(id,type,labels,values,label){
  if(charts[id]) charts[id].destroy();
  const ctx=document.getElementById(id);
  charts[id]=new Chart(ctx,{type,data:{labels,datasets:[{label:label||'',data:values,
    backgroundColor:type==='line'?'rgba(124,92,255,.2)':palette,borderColor:type==='line'?'#7c5cff':palette,
    borderWidth:type==='line'?2:0,fill:type==='line',tension:.3}]},
    options:{plugins:{legend:{display:type!=='bar'&&type!=='line',labels:{color:'#9aa3af'}}},
    scales:(type==='doughnut'||type==='pie')?{}:{x:{ticks:{color:'#9aa3af',maxrotation:60,minRotation:0},grid:{color:'#20242c'}},y:{ticks:{color:'#9aa3af'},grid:{color:'#20242c'}}}}});
}

async function loadCharts(){
  const d = await api('/api/charts');
  document.getElementById('kSalesN').textContent = d.sales_count ?? 0;
  document.getElementById('kSalesV').textContent = fmt(d.sales_total);
  document.getElementById('kRange').textContent = d.date_range || '-';
  document.getElementById('kStock').textContent = (d.stock?.count ?? 0);
  if(d.has_sales){
    draw('cDaily','line',d.daily.labels,d.daily.values,'₹/day');
    draw('cPay','doughnut',d.payment.labels,d.payment.values);
    draw('cProd','bar',d.products.labels,d.products.values,'₹');
    draw('cCust','bar',d.customers.labels,d.customers.values,'₹');
  }
  draw('cStock','doughnut',d.stock.labels,d.stock.values);
  draw('cSup','doughnut',d.supplier.labels,d.supplier.values);
}

document.getElementById('loginBtn').onclick = async ()=>{
  const email=document.getElementById('email').value.trim();
  const password=document.getElementById('password').value;
  if(!email||!password){alert('Enter email and password');return;}
  const r = await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({email,password})}).then(x=>x.json());
  if(r.ok){ TOKEN=r.access_token; document.getElementById('who').textContent='logged in: '+r.user; await refresh(); }
  else alert('Login failed: '+r.error);
};

boot();
</script>
</body>
</html>"""


def main():
    if not SB_URL or not SB_KEY:
        print("!! .env missing SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY")
        print("   Looked next to:", Path(__file__).resolve().parent / ".env")
        return
    print(f"JK Traders Data Explorer")
    print(f"  backend : {SB_URL}")
    print(f"  open    : http://{HOST}:{PORT}")
    print(f"  (Ctrl+C to stop)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
