// Hook client: forwards the hook's stdin JSON to the local routing service and prints the hook output.
const net = require("net");
const chunks = [];
process.stdin.on("data", (c) => chunks.push(c));
process.stdin.on("end", () => {
  const sock = net.createConnection({ host: "127.0.0.1", port: Number(process.argv[2]) }, () => sock.end(Buffer.concat(chunks)));
  const out = [];
  sock.setTimeout(1000, () => sock.destroy());
  sock.on("data", (d) => out.push(d));
  sock.on("close", () => {
    if (out.length) process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: "UserPromptSubmit", additionalContext: Buffer.concat(out).toString() } }));
  });
  sock.on("error", () => {});
});
