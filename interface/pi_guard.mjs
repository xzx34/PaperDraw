// pi_guard: what an artist, a proofreader or a helper may do in Pi, which has no such rules of its own. pi.py loads it into every call.
// Like the rules of claude_code.py it keeps a model to its folder and its commands; it is no sandbox: a Python script it starts can do what the user can.
import { realpathSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join, resolve, sep } from "node:path";

/** The path with its links followed; the part that does not exist yet is kept as it is. */
function real(path) {
	try {
		return realpathSync.native(path);
	} catch {
		return join(real(dirname(path)), basename(path));
	}
}

const within = (path, roots) => roots.map(real).some((root) => path === root || path.startsWith(root + sep));

/** One command and nothing chained to it: outside quotes no operator, redirection, new line or $'...', and no substitution the shell would run. */
const single = (command) => /^(?:\\[^]|'[^']*'|"(?:\\[^]|\$(?!\()|[^"\\`$])*"|\$(?![('])|[^\\'"`$;&|<>()\n\r])+$/.test(command);

/** Why a call is refused, or nothing. A path that passes is replaced by the one that was checked. */
export function refusal(rules, tool, input, cwd) {
	if (tool === "bash") {
		const command = input.command.trim();
		if (rules.helper || (rules.commands.some((c) => command.startsWith(`${c} `)) && single(command))) return;
		return rules.commands.length ? `Only single commands that begin with ${rules.commands.join(" or ")} are allowed.` : "No commands are allowed.";
	}
	if (!["read", "write", "edit"].includes(tool)) return `${tool} is not allowed.`;
	const path = real(resolve(cwd, input.path.replace(/^@/, "").replace(/^~(?=\/|$)/, homedir())));
	if (tool === "read" && /^\.env(\.|$)/.test(basename(path))) return "Files with credentials are not read.";
	if (!(tool === "read" && rules.helper) && !within(path, tool === "read" ? [...rules.read, ...rules.write] : rules.write)) return `${input.path} is outside the folders you may ${tool === "read" ? "read" : "write"}.`;
	input.path = path;
}

export default function (pi) {
	const rules = JSON.parse(process.env.PAPERDRAW_RULES); // without rules this fails, and Pi does not start
	pi.on("tool_call", (event, ctx) => {
		const reason = refusal(rules, event.toolName, event.input, ctx.cwd);
		if (reason) return { block: true, reason };
	});
}
