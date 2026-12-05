import re
from collections import Counter

LINES = [
    "User 4821 failed login from 10.0.0.5",
    "User 99 failed login from 10.0.0.8",
    "Payment 55231 completed in 120ms",
    "Payment 80412 completed in 3400ms",
    "Slow response from database: 2300ms",
    "Payment gateway timeout for order 71234 after 4100ms",
    "Connection to host db-primary lost",
    "Connection to host db-replica lost",
]


def to_template(line):
    line = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", "<*>", line)  # IP addresses first
    line = re.sub(r"\d+", "<*>", line)                         # then any number
    return line


counts = Counter(to_template(l) for l in LINES)
for template, n in counts.most_common():
    print(n, template)