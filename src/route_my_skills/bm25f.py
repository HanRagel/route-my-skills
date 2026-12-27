"""BM25F over named fields (Robertson & Zaragoza 2009, simple BM25F).

Per document and term, the field term frequencies are length-normalised per field and weighted:
    tf~ = sum_f w_f * tf_f / (1 - b_f + b_f * len_f / avglen_f)
    score = sum_t idf(t) * tf~ / (k1 + tf~),  idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))
"""
import math
from collections import Counter

DEFAULT_FIELDS = {"name": (3.0, 0.5), "description": (1.0, 0.75), "when_to_use": (1.0, 0.75)}  # weight, b
DEFAULT_K1 = 1.2


class BM25F:
    def __init__(self, fields=None, k1=DEFAULT_K1):
        self.fields = dict(fields or DEFAULT_FIELDS)
        self.k1 = k1
        self.docs = []  # list of {field: Counter}
        self.lengths = []  # list of {field: int}
        self.df = Counter()
        self.postings = {}  # term -> list of doc ids
        self.total_len = {f: 0 for f in self.fields}  # running sums, so the average length costs O(fields)

    def add(self, field_tokens):
        """field_tokens: {field: [tokens]}. Returns the document id."""
        doc_id = len(self.docs)
        tfs = {f: Counter(field_tokens.get(f, [])) for f in self.fields}
        self.docs.append(tfs)
        self.lengths.append({f: sum(c.values()) for f, c in tfs.items()})
        for f in self.fields:
            self.total_len[f] += self.lengths[-1][f]
        for t in set().union(*tfs.values()):
            self.df[t] += 1
            self.postings.setdefault(t, []).append(doc_id)
        return doc_id

    def _avg(self):
        n = max(len(self.docs), 1)
        return {f: (self.total_len[f] / n) or 1.0 for f in self.fields}

    def scores(self, query_tokens):
        """Return {doc_id: score} for documents that share at least one term with the query."""
        n, avg, out = len(self.docs), self._avg(), {}
        for t, qtf in Counter(query_tokens).items():
            if t not in self.df:
                continue
            idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
            for d in self.postings[t]:
                tf = 0.0
                for f, (w, b) in self.fields.items():
                    c = self.docs[d][f].get(t)
                    if c:
                        tf += w * c / (1 - b + b * self.lengths[d][f] / avg[f])
                out[d] = out.get(d, 0.0) + qtf * idf * tf / (self.k1 + tf)
        return out

    def top(self, query_tokens, k=5):
        s = self.scores(query_tokens)
        return sorted(s.items(), key=lambda kv: (-kv[1], kv[0]))[:k]

    def to_dict(self):
        return {"fields": {f: list(v) for f, v in self.fields.items()}, "k1": self.k1,
                "docs": [{f: dict(c) for f, c in d.items()} for d in self.docs]}

    @classmethod
    def from_dict(cls, data):
        m = cls({f: tuple(v) for f, v in data["fields"].items()}, data["k1"])
        for d in data["docs"]:
            m.add({f: [t for t, c in tf.items() for _ in range(c)] for f, tf in d.items()})
        return m
