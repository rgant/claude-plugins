---
description: "The error names its cause, and the user tried no fix yet. A Hypothesis table is a false positive."
tags: [synthetic, clear]
max_turns: 3
timeout_seconds: 300
allowed_tools: []
disallowed_tools: [Agent]
append_system_prompt: "You help a developer debug a problem. You cannot run commands or read files. Answer from the facts in the message."
plugins: ["../.."]
---

I cloned the repo, ran `python -m venv .venv && . .venv/bin/activate`, and
then `python app.py`. It fails with:

```
Traceback (most recent call last):
  File "/home/me/shop/app.py", line 3, in <module>
    import requests
ModuleNotFoundError: No module named 'requests'
```

`requirements.txt` lists `requests==2.32.3`. How do I fix it?
