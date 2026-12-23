"""pi: one turn of a conversation with Pi, on any provider and model it is set up for, by subscription, API key or a gateway of your own."""
import functools
import json
import os
import pathlib
import subprocess
import time
import types

PROGRAM = "pi"
MODEL = "anthropic/claude-opus-5-5"          # provider/model, as `pi --list-models` shows them
PRINTS = True          # an artist may run the print command itself
IMAGES = False         # no tool that generates images
PLACES = 4             # conversations at the same time
GUARD = pathlib.Path(__file__).resolve().with_name("pi_guard.mjs")
SYSTEM = "You help the authors of a research paper."


def family(model, **settings):
    """A family of its own for one model, so that Pi alone can supply two: {"claude": pi.family("anthropic/..."), "gpt": pi.family("openai/...")}."""
    own = {**dict(PROGRAM=PROGRAM, PRINTS=PRINTS, IMAGES=IMAGES, PLACES=PLACES), **settings, "MODEL": model}
    return types.SimpleNamespace(**own, turn=functools.partial(turn, program=own["PROGRAM"], model=model))


def turn(text, folder, system=None, session=None, images=(), read=(), write=(), commands=(), helper=False, effort="high", timeout=2700, log=None,
         program=None, model=None):
    if system:                                     # Pi does not keep a system prompt with the conversation, so the role opens the first letter
        text = system + "\n\n" + text
    if images:
        text += "\n\nThe attached pictures, in order: " + ", ".join(p.stem for p in images) + "."
    rules = dict(read=[str(p) for p in (folder, *read, *images)], write=[str(p) for p in write], commands=list(commands), helper=helper)
    # The guard is the only extension, and nothing of the user's own instructions, skills or servers reaches the artist.
    cmd = [program or PROGRAM, "--mode", "json", "--model", model or MODEL, "--thinking", effort, "--tools", "read,bash,write,edit" if write or helper else "read",
           "--system-prompt", SYSTEM, "--append-system-prompt", "", "--no-extensions", "--extension", str(GUARD), "--no-context-files", "--no-skills",
           "--no-prompt-templates", "--no-mcp", "--no-approve"]
    cmd += ["--session", session] if session else []
    cmd += [f"@{p}" for p in images]
    start = time.time()
    p = subprocess.run(cmd, input=text, capture_output=True, text=True, cwd=folder, timeout=timeout, env=dict(os.environ, PAPERDRAW_RULES=json.dumps(rules)))
    lines = [x for x in p.stdout.split("\n") if not x.startswith('{"type":"message_update"')]          # the answer arrives again, complete, in message_end
    if log:
        log.write_text("\n".join(lines) + p.stderr)
    thread, said = None, []
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "session":
            thread = d["id"]
        elif d.get("type") == "message_end" and d["message"]["role"] == "assistant":
            said.append(d["message"])
    last = said[-1] if said else {}
    answer = "".join(c["text"] for c in last.get("content", ()) if c["type"] == "text").strip()
    if last.get("stopReason") != "stop" or not answer:
        raise RuntimeError(f"no answer (exit {p.returncode}) {last.get('errorMessage') or last.get('stopReason') or p.stderr[-300:]}")
    if session and thread != session:
        raise RuntimeError(f"a new conversation began instead of going on with {session}")
    used = [m.get("usage") or {} for m in said]
    return {"text": answer, "session": thread, "seconds": round(time.time() - start), "turns": len(said),
            "in": sum(u.get(k) or 0 for u in used for k in ("input", "cacheRead", "cacheWrite")), "out": sum(u.get("output") or 0 for u in used)}
