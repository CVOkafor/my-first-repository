# AI Financial Planner

A web app powered by **Claude claude-opus-4-6** that analyzes your financial statements and
produces a personalized health report with a prioritized action plan.

## What it does

- Upload statements from **checking, savings, credit cards, retirement (401k/IRA), and investment** accounts
- Supports **PDF, CSV, TXT, and image** formats
- Claude reads all your statements together and returns:
  - Overall financial health score (1–10)
  - Account summaries & key metrics
  - Spending breakdown and anomaly flags
  - Retirement readiness assessment
  - A prioritized, specific action plan
  - 30 / 60 / 90-day goals
- Your files are uploaded for analysis and **immediately deleted** from Anthropic's servers afterward

## Quick start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your API key

```bash
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

Get a key at https://console.anthropic.com/

### 3. Run

```bash
python app.py
```

Open http://localhost:5000 in your browser.

## How it works

1. Files are uploaded via the Anthropic Files API.
2. Claude receives all statements as document blocks in a single request.
3. The analysis streams back token-by-token via Server-Sent Events.
4. Uploaded files are deleted from the Files API immediately after analysis.

## Project structure

```
app.py                  Flask web server + SSE streaming
financial_analyzer.py   Anthropic SDK logic (upload, analyze, cleanup)
requirements.txt
templates/
  index.html            Upload form + results page
static/
  style.css
  app.js
```

## Privacy note

Files are stored temporarily on Anthropic's servers during analysis and deleted immediately
afterward. Never upload documents containing passwords or social security numbers.
