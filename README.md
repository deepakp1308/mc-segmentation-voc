# Mailchimp Segmentation — HVC Risk Map

18-month Voice of Customer analysis of MailChimp **Segmentation** (audience filters, tags, groups, segment builder), classified into bug / barrier / missing-feature themes ranked by HVC ($299+/mo MRR) exposure.

**Live dashboard:** https://deepakp1308.github.io/mc-segmentation-voc/

## Inputs
- 3 Slack channels (#hvc_feedback, #mc-hvc-escalations, #mc-feedback-summary)
- ~18-month window: Nov 8, 2024 → May 8, 2026
- 2,747 raw messages, 2,686 deduped, 148 in-scope segmentation negative VoCs (100% HVC by channel design)

## Output
- $86,474/mo HVC MRR exposure (≈ $1.04M/yr at full-churn)
- 36 themes: 7 bugs · 17 barriers · 12 missing features
- 3-phase plan ranked by HVC MRR-at-risk

## Files
- `analyze.py` — keyword filter, sentiment classifier, theme assignment, MRR aggregation
- `generate_html.py` — standalone HTML page builder (consumes `analysis.json`)
- `analysis.json` — structured output (themes, samples, MRR aggregation)
- `index.html` — published dashboard (rendered via GitHub Pages)

## Companion analyses
- [Mailchimp Automation HVC Risk](https://deepakp1308.github.io/klaviyo-flows-competitive-analysis/mailchimp.html#hvcrisk) — same methodology, scoped to Customer Journey Builder / automations
- [Mailchimp Nav/Search Risk](https://deepakp1308.github.io/klaviyo-flows-competitive-analysis/mailchimp.html#navsearchrisk) — same methodology, scoped to navigation / wayfinding / search
