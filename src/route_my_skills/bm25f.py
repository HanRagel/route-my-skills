"""BM25F over named fields (Robertson & Zaragoza 2009, simple BM25F).

Per document and term, the field term frequencies are length-normalised per field and weighted:
    tf~ = sum_f w_f * tf_f / (1 - b_f + b_f * len_f / avglen_f)
    score = sum_t idf(t) * tf~ / (k1 + tf~),  idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))
"""
import math
from collections import Counter

# field: (weight, b). The body's weight and b, and k1, were chosen on SkillRet train queries and confirmed on 4,000 others
# (docs/PLAN.md 4.13). They are applied when the index is built, so a change needs a new `rms index`.
DEFAULT_FIELDS = {"name": (3.0, 0.5), "description": (1.0, 0.75), "when_to_use": (1.0, 0.75), "body": (0.2, 1.0)}
DEFAULT_K1 = 0.8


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

    def impacts(self):
        """Yield (term, doc ids, scores): each document's full score for one occurrence of the term in a query.
        Summing them over the query terms gives the same result as `scores`."""
        n, avg = len(self.docs), self._avg()
        for t, docs in self.postings.items():
            idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
            out = []
            for d in docs:
                tf = 0.0
                for f, (w, b) in self.fields.items():
                    c = self.docs[d][f].get(t)
                    if c:
                        tf += w * c / (1 - b + b * self.lengths[d][f] / avg[f])
                out.append(idf * tf / (self.k1 + tf))
            yield t, docs, out
