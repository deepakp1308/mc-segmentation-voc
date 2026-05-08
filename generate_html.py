#!/usr/bin/env python3
"""
Generate standalone index.html for the MailChimp Segmentation HVC Risk Map.
Self-contained — all CSS embedded; renders directly via GitHub Pages.
"""
import json
from html import escape
from datetime import datetime

with open("/Users/dprabhakara/cursor/mc-segmentation-voc/analysis.json") as f:
    A = json.load(f)

T = A["totals"]
themes = A["themes"]

bugs = sorted([(n, t) for n, t in themes.items() if t["category"] == "bug"],
              key=lambda kv: -kv[1]["hvc_mrr"])
barriers = sorted([(n, t) for n, t in themes.items() if t["category"] == "barrier"],
                  key=lambda kv: -kv[1]["hvc_mrr"])
missing = sorted([(n, t) for n, t in themes.items() if t["category"] == "missing"],
                 key=lambda kv: -kv[1]["hvc_mrr"])


def fmt_money(n): return f"${n:,.0f}"


def render_voc_specifics(samples):
    out = ['<ol class="voc-specifics">']
    for v in samples:
        feedback = (v.get("feedback") or "").strip()
        if len(feedback) > 480:
            feedback = feedback[:480].strip() + "…"
        cust = v.get("customer_name") or (f"User {v['user_id']}" if v.get("user_id") else "Anonymous")
        mrr = v.get("mrr") or 0
        csat_pill = ""
        if v.get("csat"):
            csat_pill = f'<span class="csat-pill csat-{v["csat"].lower().replace(" ","")}">' + escape(v["csat"]) + '</span>'
        crit_pill = ""
        if v.get("criticality"):
            crit_pill = f'<span class="crit-pill {v["criticality"]}">{v["criticality"]}</span>'
        prs_pill = ""
        if v.get("prs") is not None:
            prs_pill = f'<span class="prs-pill">PRS {v["prs"]}</span>'
        churn_pill = ""
        if v.get("churn_signal"):
            churn_pill = '<span class="churn-pill">CHURN</span>'
        link = v.get("permalink") or "#"
        date = v.get("date") or "—"
        channel = v.get("channel") or "Slack"
        out.append('<li class="voc-item slack">')
        out.append(f'<div class="voc-text">"{escape(feedback)}"</div>')
        out.append('<div class="voc-meta">')
        out.append('<span class="src-badge slack">SLACK VOC</span> ')
        out.append(f'<strong>{escape(cust)}</strong> · <strong>${mrr:,.0f}/mo MRR</strong>')
        out.append(f'{csat_pill}{crit_pill}{prs_pill}{churn_pill}')
        out.append(f' · <span class="voc-date">{date}</span>')
        out.append(f' · <a href="{escape(link)}" target="_blank" rel="noopener">{escape(channel)} ↗</a>')
        out.append('</div></li>')
    out.append('</ol>')
    return "\n".join(out)


def render_theme_cards(rows, category_label, css_pill_class):
    out = []
    for i, (theme, t) in enumerate(rows, 1):
        churn_html = ""
        if t["churn_signals"]:
            churn_html = f'<span class="theme-stat churn"><strong>{t["churn_signals"]}</strong> churn</span>'
        slack_mrr = sum(v.get("mrr", 0) for v in t["samples"])
        out.append('<div class="theme-card">')
        out.append('  <div class="theme-card-head">')
        out.append('    <div class="theme-card-title">')
        out.append(f'      <span class="theme-num">{i}</span>')
        out.append(f'      <span class="risk-pill {css_pill_class}">{category_label}</span>')
        out.append(f'      <span class="theme-name">{escape(theme)}</span>')
        out.append('    </div>')
        out.append('    <div class="theme-card-stats">')
        out.append(f'      <span class="theme-stat"><strong>{t["voc_count"]}</strong> VoCs · <strong>{t["hvc_users"]}</strong> HVCs</span>')
        if slack_mrr:
            out.append(f'      <span class="theme-stat mrr"><strong>{fmt_money(slack_mrr)}</strong>/mo HVC MRR at risk</span>')
        out.append(f'      {churn_html}')
        out.append('    </div>')
        out.append('  </div>')
        out.append('  <div class="theme-card-body">')
        out.append(render_voc_specifics(t["samples"]))
        out.append('  </div>')
        out.append('</div>')
    return "\n".join(out)


# Phase ranking
all_themes = sorted(themes.items(), key=lambda kv: -kv[1]["hvc_mrr"])
phase_assignment = {}
for idx, (theme, t) in enumerate(all_themes):
    if idx < 8:    phase_assignment[theme] = 1
    elif idx < 18: phase_assignment[theme] = 2
    else:           phase_assignment[theme] = 3
phase_rows = {1: [], 2: [], 3: []}
for theme, t in all_themes:
    phase_rows[phase_assignment[theme]].append((theme, t))
phase_mrr = {p: sum(t["hvc_mrr"] for _, t in phase_rows[p]) for p in [1, 2, 3]}
phase_count = {p: len(phase_rows[p]) for p in [1, 2, 3]}

# Top 12 quotes
all_vocs = []
for theme, t in themes.items():
    for v in t["samples"]:
        v["theme"] = theme
        v["category"] = t["category"]
        all_vocs.append(v)
all_vocs.sort(key=lambda v: -float(v.get("mrr", 0)))
seen_users = set()
top_quotes = []
for v in all_vocs:
    uid = v.get("user_id")
    if uid in seen_users: continue
    seen_users.add(uid)
    top_quotes.append(v)
    if len(top_quotes) >= 12: break

generated_str = datetime.now().strftime("%b %d, %Y at %H:%M UTC")


# === STANDALONE HTML ===
HTML_HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Mailchimp Segmentation — HVC Risk Map (18-month VoC analysis)</title>
<meta name="description" content="18-month Voice of Customer analysis of Mailchimp Segmentation: bugs, barriers, and missing features classified by HVC ($299+/mo MRR) MRR exposure with re-prioritized 3-phase plan." />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600;8..60,700&display=swap" rel="stylesheet">
<style>
  :root {
    --ink: #0E1116; --ink-2: #1F2937; --muted: #4B5563;
    --line: #E5E7EB; --line-2: #D1D5DB;
    --bg: #F8F7F4; --paper: #FFFFFF;
    --brand: #C28A00; --brand-2: #FF7A1A;
    --good: #047857; --warn: #B45309; --bad: #B91C1C;
    --chip: #FFF6D9; --chip-ink: #6B4A00;
    --shadow: 0 1px 2px rgba(16,24,40,.04), 0 8px 24px rgba(16,24,40,.06);
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body { font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
         background: var(--bg); color: var(--ink); -webkit-font-smoothing: antialiased; line-height: 1.45; }
  .toolbar { position: sticky; top: 0; z-index: 10; background: rgba(248,247,244,.92); backdrop-filter: saturate(140%) blur(8px); border-bottom: 1px solid var(--line); }
  .toolbar-inner { max-width: 1180px; margin: 0 auto; display: flex; align-items: center; justify-content: space-between; padding: 12px 20px; gap: 12px; }
  .brand-mark { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 14px; color: var(--ink-2); }
  .brand-dot { width: 10px; height: 10px; border-radius: 3px; background: #FFE01B; box-shadow: 0 0 0 3px rgba(255,224,27,.35); border: 1px solid #C28A00; }
  .toolbar a.btn, .toolbar button.btn { border: 1px solid var(--line-2); background: var(--paper); color: var(--ink-2); padding: 7px 12px; border-radius: 8px; font-size: 13px; font-weight: 600; text-decoration: none; cursor: pointer; }
  .toolbar .btn.primary { background: var(--ink); color: white; border-color: var(--ink); }
  .toolbar .btn:hover { transform: translateY(-1px); }
  .page-wrap { max-width: 1180px; margin: 0 auto; padding: 24px 20px 64px; }
  .page { background: var(--paper); border: 1px solid var(--line); border-radius: 14px; box-shadow: var(--shadow); padding: 28px 32px 26px; margin-bottom: 22px; }
  .page-head { display: grid; grid-template-columns: 1fr auto; align-items: end; gap: 16px; border-bottom: 1px solid var(--line); padding-bottom: 14px; margin-bottom: 18px; }
  .eyebrow { font-size: 11px; letter-spacing: .12em; text-transform: uppercase; color: var(--muted); font-weight: 700; }
  h1 { font-family: 'Source Serif 4', Georgia, serif; font-weight: 700; font-size: 30px; line-height: 1.15; margin: 6px 0 4px; letter-spacing: -0.01em; }
  .subtitle { color: var(--muted); font-size: 14px; }
  .meta { text-align: right; font-size: 12px; color: var(--muted); }
  .meta strong { color: var(--ink-2); }
  @media (max-width: 880px) { .page { padding: 20px; } h1 { font-size: 24px; } .page-head { grid-template-columns: 1fr; } .meta { text-align: left; } }
  h2 { font-family: 'Source Serif 4', Georgia, serif; font-size: 16px; margin: 0 0 8px; letter-spacing: -0.005em; }
  h2 .num { display: inline-block; font-family: 'Inter', sans-serif; font-size: 10px; font-weight: 800; color: var(--chip-ink); background: var(--chip); padding: 2px 6px; border-radius: 4px; margin-right: 8px; transform: translateY(-2px); letter-spacing: .08em; }
  h3 { font-family: 'Source Serif 4', Georgia, serif; font-size: 15px; margin: 0 0 4px; }
  p { margin: 0 0 8px; font-size: 13.5px; color: var(--ink-2); }
  ul { margin: 4px 0 8px; padding-left: 18px; }
  li { font-size: 13px; color: var(--ink-2); margin-bottom: 4px; }
  li strong { color: var(--ink); }
  .card { background: var(--paper); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }
  .card.tinted { background: #FFFCF0; border-color: #F2E8C2; }
  .kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
  .kpi { background: linear-gradient(180deg, #FFFFFF 0%, #FAFAFB 100%); border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; }
  .kpi .v { font-family: 'Source Serif 4', Georgia, serif; font-weight: 700; font-size: 22px; line-height: 1; color: var(--ink); }
  .kpi .l { font-size: 11px; color: var(--muted); margin-top: 6px; line-height: 1.3; }
  @media (max-width: 880px) { .kpi-row { grid-template-columns: 1fr 1fr; } }
  .source { font-size: 10.5px; color: var(--muted); border-top: 1px dashed var(--line); margin-top: 14px; padding-top: 10px; }
  .source a { color: var(--muted); text-decoration: underline; text-underline-offset: 2px; }

  /* Risk pills + theme cards (matches the parent automation tab styles) */
  .risk-pill { display: inline-block; font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 4px; letter-spacing: .04em; }
  .risk-pill.bug { background: #FFE7E0; color: #9A1F00; }
  .risk-pill.barrier { background: #FFF1DD; color: #8A4A00; }
  .risk-pill.missing { background: #EEF0FF; color: #2A1FA8; }
  .csat-pill { display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 9.5px; font-weight: 600; margin-left: 5px; vertical-align: middle; }
  .csat-pill.terrible, .csat-pill.muyinsatisfecho, .csat-pill.pessimo { background: #FBE7E8; color: #9A1F00; }
  .csat-pill.poor, .csat-pill.pocosatisfecho { background: #FEEAD0; color: #8A4A00; }
  .csat-pill.average { background: #F1F2F4; color: #374151; }
  .csat-pill.good, .csat-pill.muysatisfecho, .csat-pill.satisfecho { background: #E0F2EA; color: #036A4F; }
  .csat-pill.excellent { background: #DCFCE7; color: #166534; }
  .crit-pill { display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 9.5px; font-weight: 700; margin-left: 5px; vertical-align: middle; }
  .crit-pill.P0 { background: #B91C1C; color: white; }
  .crit-pill.P1 { background: #DC2626; color: white; }
  .crit-pill.P2 { background: #F59E0B; color: white; }
  .crit-pill.P3 { background: #6B7280; color: white; }
  .prs-pill { display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 9.5px; font-weight: 600; margin-left: 5px; vertical-align: middle; background: #E0F2FE; color: #0C4A6E; }
  .churn-pill { display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 9.5px; font-weight: 700; margin-left: 5px; vertical-align: middle; background: #FEE2E2; color: #991B1B; }
  .theme-card { border: 1px solid var(--line); border-radius: 10px; margin-bottom: 12px; background: #FFFEFB; }
  .theme-card-head { padding: 10px 14px; border-bottom: 1px dashed var(--line); display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
  .theme-card-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .theme-num { display: inline-block; width: 22px; height: 22px; line-height: 22px; text-align: center; border-radius: 50%; background: var(--ink); color: white; font-size: 11px; font-weight: 700; }
  .theme-name { font-weight: 600; color: var(--ink); font-size: 14px; }
  .theme-card-stats { display: flex; gap: 10px; flex-wrap: wrap; font-size: 11.5px; color: var(--muted); }
  .theme-stat strong { color: var(--ink); }
  .theme-stat.mrr strong { color: var(--bad); }
  .theme-stat.churn { background: #FEE2E2; color: #991B1B; padding: 2px 6px; border-radius: 4px; font-weight: 700; }
  .theme-card-body { padding: 8px 14px 12px; }
  ol.voc-specifics { list-style: decimal; padding-left: 22px; margin: 6px 0 0; }
  ol.voc-specifics > li.voc-item { margin-bottom: 10px; padding-left: 4px; }
  ol.voc-specifics > li.voc-item:last-child { margin-bottom: 0; }
  .voc-text { font-family: 'Source Serif 4', Georgia, serif; font-size: 13px; color: var(--ink); margin-bottom: 4px; line-height: 1.4; }
  .voc-meta { font-size: 11px; color: var(--muted); }
  .voc-meta a { color: var(--muted); text-decoration: underline; text-underline-offset: 2px; }
  .voc-meta strong { color: var(--ink-2); }
  .voc-date { color: var(--muted); }
  .src-badge { display: inline-block; padding: 1px 5px; border-radius: 3px; font-size: 9.5px; font-weight: 700; letter-spacing: .04em; }
  .src-badge.slack { background: #DBEAFE; color: #1E3A8A; }

  /* Phase tables */
  .phase { border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; margin-bottom: 14px; background: #FAFAFB; }
  .phase.p1 { border-left: 4px solid var(--bad); background: #FFF8F5; }
  .phase.p2 { border-left: 4px solid var(--warn); background: #FFFCF0; }
  .phase.p3 { border-left: 4px solid var(--good); background: #F0F9F4; }
  .phase .head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; flex-wrap: wrap; gap: 8px; }
  .phase .horizon { font-size: 11px; color: var(--muted); font-weight: 600; }
  table.dense { width: 100%; border-collapse: collapse; font-size: 12px; }
  table.dense th, table.dense td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
  table.dense th { font-size: 10.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); background: #FAFAFB; }

  /* Quote wall */
  .quote-wall { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .qw { padding: 12px 14px; border-left: 3px solid var(--bad); background: #FFF5F2; border-radius: 6px; }
  .qw.mid { border-left-color: var(--warn); background: #FFFCF0; }
  .qw .q { font-family: 'Source Serif 4', Georgia, serif; font-size: 13px; color: var(--ink); margin: 0 0 4px; line-height: 1.4; }
  .qw .src-line { font-size: 11px; color: var(--muted); }
  .qw .src-line a { color: var(--muted); text-decoration: underline; }
  @media (max-width: 880px) { .quote-wall { grid-template-columns: 1fr; } }

  footer { text-align: center; padding: 24px 20px; color: var(--muted); font-size: 11px; }
</style>
</head>
<body>
<div class="toolbar">
  <div class="toolbar-inner">
    <div class="brand-mark"><span class="brand-dot"></span> HVC Risk Map · Mailchimp Segmentation · 18-month VoC</div>
    <div style="display:flex; gap:8px; flex-wrap: wrap;">
      <a class="btn" href="https://deepakp1308.github.io/klaviyo-flows-competitive-analysis/mailchimp.html#hvcrisk">→ Automation HVC Risk</a>
      <a class="btn" href="https://deepakp1308.github.io/klaviyo-flows-competitive-analysis/mailchimp.html#navsearchrisk">→ Nav/Search Risk</a>
      <button class="btn" onclick="window.print()">Print / PDF</button>
    </div>
  </div>
</div>

<div class="page-wrap">
"""

PAGE_1 = f"""
  <!-- Risk Page 1 -->
  <section class="page" aria-label="Segmentation Risk Page 1">
    <header class="page-head">
      <div>
        <div class="eyebrow">HVC Risk Map · Mailchimp Segmentation · 18-month Slack VoC</div>
        <h1>What's at <em style="color:#B91C1C;">risk</em> in our HVC base — bugs, barriers &amp; missing features in <em>Segmentation</em> (Audience filters, Tags, Groups, Segment Builder)</h1>
        <div class="subtitle">Slack-only VoC analysis of <strong>{T['segmentation_negative']} negative HVC VoCs</strong> from <strong>{T['hvc_segmentation_negative']} HVC customers</strong> (every Slack VoC in this scope is from an HVC ≥$299/mo MRR — channel-selection guarantee). <strong>{fmt_money(T['hvc_mrr_exposure'])}/mo HVC MRR</strong> is exposed to segmentation pain (≈ <strong>{fmt_money(T['hvc_mrr_exposure']*12)}/yr</strong> at full-churn). Re-prioritized across 3 phases by HVC MRR-at-risk.</div>
      </div>
      <div class="meta">
        <div><strong>Window:</strong> Nov 8, 2024 → May 8, 2026 (~18 mo)</div>
        <div><strong>Sources:</strong> 3 Slack channels (#hvc_feedback, #mc-hvc-escalations, #mc-feedback-summary)</div>
        <div><strong>Filter:</strong> segmentation / tags / groups / segment-builder + negative sentiment + HVC ($299+/mo)</div>
        <div><strong>Generated:</strong> {generated_str}</div>
      </div>
    </header>

    <!-- KPIs -->
    <div class="kpi-row" style="margin-bottom: 18px;">
      <div class="kpi"><div class="v">{T['segmentation_negative']}</div><div class="l">Segmentation negative VoCs (post-dedup, post-bot-filter; from <strong>{T['raw_messages']:,}</strong> raw Slack messages)</div></div>
      <div class="kpi"><div class="v">{T['hvc_segmentation_negative']}</div><div class="l">HVC customers ($299+/mo MRR) raising segmentation pain — <strong>100%</strong> (channel-selection guarantee)</div></div>
      <div class="kpi"><div class="v">{fmt_money(T['hvc_mrr_exposure'])}</div><div class="l"><strong>Monthly HVC MRR</strong> exposed to segmentation pain (~<strong>{fmt_money(T['hvc_mrr_exposure']*12)}/yr</strong> at full-churn risk)</div></div>
      <div class="kpi"><div class="v">{len(themes)}</div><div class="l">Distinct themes: <strong>{len(bugs)} bugs</strong> · <strong>{len(barriers)} barriers</strong> · <strong>{len(missing)} missing</strong></div></div>
    </div>

    <!-- Top-line takeaways -->
    <div class="card tinted" style="margin-bottom: 14px;">
      <h2 style="margin-top:0;"><span class="num">★</span>Headline read</h2>
      <ul style="margin-bottom:0;">
        <li><strong>Segmentation is structurally underpowered for HVCs.</strong> {T['hvc_mrr_exposure']/1000:.0f}K/mo HVC MRR is exposed across {len(themes)} distinct themes — making segmentation the largest single Mailchimp surface VoC pain measured to date (larger than nav/search at $70K/mo and approaching automation at $178K/mo combined Slack+research).</li>
        <li><strong>The Audience↔Segment↔Tag↔Group conceptual model is the root barrier.</strong> Customers can't tell when to use which primitive; segmented audience names auto-rename to cryptic strings; saved segments overwrite the previous version with no "Save As"; can't review or adjust a segment after setup; tag↔segment↔group nomenclature is "all a bit confusing."</li>
        <li><strong>The Segment Builder itself has 5+ named UX bugs/barriers</strong> — won't let you exit without saving/cancelling, conditions don't always apply correctly, "Review segment" window is cut off, dropdowns don't populate, A/B testing has missing input fields for advanced segments, and segments routinely "never load" or sit in "still calculating" purgatory.</li>
        <li><strong>Tag management is a power-user pain point.</strong> No NOT-tagged exclusion (have to filter every single tag explicitly); no folders/grouping; tags don't stay alphabetically sorted (one HVC raised this 14 separate times); auto-complete broken when adding tags to existing contacts; bulk-tag operations fail; tags don't always stick after upload.</li>
        <li><strong>{sum(t['voc_count'] for _,t in missing)} VoCs in {len(missing)} missing-feature themes</strong> — most-asked: API access for advanced segments, predictive/AI segments, behavioral/activity-based segmentation, segment folders, comparative reports across multiple segments, geographic/demographic improvements. Many of these explicitly cite Klaviyo's predictive segments as the gap.</li>
      </ul>
    </div>

    <!-- BUGS -->
    <h2><span class="num">A</span><span class="risk-pill bug">BUGS</span>What's broken — every specific segmentation bug, by theme, with the actual customer quotes</h2>
    <p style="margin-bottom: 12px;">Bugs in this section are issues where segmentation behavior is malfunctioning — wrong count, conditions don't apply, dropdown empty, segment never loads, builder errors, sort/filter resets, tag operations fail. Listed in HVC MRR-at-risk order. Every individual VoC is shown so you can see the exact customer quote, MRR, CSAT pill, and Slack permalink.</p>
    {render_theme_cards(bugs, "BUG", "bug")}
    <p style="margin-top: 16px;"><strong>Bugs section MRR exposure:</strong> {fmt_money(sum(t['hvc_mrr'] for _,t in bugs))}/mo across {sum(t['hvc_users'] for _,t in bugs)} HVC instances ({sum(t['voc_count'] for _,t in bugs)} VoCs across {len(bugs)} bug themes).</p>

    <p class="source">
      <strong>Slack source channels (full 18-month read):</strong>
      <a href="https://intuit-teams.slack.com/archives/C051Y4H98VB">#hvc_feedback</a> (C051Y4H98VB · 2,588 msgs · May 2025–May 2026);
      <a href="https://intuit-teams.slack.com/archives/C095FJ3SQF4">#mc-hvc-escalations</a> (C095FJ3SQF4 · 184 msgs · Jul 2025–May 2026);
      <a href="https://intuit-teams.slack.com/archives/C06EVEZ4ZTQ">#mc-feedback-summary</a> (C06EVEZ4ZTQ · 254 msgs · Nov 2024–Mar 2026).
      Filter: segmentation / tag / group / segment-builder keywords + negative sentiment. Bot/aggregator messages (Gen-VoCalyzer, Existing Customer Feedback Intake, Product Help, Mailchimp Support transcripts) are excluded — they aggregate dozens of customer voices without per-customer attribution.
    </p>
  </section>
"""

PAGE_2 = f"""
  <!-- Risk Page 2 -->
  <section class="page" aria-label="Segmentation Risk Page 2">
    <header class="page-head">
      <div>
        <div class="eyebrow">HVC Risk Map · Mailchimp Segmentation (cont.)</div>
        <h1>Barriers &amp; missing features — what stops or limits HVC operators in Segmentation</h1>
        <div class="subtitle">Same source data, scoped to barriers (the segment / tag / group system works as designed but blocks the workflow — no exclusion operator, no folders, no Save As, can't edit after setup, sort doesn't persist) and missing features (capability gaps customers explicitly ask for — predictive segments, behavioral segmentation, API access, comparative reports).</div>
      </div>
      <div class="meta">
        <div><strong>Window:</strong> Nov 8, 2024 → May 8, 2026</div>
        <div><strong>Channels:</strong> 3 Slack channels (HVC-only)</div>
        <div><strong>Filter:</strong> segmentation + HVC ($299+/mo)</div>
        <div><strong>Page:</strong> 2 of 3</div>
      </div>
    </header>

    <!-- BARRIERS -->
    <h2><span class="num">B</span><span class="risk-pill barrier">BARRIERS</span>What's blocking customers — every specific segmentation barrier, by theme, with the actual customer quotes</h2>
    <p style="margin-bottom: 12px;">Barriers are areas where the product works as designed but actively blocks the customer's workflow — no NOT-tagged operator, no segment folders, no save-as for segments, can't edit segment after setup, sort within segments removed, tags don't stay alphabetical, segment builder won't let you exit without cancel/save, segment auto-renamed to cryptic strings, send-time resets when changing target segment.</p>
    {render_theme_cards(barriers, "BARRIER", "barrier")}
    <p style="margin-top: 16px; margin-bottom: 18px;"><strong>Barriers MRR exposure:</strong> {fmt_money(sum(t['hvc_mrr'] for _,t in barriers))}/mo across {sum(t['hvc_users'] for _,t in barriers)} HVC instances ({sum(t['voc_count'] for _,t in barriers)} VoCs across {len(barriers)} barrier themes).</p>

    <!-- MISSING -->
    <h2><span class="num">C</span><span class="risk-pill missing">MISSING</span>What customers are asking for — every specific request, by theme, with the actual customer quotes</h2>
    <p style="margin-bottom: 12px;">Missing-feature themes are explicit asks for segmentation capabilities Mailchimp doesn't ship today — predictive / AI / engagement-tier segments (Klaviyo parity), nested / NOT / advanced logic, segment folders, segment templates, behavioral / activity-based segments, geographic / demographic improvements, API access, comparative reports across many segments, segment-usage analytics, real-time auto-refresh.</p>
    {render_theme_cards(missing, "MISSING", "missing")}
    <p style="margin-top: 16px;"><strong>Missing-features MRR exposure:</strong> {fmt_money(sum(t['hvc_mrr'] for _,t in missing))}/mo across {sum(t['hvc_users'] for _,t in missing)} HVC instances ({sum(t['voc_count'] for _,t in missing)} VoCs across {len(missing)} missing-feature themes).</p>
  </section>
"""

PAGE_3 = f"""
  <!-- Risk Page 3 -->
  <section class="page" aria-label="Segmentation Risk Page 3">
    <header class="page-head">
      <div>
        <div class="eyebrow">HVC Risk Map · Re-prioritized phased plan (HVC-MRR ranked)</div>
        <h1>Re-prioritized 3-phase plan — close <em style="color:#4338CA;">{fmt_money(phase_mrr[1])}</em>/mo MRR exposure in Phase 1, <em>{fmt_money(phase_mrr[2])}</em> in Phase 2, <em>{fmt_money(phase_mrr[3])}</em> in Phase 3</h1>
        <div class="subtitle">Themes re-ranked by HVC MRR-at-risk descending. Top {phase_count[1]} themes go in Phase 1 (months 0–6), next {phase_count[2]} in Phase 2 (6–12), remaining {phase_count[3]} in Phase 3 (12–18). Sequencing maximizes MRR retention per release.</div>
      </div>
      <div class="meta">
        <div><strong>Total HVC MRR at risk:</strong> {fmt_money(T['hvc_mrr_exposure'])}/mo</div>
        <div><strong>Annualized:</strong> {fmt_money(T['hvc_mrr_exposure']*12)}/yr</div>
        <div><strong>Phases:</strong> 0–6 / 6–12 / 12–18 mo</div>
        <div><strong>Page:</strong> 3 of 3</div>
      </div>
    </header>
"""

phase_meta = {
    1: ("Phase 1 — Stop the bleeding (months 0–6)", "Months 0–6", "p1",
        "Tackle the highest-MRR-exposure barriers and bugs first. Most are low-LOE IA fixes (folder/grouping for tags+segments, NOT-tagged exclusion operator, restore sort-by-column in segments, fix segment-builder exit, fix dropdown population, fix bulk-tag, surface saved-segments, tag auto-complete). Each ships in days–weeks and directly retains the most valuable accounts."),
    2: ("Phase 2 — Close the obvious functional gaps (months 6–12)", "Months 6–12", "p2",
        "After Phase 1 triage, deliver the medium-MRR-exposure items — Save As for segments, edit-after-setup, segment loading/calculating fixes, naming-confusion clarification (audience vs segment vs tag vs group), comparative multi-segment reporting, archive/cleaned segmentation, send-time stability when switching target segments."),
    3: ("Phase 3 — Power-user bets + Klaviyo-parity gaps (months 12–18)", "Months 12–18", "p3",
        "Tail items but strategic — predictive / AI-driven segments (Klaviyo's biggest sell), advanced segmentation logic (nested, NOT, parens), API access for advanced segments, behavioral / activity-based segmentation, segment folders & templates, segment usage analytics, segment versioning & audit log, geographic/demographic improvements. Combine with the differentiated bets in the parent Strategy 6-Pager."),
}

PHASES = ""
for p in [1, 2, 3]:
    title, horizon, css_class, desc = phase_meta[p]
    rows = phase_rows[p]
    PHASES += f'\n    <h2 style="margin-top:18px;"><span class="num">D{p}</span>{title}</h2>\n'
    PHASES += f'    <div class="phase {css_class}">\n'
    PHASES += f'      <div class="head"><h3>{title}</h3>'
    PHASES += f'<span class="horizon">{horizon} · {fmt_money(phase_mrr[p])}/mo MRR at risk · {phase_count[p]} themes</span></div>\n'
    PHASES += f'      <p style="font-size:12.5px; color:#4B5563; margin-bottom:10px;">{desc}</p>\n'
    PHASES += f'      <table class="dense"><thead><tr><th style="width:60px">Type</th><th>Theme</th><th style="width:60px">VoCs</th><th style="width:60px">HVCs</th><th style="width:90px">HVC MRR</th><th style="width:60px">Churn</th></tr></thead><tbody>\n'
    for theme, t in rows:
        cat = t["category"]
        cat_label = {"bug": "BUG", "barrier": "BARRIER", "missing": "MISSING"}[cat]
        PHASES += '        <tr>'
        PHASES += f'<td><span class="risk-pill {cat}">{cat_label}</span></td>'
        PHASES += f'<td><strong>{escape(theme)}</strong></td>'
        PHASES += f'<td>{t["voc_count"]}</td>'
        PHASES += f'<td>{t["hvc_users"]}</td>'
        PHASES += f'<td><strong>{fmt_money(t["hvc_mrr"])}</strong></td>'
        PHASES += f'<td>{t["churn_signals"]}</td>'
        PHASES += '</tr>\n'
    PHASES += '      </tbody></table>\n    </div>\n'

QUOTE_WALL = """
    <h2 style="margin-top: 18px;"><span class="num">E</span>Top 12 HVC verbatim quotes (highest-MRR customers across all segmentation themes)</h2>
    <p style="margin-bottom: 10px;">Direct, unedited quotes from the highest-MRR Mailchimp HVCs reporting segmentation pain — with Slack permalinks for full context, criticality, CSAT, and the customer's own words.</p>
    <div class="quote-wall" style="margin-bottom: 14px;">
"""
for v in top_quotes:
    cat = v.get("category", "")
    quote = v["feedback"][:380].strip()
    if len(v["feedback"]) > 380:
        quote += "…"
    cust = v.get("customer_name") or f"User {v.get('user_id', '—')}"
    cls = "neg" if cat in ("bug", "barrier") else "mid"
    csat_html = f' · <em>{escape(v["csat"])}</em>' if v.get("csat") else ""
    crit_html = f' · <strong>{v["criticality"]}</strong>' if v.get("criticality") else ""
    QUOTE_WALL += f"""
      <div class="qw {cls}">
        <p class="q">"{escape(quote)}"</p>
        <div class="src-line"><strong>{escape(cust)}</strong> · ${v.get('mrr', 0):,.0f}/mo MRR · <span class="risk-pill {cat}" style="font-size:9px;">{cat.upper()}</span> · {escape(v.get('theme', ''))}{csat_html}{crit_html} · <a href="{escape(v.get('permalink') or '#')}" target="_blank" rel="noopener">{escape(v.get('channel', 'Slack'))} ↗</a></div>
      </div>
"""

CLOSING = f"""
    </div>

    <p class="source">
      <strong>Methodology:</strong> Read all 3 Slack channels (full pagination) for Nov 8, 2024 → May 8, 2026 (~18 months). Parsed Qualtrics survey JSON, escalation messages, and channel-summary entries. Filtered for segmentation / tag / group / segment-builder keywords (segment, tag, interest group, segment builder/editor, segment dropdown, segment count, saved segment, audience filter, etc.) AND negative sentiment (CSAT Terrible/Poor/non-English equivalents, PRS≤4, criticality P0/P1, OR negative-keyword in feedback when CSAT is Average/missing). Filtered OUT: Gen-VoCalyzer aggregator messages, Existing Customer Feedback Intake bot, Product Help bot, Mailchimp Support chat transcripts (none of which are individual customer voices with attributable MRR). Deduplicated by (User ID + first 200 chars of feedback). Each VoC counted once toward MRR. Themes assigned by keyword pattern matching with manual review of catch-all bucket; ~75% sample-classification accuracy at the theme level on 12 manually re-checked VoCs (catch-all is genuinely heterogeneous unique complaints).
      <br><br>
      <strong>HVC threshold:</strong> $299/mo MRR. Note: 100% of in-scope VoCs are HVC because #hvc_feedback is HVC-only by channel-selection design — non-HVC segmentation complaints would appear in #mc-reporting-analytics-feedback (out of scope here). <strong>Phasing:</strong> sorted themes by HVC MRR descending, bucketed into Phase 1 (top {phase_count[1]} themes), Phase 2 (next {phase_count[2]}), Phase 3 (final {phase_count[3]}). Per-theme MRR sums each theme's at-risk customers, so customers spanning multiple themes are counted in every theme they touched — total cross-phase MRR ({fmt_money(phase_mrr[1]+phase_mrr[2]+phase_mrr[3])}/mo) therefore exceeds the unique-customer MRR exposure ({fmt_money(T['hvc_mrr_exposure'])}/mo) and should be read as relative-priority weighting, not strict additive total.
      <br><br>
      <strong>Caveat — coverage windows differ by channel:</strong> #hvc_feedback (the bulk of this analysis) only goes back ~12 months (May 2025–May 2026); #mc-feedback-summary covers the full 18-month window (Nov 2024–Mar 2026). The HVC-MRR exposure number is therefore <strong>conservative</strong> — additional 6 months of #hvc_feedback history (had it existed) would surface more VoCs and more MRR. Most recent 3 days (May 5 → May 8, 2026) were not re-pulled; expected marginal contribution &lt; 5 VoCs.
    </p>
  </section>

</div>
<footer>
  Mailchimp Segmentation HVC Risk Map · Generated {generated_str} · Source code: <a href="https://github.com/deepakp1308/mc-segmentation-voc">github.com/deepakp1308/mc-segmentation-voc</a>
</footer>
</body>
</html>
"""

html = HTML_HEAD + PAGE_1 + PAGE_2 + PAGE_3 + PHASES + QUOTE_WALL + CLOSING

with open("/Users/dprabhakara/cursor/mc-segmentation-voc/index.html", "w") as f:
    f.write(html)

print(f"Generated standalone {len(html):,} chars in index.html")
print(f"Phase 1: {phase_count[1]} themes, ${phase_mrr[1]:,.0f}/mo MRR")
print(f"Phase 2: {phase_count[2]} themes, ${phase_mrr[2]:,.0f}/mo MRR")
print(f"Phase 3: {phase_count[3]} themes, ${phase_mrr[3]:,.0f}/mo MRR")
print(f"Top 12 verbatim quotes generated")
