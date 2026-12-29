#!/usr/bin/env python3
"""Run each command in hooks.json through a shell, the way Claude Code runs it.

The plugin root holds a space, because a teammate's home folder can hold one. A tool call on a UI
file must add the whole guide once for each agent, and a tool call on another file must add nothing.
A clear or a compact drops the guide from the context, so the next UI call must add it again. On any
fault the hook prints nothing and exits 0. Claude Code replaces an `additionalContext` over 10,000
characters with a file path and a preview, so the output must stay under that cap
(https://code.claude.com/docs/en/hooks.md).

Run: uv run --no-project --python ">=3.14" plugins/accessibility/tests/test_hooks.py
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
GUIDE = "accessibility-core.md"
CONTEXT_CAP = 10_000
DAY = 86_400

UI_PATHS = [
    "/repo/src/Card.tsx",
    "/repo/src/Card.jsx",
    "/repo/src/Card.vue",
    "/repo/src/Card.svelte",
    "/repo/src/pages/index.astro",
    "/repo/src/Card.TSX",
    "/repo/src/card.css",
    "/repo/src/card.module.scss",
    "/repo/src/card.less",
    "/repo/src/card.sass",
    "/repo/site/old.htm",
    "/repo/site/index.html",
    "/repo/templates/page.html.jinja",
    "/repo/app/users/[id].tsx",
    "/repo/src/app/build/page.tsx",
    "/repo/app/coverage/page.tsx",
    "/repo/web/src/dist/map.css",
]
OTHER_PATHS = [
    "/repo/src/main.py",
    "/repo/README.md",
    "/repo/src/htmlparser.go",
    "/repo/node_modules/lib/Card.tsx",
    "/repo/dist/index.html",
    "/repo/build/index.html",
    "/repo/coverage/index.html",
    "/repo/storybook-static/index.html",
    "/repo/.astro/page.html",
    "/repo/.next/page.html",
    "/repo/.nx/graph.html",
    "/repo/dist/app/index.html",
    "/repo/src/node_modules/lib/Card.tsx",
    "/repo/venv/share/page.html",
    "/repo/lib/site-packages/page.html",
    "/repo/src/a\0.ts",
]
UI_COMMANDS = [
    "cat src/Card.tsx",
    "cat 'src/my card.tsx'",
    "cat 'site/report (2).html'",
    'sed -n 1,40p "src/my card.css"',
    "cat src/Card.tsx | head -20",
    "cat src/Card.tsx; ls",
    "echo x >src/card.css",
    "cat node_modules/lib/Card.tsx src/Card.tsx",
    "git show HEAD:src/Card.tsx",
    "cat 'src/app/[id]/page.tsx'",
    "cat > src/Card.tsx <<'X'\n// don't stop here\nX",
    "node - <<'X'\nfs.readFileSync(\"src/Card.vue\")\nX",
]
OTHER_COMMANDS = [
    "ls -la",
    "grep -rn --include=*.tsx foo src",
    "rg --glob '*.html' foo",
    "ls src/*-card.css",
    "find . -name '*.css'",
    "curl -s https://example.com/docs/index.html",
    "curl -s 'https://example.com/index.html'",
    "cat node_modules/lib/Card.tsx",
    "grep -rn '\\.html' docs/notes.md",
    "uv run pytest tests/test_html.py",
]
# Scripts that build or change a page. Each line tests another part of the pattern.
UI_SCRIPTS = [
    "render() { return html`<p>Hi</p>`; }",
    "static styles = css`p { margin: 0 }`;",
    "panel.innerHTML = text;",
    "document.title = 'Home';",
    "document.body.append(panel);",
    "const last = document.activeElement;",
    "document.createElement('p');",
    "document.getElementById('nav');",
    "document.querySelector('nav');",
    "document.querySelectorAll('a');",
    "document.addEventListener('click', go);",
    "history.pushState(null, '', url);",
    "history.replaceState(null, '', url);",
    "window.addEventListener('popstate', render);",
    "outlet.replaceChildren(view);",
    "window.addEventListener('hashchange', render);",
    "@Component({ selector: 'a', template: '<button></button>' })",
    "function App() {\n  return (\n    <main id='a'>Hi</main>\n  );\n}",
    "const Logo = () => <Image src={logo} />;",
    "const Page = () => <>Hi</>;",
    "heading?.focus();",
    "const row = [\n  html`<td></td>`,\n];",
    "const view = ready ? html`<p></p>` : css`p {}`;",
    "return (\n  <section\n    className='members'\n    aria-labelledby='members-heading'\n  >\n    <Rows />\n  </section>\n);",
]
OTHER_SCRIPTS = [
    "export const htmlName = 'x'; // see document.pdf",
    "const history = []; history.push(1);",
    "const size = () => a < b;",
    "return <Member>row;",
    "const page = `${name}.html`;",
    "// Copy `dist/site.css` and the `html` tag.",
    "res.setHeader('Content-Type', `text/html`);",
    "// Returns `escaped html`, so the caller can send it.",
    "cp(`my-html`, `site.css`);",
    "return <Row>value;\n// The text ends with </p>",
    "const parser = document.bodyParser;",
]


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


class Plugin:
    """A copy of the plugin and one data folder, with the hook commands of its hooks.json."""

    def __init__(self, folder: Path) -> None:
        self.root = folder / "plugin root"
        self.data = folder / "data"
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns("__pycache__", "evals"))
        self.guide = self.root / "guides" / GUIDE

    def run(self, event: str, payload: dict[str, object] | str, data: Path | None = None, unset: bool = False) -> str:
        """Run the command of *event* if its matcher fits, as Claude Code does. Return its context or an empty string."""
        config = json.loads((self.root / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        value = str(payload.get("tool_name" if event == "PostToolUse" else "source", "")) if isinstance(payload, dict) else ""
        groups = [group for group in config["hooks"][event] if not value or re.fullmatch(group["matcher"], value)]
        commands = [hook["command"] for group in groups for hook in group["hooks"]]
        if not commands:
            return ""
        check(len(commands) == 1, f"{event} commands: {commands}")
        env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(self.root), CLAUDE_PLUGIN_DATA=str(data or self.data))
        if unset:
            del env["CLAUDE_PLUGIN_DATA"]
        raw = payload if isinstance(payload, str) else json.dumps({"hook_event_name": event, **payload})
        done = subprocess.run(["/bin/sh", "-c", commands[0]], input=raw, env=env, capture_output=True, text=True, check=False, timeout=30)
        check(done.returncode == 0 and done.stderr == "", f"{event} {raw[:80]}: exit {done.returncode}, {done.stderr}")
        if not done.stdout:
            return ""
        output = json.loads(done.stdout)["hookSpecificOutput"]
        check(output["hookEventName"] == event, f"event name: {output['hookEventName']}")
        return output["additionalContext"]

    def tool(
        self, session: str, name: str, value: str, agent: str = "", cwd: str = "/repo", data: Path | None = None, unset: bool = False
    ) -> str:
        """Send one tool call. *value* is the command of a Bash call, or the path of another tool."""
        key = "command" if name == "Bash" else "file_path"
        payload: dict[str, object] = {"session_id": session, "cwd": cwd, "tool_name": name, "tool_input": {key: value}}
        if agent:
            payload["agent_id"] = agent
        return self.run("PostToolUse", payload, data=data, unset=unset)

    def restart(self, session: str, source: str, agent: str = "") -> None:
        payload: dict[str, object] = {"session_id": session, "source": source}
        if agent:
            payload["agent_id"] = agent
        check(self.run("SessionStart", payload) == "", f"a {source} prints context")


def check_routing(plugin: Plugin, folder: Path) -> None:
    """Each UI file adds the guide, and no other file does. Each call has its own session, so no marker carries over."""
    vendor = folder / "node_modules"
    vendor.mkdir()
    scripts: dict[str, list[str]] = {"ui": [], "other": []}
    for kind, sources in (("ui", UI_SCRIPTS), ("other", OTHER_SCRIPTS)):
        for index, source in enumerate(sources):
            path = folder / f"{kind}{index}.{'ts' if index % 2 else 'js'}"
            path.write_text(source + "\n", encoding="utf-8")
            scripts[kind].append(str(path))
    lit = scripts["ui"][0]
    for suffix in ("mjs", "mts"):
        path = folder / f"module.{suffix}"
        path.write_text(UI_SCRIPTS[0], encoding="utf-8")
        scripts["ui"].append(str(path))
    odd = folder / "latin.js"
    odd.write_bytes("// caf\u00e9\ndocument.title = 'x';\n".encode("latin-1"))
    hidden = vendor / "lib.js"
    hidden.write_text(UI_SCRIPTS[0], encoding="utf-8")
    pipe = folder / "pipe.ts"
    os.mkfifo(pipe)
    ui = [("Read", path) for path in [*UI_PATHS, *scripts["ui"], str(odd)]] + [("Write", UI_PATHS[0]), ("Edit", UI_PATHS[0]), ("Edit", lit)]
    ui += [("Bash", command) for command in [*UI_COMMANDS, f"cat {lit}", f"sed -n 1,9p {scripts['other'][0]} {lit}"]]
    other = [("Read", path) for path in [*OTHER_PATHS, *scripts["other"], str(hidden), str(pipe), str(folder / "gone.ts")]]
    other += [("Bash", command) for command in [*OTHER_COMMANDS, f"cat {scripts['other'][0]}", f"cat {hidden} {pipe}", "cat gone.ts"]]
    calls = [(call, True) for call in ui] + [(call, False) for call in other]
    with ThreadPoolExecutor(8) as pool:
        loads = list(pool.map(lambda item: plugin.tool(f"route-{item[0]}", *item[1][0]) != "", enumerate(calls)))
    for (call, expected), loaded in zip(calls, loads, strict=True):
        check(loaded == expected, f"{call}: the guide loads is {loaded}, expected {expected}")

    check(
        plugin.tool("relative", "Bash", "cat ui0.js", cwd=str(folder)) != "",
        "a relative path of a script in a command does not load the guide",
    )

    # A command can change the folder first, or name the script from the home folder.
    for index, command in enumerate(
        (f"cd {folder} && cat ui0.js", f"cd '{folder}'; sed -n 1,9p ui0.js", "cat ~/ui0.js", "cat $HOME/ui0.js")
    ):
        with mock.patch.dict(os.environ, HOME=str(folder)):
            check(plugin.tool(f"folder-{index}", "Bash", command) != "", f"{command}: the guide does not load")

    # A project can live in a folder with the name of a build folder.
    for index, (cwd, expected) in enumerate((("/a/build/app", True), ("/a", False), ("", False))):
        for name, value in (("Read", "/a/build/app/src/Card.tsx"), ("Bash", "cat /a/build/app/src/Card.tsx")):
            loaded = plugin.tool(f"cwd-{index}-{name}", name, value, cwd=cwd) != ""
            check(loaded == expected, f"{name} from {cwd!r}: the guide loads is {loaded}, expected {expected}")


def check_once(plugin: Plugin) -> None:
    """Each agent gets the guide once, and a clear or a compact lets it load again."""
    card = UI_PATHS[0]
    check(plugin.tool("s1", "Read", card) != "", "the first read adds nothing")
    check(plugin.tool("s1", "Bash", f"cat {card}") == "", "a second call adds the guide again")
    check(plugin.tool("s1", "Read", card, agent="a1") != "", "a subagent gets nothing")
    check(plugin.tool("s1", "Read", card, agent="a2") != "", "a second subagent gets nothing")
    check(plugin.tool("s1", "Read", card, agent="a10") != "", "a third subagent gets nothing")
    check(plugin.tool("s10", "Read", card) != "", "another session gets nothing")

    plugin.restart("s1", "compact", agent="a1")
    check(plugin.tool("s1", "Read", card, agent="a1") != "", "a compacted subagent does not get the guide again")
    for other in ("a2", "a10"):
        check(plugin.tool("s1", "Read", card, agent=other) == "", f"the compact of a1 resets {other}")
    check(plugin.tool("s1", "Read", card) == "", "the compact of a subagent resets the main session")

    for source in ("compact", "clear"):
        plugin.restart("s1", source)
        check(plugin.tool("s1", "Read", card) != "", f"the main session does not get the guide again after a {source}")
        check(plugin.tool("s1", "Read", card, agent="a2") != "", f"a {source} of the main session keeps the marker of a subagent")
    check(plugin.tool("s10", "Read", card) == "", "the restart of s1 resets the session s10")

    with ThreadPoolExecutor(8) as pool:
        loads = [text for text in pool.map(lambda _: plugin.tool("race", "Read", card), range(8)) if text]
    check(len(loads) == 1, f"calls at the same time add the guide {len(loads)} times")


def check_cleanup(plugin: Plugin) -> None:
    """A restart deletes markers older than 30 days, and keeps newer ones."""
    for session, days in (("old", 31), ("recent", 29)):
        before = set((plugin.data / "loaded").iterdir())
        plugin.tool(session, "Read", UI_PATHS[0])
        (marker,) = set((plugin.data / "loaded").iterdir()) - before
        stamp = time.time() - days * DAY
        os.utime(marker, (stamp, stamp))
    plugin.restart("unrelated", "compact")
    check(plugin.tool("old", "Read", UI_PATHS[0]) != "", "a marker of 31 days survives")
    check(plugin.tool("recent", "Read", UI_PATHS[0]) == "", "a marker of 29 days is gone")


def check_faults(plugin: Plugin, folder: Path) -> None:
    """On a fault the hook prints nothing, because without a marker it would add the guide on every call."""
    card = UI_PATHS[0]
    check(plugin.tool("f1", "Read", card, unset=True) == "", "the hook runs with no CLAUDE_PLUGIN_DATA")
    blocked = folder / "blocked"
    blocked.write_text("a file, so no folder can exist here", encoding="utf-8")
    check(plugin.tool("f1", "Read", card, data=blocked) == "", "the hook adds the guide with no marker")
    for raw in ("", "[]", "not json", "{}", "[" * 200_000, '{"tool_name": "Read", "tool_input": 3, "session_id": "f1"}'):
        for event in ("PostToolUse", "SessionStart"):
            check(plugin.run(event, raw) == "", f"{event} input {raw!r} prints context")
    check(plugin.run("PostToolUse", {"tool_name": "Read", "tool_input": {"file_path": card}}) == "", "the hook runs with no session ID")
    check(plugin.tool("../../escape", "Read", card) != "", "an odd session ID gets nothing")
    check(not (folder / "escape").exists() and not list(folder.glob("escape*")), "a session ID writes outside the data folder")

    text = plugin.guide.read_text(encoding="utf-8")
    plugin.guide.unlink()
    check(plugin.tool("f2", "Read", card) == "", "the hook prints with no guide")
    plugin.guide.write_text(text, encoding="utf-8")
    check(plugin.tool("f2", "Read", card) != "", "a missing guide leaves a marker")


def check_suggestion(plugin: Plugin, folder: Path) -> None:
    """The guide tells Claude to look for the checks of the project in at most 3 sessions for each repository."""
    guide = plugin.guide.read_text(encoding="utf-8")
    checks_guide = plugin.root / "guides" / "project-checks.md"
    checks = checks_guide.read_text(encoding="utf-8")

    def asks(session: str, cwd: Path, agent: str = "", data: Path | None = None) -> bool:
        text = plugin.tool(session, "Read", UI_PATHS[0], agent=agent, cwd=str(cwd), data=data)
        check(guide in text, f"{session} {agent}: the guide does not load")
        return checks in text

    repo = folder / "repo"
    (repo / "web").mkdir(parents=True)
    (repo / ".git").mkdir()
    check(asks("r1", repo), "the first session of a repository gets no request")
    check(asks("r1", repo, agent="a1"), "a subagent of that session gets no request")
    plugin.restart("r1", "compact")
    check(asks("r2", repo / "web"), "the second session gets no request")
    check(asks("r3", repo), "the third session gets no request")
    check(not asks("r4", repo), "a fourth session gets the request")
    check(asks("r1", repo), "a compact drops the request, and the same session does not get it again")

    linked = folder / "linked"
    linked.mkdir()
    state = repo / ".git" / "worktrees" / "linked"
    state.mkdir(parents=True)
    (state / "commondir").write_text("../..\n", encoding="utf-8")
    (linked / ".git").write_text(f"gitdir: {state}\n", encoding="utf-8")
    check(not asks("r5", linked), "a worktree does not share the count of its repository")
    module = folder / "module"
    module.mkdir()
    (module / ".git").write_text("gitdir: ../repo/.git/modules/module\n", encoding="utf-8")
    check(asks("r6", module), "a submodule shares the count of its parent")
    check(asks("r7", folder), "a folder outside git gets no request")

    # A fault in the count must cost only the request.
    broken = folder / "broken"
    broken.mkdir()
    (broken / ".git").write_bytes(b"gitdir: \xff\n")
    check(not asks("r10", broken), "the hook makes a request for a repository that it cannot read")
    blocked = folder / "blocked count"
    blocked.mkdir()
    (blocked / "suggested").write_text("a file, so no folder can exist here", encoding="utf-8")
    check(not asks("r8", folder, data=blocked), "the hook makes a request that it cannot count")
    checks_guide.unlink()
    check(not asks("r9", folder), "the hook finds a text that does not exist")
    checks_guide.write_text(checks, encoding="utf-8")


def check_two_at_once(plugin: Plugin, folder: Path) -> None:
    """Another process can create or delete a marker between two steps of the hook, so each step must allow for it."""
    spec = importlib.util.spec_from_file_location("guide_hook", plugin.root / "hooks" / "guide-hook.py")
    if spec is None or spec.loader is None:
        sys.exit("FAIL: cannot load the hook")
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    loaded = folder / "race"
    loaded.mkdir()
    event = {"tool_name": "Read", "tool_input": {"file_path": UI_PATHS[0]}, "cwd": "/repo"}
    (loaded / "s1.").touch()
    out = io.StringIO()
    with mock.patch.object(Path, "exists", autospec=True, return_value=False), contextlib.redirect_stdout(out):
        with contextlib.suppress(FileExistsError):
            hook.add_guide(event, loaded, "s1", "")
    check(out.getvalue() == "", "a marker that appears late does not stop a second guide")

    gone = loaded / "a-gone."
    with mock.patch.object(Path, "iterdir", autospec=True, return_value=iter([gone, loaded / "s1."])):
        hook.reset(loaded, "s1", "")
    check(not (loaded / "s1.").exists(), "a marker that another session deleted stops the reset")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        plugin = Plugin(folder)
        guide = plugin.guide.read_text(encoding="utf-8")
        text = plugin.tool("size", "Read", UI_PATHS[0])
        check(guide in text, "additionalContext does not hold the whole guide")
        check(str(plugin.guide) in text, "the context does not name the path of the guide")
        check(len(text) <= CONTEXT_CAP, f"the output holds {len(text)} characters, over the hook cap of {CONTEXT_CAP}")
        check_routing(plugin, folder)
        check_once(plugin)
        check_cleanup(plugin)
        check_faults(plugin, folder)
        check_suggestion(plugin, folder)
        check_two_at_once(plugin, folder)
    print("ALL PASS")


if __name__ == "__main__":
    main()
