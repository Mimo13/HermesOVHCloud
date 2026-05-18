"""
OUTCOMEIQ_SHADOW v2 — Multi-trader dashboard with auto-refresh and P&L tracking.
"""

import json, os, sys, time
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))
import polymarket_api as api
from shadow_engine import ShadowEngine

# ── Version ──
VERSION_PATH = Path(__file__).parent / "VERSION"
VERSION = VERSION_PATH.read_text().strip() if VERSION_PATH.exists() else "0.0.0"

st.set_page_config(page_title=f"OUTCOMEIQ SHADOW v{VERSION}", page_icon="🐳",
                   layout="wide", initial_sidebar_state="collapsed")

# ── CSS ──
st.markdown("""
<style>
*{box-sizing:border-box}
.stApp{background:#0a0a0a;color:#c8d6c0;font-family:'Courier New',monospace}
.block-container{max-width:100%!important;padding:0.5rem!important}
.hdr{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-bottom:6px}
.hdr-title{font-size:clamp(0.65rem,1.8vw,1rem);color:#fa0;letter-spacing:1px;flex:1;min-width:140px}
.hdr-badge{display:inline-block;padding:1px 6px;border-radius:3px;font-size:clamp(0.5rem,1.1vw,0.65rem);font-weight:bold;white-space:nowrap}
.b-stopped{background:#311;color:#f44;border:1px solid #f44}
.b-running{background:#131;color:#0f8;border:1px solid #0f8}
.b-paper{background:#123;color:#4af;border:1px solid #4af}
.b-kill{background:#311;color:#f64;border:1px solid #f64}
.hdr-clock{color:#666;font-size:clamp(0.5rem,1.1vw,0.7rem);margin-left:auto;white-space:nowrap}
.pg{display:grid;grid-template-columns:1fr;gap:5px;margin-bottom:5px}
@media(min-width:700px){.pg{grid-template-columns:1fr 1fr}}
@media(min-width:1100px){.pg{grid-template-columns:1fr 1fr 1fr}}
.panel{background:#111;border:1px solid #222;border-radius:4px;padding:7px 9px;overflow:hidden}
.panel-title{color:#fa0;font-size:clamp(0.55rem,1.1vw,0.7rem);font-weight:bold;text-transform:uppercase;letter-spacing:1px;border-bottom:1px solid #333;padding-bottom:3px;margin-bottom:4px}
.prow{font-size:clamp(0.5rem,1vw,0.65rem);line-height:1.4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lbl{color:#666}.val{color:#c8d6c0}.grn{color:#0f8;font-weight:bold}.red{color:#f44;font-weight:bold}.yel{color:#fa0}.why{color:#8af;font-size:clamp(0.45rem,0.9vw,0.6rem);font-style:italic}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:0 -2px}
table{width:100%;min-width:320px;border-collapse:collapse;font-size:clamp(0.45rem,0.9vw,0.6rem)}
th{color:#fa0;text-align:left;padding:2px 3px;border-bottom:1px solid #333;font-weight:bold;white-space:nowrap}
td{padding:2px 3px;border-bottom:1px solid #1a1a1a;color:#c8d6c0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100px}
tr:hover td{background:#1a1a1a}
.ac-copy{color:#0f8;font-weight:bold}.ac-skip{color:#f44}.ac-resolved{color:#4af}
.stButton button{background:#222!important;color:#c8d6c0!important;border:1px solid #444!important;border-radius:3px!important;font-family:'Courier New',monospace!important;font-size:clamp(0.5rem,1vw,0.65rem)!important;padding:1px 6px!important;min-height:26px!important}
.stButton button:hover{border-color:#fa0!important;color:#fa0!important}
.stTextInput input,.stNumberInput input{background:#1a1a1a!important;color:#c8d6c0!important;border:1px solid #333!important;font-family:'Courier New',monospace!important;font-size:clamp(0.5rem,1vw,0.65rem)!important}
.ph{font-size:clamp(0.45rem,0.9vw,0.6rem);padding:1px 0}
.ph-done{color:#0f8}.ph-pend{color:#555}
hr{border-color:#222!important;margin:3px 0!important}
.ftr{text-align:center;color:#444;font-size:clamp(0.4rem,0.75vw,0.55rem);padding:3px 0}
</style>
""", unsafe_allow_html=True)

# ── State ──
def load_cfg():
    p = Path(__file__).parent/"config.json"
    if p.exists():
        with open(p) as f: return json.load(f)
    return {"traders":[],"strategy":{},"initial_balance":200,"data_dir":"data"}

if "engine" not in st.session_state:
    c = load_cfg()
    st.session_state.engine = ShadowEngine(c)
    st.session_state.cfg = c
    st.session_state.results = []

eng = st.session_state.engine
cfg = st.session_state.cfg
ws = eng.wallet.get_stats()
strat = cfg.get("strategy",{})

# ── Header ──
badges = []
if eng.kill_switch: badges.append('<span class="hdr-badge b-stopped">⛔ STOPPED</span>')
elif eng.get_agent_status().get("running"): badges.append('<span class="hdr-badge b-running">▶ RUN</span>')
else: badges.append('<span class="hdr-badge b-stopped">⏹ STOP</span>')
badges.append('<span class="hdr-badge b-paper">📄 PAPER</span>')
badges.append(f'<span class="hdr-badge b-paper" style="background:#212">🎯 {eng.get_agent_status().get("active_traders",0)} TRADERS</span>')
if eng.kill_switch: badges.append('<span class="hdr-badge b-kill">⚠ KILL</span>')

st.markdown(f'''<div class="hdr">
  <span class="hdr-title">OUTCOMEIQ SHADOW <span style="color:#666;font-size:0.7em;">v{VERSION}</span></span>
  {" ".join(badges)}
  <span class="hdr-clock">{time.strftime("%I:%M:%S %p")}</span>
</div>''', unsafe_allow_html=True)

# ── Control Row ──
st.markdown('<div class="panel"><div class="panel-title">🎯 SHADOW COPY CONTROL</div>', unsafe_allow_html=True)
a1, a2, a3 = st.columns([1,1,2])
with a1:
    if st.button("▶ RUN CYCLE", use_container_width=True):
        if eng.kill_switch: eng.toggle_kill_switch()
        st.session_state.results = eng.run_cycle()
        st.rerun()
with a2:
    if st.button("⏹ STOP", use_container_width=True):
        if not eng.kill_switch: eng.toggle_kill_switch()
        st.rerun()
with a3:
    if st.button("🔬 TEST (resolve+copy)", use_container_width=True):
        ks = eng.kill_switch
        if ks: eng.toggle_kill_switch()
        st.session_state.results = eng.run_cycle()
        if ks: eng.toggle_kill_switch()
        st.rerun()
st.markdown('</div>', unsafe_allow_html=True)

# ── Panel Grid ──
all_decisions = eng.logger.get_recent(limit=2000)
decisions_all = eng.logger.get_all()
copied = sum(1 for d in all_decisions if d.get("action")=="COPY")
skipped = sum(1 for d in all_decisions if d.get("action")=="SKIP")
resolved_count = sum(1 for d in all_decisions if d.get("action")=="RESOLVED")

def pnl(total, label):
    cls = "grn" if total >= 0 else "red"
    return f'<span class="{cls}">{"+"if total>=0 else""}${total:.2f}</span>'

pr = ws.get("realized_pnl", 0)
panels = []

# Wallet
panels.append(f'<div class="panel"><div class="panel-title">📊 WALLET</div>'
    f'<div class="prow"><span class="lbl">Cash:</span> <span class="grn">${ws["cash"]:.2f}</span></div>'
    f'<div class="prow"><span class="lbl">Open:</span> <span class="yel">${ws["open_value"]:.2f}</span></div>'
    f'<div class="prow"><span class="lbl">Equity:</span> <span class="grn">${ws["total_equity"]:.2f}</span></div>'
    f'<div class="prow"><span class="lbl">Initial:</span> <span class="val">${ws.get("initial_balance",200):.2f}</span></div>'
    f'</div>')

# P&L
panels.append(f'<div class="panel"><div class="panel-title">📈 P&L</div>'
    f'<div class="prow"><span class="lbl">Realized:</span> {pnl(pr,"")}</div>'
    f'<div class="prow"><span class="lbl">ROI:</span> {pnl(pr/ws.get("initial_balance",200)*100,"%")}</div>'
    f'<div class="prow"><span class="lbl">COPY:</span> <span class="grn">{copied}</span> | <span class="lbl">SKIP:</span> <span class="red">{skipped}</span></div>'
    f'<div class="prow"><span class="lbl">Resolved:</span> <span class="yel">{resolved_count}</span></div>'
    f'</div>')

# Strategy
panels.append(f'<div class="panel"><div class="panel-title">⚙ STRATEGY</div>'
    f'<div class="prow"><span class="lbl">Enter:</span> <span class="val">≤ ${strat.get("max_entry_price",0.95):.2f}</span></div>'
    f'<div class="prow"><span class="lbl">Min size:</span> <span class="val">≥ ${strat.get("min_leader_size",5):.2f}</span></div>'
    f'<div class="prow"><span class="lbl">Bet:</span> <span class="val">${strat.get("default_bet_size",10):.2f}</span></div>'
    f'<div class="prow"><span class="lbl">Max exposure:</span> <span class="val">${strat.get("max_exposure_total",100):.2f}</span></div>'
    f'<div class="prow"><span class="lbl">Kill:</span> {"<span class=red>🔴 ON</span>" if eng.kill_switch else "<span class=grn>🟢 OFF</span>"}</div>'
    f'</div>')

# Traders
traders_html = ""
for t in cfg.get("traders",[]):
    traders_html += f'<div class="prow"><span class="lbl">•</span> <span class="yel">{t.get("label","?")[:20]}</span> <span class="val">${t.get("avg_trade_size",0):.2f}</span> <span class="lbl">{t.get("direction","")}</span></div>'
if not traders_html:
    traders_html = '<div class="prow"><span class="val">No traders configured</span></div>'
panels.append(f'<div class="panel"><div class="panel-title">🎯 TRADERS ({len(cfg.get("traders",[]))})</div>{traders_html}</div>')

# Agent Status
cur = "IDLE"
lr = st.session_state.get("results",[])
if lr:
    a = lr[0].get("action","")
    if a=="COPY": cur="LOG"
    elif a in ("SKIP","IDLE","RESOLVED"): cur="CHECK"
    elif a=="ERROR": cur="WATCH"
ph = ""
for p in ["WATCH","CHECK","SIMULATE","LOG"]:
    c = "ph-done" if p==cur else "ph-pend"
    ph += f'<div class="ph {c}">{"▶" if p==cur else "○"} {p}</div>'
as_ = eng.get_agent_status()
ph += f'<hr><div class="prow"><span class="lbl">Cycle:</span> <span class="val">#{eng.cycle_count}</span></div>'
ph += f'<div class="prow"><span class="lbl">Runtime:</span> <span class="yel">{as_.get("runtime","0s")}</span></div>'
ph += f'<div class="prow"><span class="lbl">Last:</span> <span class="val">{as_.get("last_check","never")}</span></div>'
panels.append(f'<div class="panel"><div class="panel-title">🤖 STATUS</div>{ph}</div>')

# Target Feed
feed = eng.wallet.get_recent_trades(limit=1)
if feed:
    t = feed[0]
    feed_html = f'<div class="prow"><span class="yel">🎯 Latest: {t.get("market_title","?")[:35]}</span></div>'
    feed_html += f'<div class="prow"><span class="lbl">Side:</span> {t.get("side","?")} | <span class="lbl">Entry:</span> {t.get("entry_price",0):.3f} | <span class="lbl">Size:</span> ${t.get("size",0):.0f}</div>'
else:
    feed_html = '<div class="prow"><span class="val">⏳ No trades yet</span></div>'
panels.append(f'<div class="panel"><div class="panel-title">📡 LATEST COPY</div>{feed_html}</div>')

# Open Positions
positions = eng.wallet.get_open_positions()
if positions:
    pos_html = '<div class="tw"><table><tr><th>MKT</th><th>SRC</th><th>ENTRY</th><th>SZ</th></tr>'
    for p in positions[:8]:
        pos_html += f"<tr><td>{p.get('market_title','')[:16]}</td><td style='color:#fa0'>{p.get('trader_label','')[:10]}</td><td>{p.get('entry_price',0):.3f}</td><td>${p.get('size',0):.0f}</td></tr>"
    pos_html += "</table></div>"
else:
    pos_html = '<div class="prow"><span class="val">None open</span></div>'
panels.append(f'<div class="panel"><div class="panel-title">📌 OPEN ({len(positions)})</div>{pos_html}</div>')

# Controls
st.markdown(f'<div class="pg">{"".join(panels)}</div>', unsafe_allow_html=True)
ctrl1, ctrl2, ctrl3, ctrl4 = st.columns(4)
with ctrl1:
    if st.button("🔄 Refresh", use_container_width=True): st.rerun()
with ctrl2:
    if st.button("⛔ Toggle Kill", use_container_width=True):
        eng.toggle_kill_switch(); st.rerun()
with ctrl3:
    if st.button("🔁 Resolve Markets", use_container_width=True):
        r = eng.resolve_positions(); st.session_state.results = r; st.rerun()
with ctrl4:
    if st.button("🔄 Reset Wallet", use_container_width=True):
        eng.wallet.reset(); st.rerun()

# ── Decision Log ──
st.markdown(f'<div class="panel"><div class="panel-title">📝 DECISION LOG ({len(decisions_all)})</div>', unsafe_allow_html=True)
decisions = eng.logger.get_recent(limit=60)
if decisions:
    rows = '<div class="tw"><table><tr><th>TIME</th><th>MARKET</th><th>SIDE</th><th>PX</th><th>SZ</th><th>ACT</th><th>SOURCE</th><th>WHY</th></tr>'
    for d in decisions:
        act = d.get("action","")
        cls = "ac-copy" if act=="COPY" else ("ac-skip" if "SKIP" in act else ("ac-resolved" if act=="RESOLVED" else "ac-idle"))
        rows += (f"<tr><td style='color:#666'>{d.get('timestamp','')[-8:]}</td>"
                 f"<td>{d.get('market_title','')[:18]}</td>"
                 f"<td>{d.get('side','')}</td>"
                 f"<td>{d.get('price','')}</td>"
                 f"<td>{d.get('size','')}</td>"
                 f"<td class='{cls}'>{act}</td>"
                 f"<td style='color:#fa0'>{d.get('trader_label','')[:10]}</td>"
                 f"<td class='why'>{d.get('why','')[:80]}</td></tr>")
    rows += "</table></div>"
    st.markdown(rows, unsafe_allow_html=True)
else:
    st.markdown('<div class="prow"><span class="val">No decisions yet. Press RUN.</span></div>', unsafe_allow_html=True)
st.markdown('</div>', unsafe_allow_html=True)

# ── Footer ──
all_logged = len(decisions_all)
st.markdown("---")
st.markdown(
    f'<div class="ftr">OUTCOMEIQ SHADOW v{VERSION} | '
    f'Equity: ${ws["total_equity"]:.2f} | '
    f'P&L: {"+" if pr>=0 else ""}{pr:.2f} | '
    f'Trades: {copied} copy, {skipped} skip, {resolved_count} resolved | '
    f'Active: {len(positions)} positions</div>',
    unsafe_allow_html=True,
)

# ── Auto-refresh every 20s ──
time.sleep(0.1)
st.rerun()
