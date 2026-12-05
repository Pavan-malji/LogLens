import re

WILDCARD = "<*>"


def preprocess(line):
    line = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", WILDCARD, line)  # IPs first
    return re.sub(r"\d+", WILDCARD, line)                        # then numbers


class Template:
    def __init__(self, words):
        self.words = words
        self.count = 1

    def text(self):
        return " ".join(self.words)


class Drain:
    def __init__(self, threshold=0.5):
        self.threshold = threshold
        self.buckets = {}  # word count -> list of Template

    def similarity(self, template_words, words):
        same = sum(1 for a, b in zip(template_words, words)
                   if a == b or a == WILDCARD)
        return same / len(words)

    def add(self, line):
        words = preprocess(line).split()
        bucket = self.buckets.setdefault(len(words), [])

        best, best_sim = None, 0.0
        for t in bucket:
            sim = self.similarity(t.words, words)
            if sim > best_sim:
                best, best_sim = t, sim

        if best is not None and best_sim >= self.threshold:
            # merge: differing positions become wildcards
            best.words = [a if a == b else WILDCARD
                          for a, b in zip(best.words, words)]
            best.count += 1
            return best

        new = Template(words)
        bucket.append(new)
        return new

    def templates(self):
        return [t for b in self.buckets.values() for t in b]