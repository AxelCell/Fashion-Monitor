# Workflows

Each file here is a Markdown SOP — a plain-language brief for the agent.

## Structure of a workflow file
```
# Workflow Name

## Objective
What this workflow accomplishes.

## Inputs
What the agent needs before starting.

## Steps
Ordered steps — which tools to call, in what order, with what inputs.

## Outputs
Where results are delivered (Google Sheet URL, Telegram channel, etc.)

## Edge Cases & Known Quirks
Rate limits, retries, fallback logic, lessons learned.
```

## Naming convention
`<domain>_<action>.md`  →  e.g., `fashion_trend_monitor.md`, `competitor_price_scrape.md`
