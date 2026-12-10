from datetime import datetime, timezone

from api import detector

def m(h, mi):
    return datetime(2026, 12, 10, h, mi, tzinfo=timezone.utc)

history = [m(15, x) for x in range(14, 21)]   # 15:14 to 15:20
for a in detector.detect(1, m(15, 21), history):
    print(a)