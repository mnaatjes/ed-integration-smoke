---
title: "Switching Antigravity CLI Back to Regular Plan Weekly Allotment"
tags: ["agy", "gemini", "billing", "cli", "notes"]
created_at: "2026-12-18"
last_updated_at: "2026-12-18"
---

# Switching Antigravity CLI Back to Regular Plan Weekly Allotment

## Overview

When using `agy` with a personal Google Gemini API key (`GEMINI_API_KEY` or `--model gemini-*`), token usage bills against your Gemini API quota instead of your regular Antigravity subscription's weekly allotment.

## Steps to Switch Back to Weekly Allotment

1. **Unset the API key in your shell** (and remove or comment it out in `~/.bashrc`, `~/.zshrc`, or `~/.profile` if exported there):

```bash
unset GEMINI_API_KEY
unset GOOGLE_API_KEY
```

2. **Resume or start `agy` without an explicit API-key model flag:**

```bash
agy --resume 1b7bde21-2f19-4ccc-b45f-5b6f1a7166e5
```

3. **Verify your active plan / model inside `agy`:**
   - Run `/model` inside the `agy` CLI and select a plan-included model (e.g., Gemini 4 Neon / Hydrogen) rather than an external API-key model.
   - If you previously logged out of your Google account in `agy`, run `agy auth login` to sign back into your Antigravity subscription account.
