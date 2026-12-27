# Minimal hook body: read stdin JSON, mmap a 10k x 384 float16 matrix, score, print JSON.
import json, sys
import numpy as np
data = json.load(sys.stdin)
m = np.load(sys.argv[1], mmap_mode="r")
q = np.ones(m.shape[1], dtype=np.float32)
s = m @ q.astype(np.float16)
top = np.argpartition(-s, 5)[:5]
print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": str(top.tolist())}}))
