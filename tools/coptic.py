import datetime as dt
EPOCH = 1825030  # JDN of 1 Thout 1 A.M.
def g2jdn(d): return d.toordinal() + 1721425
def jdn2g(j): return dt.date.fromordinal(j - 1721425)
def to_coptic(d):
    j = g2jdn(d)
    y = (4 * (j - EPOCH) + 1463) // 1461
    start = EPOCH + 365 * (y - 1) + y // 4
    doy = j - start
    return y, doy // 30 + 1, doy % 30 + 1
def from_coptic(y, m, day):
    return jdn2g(EPOCH + 365 * (y - 1) + y // 4 + 30 * (m - 1) + day - 1)
if __name__ == '__main__':
    for s in ['2026-12-12','2027-01-07','2026-09-11','2027-09-12','2027-09-11']:
        d=dt.date.fromisoformat(s); c=to_coptic(d); print(s,c,from_coptic(*c))
