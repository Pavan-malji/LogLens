from api.drain import Drain

LINES = [
    "User 4821 failed login from 10.0.0.5",
    "User 99 failed login from 10.0.0.8",
    "Payment 55231 completed in 120ms",
    "Payment 80412 completed in 3400ms",
    "Slow response from database: 2300ms",
    "Payment gateway timeout for order 71234 after 4100ms",
    "Connection to host db-primary lost",
    "Connection to host db-replica lost",
    "Connection to host db-cache lost",
]

d = Drain()
for line in LINES:
    d.add(line)

for t in sorted(d.templates(), key=lambda t: -t.count):
    print(t.count, t.text())