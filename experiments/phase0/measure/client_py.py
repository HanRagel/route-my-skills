import sys, socket, json
p = sys.stdin.buffer.read(); c = socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=1)
c.sendall(p); c.shutdown(socket.SHUT_WR); r = b""
while True:
    d = c.recv(65536)
    if not d: break
    r += d
print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": r.decode()}}))
