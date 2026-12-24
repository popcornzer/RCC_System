import json
import os
import re
from datetime import datetime, timedelta, timezone
from html import escape as h

import pandas as pd
import psycopg2
import psycopg2.extras
import streamlit as st

from carry import period_for, plan_carry, prev_period, spend_total, split_amounts
from export import build_pdf, build_xlsx

st.set_page_config(page_title="RCC Tracker", page_icon="⚡", layout="centered",
                   initial_sidebar_state="collapsed")

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
TH_M = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]
NAMES = ["Pop", "Tim", "Mom", "k-bank", "EXAT"]
PEOPLE = [""] + NAMES
TZ = timezone(timedelta(hours=7))              # เวลาไทย (เซิร์ฟเวอร์รันเป็น UTC)


def today_th():
    return datetime.now(TZ).date()


PCLS = {"Pop": "pop", "Tim": "tim", "Mom": "mom", "k-bank": "kb", "EXAT": "ex"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+Thai:wght@400;500;600;700&display=swap');
.stApp, .stApp p, .stApp label, .stApp button, .stApp input, .stApp textarea,
.stApp h1, .stApp h2, .stApp h3 {font-family:'Inter','Noto Sans Thai',sans-serif;}
.stApp {background:#f5f7fb !important;}
#MainMenu, footer {visibility:hidden;}
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"] {display:none !important;}
.block-container {padding:0 .8rem 7rem !important; max-width:720px;}
div[data-baseweb="popover"] {z-index:1000002 !important;}

/* ช่องกรอก/เลือก สไตล์เรียบ */
[data-baseweb="select"] > div, [data-baseweb="input"], .stTextInput input, .stNumberInput input {
  border-radius:12px !important; border-color:#e3e8f0 !important; background:#fff !important; box-shadow:none !important;}

/* แถวที่ต้องอยู่บรรทัดเดียวกันแม้บนมือถือ */
.st-key-topbar [data-testid="stHorizontalBlock"],
div[class*="st-key-row_"] [data-testid="stHorizontalBlock"] {
  flex-direction:row !important; flex-wrap:nowrap !important; gap:.4rem !important; align-items:center;}
.st-key-topbar [data-testid="stColumn"],
div[class*="st-key-row_"] [data-testid="stColumn"] {min-width:0 !important;}
.st-key-topbar [data-testid="stColumn"]:first-child {flex:0 0 34% !important; width:34% !important;}
.st-key-topbar [data-testid="stColumn"]:last-child {flex:1 1 0 !important; width:auto !important;}
div[class*="st-key-row_"] [data-testid="stColumn"]:first-child {flex:1 1 auto !important; width:auto !important;}
div[class*="st-key-row_"] [data-testid="stColumn"]:not(:first-child) {flex:0 0 40px !important; width:40px !important;}

/* แถบเลือกปี/งวด ติดบนสุดเสมอ */
.st-key-topbar, [data-testid="stLayoutWrapper"]:has(> .st-key-topbar) {
  position:sticky; top:0; z-index:90; background:#f5f7fb; padding:.55rem .8rem .4rem; margin:0 -.8rem;}
.st-key-topbar [data-baseweb="select"] > div {min-height:44px; border:1px solid #e3e8f0 !important;}

/* การ์ดรายการ (มือถือ) */
div[class*="st-key-row_"] {background:#fff; border:1px solid #e8ecf4; border-radius:16px; padding:10px 12px; margin-bottom:8px;}
div[class*="st-key-row_"] button {min-height:34px; width:34px; padding:0; border-radius:10px; border:1px solid #e3e8f0; background:#fff;}
div[class*="st-key-row_"] [data-testid="stMarkdownContainer"] {margin-bottom:0 !important;}
.tx {display:grid; grid-template-columns:1fr auto; grid-template-areas:"main amt" "meta meta"; gap:2px 8px; align-items:start;}
.tx-main {grid-area:main; min-width:0;} .tx-amt {grid-area:amt;} .tx-meta {grid-area:meta; display:flex; flex-wrap:wrap; gap:4px; margin-top:4px;}
.tx-date {display:none; grid-area:date;}
.tx-title {font-weight:500; font-size:.95rem; color:#0f172a; word-break:break-word;}
.tx-amt {font-weight:600; font-size:.98rem; color:#1d4ed8; white-space:nowrap; text-align:right;}
.tx-desc {color:#94a3b8; font-size:.72rem; margin-top:3px;}
.th {display:none;}
.chip {border-radius:999px; padding:1px 8px; font-size:.68rem; background:#f1f5f9; color:#475569;}
.chip.card {background:#eef2ff; color:#4338ca;}
.chip.inst {background:#fff4e0; color:#b45309;}
.chip.p-pop {background:#e0f2fe; color:#0369a1;}
.chip.p-tim {background:#ede9fe; color:#6d28d9;}
.chip.p-mom {background:#d1fae5; color:#047857;}
.chip.p-kb {background:#ffedd5; color:#c2410c;}
.chip.p-ex {background:#e2e8f0; color:#334155;}
.txh {display:flex; justify-content:space-between; align-items:baseline; margin:.2rem 0 .5rem;}
.txh b {font-size:1.02rem;} .txh small {color:#94a3b8; font-size:.78rem;}

/* ช่องค้นหา + ตัวกรอง */
.st-key-filters {display:grid !important; grid-template-columns:1fr 1fr; gap:.5rem !important; margin-bottom:.5rem;}
.st-key-filters > *:first-child {grid-column:1/-1;}

/* การ์ดสรุปด้านบน */
.hero {background:linear-gradient(135deg,#2f6bed,#2563eb); color:#fff; border-radius:22px; padding:20px 22px;
  box-shadow:0 12px 28px rgba(37,99,235,.22); margin:.5rem 0 .8rem; position:relative; overflow:hidden;}
.hero::after {content:""; position:absolute; right:-70px; bottom:-90px; width:260px; height:260px; border-radius:50%;
  background:rgba(255,255,255,.07); pointer-events:none;}
.hero-top {display:flex; justify-content:space-between; align-items:center; font-size:.85rem;}
.hero-pill {background:rgba(255,255,255,.18); border:1px solid rgba(255,255,255,.3); border-radius:999px; padding:2px 10px; font-size:.75rem;}
.hero-label {font-size:.8rem; opacity:.88; margin-top:10px;}
.hero-amt {font-size:2.1rem; font-weight:700; line-height:1.15;}
.hero-grid {display:grid; grid-template-columns:repeat(3,1fr); gap:0; margin-top:14px;}
.hero-grid div {padding:0 10px; border-left:1px solid rgba(255,255,255,.25);}
.hero-grid div:first-child {padding-left:0; border-left:none;}
.hero-grid small {display:block; font-size:.68rem; opacity:.85;}
.hero-grid b {font-size:.9rem; font-weight:600;}
.stats {display:grid; grid-template-columns:1fr 1fr; gap:10px; margin:.5rem 0 .8rem;}
.stat {background:#fff; border:1px solid #e8ecf4; border-radius:18px; padding:14px 16px; display:flex; flex-direction:column; justify-content:space-between; gap:8px;}
.stat small {color:#64748b; font-size:.76rem;} .stat b {font-size:1.25rem; font-weight:700; color:#0f172a;} .stat span {color:#94a3b8; font-size:.7rem;}
.sec {font-size:.78rem; font-weight:600; color:#64748b; margin:.7rem 0 .3rem;}

/* การ์ดรายการยอด (บัตร/บุคคล) */
.lcard {background:#fff; border:1px solid #e8ecf4; border-radius:18px; padding:14px 16px 8px; margin-bottom:12px;}
.lcard h4 {margin:0 0 4px; font-size:.95rem; font-weight:600;}
.lrow {display:flex; justify-content:space-between; gap:8px; padding:9px 0; border-top:1px solid #f1f4f9; font-size:.88rem;}
.lrow small {color:#94a3b8; margin-left:4px;} .lrow b {font-weight:600; white-space:nowrap;}
.lgrid {display:grid; grid-template-columns:1fr 1fr; column-gap:18px;}

/* แท็บแผนปี */
.ph {display:flex; justify-content:space-between; align-items:center; margin:14px 2px 6px; font-size:1rem;}
.ph b {color:#0f172a;} .ph span {font-weight:600; color:#1d4ed8;}
.ptag {font-size:.7rem; border-radius:999px; padding:1px 9px; margin-left:6px; font-weight:500;}
.ptag.inc {background:#d1fae5; color:#047857;} .ptag.exp {background:#e0e7ff; color:#3730a3;}
.pbar {height:8px; border-radius:9px; background:rgba(255,255,255,.25); margin-top:14px; overflow:hidden;}
.pbar i {display:block; height:100%; background:#fff;}

/* ปุ่มเพิ่มรายการลอยกลางล่าง */
.st-key-fab {position:fixed !important; left:50%; transform:translateX(-50%);
  bottom:calc(18px + env(safe-area-inset-bottom)); z-index:100; width:auto !important;}
.st-key-fab button {background:#2563eb; border:none; border-radius:999px;
  padding:.7rem 1.3rem; box-shadow:0 10px 24px rgba(37,99,235,.4);}
.st-key-fab button p {color:#fff !important; font-weight:600; font-size:1.02rem; margin:0;}

/* ===== หน้าจอคอม (กว้าง ≥ 1000px) ===== */
@media (min-width:1000px) {
  .block-container {max-width:1240px !important;}
  .st-key-topbar [data-testid="stHorizontalBlock"] {max-width:440px;}
  .st-key-side, .st-key-plan_side {position:sticky; top:84px;}
  .st-key-fab {left:auto !important; right:40px; transform:none !important;}
  .hero {padding:24px 28px; min-height:178px; margin-top:0;} .hero-amt {font-size:2.5rem;}
  .stats {margin-top:0; height:calc(100% - .8rem);} .stat {padding:18px 20px;} .stat b {font-size:1.7rem;}
  /* ตารางรายการ */
  .st-key-txcard {background:#fff; border:1px solid #e8ecf4; border-radius:20px; padding:18px 22px 10px;}
  .st-key-filters {grid-template-columns:2fr 1fr 1fr;} .st-key-filters > *:first-child {grid-column:auto;}
  .st-key-txcard div[class*="st-key-row_"] {background:none; border:none; border-bottom:1px solid #eef1f6; border-radius:0; padding:8px 0; margin:0;}
  .tx {grid-template-columns:1.7fr 1.5fr .8fr .9fr; grid-template-areas:"main meta date amt"; gap:12px; align-items:center;}
  .tx-meta {margin-top:0;} .tx-date {display:block; color:#94a3b8; font-size:.8rem;} .only-m {display:none;}
  .th {display:grid; grid-template-columns:1.7fr 1.5fr .8fr .9fr; gap:12px; padding:8px 94px 8px 0;
       border-bottom:1px solid #eef1f6; color:#94a3b8; font-size:.72rem; font-weight:600;}
  .th span:last-child {text-align:right;}
}
/* จอกลาง: ซ้อนเป็นคอลัมน์เดียว */
@media (max-width:999px) {
  .st-key-main_cols [data-testid="stHorizontalBlock"], .st-key-plan_cols [data-testid="stHorizontalBlock"],
  .st-key-top_cols [data-testid="stHorizontalBlock"] {flex-wrap:wrap !important;}
  .st-key-main_cols [data-testid="stColumn"], .st-key-plan_cols [data-testid="stColumn"],
  .st-key-top_cols [data-testid="stColumn"] {flex:1 1 100% !important; width:100% !important; min-width:100% !important;}
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def secret(key):
    try:
        return st.secrets[key]
    except Exception:
        return os.environ.get(key)


@st.cache_resource(ttl=1800)
def get_conn():
    """เชื่อมต่อ DB ครั้งเดียวแล้วใช้ซ้ำ (เดิมเปิดการเชื่อมต่อใหม่ทุก query ทำให้ช้า)"""
    conn = psycopg2.connect(secret("DATABASE_URL"), keepalives=1, keepalives_idle=30,
                            keepalives_interval=10, keepalives_count=3)
    conn.autocommit = True
    return conn


def _exec(query, params, fetch, many):
    for attempt in (1, 2):
        conn = get_conn()
        try:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                if many:
                    cur.executemany(query, params)
                    return None
                cur.execute(query, params)
                return cur.fetchall() if fetch else None
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            get_conn.clear()          # Neon ตัดการเชื่อมต่อตอน idle → เชื่อมต่อใหม่แล้วลองอีกครั้ง
            if attempt == 2:
                raise


@st.cache_data(ttl=20, show_spinner=False)
def _read(query, params):
    return _exec(query, params, True, False)


def run(query, params=None, fetch=False, many=False):
    if fetch:
        return _read(query, tuple(params) if params else None)
    _exec(query, params, False, many)
    _read.clear()                      # มีการเขียนข้อมูล → ล้างแคชการอ่าน


def plabel(p):
    try:
        y, m = p.split("-")
        return f"{MONTHS[int(m) - 1]} {y}"
    except Exception:
        return p


def has(x):
    return x is not None and not pd.isna(x)


def iv(x):
    return int(x) if has(x) else 0


def dash(x):
    return x if x else "-"


def money(x):
    return f"฿{x:,.2f}"


def inst_txt(no, tot):
    if not has(no):
        return ""
    return f"{int(no)}/{int(tot)}" if has(tot) else f"#{int(no)}"


def blank(s):
    return s.fillna("").astype(str).str.strip().isin(["", "-"])


# ---------- รหัสผ่าน ----------
pw = secret("APP_PASSWORD")
if pw and not st.session_state.get("ok"):
    st.title("⚡ RCC Tracker")
    x = st.text_input("รหัสผ่าน", type="password")
    if x:
        if x == pw:
            st.session_state["ok"] = True
            st.rerun()
        else:
            st.error("รหัสผ่านไม่ถูกต้อง")
    st.stop()


@st.cache_resource
def init_db():
    run("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    run("CREATE TABLE IF NOT EXISTS period_salary (period TEXT PRIMARY KEY, salary NUMERIC NOT NULL)")
    run("ALTER TABLE expense_types ADD COLUMN IF NOT EXISTS bill_day INT")
    run("CREATE TABLE IF NOT EXISTS yearly_plan (id SERIAL PRIMARY KEY, year INT NOT NULL, kind TEXT NOT NULL, "
        "grp TEXT NOT NULL, item TEXT NOT NULL, amount NUMERIC NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '')")
    run("CREATE TABLE IF NOT EXISTS trash (id SERIAL PRIMARY KEY, src TEXT NOT NULL, data JSONB NOT NULL, "
        "deleted_at TIMESTAMPTZ NOT NULL DEFAULT now())")
    if not run("SELECT 1 FROM settings WHERE key='plan_seed_2026'", fetch=True):     # ใส่ข้อมูลตั้งต้นครั้งเดียว
        run("INSERT INTO yearly_plan (year,kind,grp,item,amount,note) VALUES (%s,%s,%s,%s,%s,%s)", [
            (2026, "income", "รายรับ", "Bonus", 136000, "โบนัสสิ้นปี (ประมาณการ)"),
            (2026, "expense", "รถ", "ประกันรถ", 14584, ""),
            (2026, "expense", "รถ", "ภาษีรถ", 2037, ""),
            (2026, "expense", "รถ", "เช็กระยะ 2 ครั้ง", 7000, ""),
            (2026, "expense", "ประกัน", "ประกันสุขภาพ", 20248, "aia"),
            (2026, "expense", "ท่องเที่ยว", "เที่ยวเกาหลี", 30000, "")], many=True)
        run("INSERT INTO settings (key,value) VALUES ('plan_seed_2026','1') ON CONFLICT (key) DO NOTHING")
    return True


init_db()

if msg := st.session_state.pop("msg", None):
    st.toast(msg, icon="✅")

# ---------- เลือกปี / งวด ----------
today_p = today_th().strftime("%Y-%m")
_cp = run("SELECT value FROM settings WHERE key='current_period'", fetch=True)
default_p = _cp[0]["value"] if _cp and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", _cp[0]["value"]) else today_p
db_periods = {x["period"] for x in run("SELECT DISTINCT period FROM expenses", fetch=True)}
years = sorted({int(p[:4]) for p in db_periods if p[:4].isdigit()}
               | {today_th().year, today_th().year + 1, int(default_p[:4])})
all_periods = sorted({f"{y}-{m:02d}" for y in years for m in range(1, 13)} | db_periods)
nav = st.session_state.get("nav_ver", 0)      # เปลี่ยนค่านี้เพื่อให้ช่องเลือกกลับไปที่งวดปัจจุบันใหม่
with st.container(key="topbar"):
    cy, cp = st.columns([1, 2])
    year = cy.selectbox("ปี", years, index=years.index(int(default_p[:4])), key=f"year_{nav}",
                        label_visibility="collapsed")
    periods_y = [f"{year}-{m:02d}" for m in range(1, 13)]
    period = cp.selectbox("งวด", periods_y, key=f"period_{year}_{nav}", label_visibility="collapsed",
                          format_func=lambda p: f"งวด {MONTHS[int(p[5:]) - 1]}",
                          index=periods_y.index(default_p) if default_p in periods_y else 0)

# ---------- ฐานเงินเดือนแยกรายงวด ----------
exact = run("SELECT salary::float AS s FROM period_salary WHERE period=%s", (period,), fetch=True)
if exact:
    salary, saved = exact[0]["s"], True
else:
    fb = run("SELECT salary::float AS s FROM period_salary WHERE period < %s ORDER BY period DESC LIMIT 1",
             (period,), fetch=True)
    legacy = run("SELECT value FROM settings WHERE key='salary'", fetch=True)
    salary = fb[0]["s"] if fb else (float(legacy[0]["value"]) if legacy else 0.0)
    saved = False

trows = run("SELECT name, bill_day FROM expense_types ORDER BY id", fetch=True)
cards = [t["name"] for t in trows]
bill_days = {t["name"]: t["bill_day"] for t in trows if t["bill_day"]}
types = [""] + cards

rows = run(
    """SELECT id, period, date, item, type, name, amount::float AS amount, description,
              inst_no, inst_total, recurring
       FROM expenses WHERE period = %s ORDER BY date NULLS FIRST, id""", (period,), fetch=True)
df = pd.DataFrame(rows, columns=["id", "period", "date", "item", "type", "name", "amount",
                                 "description", "inst_no", "inst_total", "recurring"])


# ---------- ถังขยะ: ลบ = ย้ายไปตาราง trash ในคำสั่งเดียว จึงไม่มีทางหายกลางทาง ----------
TRASH_SRC = ("expenses", "yearly_plan")          # whitelist ชื่อตาราง


def move_to_trash(src, rec_id):
    assert src in TRASH_SRC
    run(f"WITH d AS (DELETE FROM {src} WHERE id=%s RETURNING *) "
        "INSERT INTO trash (src, data) SELECT %s, to_jsonb(d) FROM d", (int(rec_id), src))


def restore_from_trash(src, trash_id):
    assert src in TRASH_SRC
    run("WITH t AS (DELETE FROM trash WHERE id=%s AND src=%s RETURNING data) "
        f"INSERT INTO {src} SELECT (jsonb_populate_record(NULL::{src}, data)).* FROM t", (int(trash_id), src))


# ---------- ฟอร์ม / dialog ----------
def do_carry():
    prev_p = prev_period(period)
    src = run("SELECT * FROM expenses WHERE period=%s AND (recurring OR inst_no IS NOT NULL) ORDER BY id",
              (prev_p,), fetch=True)
    have = [(x["item"], x["type"], x["name"]) for x in
            run("SELECT item,type,name FROM expenses WHERE period=%s", (period,), fetch=True)]
    new = plan_carry(src, have)
    if new:
        run("INSERT INTO expenses (period,date,item,type,name,amount,description,inst_no,inst_total,recurring) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            [(period, n["date"], n["item"], n["type"], n["name"], n["amount"], n["description"],
              n["inst_no"], n["inst_total"], n["recurring"]) for n in new], many=True)
    st.session_state["msg"] = f"ยกมา {len(new)} รายการจาก {plabel(prev_p)}"
    st.rerun()


@st.dialog("➕ เพิ่มรายการ")
def add_dialog():
    r = run("SELECT value FROM settings WHERE key='last_add'", fetch=True)
    last = json.loads(r[0]["value"]) if r else {}
    with st.form("quick_add", clear_on_submit=True):
        amount = st.number_input("จำนวนเงิน (฿)", min_value=0.0, step=1.0, format="%.2f")
        item = st.text_input("รายการ", placeholder="เช่น Tops, เติมน้ำมัน")
        typ = st.pills("บัตร", cards, selection_mode="single",
                       default=last.get("type") if last.get("type") in cards else None)
        who = st.pills("ผู้จ่าย", NAMES, selection_mode="single",
                       default=last.get("name") if last.get("name") in NAMES else None)
        split = st.toggle("แบ่งจ่ายหลายคน (สร้างแถวยอดรวมบัตร + แถวแบ่งให้เอง)")
        split_who = st.multiselect("แบ่งระหว่าง (ใช้เมื่อเปิดแบ่งจ่าย)", NAMES, default=["Pop", "Tim"])
        d = st.date_input("วันที่จ่ายจริง", today_th())
        with st.expander("ตัวเลือกเพิ่มเติม (งวด / ผ่อน / หมายเหตุ)"):
            per_sel = st.selectbox("งวดตัดยอด", ["auto"] + all_periods, index=0,
                                   format_func=lambda p: "อัตโนมัติ (ตามวันตัดบัตร)" if p == "auto" else plabel(p))
            i1, i2 = st.columns(2)
            inst_no = i1.number_input("ผ่อน/เก็บ งวดที่ (0 = ไม่มี)", 0, 999, 0)
            inst_total = i2.number_input("จากทั้งหมด (0 = ไม่กำหนด)", 0, 999, 0)
            recurring = st.checkbox("รายการประจำทุกงวด")
            desc = st.text_input("หมายเหตุ")
        if st.form_submit_button("บันทึก", type="primary", width="stretch"):
            typ, who = typ or "", who or ""
            if not item.strip() or amount <= 0:
                st.error("กรุณากรอกรายการและจำนวนเงิน")
            elif inst_total and inst_no > inst_total:
                st.error("งวดที่ต้องไม่มากกว่าจำนวนงวดทั้งหมด")
            elif split and len(split_who) < 2:
                st.error("แบ่งจ่ายต้องเลือกอย่างน้อย 2 คน")
            else:
                per = period_for(d, bill_days.get(typ), period) if per_sel == "auto" else per_sel

                def row(t, n, a):
                    return (per, d, item.strip(), t, n, a, desc.strip(),
                            inst_no or None, inst_total or None, recurring)

                new_rows = []
                if split:
                    if typ:
                        new_rows.append(row(typ, "", amount))          # แถวยอดรวมบัตร
                    new_rows += [row("", n, a) for n, a in zip(split_who, split_amounts(amount, len(split_who)))]
                else:
                    new_rows.append(row(typ, who, amount))
                run("INSERT INTO expenses (period,date,item,type,name,amount,description,inst_no,inst_total,"
                    "recurring) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", new_rows, many=True)
                keep = {"type": typ or last.get("type"), "name": who if (who and not split) else last.get("name")}
                run("INSERT INTO settings (key,value) VALUES ('last_add',%s) "
                    "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value", (json.dumps(keep),))
                st.session_state["msg"] = f"บันทึกแล้ว → งวด {plabel(per)}"
                st.rerun()


def record_form(rec):
    k = f"edit_{int(rec['id'])}"
    with st.form(k):
        c0, c01 = st.columns([2, 1])
        d = c0.date_input("วันที่จ่ายจริง", rec["date"] if has(rec["date"]) else today_th(), key=f"{k}_d")
        no_date = c01.checkbox("ไม่ระบุวันที่", value=not has(rec["date"]), key=f"{k}_nd")
        p_default = rec["period"] if rec["period"] in all_periods else period
        per = st.selectbox("งวดตัดยอด", all_periods, index=all_periods.index(p_default),
                           format_func=plabel, key=f"{k}_p")
        amount = st.number_input("จำนวนเงิน (฿)", min_value=0.0, step=1.0, format="%.2f",
                                 value=float(rec["amount"]), key=f"{k}_a")
        item = st.text_input("รายการ", rec["item"], key=f"{k}_i")
        c1, c2 = st.columns(2)
        typ = c1.selectbox("บัตร/ประเภท", types, format_func=dash, key=f"{k}_t",
                           index=types.index(rec["type"]) if rec["type"] in types else 0)
        name = c2.selectbox("ผู้รับผิดชอบ", PEOPLE, format_func=dash, key=f"{k}_n",
                            index=PEOPLE.index(rec["name"]) if rec["name"] in PEOPLE else 0)
        i1, i2, i3 = st.columns(3)
        inst_no = i1.number_input("ผ่อน งวดที่", 0, 999, iv(rec["inst_no"]), key=f"{k}_in")
        inst_total = i2.number_input("จากทั้งหมด", 0, 999, iv(rec["inst_total"]), key=f"{k}_it")
        recurring = i3.checkbox("ประจำ", value=bool(rec["recurring"]), key=f"{k}_r")
        desc = st.text_area("หมายเหตุ", rec["description"] or "", key=f"{k}_ds")
        if st.form_submit_button("บันทึกข้อมูล", type="primary", width="stretch"):
            if not item.strip() or amount <= 0:
                st.error("กรุณากรอกรายการและจำนวนเงิน")
            elif inst_total and inst_no > inst_total:
                st.error("งวดที่ต้องไม่มากกว่าจำนวนงวดทั้งหมด")
            else:
                run("UPDATE expenses SET period=%s,date=%s,item=%s,type=%s,name=%s,amount=%s,description=%s,"
                    "inst_no=%s,inst_total=%s,recurring=%s WHERE id=%s",
                    (per, None if no_date else d, item.strip(), typ, name, amount, desc.strip(),
                     inst_no or None, inst_total or None, recurring, int(rec["id"])))
                st.session_state["msg"] = "บันทึกสำเร็จ"
                st.rerun()


@st.dialog("✏️ แก้ไขรายการ")
def edit_dialog(rec):
    record_form(rec)


@st.dialog("🗑️ ยืนยันการลบ")
def delete_dialog(rec):
    st.warning(f"ลบ: {rec['item']}  {money(rec['amount'])}\n\nกู้คืนได้ที่แท็บ ตั้งค่า → ถังขยะ")
    b1, b2 = st.columns(2)
    if b1.button("ลบรายการ", type="primary", width="stretch"):
        move_to_trash("expenses", rec["id"])
        st.session_state["msg"] = "ย้ายไปถังขยะแล้ว"
        st.rerun()
    if b2.button("ยกเลิก", width="stretch"):
        st.rerun()


# ---------- การ์ดสรุปด้านบน ----------
def spend(d):
    return spend_total(d[["id", "date", "item", "type", "name", "amount"]].to_dict("records"))


by_card = df[~blank(df["type"])]
by_person = df[~blank(df["name"])]
pop = df.loc[df["name"] == "Pop", "amount"].sum()
remain = salary - pop
pill = f"🔒 ฐานเงินเดือน ฿{salary:,.0f}" if saved else f"ฐานเงินเดือน ฿{salary:,.0f}"
def render_hero():
    st.markdown(f"""
<div class="hero">
  <div class="hero-top"><b>{plabel(period)}{" · 📌 งวดปัจจุบัน" if period == default_p else ""}</b><span class="hero-pill">{pill}</span></div>
  <div class="hero-label">เงินเดือนคงเหลือ (หักยอด Pop)</div>
  <div class="hero-amt" style="{'color:#fecaca' if remain < 0 else ''}">{money(remain)}</div>
  <div class="hero-grid">
    <div><small>ยอด Pop</small><b>{money(pop)}</b></div>
    <div><small>รวมทุกบัตร</small><b>{money(by_card['amount'].sum())}</b></div>
    <div><small>รวมทุกคน</small><b>{money(by_person['amount'].sum())}</b></div>
  </div>
</div>""", unsafe_allow_html=True)


@st.fragment
def fab():
    with st.container(key="fab"):
        if st.button("＋ เพิ่มรายการ", key="fab_btn"):
            add_dialog()


fab()

tab1, tab2, tab_export, tab_plan, tab3 = st.tabs(["📋 รายการ", "📊 ภาพรวม", "📤 ส่งออก", "🗓️ แผนปี", "⚙️ ตั้งค่า"])

# ---------- Tab 1: รายการ ----------
@st.fragment                       # ค้นหา/กรอง/เปิดฟอร์ม → วาดใหม่เฉพาะส่วนนี้ ไม่รันทั้งหน้า
def tx_list():
    with st.container(key="txcard"):
        st.markdown('<div class="txh"><b>รายการธุรกรรม</b></div>', unsafe_allow_html=True)
        with st.container(key="filters"):
            q = st.text_input("ค้นหา", placeholder="🔎 ค้นหารายการ / บัตร / ผู้จ่าย…", label_visibility="collapsed")
            fc = st.selectbox("บัตร", ["บัตรทั้งหมด"] + cards, label_visibility="collapsed")
            fp = st.selectbox("ผู้จ่าย", ["ผู้จ่ายทั้งหมด"] + NAMES, label_visibility="collapsed")
        view = df
        if q:
            mask = df[["item", "type", "name", "description"]].fillna("").apply(
                lambda col: col.astype(str).str.contains(q, case=False)).any(axis=1)
            view = view[mask]
        if fc != "บัตรทั้งหมด":
            view = view[view["type"] == fc]
        if fp != "ผู้จ่ายทั้งหมด":
            view = view[view["name"] == fp]

        st.markdown(f'<div class="txh"><small>แสดง {len(view)} จาก {len(df)} รายการ · รวม {money(spend(view))}</small></div>'
                    '<div class="th"><span>รายการ</span><span>บัตร / ผู้จ่าย</span><span>วันที่</span>'
                    '<span>จำนวนเงิน</span></div>', unsafe_allow_html=True)

        for r in view.itertuples():
            chips = []
            if r.type:
                chips.append(f'<span class="chip card">{h(r.type)}</span>')
            if r.name:
                chips.append(f'<span class="chip p-{PCLS.get(r.name, "oth")}">{h(r.name)}</span>')
            if has(r.inst_no):
                chips.append(f'<span class="chip inst">ผ่อน {inst_txt(r.inst_no, r.inst_total)}</span>')
            dtxt = f"{r.date.day} {TH_M[r.date.month - 1]}" if has(r.date) else ""
            if dtxt:
                chips.append(f'<span class="chip only-m">{dtxt}</span>')
            desc = f'<div class="tx-desc">{h(r.description)}</div>' if r.description else ""
            with st.container(key=f"row_{r.id}"):
                c = st.columns([1, 0.1, 0.1], vertical_alignment="center")
                c[0].markdown(
                    f'<div class="tx"><div class="tx-main"><div class="tx-title">{h(r.item)}{" 🔁" if r.recurring else ""}</div>{desc}</div>'
                    f'<div class="tx-meta">{"".join(chips)}</div><div class="tx-date">{dtxt or "—"}</div>'
                    f'<div class="tx-amt">{money(r.amount)}</div></div>', unsafe_allow_html=True)
                if c[1].button("✏️", key=f"e{r.id}", help="แก้ไข"):
                    edit_dialog(df[df["id"] == r.id].iloc[0])
                if c[2].button("🗑️", key=f"d{r.id}", help="ลบ"):
                    delete_dialog(df[df["id"] == r.id].iloc[0])


with tab1:
    with st.container(key="top_cols"):
        top_l, top_r = st.columns([2.1, 2], gap="medium")
    with top_l:
        render_hero()
    with top_r:
        n_cards = by_card["type"].nunique()
        n_people = by_person["name"].nunique()
        st.markdown(f"""
<div class="stats">
  <div class="stat"><small>ยอดใช้จ่ายทั้งหมด</small><b>{money(spend(df))}</b><span>{len(df)} รายการ · บิลแบ่งจ่ายนับครั้งเดียว</span></div>
  <div class="stat"><small>บัตร / ผู้จ่าย</small><b>{n_cards} / {n_people}</b><span>สรุปตามบัตร {n_cards} ใบ</span></div>
</div>""", unsafe_allow_html=True)

    with st.container(key="main_cols"):
        left, right = st.columns([1, 2.1], gap="medium")

    with left:
        if not df.empty:
            with st.container(key="side"):
                if not by_card.empty:
                    st.markdown('<div class="lcard"><h4>ยอดตามบัตร</h4>' + "".join(
                        f'<div class="lrow"><span>{h(c)}{"<small>ตัด " + str(bill_days[c]) + "</small>" if c in bill_days else ""}</span>'
                        f'<b>{money(v)}</b></div>'
                        for c, v in by_card.groupby("type")["amount"].sum().sort_values(ascending=False).items())
                        + "</div>", unsafe_allow_html=True)
                if not by_person.empty:
                    st.markdown('<div class="lcard"><h4>ยอดรายบุคคล</h4><div class="lgrid">' + "".join(
                        f'<div class="lrow"><span>{h(n)}</span><b>{money(v)}</b></div>'
                        for n, v in by_person.groupby("name")["amount"].sum().sort_values(ascending=False).items())
                        + "</div></div>", unsafe_allow_html=True)

    with right:
        if df.empty:
            st.info("งวดนี้ยังไม่มีรายการ กด ＋ เพิ่มรายการ หรือยกรายการผ่อน/รายการประจำจากงวดก่อน")
            if st.button(f"📥 ยกรายการต่อเนื่องจาก {plabel(prev_period(period))}", key="carry_empty", width="stretch"):
                do_carry()
        else:
            tx_list()

# ---------- Tab 2: ภาพรวมทั้งปี ----------
with tab2:
    by = st.radio("สรุปตาม", ["ผู้จ่าย", "บัตร"], horizontal=True)
    col = "name" if by == "ผู้จ่าย" else "type"          # whitelist เท่านั้น
    srows = run(
        f"""SELECT period, {col} AS grp, SUM(amount)::float AS total
            FROM expenses WHERE period LIKE %s AND {col} NOT IN ('', '-') GROUP BY 1,2""",
        (f"{year}-%",), fetch=True)
    s = pd.DataFrame(srows, columns=["period", "grp", "total"])
    if s.empty:
        st.info("ยังไม่มีข้อมูลของปีนี้")
    else:
        pivot = s.pivot_table(index="period", columns="grp", values="total", aggfunc="sum", fill_value=0)
        pivot = pivot.reindex(periods_y, fill_value=0)
        pivot.index = MONTHS
        pivot.insert(0, "รวม", pivot.sum(axis=1))
        st.metric(f"รวมทั้งปี {year} (ตาม{by})", money(pivot["รวม"].sum()))
        st.bar_chart(pivot["รวม"])
        st.subheader(f"สะสมทั้งปีแยกตาม{by}")
        st.dataframe(pivot.drop(columns="รวม").sum().rename("รวม").to_frame().style.format("{:,.2f}"),
                     width="stretch")
        st.subheader("รายละเอียดแต่ละงวด")
        st.dataframe(pivot.style.format("{:,.2f}"), width="stretch")

# ---------- Tab: ส่งออก Excel / PDF ----------
with tab_export:
    st.subheader("ส่งออกข้อมูล")
    scope_labels = {"period": f"งวดที่เลือก ({plabel(period)})", "year": f"ทั้งปี {year}", "all": "ทุกปี (ข้อมูลทั้งหมด)"}
    scope = st.radio("ช่วงข้อมูล", list(scope_labels), format_func=scope_labels.get, key="exp_scope")

    def export_rows():
        where, prm = {"period": ("WHERE period = %s", (period,)), "year": ("WHERE period LIKE %s", (f"{year}-%",)),
                      "all": ("", None)}[scope]
        return run("SELECT period, date, item, type, name, amount::float AS amount, description, inst_no, "
                   "inst_total, recurring FROM expenses " + where + " ORDER BY period, date NULLS FIRST, id",
                   prm, fetch=True)

    fname = {"period": period, "year": str(year), "all": "all"}[scope]
    title = "รายงานค่าใช้จ่าย RCC — " + {"period": f"งวด {plabel(period)}", "year": f"ปี {year}",
                                          "all": "ข้อมูลทั้งหมด"}[scope]

    def make_pdf():
        info = dict(remain=remain, salary=salary, owner="Pop", pop=pop) if scope == "period" else None
        return build_pdf(export_rows(), title, salary_info=info)

    x1, x2 = st.columns(2)
    x1.download_button("📊 Excel (.xlsx)", data=lambda: build_xlsx(export_rows(), title),
                       file_name=f"RCC_{fname}.xlsx", on_click="ignore", width="stretch",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    x2.download_button("📄 PDF", data=make_pdf, file_name=f"RCC_{fname}.pdf", mime="application/pdf",
                       on_click="ignore", width="stretch")
    st.caption("Excel มี 3 ชีต: รายการ (กรองได้ ใช้ทำ Pivot ต่อ), สรุปตามผู้จ่าย, สรุปตามบัตร · "
               "PDF เหมาะสำหรับดู/ส่งต่อ มีสรุปและรายการแยกตามงวด")

# ---------- Tab: แผนปี (โน้ตวางแผนการเงินรายปี แยกจากรายการจริง) ----------
NEW_GRP = "➕ กลุ่มใหม่…"


@st.dialog("➕ เพิ่มรายการแผน")
def plan_add_dialog(kind, groups, default_grp=None):
    groups = groups or (["รายรับ"] if kind == "income" else [])
    opts = groups + [NEW_GRP]
    with st.form("plan_add"):
        g_sel = st.selectbox("กลุ่ม", opts, index=opts.index(default_grp) if default_grp in opts else len(opts) - 1)
        g_new = st.text_input("ชื่อกลุ่มใหม่ (กรอกเมื่อเลือก “กลุ่มใหม่”)")
        item = st.text_input("รายการ", placeholder="เช่น ประกันรถ, Bonus")
        amount = st.number_input("จำนวนเงิน (฿)", min_value=0.0, step=100.0, format="%.2f")
        note = st.text_input("หมายเหตุ")
        if st.form_submit_button("บันทึก", type="primary", width="stretch"):
            g = g_new.strip() if g_sel == NEW_GRP else g_sel
            if not g or not item.strip() or amount <= 0:
                st.error("กรุณากรอกกลุ่ม รายการ และจำนวนเงิน")
            else:
                run("INSERT INTO yearly_plan (year,kind,grp,item,amount,note) VALUES (%s,%s,%s,%s,%s,%s)",
                    (year, kind, g, item.strip(), amount, note.strip()))
                st.session_state["msg"] = "เพิ่มรายการแผนแล้ว"
                st.rerun()


@st.dialog("✏️ แก้ไขรายการแผน")
def plan_edit_dialog(rec):
    with st.form("plan_edit"):
        g = st.text_input("กลุ่ม", rec["grp"])
        item = st.text_input("รายการ", rec["item"])
        amount = st.number_input("จำนวนเงิน (฿)", min_value=0.0, step=100.0, format="%.2f", value=float(rec["amount"]))
        note = st.text_input("หมายเหตุ", rec["note"] or "")
        if st.form_submit_button("บันทึกข้อมูล", type="primary", width="stretch"):
            if not g.strip() or not item.strip() or amount <= 0:
                st.error("กรุณากรอกกลุ่ม รายการ และจำนวนเงิน")
            else:
                run("UPDATE yearly_plan SET grp=%s,item=%s,amount=%s,note=%s WHERE id=%s",
                    (g.strip(), item.strip(), amount, note.strip(), int(rec["id"])))
                st.session_state["msg"] = "บันทึกสำเร็จ"
                st.rerun()


@st.dialog("🗑️ ยืนยันการลบ")
def plan_delete_dialog(rec):
    st.warning(f"ลบ: {rec['item']}  {money(rec['amount'])}\n\nกู้คืนได้ที่แท็บ ตั้งค่า → ถังขยะ")
    b1, b2 = st.columns(2)
    if b1.button("ลบรายการ", type="primary", width="stretch"):
        move_to_trash("yearly_plan", rec["id"])
        st.session_state["msg"] = "ย้ายไปถังขยะแล้ว"
        st.rerun()
    if b2.button("ยกเลิก", width="stretch"):
        st.rerun()


@st.fragment
def plan_sim(inc, expn):
    st.markdown("**ลองคำนวณ** (ไม่บันทึกลงข้อมูล)")
    sim = st.number_input("ถ้ารายรับ (โบนัส) ได้ ฿", min_value=0.0, value=inc, step=1000.0,
                          key=f"sim_{year}_{int(inc)}")
    st.metric("จะเหลือ", money(sim - expn))


with tab_plan:
    prow = run("SELECT id, kind, grp, item, amount::float AS amount, note FROM yearly_plan "
               "WHERE year=%s ORDER BY id", (year,), fetch=True)
    pdf = pd.DataFrame(prow, columns=["id", "kind", "grp", "item", "amount", "note"])
    inc = float(pdf.loc[pdf["kind"] == "income", "amount"].sum())
    expn = float(pdf.loc[pdf["kind"] == "expense", "amount"].sum())
    left_amt = inc - expn
    pct = min(100.0, expn / inc * 100) if inc > 0 else 0.0

    with st.container(key="plan_cols"):
        pl, pr = st.columns([1, 2.1], gap="medium")

    with pl:
        with st.container(key="plan_side"):
            st.markdown(f"""
<div class="hero">
  <div class="hero-label" style="margin-top:0">แผนปี {year} · เหลือหลังหักแผนรายจ่าย</div>
  <div class="hero-amt" style="{'color:#fecaca' if left_amt < 0 else ''}">{money(left_amt)}</div>
  <div class="hero-grid" style="grid-template-columns:1fr 1fr">
    <div><small>รายรับคาดการณ์</small><b>{money(inc)}</b></div>
    <div><small>แผนรายจ่ายรวม</small><b>{money(expn)}</b></div>
  </div>
  <div class="pbar"><i style="width:{pct:.0f}%"></i></div>
  <div class="hero-label" style="margin-top:5px">ใช้ไปตามแผน {pct:.0f}% ของรายรับ</div>
</div>""", unsafe_allow_html=True)
            with st.container(border=True):
                plan_sim(inc, expn)

    with pr:
        if pdf.empty:
            st.info(f"ปี {year} ยังไม่มีแผน กดปุ่มด้านล่างเพื่อเพิ่มรายรับหรือรายจ่าย")
        for kind, title, tag in (("income", "💰 รายรับ", "inc"), ("expense", "🧾 แผนรายจ่าย", "exp")):
            sub = pdf[pdf["kind"] == kind]
            groups = list(dict.fromkeys(sub["grp"]))
            if kind == "income" and sub.empty:
                continue
            if kind == "expense":
                st.markdown('<div class="sec" style="margin-top:1rem">แผนรายจ่าย</div>', unsafe_allow_html=True)
            for gi, g in enumerate(groups):
                gdf = sub[sub["grp"] == g]
                st.markdown(f'<div class="ph"><div><b>{h(g)}</b><span class="ptag {tag}">'
                            f'{"รายรับ" if kind == "income" else "รายจ่าย"}</span></div>'
                            f'<span>{money(gdf["amount"].sum())}</span></div>', unsafe_allow_html=True)
                for r in gdf.itertuples():
                    note = f'<div class="tx-desc">{h(r.note)}</div>' if r.note else ""
                    with st.container(key=f"row_p{r.id}"):
                        c = st.columns([1, 0.1, 0.1], vertical_alignment="center")
                        c[0].markdown(
                            f'<div class="tx"><div><div class="tx-title">{h(r.item)}</div>{note}</div>'
                            f'<div class="tx-amt">{money(r.amount)}</div></div>', unsafe_allow_html=True)
                        if c[1].button("✏️", key=f"pe{r.id}", help="แก้ไข"):
                            plan_edit_dialog(pdf[pdf["id"] == r.id].iloc[0])
                        if c[2].button("🗑️", key=f"pd{r.id}", help="ลบ"):
                            plan_delete_dialog(pdf[pdf["id"] == r.id].iloc[0])
                if st.button(f"＋ เพิ่มในกลุ่ม {g}", key=f"pa_{kind}_{gi}"):
                    plan_add_dialog(kind, groups, g)
        a1, a2 = st.columns(2)
        if a1.button("＋ เพิ่มรายรับ", key="pa_new_income", width="stretch"):
            plan_add_dialog("income", list(dict.fromkeys(pdf.loc[pdf["kind"] == "income", "grp"])))
        if a2.button("＋ เพิ่มกลุ่มรายจ่ายใหม่", key="pa_new_expense", width="stretch"):
            plan_add_dialog("expense", list(dict.fromkeys(pdf.loc[pdf["kind"] == "expense", "grp"])))

# ---------- Tab 3: ตั้งค่า ----------
with tab3:
    st.subheader("📌 งวดปัจจุบัน")
    st.caption("แอป (และบอท Telegram) จะเปิดมาที่งวดนี้ทุกครั้ง ไม่ได้ดูจากเดือนในปฏิทิน เปลี่ยนเมื่อขึ้นงวดใหม่")
    cur_sel = st.selectbox("งวดปัจจุบัน", all_periods, index=all_periods.index(default_p),
                           format_func=plabel, key="cur_period_sel")
    if st.button("📌 บันทึกเป็นงวดปัจจุบัน", key="save_cur_period", disabled=cur_sel == default_p):
        run("INSERT INTO settings (key,value) VALUES ('current_period',%s) "
            "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value", (cur_sel,))
        st.session_state["nav_ver"] = nav + 1
        st.session_state["msg"] = f"ตั้งงวดปัจจุบันเป็น {plabel(cur_sel)} แล้ว"
        st.rerun()

    st.divider()
    st.subheader(f"ฐานเงินเดือน {plabel(period)}")
    if saved:
        st.caption(f"🔒 ล็อกแล้ว ฿{salary:,.0f} (แก้งวดอื่นไม่กระทบงวดนี้)")
        editing = st.checkbox("🔓 ปลดล็อกเพื่อแก้ไข", key=f"unlock_{period}")
    else:
        st.caption(f"ยังไม่ได้ตั้งค่า ใช้ค่าของงวดก่อนหน้า ฿{salary:,.0f}")
        editing = True
    if editing:
        new_salary = st.number_input("ฐานเงินเดือน (฿)", min_value=0.0, value=float(salary), step=100.0,
                                     key=f"sal_{period}")
        if st.button("🔒 บันทึกและล็อก", key=f"save_sal_{period}"):
            run("INSERT INTO period_salary (period, salary) VALUES (%s,%s) "
                "ON CONFLICT (period) DO UPDATE SET salary=EXCLUDED.salary", (period, new_salary))
            st.session_state.pop(f"unlock_{period}", None)
            st.session_state["msg"] = f"ล็อกฐานเงินเดือน {plabel(period)} = ฿{new_salary:,.0f}"
            st.rerun()

    st.divider()
    st.subheader("ยกรายการต่อเนื่อง")
    st.caption("ยกรายการประจำ + ผ่อน/เก็บต่อเนื่องจากงวดก่อน (งวดที่ +1, ผ่อนครบไม่ยก, กดซ้ำไม่ซ้ำซ้อน)")
    if st.button(f"📥 ยกรายการจาก {plabel(prev_period(period))} มา {plabel(period)}", key="carry_set"):
        do_carry()

    st.divider()
    with st.expander("💳 วันตัดบัตร (ใช้เลือกงวดอัตโนมัติตอนเพิ่มรายการ)"):
        bd_df = pd.DataFrame([{"บัตร": c, "วันตัด": bill_days.get(c)} for c in cards])
        ed = st.data_editor(bd_df, hide_index=True, disabled=["บัตร"], key="bd_editor", width="stretch",
                            column_config={"วันตัด": st.column_config.NumberColumn(min_value=1, max_value=31, step=1)})
        if st.button("บันทึกวันตัดบัตร"):
            run("UPDATE expense_types SET bill_day=%s WHERE name=%s",
                [(None if pd.isna(v) else int(v), n) for n, v in zip(ed["บัตร"], ed["วันตัด"])], many=True)
            st.session_state["msg"] = "บันทึกวันตัดบัตรแล้ว"
            st.rerun()

    with st.expander("🗑️ ถังขยะ (กู้คืนรายการที่ลบ)"):
        bin_rows = run("SELECT id, src, data, deleted_at FROM trash ORDER BY id DESC LIMIT 50", fetch=True)
        if not bin_rows:
            st.caption("ยังไม่มีรายการที่ลบ")
        else:
            st.caption("แสดง 50 รายการล่าสุดที่ลบ")
        for t in bin_rows:
            x = t["data"]
            where = (plabel(x["period"]) if t["src"] == "expenses" else f"แผนปี {x['year']}")
            who = " · ".join(v for v in (x.get("type"), x.get("name")) if v and v != "-")
            when = t["deleted_at"].astimezone(TZ)
            with st.container(key=f"trash_{t['id']}"):
                b1, b2 = st.columns([3, 1], vertical_alignment="center")
                b1.markdown(f'<b>{h(x["item"])}</b> {money(float(x["amount"]))}<br><small>{h(where)}'
                            f'{" · " + h(who) if who else ""} · ลบเมื่อ {when.day} {TH_M[when.month - 1]} '
                            f'{when:%H:%M}</small>', unsafe_allow_html=True)
                if b2.button("กู้คืน", key=f"restore_{t['id']}", width="stretch"):
                    restore_from_trash(t["src"], t["id"])
                    st.session_state["msg"] = f"กู้คืน {x['item']} แล้ว"
                    st.rerun()
