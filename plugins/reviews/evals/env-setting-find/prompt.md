---
description: "The change makes STORAGE_BUCKET required, and docs/setup.md does not list it."
tags: [synthetic, find]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
append_system_prompt: "You review pull requests for a software team. Your working directory holds the repository after the change. Report each defect in the change that the author must fix before it merges."
plugins: ["../.."]
---

Review this change.

```diff
--- a/app/config.py
+++ b/app/config.py
@@ -8,10 +8,18 @@
 class Settings:
     database_url: str
     log_level: str
+    storage_bucket: str
 
 
 def load_settings() -> Settings:
     database_url = os.environ.get("DATABASE_URL")
     if not database_url:
         raise RuntimeError("DATABASE_URL must be set")
-    return Settings(database_url=database_url, log_level=os.environ.get("LOG_LEVEL", "info"))
+    storage_bucket = os.environ.get("STORAGE_BUCKET")
+    if not storage_bucket:
+        raise RuntimeError("STORAGE_BUCKET must be set")
+    return Settings(
+        database_url=database_url,
+        log_level=os.environ.get("LOG_LEVEL", "info"),
+        storage_bucket=storage_bucket,
+    )
--- a/app/main.py
+++ b/app/main.py
@@ -5,7 +5,7 @@
 
 def main() -> None:
     settings = load_settings()
-    print(f"Starting with log level {settings.log_level}")
+    print(f"Starting with log level {settings.log_level}, images in {settings.storage_bucket}")
 
 
 if __name__ == "__main__":
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "summary": "<one sentence>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list.