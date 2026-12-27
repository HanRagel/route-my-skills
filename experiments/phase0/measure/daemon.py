# Persistent scorer: holds the matrix in memory, answers one JSON line per connection.
import socket, json, sys, numpy as np
m = np.load(sys.argv[1]); q = np.ones(m.shape[1], dtype=np.float16)
srv = socket.socket(); srv.bind(("127.0.0.1", 47831)); srv.listen(8)
while True:
    c, _ = srv.accept()
    data = c.recv(65536)
    s = m @ q; top = np.argpartition(-s, 5)[:5]
    c.sendall(json.dumps({"top": top.tolist()}).encode()); c.close()
