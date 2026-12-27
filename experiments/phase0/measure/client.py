import sys, socket, json
p = sys.stdin.buffer.read()
c = socket.create_connection(("127.0.0.1", 47831), timeout=1); c.sendall(p)
r = c.recv(65536); c.close()
print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": r.decode()}}))
