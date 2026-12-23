"""Offline checks for the Pi interface: how pi.py reads an answer, and what pi_guard.mjs refuses."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

INTERFACE = pathlib.Path(__file__).resolve().parents[1] / "interface"
sys.path.insert(0, str(INTERFACE))
import pi  # noqa: E402


def said(text, stop="stop", **more):
    return {"type": "message_end", "message": {"role": "assistant", "content": [{"type": "text", "text": text}], "stopReason": stop,
                                               "usage": {"input": 10, "cacheRead": 5, "cacheWrite": 1, "output": 2}, **more}}


class Answers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.folder = pathlib.Path(tmp.name).resolve()

    def turn(self, *events, **options):
        """One turn with a program that prints these events and keeps the letter it was given."""
        program = self.folder / "pi"
        out = "".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n" for e in ({"type": "session", "id": "s1"}, *events))
        program.write_text(f"#!{sys.executable}\nimport sys\nopen('letter', 'w').write(sys.stdin.read())\nsys.stdout.buffer.write({out!r}.encode())\n")
        program.chmod(0o755)
        return pi.family("some/model", PROGRAM=str(program)).turn("Draw.", self.folder, **options)

    def test_last_message_is_the_answer_and_tokens_add_up(self):
        r = self.turn(said("Looking.", "toolUse"), said("done\u2028here"), system="You are the artist.")
        self.assertEqual((r["text"], r["session"], r["turns"], r["in"], r["out"]), ("done\u2028here", "s1", 2, 32, 4))
        self.assertEqual((self.folder / "letter").read_text(), "You are the artist.\n\nDraw.")

    def test_a_failure_carries_the_message_of_the_service(self):
        with self.assertRaisesRegex(RuntimeError, "usage limit reached"):
            self.turn(said("Looking.", "toolUse"), said("", "error", errorMessage="usage limit reached"))

    def test_an_answer_cut_off_is_a_failure(self):
        with self.assertRaisesRegex(RuntimeError, "length"):
            self.turn(said("The figure sho", "length"))

    def test_another_conversation_is_a_failure(self):
        with self.assertRaisesRegex(RuntimeError, "new conversation"):
            self.turn(said("done"), session="s0")

    def test_two_families_keep_their_models(self):
        a, b = pi.family("one/a"), pi.family("two/b", PLACES=2)
        self.assertEqual((a.MODEL, a.PLACES, b.MODEL, b.PLACES), ("one/a", pi.PLACES, "two/b", 2))


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class Guard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve(); self.fig = self.root / "fig"
        self.fig.mkdir(); (self.root / "fig-2").mkdir(); (self.root / "paper").mkdir()
        os.symlink(self.root, self.fig / "up")
        self.rules = {"read": [str(self.root / "paper")], "write": [str(self.fig)], "commands": ["/venv/bin/python"], "helper": False}

    def allowed(self, tool, value, **rules):
        call = [{**self.rules, **rules}, tool, {"command" if tool == "bash" else "path": value}, str(self.fig)]
        script = f"import {{ refusal }} from {json.dumps((INTERFACE / 'pi_guard.mjs').as_uri())}; console.log(refusal(...{json.dumps(call)}) ?? 'allowed');"
        r = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        return r.stdout.strip() == "allowed"

    def test_paths(self):
        for tool, path, expected in (("write", "picture.html", True), ("write", "scratch/new/a.py", True), ("read", "../paper/main.tex", True), ("write", "../paper/main.tex", False),
                                     ("read", "../fig-2/a", False), ("write", "up/a", False), ("read", "@../a", False), ("read", ".env", False), ("grep", "picture.html", False)):
            with self.subTest(tool=tool, path=path):
                self.assertEqual(self.allowed(tool, path), expected)

    def test_commands(self):
        for command, expected in (("/venv/bin/python own.py", True), ("/venv/bin/python d.py a.png \"a cat; it's (small)\"", True), ("ls", False), ("/venv/bin/python3 own.py", False),
                                  ("/venv/bin/python a.py; ls", False), ("/venv/bin/python a.py > b", False), ("/venv/bin/python a.py \"$(ls)\"", False), ("/venv/bin/python a.py\nls", False)):
            with self.subTest(command=command):
                self.assertEqual(self.allowed("bash", command), expected)

    def test_a_helper_reads_and_runs_anything_and_writes_to_its_folders(self):
        self.assertTrue(self.allowed("read", "/etc/hosts", helper=True) and self.allowed("bash", "ls | wc", helper=True))
        self.assertFalse(self.allowed("write", "../paper/main.tex", helper=True))


if __name__ == "__main__":
    unittest.main()
