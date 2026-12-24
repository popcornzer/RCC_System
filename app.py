import json
import os
import re
from datetime import datetime, timedelta, timezone
from html import escape as h

import altair as alt
import pandas as pd
import psycopg2
import psycopg2.extras
import streamlit as st

from carry import pair_bills, period_for, plan_carry, prev_period, spend_total, split_amounts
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


CSS = """
<style>
:root {
  --bg:#eef3fb; --card:#ffffff; --nav:#ffffff; --field:#eef3fb; --line:#e4eaf5; --text:#0b1b3a; --muted:#54627f;
  --accent:#1546c0; --on-accent:#ffffff; --track:#d3deef; --neg:#c0262d; --shadow:0 6px 24px rgba(11,27,58,.12);}
@media (prefers-color-scheme: dark) {
  :root {
    --bg:#0a1020; --card:#131b30; --nav:#1b2540; --field:#1c2641; --line:#222d48; --text:#eef3fb; --muted:#a3b1cb;
    --accent:#9ccbff; --on-accent:#0a1020; --track:#1e2942; --neg:#ff9a9a; --shadow:0 6px 24px rgba(0,0,0,.4);}
}
.stApp {background:var(--bg) !important; color:var(--text); font-variant-numeric:tabular-nums;}
#MainMenu, footer {visibility:hidden;}
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"] {display:none !important;}
.block-container {padding:0 14px calc(120px + env(safe-area-inset-bottom)) !important; max-width:720px;}
.only-d {display:none;}
[data-testid="stElementContainer"]:has(style) {display:none;}
[data-testid="stLayoutWrapper"]:has(> .st-key-fab) {position:absolute;}
[data-testid="stMarkdownContainer"]:has(> .ring, > .count, > .ph, > details) {margin-bottom:0 !important;}
.stCheckbox label > span + div, [data-testid="stRadioOption"] > span + div > div:first-child {box-shadow:0 0 0 1.5px var(--muted);}
.stCheckbox:not(:has([role="switch"])) label > span + div {border-radius:5px;}
.stMultiSelect [role="row"], .stMultiSelect [role="row"] *, .stMultiSelect [data-tag], .stMultiSelect [data-tag] * {color:var(--on-accent) !important;}
button[data-variant="pills"][aria-checked="true"], button[data-variant="pills"][aria-checked="true"] p {background:var(--accent) !important; color:var(--on-accent) !important; border-color:var(--accent);}
.st-key-pa_new_income button, .st-key-pa_new_expense button {background:var(--card) !important;}
.stApp h3 {font-size:17px; font-weight:600; padding:0 0 6px;}
button[data-testid="stBaseButton-secondary"], button[data-testid="stBaseButton-secondaryFormSubmit"] {background:var(--field); border-color:var(--line);}
button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"],
button[data-testid="stBaseButton-primary"] p, button[data-testid="stBaseButton-primaryFormSubmit"] p {color:var(--on-accent) !important;}
[data-testid="stDialog"] [role="dialog"] {background:var(--card);}

/* แถบบน: เลือกงวด */
[data-testid="stLayoutWrapper"]:has(> .st-key-topbar) {position:sticky; top:0; z-index:90; background:var(--bg);
  margin:0 -14px; padding:10px 22px 6px; width:calc(100% + 28px) !important; max-width:none;}
.st-key-topbar .stSelectbox {width:114px;}
.st-key-topbar .stSelectbox [role="group"] {background:none; border:none !important; box-shadow:none !important; padding:0; min-height:44px; align-items:center;}
.st-key-topbar input {font-size:16px; font-weight:500; padding:0; color:var(--text); text-overflow:clip;}
.st-key-topbar .stSelectbox button {color:var(--accent);}

/* เมนูหลัก (st.tabs): มือถือติดล่าง */
.st-key-nav > div > [role="tablist"], .st-key-nav [role="tablist"] {position:fixed; z-index:100; left:14px; right:84px;
  bottom:calc(22px + env(safe-area-inset-bottom)); height:60px; border-radius:30px; background:var(--nav); padding:0 8px;
  box-shadow:var(--shadow); display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); align-items:center; gap:0; border:none; overflow:visible;}
.st-key-nav [role="tab"] {height:48px; padding:0; margin:0; justify-content:center; border-radius:24px; color:var(--muted); border:none;}
.st-key-nav [role="tab"] p {font-size:13px; font-weight:400; white-space:nowrap;}
.st-key-nav [role="tab"][aria-selected="true"], .st-key-nav [role="tab"][aria-selected="true"] p {color:var(--accent); font-weight:600;}
.st-key-nav .react-aria-SelectionIndicator, .st-key-nav [role="tablist"]::before, .st-key-nav [role="tablist"]::after {display:none !important;}
.st-key-nav [data-testid="stTabPanel"] {padding-top:0;}

/* ปุ่มเพิ่มรายการ */
.st-key-fab {position:fixed !important; z-index:101; right:14px; bottom:calc(22px + env(safe-area-inset-bottom)); width:60px !important;}
.st-key-fab button {width:60px; height:60px; border:none; border-radius:30px; background:var(--accent); color:var(--on-accent); padding:0;
  box-shadow:var(--shadow);}
.st-key-fab button:hover, .st-key-fab button:focus {background:var(--accent); color:var(--on-accent);}
.st-key-fab [data-testid="stIconMaterial"] {font-size:30px; color:var(--on-accent);}
.st-key-fab [data-testid="stMarkdownContainer"] {position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%);}

/* วงแหวน */
.ring {position:relative; width:256px; height:256px; margin:0 auto;}
.ring > svg {display:block;} .ring > svg circle {fill:none; stroke-width:7;}
.ring .t {stroke:var(--track);} .ring .v {stroke:var(--accent); stroke-linecap:round;}
.ring-in {position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;}
.ring-in span {font-size:14px; color:var(--muted);} .ring-in em {font-style:normal; font-size:14px; color:var(--accent);}
.ring-in b {font-size:42px; line-height:1.25; font-weight:400; letter-spacing:-.01em; white-space:nowrap;}
.ring-in b small {font-size:20px;} .ring-in b.long {font-size:32px;}
/* น้องออม มาสคอตในวงแหวน */
.om {position:absolute; left:0; right:0; bottom:14px; text-align:center; line-height:0; pointer-events:none;}
.om svg {display:inline-block; transform-origin:50% 100%; animation:om-bob 2.6s ease-in-out infinite;}
@keyframes om-bob {0%,100% {transform:none;} 50% {transform:translateY(-2px) scale(.985,1.02);}}
@media (prefers-reduced-motion: reduce) {.om svg {animation:none;}}
.neg {color:var(--neg) !important;}
.ring-note {text-align:center; font-size:13px; color:var(--muted); margin-top:8px;}
.trio {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); text-align:center; margin:14px 8px 0;}
.trio.plan {margin-bottom:14px;}
.trio b {display:block; font-size:17px; font-weight:500;} .trio span {font-size:13px; color:var(--muted);}

/* ยอดบัตร / ยอดรายคน */
.tot {margin-top:28px;} .tot-h {display:flex; justify-content:space-between; font-size:15px; font-weight:500;}
.tot-h small {color:var(--muted); font-weight:400; font-size:13px;}
.tot-r {display:flex; justify-content:space-between; gap:8px; font-size:14px; color:var(--muted);}
.bar {margin-top:12px;} .bar i {display:block; margin-top:5px; height:4px; border-radius:2px; background:var(--track);}
.bar i u {display:block; height:4px; border-radius:2px; background:var(--accent);}
.duo {margin-top:8px; display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:6px 28px;}
details.side-m {background:var(--card); border-radius:22px; padding:0 18px; border:none;}
details.side-m summary {min-height:48px; display:flex; align-items:center; justify-content:space-between; font-size:15px; font-weight:500; cursor:pointer; list-style:none; padding:0;}
details.side-m summary::-webkit-details-marker {display:none;}
details.side-m summary::after {content:""; width:7px; height:7px; border:solid var(--accent); border-width:0 1.8px 1.8px 0; transform:rotate(45deg); margin-right:4px;}
details.side-m[open] summary::after {transform:rotate(225deg);}
details.side-m .tot {margin:6px 0 18px;}

/* การ์ด */
.st-key-txcard, div[class*="st-key-card_"] {background:var(--card); border-radius:22px; padding:6px 18px;}
div[class*="st-key-card_"] {padding:18px;}
.st-key-txcard {gap:0 !important;} div[class*="st-key-card_plang_"] {gap:0 !important; padding:12px 18px 10px;}
.count {font-size:13px; color:var(--muted); padding:10px 0 4px;}

/* ค้นหา + ตัวกรอง: มือถือซ่อนไว้หลังไอคอนแว่นขยาย */
.st-key-search_btn {position:fixed !important; z-index:91; top:10px; right:max(11px, calc(50vw - 349px)); width:44px !important;}
.st-key-search_btn button {width:44px; height:44px; padding:0; border:none; background:none; color:var(--text);}
.st-key-search_btn [data-testid="stIconMaterial"] {font-size:24px;}
.st-key-search_btn [data-testid="stMarkdownContainer"] {position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%);}
.st-key-filters_off {display:none !important;}
[data-testid="stLayoutWrapper"]:has(> .st-key-filters_on) {position:sticky; top:60px; z-index:80; background:var(--card); padding:10px 0;}
.st-key-filters_on {display:grid !important; grid-template-columns:1fr 1fr; gap:8px !important;}
.st-key-filters_on > *:first-child {grid-column:1/-1;}
div[class*="st-key-filters_"] [role="group"], div[class*="st-key-filters_"] [data-testid="stTextInputRootElement"] {
  background:var(--field); border-color:transparent; border-radius:22px; min-height:44px;}
div[class*="st-key-filters_"] .stSelectbox button {color:var(--accent);}

/* แถวรายการ */
div[class*="st-key-row_"] {border-bottom:1px solid var(--line); padding:10px 0;}
div[class*="st-key-row_"] [data-testid="stMarkdownContainer"] {margin-bottom:0 !important;}
div[class*="st-key-row_"] [data-testid="stHorizontalBlock"] {flex-direction:row !important; flex-wrap:nowrap !important; gap:2px !important; align-items:center;}
div[class*="st-key-row_"] [data-testid="stColumn"] {min-width:0 !important;}
div[class*="st-key-row_"] [data-testid="stColumn"]:first-child {flex:1 1 auto !important; width:auto !important;}
div[class*="st-key-row_"] [data-testid="stColumn"]:last-child {flex:0 0 44px !important; width:44px !important; margin:-6px -14px -6px 0;}
div[class*="st-key-row_"] button {width:44px; min-height:44px; height:44px; padding:0; border:none; background:none; color:var(--muted);}
[data-testid="stLayoutWrapper"]:last-child > div[class*="st-key-row_"] {border-bottom:none;}
.tx {display:grid; grid-template-columns:minmax(0,1fr) auto; gap:0 10px; align-items:center;}
.tx-title {font-size:16px; font-weight:500; line-height:1.45; overflow-wrap:anywhere;}
.tx-sub, .tx-desc {font-size:13px; line-height:1.5; color:var(--muted); overflow-wrap:anywhere;}
.tx-amt {font-size:16px; font-weight:500; white-space:nowrap; text-align:right;}
.tag {color:var(--accent); font-size:13px; font-weight:400;}
.th {display:none;}
.ph {display:flex; justify-content:space-between; font-size:15px; font-weight:600; padding-bottom:4px;} .ph .tag {margin-left:6px;}

/* จอกลาง/มือถือ: คอลัมน์เดียว */
@media (max-width:999px) {
  .st-key-main_cols > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"], .st-key-main_cols > [data-testid="stHorizontalBlock"],
  .st-key-plan_cols > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"], .st-key-plan_cols > [data-testid="stHorizontalBlock"] {flex-direction:column !important;}
  .st-key-main_cols [data-testid="stHorizontalBlock"]:not(div[class*="st-key-row_"] *) > [data-testid="stColumn"],
  .st-key-plan_cols [data-testid="stHorizontalBlock"]:not(div[class*="st-key-row_"] *) > [data-testid="stColumn"] {flex:1 1 auto !important; width:100% !important; min-width:0 !important;}
}
/* จอคอม */
@media (min-width:1000px) {
  .only-d {display:inline;} .only-m {display:none !important;}
  .block-container {max-width:1320px !important; padding:0 40px 40px !important;}
  [data-testid="stLayoutWrapper"]:has(> .st-key-topbar) {margin:0 -40px; padding:24px 40px 20px; width:calc(100% + 80px) !important;}
  .st-key-topbar .stSelectbox {width:178px;}
  .st-key-topbar .stSelectbox [role="group"]::before {content:"งวด"; font-size:20px; font-weight:500; margin-right:8px;}
  .st-key-topbar input {font-size:20px;}
  .st-key-nav > div > [role="tablist"], .st-key-nav [role="tablist"] {top:24px; bottom:auto; left:50%; right:auto; transform:translateX(-50%); height:48px;
    border-radius:24px; display:flex; box-shadow:none;}
  .st-key-nav [role="tab"] {height:44px; padding:0 16px;} .st-key-nav [role="tab"] p {font-size:15px;}
  .st-key-fab {top:24px; bottom:auto; right:max(40px, calc(50vw - 620px)); width:auto !important;}
  .st-key-fab button {width:auto; height:48px; border-radius:24px; padding:0 24px; box-shadow:none;}
  .st-key-fab span:has(> [data-testid="stIconMaterial"]) {display:none;}
  .st-key-fab [data-testid="stMarkdownContainer"] {position:static; width:auto; height:auto; clip-path:none;}
  .st-key-fab button p {font-size:16px; font-weight:600;}
  [data-testid="stLayoutWrapper"]:has(> .st-key-side), [data-testid="stLayoutWrapper"]:has(> .st-key-plan_side) {position:sticky; top:96px;}
  [data-testid="stColumn"]:has(.st-key-side), [data-testid="stColumn"]:has(.st-key-plan_side) {flex:0 0 300px !important; width:300px !important; min-width:300px !important;}
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-side), [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-plan_side) {flex-wrap:nowrap !important;}
  .st-key-main_cols [data-testid="stColumn"]:not(:has(.st-key-side)):has(.st-key-txcard, .st-key-card_empty), .st-key-plan_cols [data-testid="stColumn"]:has(.st-key-pa_new_income):has(.st-key-pa_new_expense) {flex:1 1 0 !important; min-width:0 !important;}
  .trio:not(.plan), .st-key-search_btn {display:none !important;}
  .st-key-txcard {padding:20px 24px 12px;} .count {padding:14px 8px;}
  [data-testid="stLayoutWrapper"]:has(> .st-key-filters_on) {position:static; padding:0;}
  .st-key-filters_on, .st-key-filters_off {display:grid !important; grid-template-columns:minmax(0,1fr) 150px 150px; gap:10px !important;}
  .st-key-filters_on > *:first-child {grid-column:auto;}
  .st-key-txcard .tx, .th {display:grid; grid-template-columns:32fr 18fr 17fr 11fr 15fr; gap:0 16px;}
  .st-key-txcard div[class*="st-key-row_"] {padding:8px 0 8px 8px;}
  .st-key-txcard .tx .only-d {display:block; font-size:14px;} .st-key-txcard .tx .tag.only-d {display:inline; font-size:13px;}
  .tx .dt {color:var(--muted);}
  .th {padding:0 32px 10px 8px; border-bottom:1px solid var(--line); color:var(--muted); font-size:13px; font-weight:500;}
  .th span:last-child {text-align:right;}
  .st-key-settings {max-width:760px; margin:0 auto;}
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


def tlabel(p):
    """ชื่องวดที่แสดงในแอป: '2027-01' -> 'ม.ค. 2570' (plabel ใช้กับไฟล์ส่งออก)"""
    try:
        y, m = p.split("-")
        return f"{TH_M[int(m) - 1]} {int(y) + 543}"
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


def short(x):
    """มีลูกน้ำ แสดงสตางค์เฉพาะเมื่อมีเศษ"""
    x = round(float(x), 2)
    return f"{x:,.0f}" if x == int(x) else f"{x:,.2f}"


def line(x):
    """ข้อความหลายบรรทัด -> บรรทัดเดียว และ escape ก่อนใส่ใน HTML"""
    return h(" ".join(str(x or "").split()))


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
    pick = [f"{y}-{m:02d}" for y in years for m in range(1, 13)]
    period = st.selectbox("งวด", pick, key=f"period_{nav}", label_visibility="collapsed", format_func=tlabel,
                          filter_mode=None, index=pick.index(default_p))
year = int(period[:4])
periods_y = [f"{year}-{m:02d}" for m in range(1, 13)]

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
    st.session_state["msg"] = f"ยกมา {len(new)} รายการจาก {tlabel(prev_p)}"
    st.rerun()


@st.dialog("เพิ่มรายการ")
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
                                   format_func=lambda p: "อัตโนมัติ (ตามวันตัดบัตร)" if p == "auto" else tlabel(p))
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
                st.session_state["msg"] = f"บันทึกแล้ว → งวด {tlabel(per)}"
                st.rerun()


def record_form(rec):
    k = f"edit_{int(rec['id'])}"
    with st.form(k):
        c0, c01 = st.columns([2, 1])
        d = c0.date_input("วันที่จ่ายจริง", rec["date"] if has(rec["date"]) else today_th(), key=f"{k}_d")
        no_date = c01.checkbox("ไม่ระบุวันที่", value=not has(rec["date"]), key=f"{k}_nd")
        p_default = rec["period"] if rec["period"] in all_periods else period
        per = st.selectbox("งวดตัดยอด", all_periods, index=all_periods.index(p_default),
                           format_func=tlabel, key=f"{k}_p")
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


def row_label(r):
    who = [x for x in (r["type"], r["name"]) if x and x.strip() not in ("", "-")]
    return f"{' · '.join(who) or r['item']} {money(r['amount'])}"


@st.dialog("แก้ไขรายการ")
def edit_dialog(recs):
    """recs = แถวของบิลเดียวกัน (แถวยอดบัตรก่อน ตามด้วยแถวรายคน)"""
    i = 0
    if len(recs) > 1:
        i = st.selectbox("บิลแบ่งจ่าย เลือกแถวที่จะแก้", range(len(recs)), format_func=lambda n: row_label(recs[n]))
        st.caption("แก้ยอดแถวหนึ่ง แถวอื่นไม่เปลี่ยนตาม")
    record_form(recs[i])


@st.dialog("ยืนยันการลบ")
def delete_dialog(recs):
    gone = recs
    if len(recs) > 1:
        i = st.selectbox("บิลแบ่งจ่าย เลือกที่จะลบ", range(-1, len(recs)),
                         format_func=lambda n: f"ทั้งบิล ({len(recs)} แถว)" if n < 0 else "เฉพาะ " + row_label(recs[n]))
        gone = recs if i < 0 else [recs[i]]
    st.warning(f"ลบ: {gone[0]['item']}  {money(gone[0]['amount'])}\n\nกู้คืนได้ที่ ตั้งค่า → ถังขยะ")
    b1, b2 = st.columns(2)
    if b1.button("ลบรายการ", type="primary", width="stretch"):
        for r in gone:
            move_to_trash("expenses", r["id"])
        st.session_state["msg"] = "ย้ายไปถังขยะแล้ว"
        st.rerun()
    if b2.button("ยกเลิก", width="stretch"):
        st.rerun()


def row_menu(key):
    """ปุ่ม ⋮ ท้ายแถว -> 'แก้ไข' / 'ลบ' / None"""
    return st.menu_button("", ["แก้ไข", "ลบ"], icon=":material/more_vert:", type="tertiary", key=key)


# ---------- การ์ดสรุปด้านบน ----------
def spend(d):
    return spend_total(d[["id", "date", "item", "type", "name", "amount"]].to_dict("records"))


by_card = df[~blank(df["type"])]
by_person = df[~blank(df["name"])]
pop = df.loc[df["name"] == "Pop", "amount"].sum()
remain = salary - pop


def mascot_html(left, base):
    """น้องออม: ยิ้ม (เหลือ 20% ขึ้นไป) · กังวล (น้อยกว่า 20%) · ร้องไห้ (ใช้เกิน)"""
    left = round(float(left), 2)
    ink = 'stroke="#17443c" stroke-linecap="round" fill="none"'
    dots = '<circle cx="24" cy="37" r="2.6" fill="#17443c"/><circle cx="40" cy="37" r="2.6" fill="#17443c"/>'
    if left < 0:
        tilt, mouth = 62, "M28.5 45q3.5-3.5 7 0"
        face = (f'<path d="M20.5 36q3.5 3.5 7 0M36.5 36q3.5 3.5 7 0" stroke-width="2.2" {ink}/>'
                '<path d="M23 41q3 5 0 6.5q-3-1.5 0-6.5zM41 41q3 5 0 6.5q-3-1.5 0-6.5z" fill="#6bb8f2"/>')
    elif base > 0 and left / base < 0.2:
        tilt, mouth = 14, "M29 43.5h6"
        face = (dots + f'<path d="M20 31l6-1.5M44 31l-6-1.5" stroke-width="1.8" {ink}/>'
                '<path d="M49 24q4 5 0 7q-4-2 0-7z" fill="#6bb8f2"/>')
    else:
        tilt, mouth, face = 0, "M28 41.5q4 4.5 8 0", dots
    return ('<div class="om"><svg width="50" height="50" viewBox="0 0 64 64" aria-hidden="true">'
            f'<g transform="rotate({tilt} 32 17)"><path d="M32 19V11" stroke="#3f9d5d" stroke-width="2.6"/>'
            '<path d="M32 12Q22 12 20 3Q31 2 32 12z" fill="#5cbf74"/><path d="M32 12Q33 4 43 5Q42 13 32 12z" fill="#84d68f"/></g>'
            '<ellipse cx="25" cy="59" rx="5" ry="3" fill="#4fae96"/><ellipse cx="39" cy="59" rx="5" ry="3" fill="#4fae96"/>'
            '<path d="M32 17C45 17 54 29 54 41C54 53 45 59 32 59S10 53 10 41C10 29 19 17 32 17z" fill="#8fdcc6"/>'
            '<ellipse cx="32" cy="50" rx="11" ry="7" fill="#d9f5ec"/>'
            '<circle cx="18" cy="42" r="3" fill="#ff9e8f" opacity=".75"/><circle cx="46" cy="42" r="3" fill="#ff9e8f" opacity=".75"/>'
            f'{face}<path d="{mouth}" stroke-width="2.2" {ink}/></svg></div>')


def ring_html(label, left, base, empty, extra=""):
    """วงแหวน: เส้นสี = สัดส่วนที่ยังเหลือ · เกินหรือฐานเป็น 0 = วงว่าง"""
    left = round(float(left), 2)
    frac = min(1.0, max(0.0, left / base)) if base > 0 else 0.0
    pct = f"{frac * 100:.0f}"
    num, _, dec = short(abs(left)).partition(".")
    neg = left < 0
    if base <= 0:
        sub = empty
    elif neg:
        sub = f"เกิน {-left / base * 100:,.0f}%"
    else:
        sub = f"เหลือ {pct}%"
    full = 741.4                                          # เส้นรอบวง r=118
    arc = (f'<circle class="v" cx="128" cy="128" r="118" stroke-dasharray="{full * frac:.1f} {full}" '
           f'transform="rotate(-90 128 128)"/>') if frac > 0 else ""
    cls = ("neg " if neg else "") + ("long" if len(num) > 8 or (dec and len(num) > 6) else "")
    return (f'<div class="ring"><svg width="256" height="256" viewBox="0 0 256 256" role="img" aria-label="{sub}">'
            f'<circle class="t" cx="128" cy="128" r="118"/>{arc}</svg><div class="ring-in"><span>{label}</span>'
            f'<b class="{cls}">{"−" if neg else ""}฿{num}{f"<small>.{dec}</small>" if dec else ""}</b>'
            f'<em class="{"neg" if neg else ""}">{sub}'
            f'{f"""<i class="only-d" style="font-style:normal"> จาก ฿{short(base)}</i>""" if base > 0 else ""}</em></div>{extra}</div>')


def totals_html():
    out = ""
    if not by_card.empty:
        g = by_card.groupby("type")["amount"].sum().sort_values(ascending=False)
        top = max(g.max(), 0.01)
        out += (f'<div class="tot"><div class="tot-h"><span>ทุกบัตร <small>{len(g)} ใบ</small></span>'
                f'<span>฿{short(g.sum())}</span></div>' + "".join(
                    f'<div class="bar"><div class="tot-r"><span>{h(c)}{f" · ตัด {bill_days[c]}" if c in bill_days else ""}</span>'
                    f'<span>{short(v)}</span></div><i><u style="width:{max(0, v / top * 100):.0f}%"></u></i></div>'
                    for c, v in g.items()) + "</div>")
    if not by_person.empty:
        g = by_person.groupby("name")["amount"].sum().sort_values(ascending=False)
        out += (f'<div class="tot"><div class="tot-h"><span>ทุกคน <small>{len(g)} คน</small></span>'
                f'<span>฿{short(g.sum())}</span></div><div class="duo">' + "".join(
                    f'<div class="tot-r"><span>{h(n)}</span><span>{short(v)}</span></div>' for n, v in g.items())
                + "</div></div>")
    return out


@st.fragment
def fab():
    with st.container(key="fab"):
        if st.button("เพิ่มรายการ", key="fab_btn", icon=":material/add:"):
            add_dialog()


fab()

tab1, tab2, tab_plan, tab3 = st.tabs(["รายการ", "ภาพรวม", "แผนปี", "ตั้งค่า"], key="nav")

# ---------- หน้ารายการ ----------
ALL_CARDS, ALL_PEOPLE = "ทุกบัตร", "ทุกคน"


def toggle_search():
    """เปิด/ปิดช่องค้นหาบนมือถือ ปิดแล้วล้างตัวกรอง จะได้ไม่มีตัวกรองค้างโดยมองไม่เห็น"""
    on = st.session_state["search_on"] = not st.session_state.get("search_on", False)
    if not on:
        st.session_state.update(tx_q="", tx_card=ALL_CARDS, tx_who=ALL_PEOPLE)


@st.fragment                       # ค้นหา/กรอง/เปิดฟอร์ม → วาดใหม่เฉพาะส่วนนี้ ไม่รันทั้งหน้า
def tx_list():
    on = st.session_state.get("search_on", False)
    with st.container(key="txcard"):
        st.button("ปิดค้นหา" if on else "ค้นหา", key="search_btn", type="tertiary", on_click=toggle_search,
                  icon=":material/close:" if on else ":material/search:")
        with st.container(key="filters_on" if on else "filters_off"):
            q = st.text_input("ค้นหา", placeholder="ค้นหารายการ บัตร ผู้จ่าย", label_visibility="collapsed",
                              key="tx_q", icon=":material/search:")
            fc = st.selectbox("บัตร", [ALL_CARDS] + cards, label_visibility="collapsed", key="tx_card", filter_mode=None)
            fp = st.selectbox("ผู้จ่าย", [ALL_PEOPLE] + NAMES, label_visibility="collapsed", key="tx_who", filter_mode=None)
        view = df
        if q:
            mask = df[["item", "type", "name", "description"]].fillna("").apply(
                lambda col: col.astype(str).str.contains(q, case=False, regex=False)).any(axis=1)
            view = view[mask]
        if fc != ALL_CARDS:
            view = view[view["type"] == fc]
        if fp != ALL_PEOPLE:
            view = view[view["name"] == fp]

        # บิลแบ่งจ่าย: ถ้าแถวยอดบัตรผ่านตัวกรอง แสดงเป็นแถวเดียว ถ้าผ่านเฉพาะแถวรายคน แสดงแถวนั้นตามยอดของคนนั้น
        recs = {int(r["id"]): r for r in df.to_dict("records")}
        pairs = pair_bills(recs.values())
        shares = {}
        for sid, hid in pairs.items():
            shares.setdefault(hid, []).append(recs[sid])
        ids = {int(i) for i in view["id"]}
        shown = [recs[i] for i in ids if pairs.get(i) not in ids]
        shown.sort(key=lambda r: (has(r["date"]), str(r["date"]), r["id"]), reverse=True)      # ใหม่สุดก่อน ไม่มีวันที่ไว้ท้าย

        st.markdown(f'<div class="count">แสดง {len(shown)} จาก {len(df) - len(pairs)} รายการ · ใช้จ่าย {money(spend(view))}</div>'
                    '<div class="th"><span>รายการ</span><span>บัตร</span><span>ผู้จ่าย</span><span>วันที่</span>'
                    '<span>จำนวนเงิน</span></div>', unsafe_allow_html=True)

        for r in shown:
            sh = shares.get(r["id"], [])
            card = line(r["type"]).strip("-")
            who = ", ".join(dict.fromkeys(line(x["name"]) for x in sh)) or line(r["name"]).strip("-")
            tags = [t for t in ("แบ่งจ่าย" if sh or r["id"] in pairs else "",
                                f'ผ่อน {inst_txt(r["inst_no"], r["inst_total"])}' if has(r["inst_no"]) else "",
                                "ประจำ" if r["recurring"] else "") if t]
            day = f'{r["date"].day} {TH_M[r["date"].month - 1]}' if has(r["date"]) else ""
            sub = [x for x in ("วันนี้" if has(r["date"]) and r["date"] == today_th() else day, card,
                               f"แบ่ง {who}" if sh else who) if x]
            sub += [f'<span class="tag">{t}</span>' for t in tags if not (sh and t == "แบ่งจ่าย")]
            desc = f'<div class="tx-desc">{line(r["description"])}</div>' if r["description"] else ""
            with st.container(key=f'row_{r["id"]}'):
                c = st.columns([1, 0.1], vertical_alignment="center")
                c[0].markdown(
                    f'<div class="tx"><div><div class="tx-title">{line(r["item"])}'
                    f'{"".join(f"""<span class="tag only-d"> · {t}</span>""" for t in tags)}</div>'
                    f'<div class="tx-sub only-m">{" · ".join(sub)}</div>{desc}</div>'
                    f'<div class="only-d">{card or "—"}</div><div class="only-d">{who or "—"}</div>'
                    f'<div class="only-d dt">{day or "—"}</div><div class="tx-amt">{r["amount"]:,.2f}</div></div>',
                    unsafe_allow_html=True)
                with c[1]:
                    act = row_menu(f'm{r["id"]}')
                if act == "แก้ไข":
                    edit_dialog([r] + sh)
                elif act == "ลบ":
                    delete_dialog([r] + sh)


with tab1:
    with st.container(key="main_cols"):
        left, right = st.columns([300, 872], gap="medium")

    with left:
        with st.container(key="side"):
            note = [x for x in ("งวดปัจจุบัน" if period == default_p else "",
                                "ล็อกฐานเงินเดือนแล้ว" if saved else "ยังไม่ล็อกฐานเงินเดือน") if x]
            st.markdown(ring_html("เงินเดือนคงเหลือ", remain, salary, "ยังไม่ได้ตั้งฐานเงินเดือน",
                                  mascot_html(remain, salary))
                        + f'<div class="ring-note">{f"""<span class="only-m">ฐาน ฿{short(salary)} · </span>""" if salary > 0 else ""}'
                        + f'{" · ".join(note)}</div>'
                        + f'<div class="trio"><div><b>{short(pop)}</b><span>ยอด Pop</span></div>'
                          f'<div><b>{short(by_card["amount"].sum())}</b><span>ทุกบัตร</span></div>'
                          f'<div><b>{short(by_person["amount"].sum())}</b><span>ทุกคน</span></div></div>'
                        + f'<div class="only-d">{totals_html()}</div>', unsafe_allow_html=True)
            if not df.empty:
                with st.container(key="side_mobile"):
                    st.markdown(f'<details class="side-m only-m"><summary>ยอดตามบัตรและคน</summary>{totals_html()}</details>',
                                unsafe_allow_html=True)

    with right:
        if df.empty:
            with st.container(key="card_empty"):
                st.markdown("งวดนี้ยังไม่มีรายการ กดเพิ่มรายการ หรือยกรายการผ่อน/รายการประจำจากงวดก่อน")
                if st.button(f"ยกรายการต่อเนื่องจาก {tlabel(prev_period(period))}", key="carry_empty", width="stretch"):
                    do_carry()
        else:
            tx_list()

# ---------- Tab 2: ภาพรวมทั้งปี ----------
with tab2:
    with st.container(key="card_overview"):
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
            pivot.index = pd.Index(TH_M, name="งวด")
            pivot.insert(0, "รวม", pivot.sum(axis=1))
            st.metric(f"รวมทั้งปี {year + 543} (ตาม{by})", money(pivot["รวม"].sum()))
            st.altair_chart(
                alt.Chart(pd.DataFrame({"งวด": TH_M, "รวม": pivot["รวม"].values}), background="transparent", height=280)
                .mark_bar(cornerRadiusEnd=4).encode(
                    x=alt.X("งวด", sort=None, title=None), y=alt.Y("รวม", title=None),
                    tooltip=["งวด", alt.Tooltip("รวม", format=",.2f")]), width="stretch")
            st.subheader(f"สะสมทั้งปีแยกตาม{by}")
            st.dataframe(pivot.drop(columns="รวม").sum().rename("รวม").rename_axis(by).to_frame().style.format("{:,.2f}"),
                         width="stretch")
            st.subheader("รายละเอียดแต่ละงวด")
            st.dataframe(pivot.style.format("{:,.2f}"), width="stretch")

# ---------- Tab: แผนปี (โน้ตวางแผนการเงินรายปี แยกจากรายการจริง) ----------
NEW_GRP = "กลุ่มใหม่…"


@st.dialog("เพิ่มรายการแผน")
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


@st.dialog("แก้ไขรายการแผน")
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


@st.dialog("ยืนยันการลบ")
def plan_delete_dialog(rec):
    st.warning(f"ลบ: {rec['item']}  {money(rec['amount'])}\n\nกู้คืนได้ที่ ตั้งค่า → ถังขยะ")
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
            st.markdown(ring_html(f"แผนปี {year + 543} คงเหลือ", left_amt, inc, "ยังไม่มีรายรับในแผน")
                        + f'<div class="trio plan"><div><b>{short(inc)}</b><span>รายรับคาดการณ์</span></div>'
                          f'<div><b>{short(expn)}</b><span>แผนรายจ่าย</span></div>'
                          f'<div><b>{pct:.0f}%</b><span>ใช้ตามแผน</span></div></div>', unsafe_allow_html=True)
            with st.container(key="card_sim"):
                plan_sim(inc, expn)

    with pr:
        if pdf.empty:
            st.info(f"ปี {year + 543} ยังไม่มีแผน กดปุ่มด้านล่างเพื่อเพิ่มรายรับหรือรายจ่าย")
        for kind in ("income", "expense"):
            sub = pdf[pdf["kind"] == kind]
            groups = list(dict.fromkeys(sub["grp"]))
            for gi, g in enumerate(groups):
                gdf = sub[sub["grp"] == g]
                with st.container(key=f"card_plang_{kind}_{gi}"):
                    st.markdown(f'<div class="ph"><div>{line(g)}<span class="tag">'
                                f'{"รายรับ" if kind == "income" else "รายจ่าย"}</span></div>'
                                f'<span>{money(gdf["amount"].sum())}</span></div>', unsafe_allow_html=True)
                    for r in gdf.itertuples():
                        note = f'<div class="tx-desc">{line(r.note)}</div>' if r.note else ""
                        with st.container(key=f"row_p{r.id}"):
                            c = st.columns([1, 0.1], vertical_alignment="center")
                            c[0].markdown(
                                f'<div class="tx"><div><div class="tx-title">{line(r.item)}</div>{note}</div>'
                                f'<div class="tx-amt">{r.amount:,.2f}</div></div>', unsafe_allow_html=True)
                            with c[1]:
                                act = row_menu(f"pm{r.id}")
                            if act == "แก้ไข":
                                plan_edit_dialog(pdf[pdf["id"] == r.id].iloc[0])
                            elif act == "ลบ":
                                plan_delete_dialog(pdf[pdf["id"] == r.id].iloc[0])
                    if st.button(f"เพิ่มในกลุ่ม {g}", key=f"pa_{kind}_{gi}", type="tertiary", icon=":material/add:"):
                        plan_add_dialog(kind, groups, g)
        a1, a2 = st.columns(2)
        if a1.button("เพิ่มรายรับ", key="pa_new_income", width="stretch"):
            plan_add_dialog("income", list(dict.fromkeys(pdf.loc[pdf["kind"] == "income", "grp"])))
        if a2.button("เพิ่มกลุ่มรายจ่ายใหม่", key="pa_new_expense", width="stretch"):
            plan_add_dialog("expense", list(dict.fromkeys(pdf.loc[pdf["kind"] == "expense", "grp"])))

# ---------- หน้าตั้งค่า (รวมส่งออก) ----------
with tab3, st.container(key="settings"):
    with st.container(key="card_period"):
        st.subheader("งวดปัจจุบัน")
        st.caption("แอป (และบอท Telegram) จะเปิดมาที่งวดนี้ทุกครั้ง ไม่ได้ดูจากเดือนในปฏิทิน เปลี่ยนเมื่อขึ้นงวดใหม่")
        cur_sel = st.selectbox("งวดปัจจุบัน", all_periods, index=all_periods.index(default_p),
                               format_func=tlabel, key="cur_period_sel")
        if st.button("บันทึกเป็นงวดปัจจุบัน", key="save_cur_period", disabled=cur_sel == default_p):
            run("INSERT INTO settings (key,value) VALUES ('current_period',%s) "
                "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value", (cur_sel,))
            st.session_state["nav_ver"] = nav + 1
            st.session_state["msg"] = f"ตั้งงวดปัจจุบันเป็น {tlabel(cur_sel)} แล้ว"
            st.rerun()

    with st.container(key="card_salary"):
        st.subheader(f"ฐานเงินเดือน {tlabel(period)}")
        if saved:
            st.caption(f"ล็อกแล้ว ฿{salary:,.0f} (แก้งวดอื่นไม่กระทบงวดนี้)")
            editing = st.checkbox("ปลดล็อกเพื่อแก้ไข", key=f"unlock_{period}")
        else:
            st.caption(f"ยังไม่ได้ตั้งค่า ใช้ค่าของงวดก่อนหน้า ฿{salary:,.0f}")
            editing = True
        if editing:
            new_salary = st.number_input("ฐานเงินเดือน (฿)", min_value=0.0, value=float(salary), step=100.0,
                                         key=f"sal_{period}")
            if st.button("บันทึกและล็อก", key=f"save_sal_{period}"):
                run("INSERT INTO period_salary (period, salary) VALUES (%s,%s) "
                    "ON CONFLICT (period) DO UPDATE SET salary=EXCLUDED.salary", (period, new_salary))
                st.session_state.pop(f"unlock_{period}", None)
                st.session_state["msg"] = f"ล็อกฐานเงินเดือน {tlabel(period)} = ฿{new_salary:,.0f}"
                st.rerun()

    with st.container(key="card_carry"):
        st.subheader("ยกรายการต่อเนื่อง")
        st.caption("ยกรายการประจำ + ผ่อน/เก็บต่อเนื่องจากงวดก่อน (งวดที่ +1, ผ่อนครบไม่ยก, กดซ้ำไม่ซ้ำซ้อน)")
        if st.button(f"ยกรายการจาก {tlabel(prev_period(period))} มา {tlabel(period)}", key="carry_set"):
            do_carry()

    with st.container(key="card_export"):
        st.subheader("ส่งออกข้อมูล")
        scope_labels = {"period": f"งวดที่เลือก ({tlabel(period)})", "year": f"ทั้งปี {year + 543}", "all": "ทุกปี (ข้อมูลทั้งหมด)"}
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
        x1.download_button("Excel (.xlsx)", data=lambda: build_xlsx(export_rows(), title),
                           file_name=f"RCC_{fname}.xlsx", on_click="ignore", width="stretch",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        x2.download_button("PDF", data=make_pdf, file_name=f"RCC_{fname}.pdf", mime="application/pdf",
                           on_click="ignore", width="stretch")
        st.caption("Excel มี 3 ชีต: รายการ (กรองได้ ใช้ทำ Pivot ต่อ), สรุปตามผู้จ่าย, สรุปตามบัตร · "
                   "PDF เหมาะสำหรับดู/ส่งต่อ มีสรุปและรายการแยกตามงวด")

    with st.container(key="card_more"):
        with st.expander("วันตัดบัตร (ใช้เลือกงวดอัตโนมัติตอนเพิ่มรายการ)"):
            bd_df = pd.DataFrame([{"บัตร": c, "วันตัด": bill_days.get(c)} for c in cards])
            ed = st.data_editor(bd_df, hide_index=True, disabled=["บัตร"], key="bd_editor", width="stretch",
                                column_config={"วันตัด": st.column_config.NumberColumn(min_value=1, max_value=31, step=1)})
            if st.button("บันทึกวันตัดบัตร"):
                run("UPDATE expense_types SET bill_day=%s WHERE name=%s",
                    [(None if pd.isna(v) else int(v), n) for n, v in zip(ed["บัตร"], ed["วันตัด"])], many=True)
                st.session_state["msg"] = "บันทึกวันตัดบัตรแล้ว"
                st.rerun()

        with st.expander("ถังขยะ (กู้คืนรายการที่ลบ)"):
            bin_rows = run("SELECT id, src, data, deleted_at FROM trash ORDER BY id DESC LIMIT 50", fetch=True)
            if not bin_rows:
                st.caption("ยังไม่มีรายการที่ลบ")
            else:
                st.caption("แสดง 50 รายการล่าสุดที่ลบ")
            for t in bin_rows:
                x = t["data"]
                where = (tlabel(x["period"]) if t["src"] == "expenses" else f"แผนปี {x['year'] + 543}")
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
