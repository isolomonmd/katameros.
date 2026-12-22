"""Build the Katameros app data: one JSON per day (Dec 2026 - Dec 2027),
Bible text from the public-domain KJV (with Apocrypha), and Church Fathers
commentary from the public-domain Commentaries-Database."""
import datetime as dt, json, re, sqlite3, os, sys, glob, tomllib, html
sys.path.insert(0, os.path.dirname(__file__))
from coptic import to_coptic, from_coptic

SRC = '/home/claude/src'
DB = sqlite3.connect(f'file:{SRC}/katameros-api/Core/KatamerosDatabase.db?mode=ro', uri=True)
OUT = os.environ.get('KAT_OUT', '/home/claude/app')
os.makedirs(f'{OUT}/days', exist_ok=True)

# ---------- Bible ----------
BOOKS = {r[0]: r[1] for r in DB.execute('select BookId, Text from BooksTranslations where LanguageId=2')}
KJV_NAME = {
    '1 Samuel': 'I Samuel', '2 Samuel': 'II Samuel', '1 Kings': 'I Kings', '2 Kings': 'II Kings',
    '1 Chronicles': 'I Chronicles', '2 Chronicles': 'II Chronicles', '1 Corinthians': 'I Corinthians',
    '2 Corinthians': 'II Corinthians', '1 Thessalonians': 'I Thessalonians', '2 Thessalonians': 'II Thessalonians',
    '1 Timothy': 'I Timothy', '2 Timothy': 'II Timothy', '1 Peter': 'I Peter', '2 Peter': 'II Peter',
    '1 John': 'I John', '2 John': 'II John', '3 John': 'III John', 'Revelation': 'Revelation of John',
    '1 Maccabees': 'I Maccabees', '2 Maccabees': 'II Maccabees', 'Wisdom of Solomon': 'Wisdom'}
kj = json.load(open('/home/claude/bibles/KJVA.json'))
BIBLE = {}
for b in kj['books']:
    BIBLE[b['name']] = {c['chapter']: {v['verse']: v['text'].strip() for v in c['verses']} for c in b['chapters']}

def kjv_book(bid):
    n = BOOKS[bid]
    return BIBLE.get(KJV_NAME.get(n, n))

def parse_piece(piece):
    """'40.13:44-52' or '60.3:15-4:6' or '19.65:11,12' -> (bookId, [(ch, v), ...])"""
    bid, rest = piece.split('.', 1)
    bid = int(bid)
    ch, vs = rest.split(':', 1)
    ch = int(ch)
    out = []
    book = kjv_book(bid) or {}
    for part in vs.split(','):
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            a, b = part.split('-', 1)
            a = int(a)
            if ':' in b:  # cross chapter
                ch2, v2 = map(int, b.split(':'))
                c = ch; v = a
                while (c, v) <= (ch2, v2):
                    if v in book.get(c, {}):
                        out.append((c, v)); v += 1
                    else:
                        c += 1; v = 1
                        if c > ch2 + 1: break
                ch = ch2
            else:
                if b == 'end': b = max(book.get(ch, {a: 0}))
                for v in range(a, int(b) + 1):
                    out.append((ch, v))
        else:
            out.append((ch, int(part)))
    return bid, out

def label_piece(bid, verses):
    if not verses: return BOOKS[bid]
    (c1, v1), (c2, v2) = verses[0], verses[-1]
    return f"{BOOKS[bid]} {c1}:{v1}" + ("" if (c1, v1) == (c2, v2) else (f"-{v2}" if c1 == c2 else f"-{c2}:{v2}"))

SUBST = {'26.21:33-37': '26.21:28-32'}
def passage(ref):
    """A reading reference (pieces joined with *@+). Returns dict with label, verses."""
    pieces = [p for p in ref.split('*@+') if p.strip()]
    labels, verses, books = [], [], []
    for p in pieces:
        p = p.strip()
        p = SUBST.get(p, p)
        bid, vv = parse_piece(p)
        book = kjv_book(bid) or {}
        if bid == 27 and vv and vv[0][0] in (13, 14):
            book = BIBLE['Susanna' if vv[0][0] == 13 else 'Bel and the Dragon']
            vv = [(1, v) for c, v in vv]
        sp = re.sub(r'\b(\d+)-\1\b', r'\1', p.split('.', 1)[1]).replace(',', ', ')
        labels.append(f"{BOOKS[bid]} {sp}" if bid not in (27,) or not vv or vv[0][0] != 1 or ':' in sp else f"{BOOKS[bid]} {sp}")
        books.append(bid)
        for c, v in vv:
            t = book.get(c, {}).get(v)
            if t:
                verses.append([c, v, t])
    # merge labels of same book
    merged = []
    for l in labels:
        if merged and l.split(' ')[:-1] == merged[-1].split(' ')[:-1] and len(l.split(' ')) > 1:
            merged[-1] += '; ' + l.split(' ')[-1]
        else:
            merged.append(l)
    return {'label': '; '.join(merged), 'verses': verses, 'books': books, 'raw': ref}

def readings_from(kind, ref):
    if not ref: return []
    return [dict(kind=kind, **passage(r)) for r in ref.split('@') if r.strip() and not r.startswith('+')] if '*@+' not in ref or '@' in ref.replace('*@+', '') else [dict(kind=kind, **passage(ref))]

def split_refs(ref):
    """split on '@' that is not part of '*@+'"""
    if not ref: return []
    parts = re.split(r'(?<!\*)@(?!\+)', ref)
    return [p for p in parts if p.strip()]

def R(kind, ref):
    return [dict(kind=kind, **passage(r)) for r in split_refs(ref)]

def vespers(ps, gs, proph=None):
    return {'name': 'Vespers', 'readings': R('Prophecy', proph) + R('Psalm', ps) + R('Gospel', gs)}
def matins(ps, gs, proph=None):
    return {'name': 'Matins', 'readings': R('Prophecy', proph) + R('Psalm', ps) + R('Gospel', gs)}
def liturgy(p, c, x, ps, gs):
    return {'name': 'Liturgy', 'readings': R('Pauline Epistle', p) + R('Catholic Epistle', c) + R('Acts', x) + R('Psalm', ps) + R('Gospel', gs)}

COLS = 'V_Psalm_Ref,V_Gospel_Ref,M_Psalm_Ref,M_Gospel_Ref,P_Gospel_Ref,C_Gospel_Ref,X_Gospel_Ref,L_Psalm_Ref,L_Gospel_Ref'
def from_row(row, proph=None):
    v_ps, v_g, m_ps, m_g, p, c, x, l_ps, l_g = row
    secs = []
    if v_ps: secs.append(vespers(v_ps, v_g))
    secs.append(matins(m_ps, m_g, proph))
    secs.append(liturgy(p, c, x, l_ps, l_g))
    return secs

def annual(m, d):
    r = DB.execute(f'select {COLS}, DayName, Season, Day_Tune from AnnualReadings where Month_Number=? and Day=?', (m, d)).fetchone()
    return from_row(r[:9]), r[9]
def sunday(m, n):
    r = DB.execute(f'select {COLS}, DayName from SundayReadings where Month_Number=? and Day=?', (m, n)).fetchone()
    if not r: return None, None
    return from_row(r[:9]), r[9]
def lent(week, dow):
    r = DB.execute(f'select {COLS}, Prophecy, DayName from GreatLentReadings where Week=? and DayOfWeek=?', (week, dow)).fetchone()
    return from_row(r[:9], r[9]), r[10]
def pentecost(week, dow):
    r = DB.execute(f'select {COLS}, DayName from PentecostReadings where Week=? and DayOfWeek=?', (week, dow)).fetchone()
    return from_row(r[:9]), r[9]

FT_COLS = [d[1] for d in DB.execute('pragma table_info(FeastsTranslations)')]
FEAST = {}
for r in DB.execute('select * from FeastsTranslations where LanguageId=2'):
    row = dict(zip(FT_COLS, r))
    FEAST[row[FT_COLS[0]]] = row
FID = {r[1]: r[0] for r in DB.execute('select Id, Name from Feasts')}
def feast_info(name):
    row = FEAST.get(FID.get(name), {})
    vals = [v for k, v in row.items() if isinstance(v, str)]
    return (vals[0] if vals else name), (vals[1] if len(vals) > 1 else '')

# ---------- Holy Week parsing from the open-source lectionary ----------
SECNAME = {'FirstHour': 'First Hour', 'ThirdHour': 'Third Hour', 'SixthHour': 'Sixth Hour', 'NinthHour': 'Ninth Hour',
           'EleventhHour': 'Eleventh Hour', 'TwelfthHour': 'Twelfth Hour', 'EveFirstHour': 'First Hour of the Eve',
           'EveThirdHour': 'Third Hour of the Eve', 'EveSixthHour': 'Sixth Hour of the Eve',
           'EveNinthHour': 'Ninth Hour of the Eve', 'EveEleventhHour': 'Eleventh Hour of the Eve'}
def parse_pascha(fname):
    secs, cur = [], None
    for line in open(f'{SRC}/katameros-api/Core/Factories/Feasts/{fname}.cs', encoding='utf-8-sig'):
        s = line.strip()
        if s.startswith('//'): continue
        m = re.search(r'new Section\(SectionType\.(\w+)\)', s)
        if m:
            cur = {'name': SECNAME.get(m.group(1), m.group(1)), 'readings': []}; secs.append(cur); continue
        m = re.search(r'Make(\w+)\((.*)\)', s)
        if not m or cur is None: continue
        meth, args = m.group(1), m.group(2)
        if meth == 'PsalmsAndGospels':
            groups = re.findall(r'Tk\.A\(([^)]*)\)', args)
            ps = re.findall(r'"([^"]+)"', groups[0]); gs = re.findall(r'"([^"]+)"', groups[1])
            for p in ps: cur['readings'] += R('Psalm', p)
            for g in gs: cur['readings'] += R('Gospel', g)
            continue
        strs = re.findall(r'"([^"]+)"', args)
        if meth == 'OldTestament': cur['readings'] += R('Prophecy', strs[0])
        elif meth in ('PsalmAndGospelLent', 'PsalmAndGospel'):
            cur['readings'] += R('Psalm', strs[0]) + R('Gospel', strs[1])
        elif meth == 'Acts': cur['readings'] += R('Acts', strs[0])
        elif meth == 'Pauline': cur['readings'] += R('Pauline Epistle', strs[0])
        elif meth == 'Catholic': cur['readings'] += R('Catholic Epistle', strs[0])
    return [s for s in secs if s['readings']]

PASCHA = {k: parse_pascha(k) for k in ['PaschaMonday', 'PaschaTuesday', 'PaschaWednesday', 'PaschaThursday', 'PaschaFriday']}

def easter(year):
    A, B, C = year % 19, year % 4, year % 7
    X = (19 * A + 16) % 30
    Y = (2 * B + 4 * C + 6 * X) % 7
    return dt.date(year, 3, 31) + dt.timedelta(days=X + Y + 3)

FIXED = {  # (coptic month, day): (feast name, sections)
    (6, 8): ('TempleEntrance', lambda: [vespers("19.116:16-19", "42.2:15-20"), matins("19.66:13-15", "42.2:40-52"), liturgy("50.3:1-12", "61.1:12-21", "44.15:13-21", "19.50:14,23", "42.2:21-39")]),
    (9, 24): ('EgyptEntrance', lambda: [vespers("19.105:23,27", "40.4:12-17"), matins("19.106:21,22,4", "40.12:15-23"), liturgy("49.2:1-22", "62.4:7-19", "44.7:20-34", "19.105:36,38", "40.2:13-23")]),
    (7, 29): ('Annunciation', lambda: [vespers("19.144:5,7", "42.7:36-50"), matins("19.72:6-7", "42.11:20-28"), liturgy("45.3:1-31", "62.1:1-10*@+62.2:1-6", "44.7:23-34", "19.45:10-11", "42.1:26-38")]),
    (7, 10): ('Cross', lambda: CROSS1()),
    (1, 17): ('Cross', lambda: CROSS1()),
    (1, 18): ('Cross', lambda: [vespers("19.99:9,5", "43.4:19-24"), matins("19.118:28,16", "43.3:14-21"), liturgy("48.6:11-18", "60.1:3-12", "44.4:8-18", "19.145:1-2", "43.6:35-46")]),
    (1, 19): ('Cross', lambda: [vespers("19.45:6,17", "40.16:21-26"), matins("19.74:2,12", "41.8:34-38*@+41.9:1"), liturgy("51.2:6-19", "62.5:13-21", "44.3:12-21", "19.61:2,3,5", "42.14:25-35")]),
    (5, 10): ('TheophanyParamoun', lambda: PARAMOUN_TH()),
    (5, 11): ('Theophany', lambda: annual(5, 11)[0]),
    (5, 13): ('WeddingofCana', lambda: annual(5, 13)[0]),
    (1, 1): ('Nayrouz', lambda: annual(1, 1)[0]),
    (5, 6): ('Circumcision', None), (11, 5): ('Apostles', None), (12, 13): ('Transfiguration', None), (12, 16): ('StMaryAssumption', None),
}
def CROSS1(): return [vespers("19.4:6-8", "43.8:28-42"), matins("19.60:4-5", "43.12:26-36"), liturgy("46.1:17-31", "60.2:11-25", "44.10:34-43", "19.65:1-2", "43.10:22-38")]
def PARAMOUN_TH(): return [vespers("19.42:2,5", "40.4:12-22"), matins("19.42:7,8", "43.3:22-29"), liturgy("46.1:1-17", "61.1:12-19", "44.16:25-34", "19.45:2", "42.3:1-18")]
def CHRISTMAS(): return [vespers("19.72:10", "42.3:23-38"), matins("19.72:15", "43.1:14-17"), liturgy("58.1:1-14*@+58.2:1-4", "61.1:12-17", "44.13:26-33", "19.2:7-8", "40.2:1-12")]
def D29(): return [vespers("19.144:5,7", "42.7:36-50"), matins("19.72:6-7", "42.11:20-28"), liturgy("45.3:1-31", "62.1:1-10*@+62.2:1-6", "44.7:23-34", "19.45:10-11", "42.1:26-38")]

EASTER_FEASTS = {
    39: ('Ascension', None), 49: ('Pentecost', None), 7: ('ThomasSunday', None),
    -8: ('LazarusSaturday', lambda: [matins("19.30:3,11", "42.18:35-43", "1.49:1-28*@+23.40:9-31*@+36.3:14-20*@+38.9:9-15"), liturgy("46.2:1-8", "60.1:25*@+60.2:1-6", "44.27:38-44*@+44.28:1-10", "19.129:8,2", "43.11:1-45")]),
    -69: ('FastOfNinevah', lambda: [vespers("19.95:1-2", "42.13:1-5", "32.1:1-17"), matins("19.103:1,8", "40.7:6-12"), liturgy("45.6:17-23", "65.1:1-13", "44.2:38-47", "19.130:3-4", "40.12:35-45")]),
    -68: ('FastOfNinevah', lambda: [matins("19.103:14,15,9,10", "42.13:6-9", "32.2:2-10"), liturgy("51.1:21-29", "60.4:3-11", "44.17:30-34", "19.85:2-3", "42.11:29-36")]),
    -67: ('FastOfNinevah', lambda: [matins("19.103:13,12", "40.11:25-30", "32.3:1-10*@+32.4:1-11"), liturgy("49.2:1-23", "62.2:12-17", "44.15:12-20", "19.32:1,5", "40.15:32-39*@+40.16:1-4")]),
    -66: ('Jonas', lambda: [matins("19.30:10,11", "41.8:10-21"), liturgy("45.10:4-18", "60.3:17-22", "44.3:22-26", "19.118:5,18", "43.2:13-25")]),
    -7: ('PalmSunday', lambda: [vespers("19.118:26-27", "43.12:1-11"), matins("19.68:19,35", "42.19:1-10"),
         {'name': 'Liturgy', 'readings': R('Pauline Epistle', "58.9:11-28") + R('Catholic Epistle', "60.4:1-11") + R('Acts', "44.28:11-31")
          + R('Psalm', "19.81:3,1,2") + R('Gospel', "40.21:1-17") + R('Gospel', "41.11:1-11") + R('Gospel', "42.19:29-48") + R('Psalm', "19.65:1-2") + R('Gospel', "43.12:12-19")}]),
    -6: ('PaschaMonday', lambda: PASCHA['PaschaMonday']), -5: ('PaschaTuesday', lambda: PASCHA['PaschaTuesday']),
    -4: ('PaschaWednesday', lambda: PASCHA['PaschaWednesday']), -3: ('PaschaThursday', lambda: PASCHA['PaschaThursday']),
    -2: ('PaschaFriday', lambda: PASCHA['PaschaFriday']),
    -1: ('PaschaSaturday', lambda: [liturgy("46.15:1-22", "60.1:1-9", "44.3:12-21", "19.3:5,3*@+19.82:8", "40.28:1-20")]),
    0: ('Easter', lambda: [matins("19.78:65,69", "41.16:2-11"), liturgy("46.15:23-50", "60.3:15-4:6", "44.2:22-35", "19.118:24,25,27", "43.20:1-18")]),
    -57: ('GreatLentPreparationSaturday', lambda: [vespers("19.17:1-2", "42.17:3-6"), matins("19.119:49,52", "41.13:33-37"), liturgy("47.6:14-18*@+47.7:1-16", "60.1:1-12", "44.21:1-14", "19.95:1-2", "42.13:1-5")]),
    -56: ('GreatLentPreparationSunday', lambda: [vespers("19.46:10", "41.11:22-26"), matins("19.100:2-3", "42.17:3-10"), liturgy("47.11:16-28", "61.1:1-11", "44.21:15-26", "19.2:11,10", "40.6:1-18")]),
}
# Order in the original factory: Christmas, Paramoun, Ascension, Pentecost, Thomas, Lazarus, then coptic-date feasts, then the rest.
EARLY_EASTER = [39, 49, 7, -8]

def sunday_of_month(cd):  # 1-based week of Coptic month
    return (cd - 1) // 7 + 1

def is_last_sunday(day): return day + 7 > 30

def day_readings(g):
    cy, cm, cd = to_coptic(g)
    dow = (g.weekday() + 1) % 7  # 0 = Sunday
    ed = (g - easter(g.year)).days
    title, desc, period = '', '', ''

    # --- special cases (Kiahk, Theophany paramoun) ---
    if cm == 4 and dow == 0 and cd == 30:
        return annual(4, 30)[0], '', '', ''
    if cm == 4 and cd == 29 and to_coptic(dt.date(g.year, 1, 7))[2] == 28:
        return annual(4, 29)[0], '', '', ''
    par = dt.date(g.year + 1, 1, 6)
    if g.month != 1 and ((par.weekday() + 1) % 7) == 0 and dow == 0:
        n = sum(1 for i in range(1, cd + 1) if ((from_coptic(cy, cm, i).weekday() + 1) % 7) == 0)
        if cm == 3 and is_last_sunday(cd):
            s, nm = sunday(4, 1); return s, '', '', 'First Sunday of Kiahk'
        if cm == 4:
            s, nm = sunday(4, n + 1); return s, '', '', nm or ''
    if cm == 5:
        th = from_coptic(cy, 5, 11); thd = (th.weekday() + 1) % 7
        if (thd == 1 and ((dow == 5 and cd == 8) or (dow == 6 and cd == 9))) or (thd == 0 and dow == 5 and cd == 9):
            t, d = feast_info('TheophanyParamoun'); return PARAMOUN_TH(), t, d, ''

    # --- feasts ---
    feast = None
    if g.month == 1 and g.day == 7:
        feast = ('Christmas', CHRISTMAS)
    else:
        p = dt.date(g.year, 1, 6); pd = (p.weekday() + 1) % 7
        if cm == 4 and ((pd == 0 and p - dt.timedelta(2) <= g < p) or (pd == 6 and p - dt.timedelta(1) <= g < p) or g == p):
            feast = ('NativityParamoun', lambda: annual(4, 28)[0])
    if not feast:
        for e in EARLY_EASTER:
            if ed == e: feast = EASTER_FEASTS[e]; break
    if not feast and (cm, cd) in FIXED and not (-8 <= ed <= 0):
        feast = FIXED[(cm, cd)]
    if not feast and ed in EASTER_FEASTS:
        feast = EASTER_FEASTS[ed]
    if feast:
        title, desc = feast_info(feast[0])
        if feast[1]:
            return feast[1](), title, desc, ''

    # --- seasons ---
    e = easter(g.year)
    lb, le = e - dt.timedelta(55), e - dt.timedelta(9)
    if lb <= g <= le:
        secs, nm = lent((g - lb).days // 7 + 1, dow); period = f'Great Lent · Week {(g - lb).days // 7 + 1}'
    elif 0 < ed <= 49:
        wk = ed // 7 + 1 - (1 if dow == 0 else 0)
        secs, nm = pentecost(wk, dow); period = 'The Holy Fifty Days'
    elif cd == 29 and dow == 0 and cm not in (5, 6):
        secs = D29(); nm = ''
    elif dow == 0:
        n = sunday_of_month(cd)
        secs, nm = sunday(cm, n)
        if secs is None: secs, nm = annual(cm, cd)
        period = nm or ''
    else:
        secs, nm = annual(cm, cd)
        period = nm or ''
    return secs, title, desc, period.replace('Kiyank', 'Kiahk').replace('Kiyahk', 'Kiahk')

MONTHS = ['Thout', 'Paopi', 'Hathor', 'Kiahk', 'Tobi', 'Meshir', 'Paremhat', 'Parmouti', 'Pashons', 'Paoni', 'Epip', 'Mesori', 'Nasie']

# ---------- Synaxarium titles ----------
def saints(cm, cd):
    return [r[0] for r in DB.execute('select Title from Synaxarium where LanguageId=2 and Month=? and Day=? order by "Order"', (cm, cd))]

# ---------- Synaxarium (full stories) ----------
def synax(cm, cd):
    out = []
    for t, txt in DB.execute('select Title, Text from Synaxarium where LanguageId=2 and Month=? and Day=? order by "Order"', (cm, cd)):
        paras = [html.unescape(re.sub(r'<[^>]+>', '', p)).strip() for p in re.split(r'</p>\s*<p>|<br\s*/?>|</?p>', txt or '')]
        out.append({'title': t, 'paras': [p for p in paras if p]})
    return out

# ---------- Fathers ----------
# Only works whose English translations are in the public domain (ANF/NPNF and other pre-1929 translations).
FATHERS = {  # folder -> (display name, priority, allowed works (prefixes of the source path), allow Catena)
    'Cyril of Alexandria': ('St. Cyril of Alexandria', 0, ['Commentary on the Gospel of Luke', 'Commentary on the Gospel of John', 'Five tomes against Nestorius', 'Five Tomes against Nestorius'], True),
    'Athanasius of Alexandria': ('St. Athanasius the Apostolic', 0, ['*'], True),
    'Clement of Alexandria': ('St. Clement of Alexandria', 2, ['*'], True),
    'John Chrysostom': ('St. John Chrysostom', 1, ['Homilies'], True),
    'Basil of Caesarea': ('St. Basil the Great', 1, ['The Longer Rules', 'ON THE SPIRIT', 'Letters', 'On the Spirit'], True),
    'Gregory of Nazianzus': ('St. Gregory the Theologian', 1, ['Orations', 'Letters'], True),
    'Gregory of Nyssa': ('St. Gregory of Nyssa', 2, ['Against Eunomius', 'On Virginity', 'On the Making of Man', 'On the Soul and the Resurrection', 'The Great Catechism', 'On the Holy Trinity', 'On the Baptism of Christ', 'Letters'], True),
    'Cyril of Jerusalem': ('St. Cyril of Jerusalem', 2, ['*'], True),
    'Irenaeus': ('St. Irenaeus of Lyons', 2, ['*'], True),
    'Cyprian': ('St. Cyprian of Carthage', 2, ['*'], True),
    'Ephrem the Syrian': ('St. Ephrem the Syrian', 1, ['Homily', 'Nineteen Hymns', 'Against Heresies'], True),
    'John Cassian': ('St. John Cassian', 2, ['*'], True),
    'Augustine of Hippo': ('St. Augustine of Hippo', 3, ['*'], True),
    'Hilary of Poitiers': ('St. Hilary of Poitiers', 3, ['On the Trinity', 'On the Councils'], True),
    'Ambrose of Milan': ('St. Ambrose of Milan', 3, ['Exposition of the Christian Faith', 'On the Holy Spirit', 'ON THE DUTIES OF THE CLERGY', 'On the Mysteries', 'On the Sacraments', 'On Repentance', 'Concerning Virgins', 'On the Belief in the Resurrection', 'Letters', 'On the Death of Satyrus', 'On the Decease of Satyrus'], True),
    'Jerome': ('St. Jerome', 3, ['Letters', 'Against Jovinianus', 'Against Helvidius', 'Against Vigilantius', 'Against the Pelagians', 'Apology', 'Lives', 'The Perpetual Virginity', 'Dialogue'], True),
}
OK_HOSTS = ('newadvent.org', 'ccel.org')
import urllib.parse
def allowed(folder, item):
    disp, pri, works, catena = FATHERS[folder]
    t = item.get('source_title') or ''
    u = item.get('source_url') or ''
    if 'Catena' in t or 'Catena%2520Aurea' in u: return catena
    if 'DIATESSARON' in t.upper(): return False
    if 'by_father.php?file=' in u:
        path = urllib.parse.unquote(urllib.parse.unquote(u.split('file=')[1])).split('/')
        work = '/'.join(path[1:])
        return works == ['*'] or any(work.startswith(w) for w in works)
    return any(h in u for h in OK_HOSTS)

FILE_BOOK = {'Wisdom of Solomon': 'Wisdom'}
COMM = {}  # file book -> list
def parse_fname(f):
    m = re.match(r'(.+?) (\d+)_(\d+)(?:-(?:(\d+)_)?(\d+))?\.toml$', f)
    if not m: return None
    b, c1, v1, c2, v2 = m.groups()
    c1, v1 = int(c1), int(v1)
    c2 = int(c2) if c2 else c1
    v2 = int(v2) if v2 else v1
    return b, c1, v1, c2, v2
def clean(q):
    q = re.sub(r'\s+', ' ', q).strip()
    return re.sub(r'\[\d+\]', '', q)
for folder in FATHERS:
    for path in glob.glob(f'{SRC}/Commentaries-Database/{folder}/*.toml'):
        pf = parse_fname(os.path.basename(path))
        if not pf: continue
        try: data = tomllib.loads(open(path, encoding='utf-8').read())
        except Exception: continue
        for item in data.get('commentary', []):
            if not allowed(folder, item): continue
            q = clean(item.get('quote', '') or '')
            if len(q) < 160: continue
            t = (item.get('source_title') or '').strip()
            u = (item.get('source_url') or '').strip()
            if 'Catena' in t: t = 'Catena Aurea (tr. J. H. Newman)'
            COMM.setdefault(pf[0], []).append((pf[1], pf[2], pf[3], pf[4], folder, q, t, u))
print('commentary entries:', sum(len(v) for v in COMM.values()))

def trim(q, n=1300):
    if len(q) <= n: return q
    cut = q[:n]
    i = max(cut.rfind('. '), cut.rfind('? '), cut.rfind('! '))
    return (cut[:i + 1] if i > n * 0.5 else cut) + ' …'

LIMIT = {'Gospel': 6, 'Pauline Epistle': 3, 'Catholic Epistle': 3, 'Acts': 3, 'Psalm': 2, 'Prophecy': 2}
used_global = {}
def fathers_for(reading, used_today, k):
    if not reading['verses']: return []
    bname = BOOKS[reading['books'][0]]
    if reading['books'][0] == 27 and reading['verses'][0][0] in (13, 14): return []
    vs = sorted({(c, v) for c, v, _ in reading['verses']})
    first, last = vs[0], vs[-1]
    cands = []
    for (c1, v1, c2, v2, fa, q, t, u) in COMM.get(FILE_BOOK.get(bname, bname), []):
        if not any((c1, v1) <= x <= (c2, v2) for x in vs): continue
        if q[:80] in used_today: continue
        cands.append((fa, q, t, u, (c1, v1, c2, v2)))
    def score(x):
        fa, q, t, u, rng = x
        return (used_global.get(q[:80], 0), FATHERS[fa][1], 0 if 350 <= len(q) <= 2500 else 1, hash(q) % 97)
    cands.sort(key=score)
    # greedy: spread across the passage, at most 2 per father, prefer uncovered verses
    out, per_father, covered = [], {}, set()
    for rounds in (0, 1):
        for fa, q, t, u, rng in cands:
            if len(out) >= k: break
            if q[:80] in used_today: continue
            if per_father.get(fa, 0) >= (1 if rounds == 0 else 2): continue
            span = {x for x in vs if (rng[0], rng[1]) <= x <= (rng[2], rng[3])}
            if rounds == 0 and span and span <= covered: continue
            covered |= span; per_father[fa] = per_father.get(fa, 0) + 1
            used_today.add(q[:80]); used_global[q[:80]] = used_global.get(q[:80], 0) + 1
            c1, v1, c2, v2 = rng
            on = f"{bname} {c1}:{v1}" + ('' if (c1, v1) == (c2, v2) else (f"-{v2}" if c1 == c2 else f"-{c2}:{v2}"))
            out.append({'father': FATHERS[fa][0], 'on': on, 'start': [c1, v1], 'text': trim(q), 'source': t, 'url': u})
    out.sort(key=lambda f: f['start'])
    for f in out: f.pop('start')
    return out

# ---------- Build ----------
import os as _os
start = dt.date(2026, 12, 1)
end = dt.date.fromisoformat(_os.environ.get('KAT_END', '2028-12-31'))
WRITE_FROM = dt.date.fromisoformat(_os.environ.get('KAT_WRITE_FROM', '2028-01-01'))
d = start; idx = []; tot = 0
while d <= end:
    secs, title, desc, period = day_readings(d)
    import copy as _copy; secs = _copy.deepcopy(secs)
    cy, cm, cd = to_coptic(d)
    gospels = [(s['name'], r) for s in secs for r in s['readings'] if r['kind'] == 'Gospel']
    lit = [r for n, r in gospels if n == 'Liturgy']
    main = lit[-1] if lit else (gospels[-1][1] if gospels else None)
    used_today = set()
    nread = sum(len(s['readings']) for s in secs)
    budget = 40
    # main Gospel first so it gets the best passages
    order = ([main] if main else []) + [r for s in secs for r in s['readings'] if r is not main]
    for r in order:
        k = LIMIT.get(r['kind'], 2)
        if r is main: k = 8
        elif nread > 12: k = min(k, 2)
        k = min(k, budget)
        r['fathers'] = fathers_for(r, used_today, k) if k > 0 else []
        budget -= len(r['fathers'])
    for s in secs:
        for r in s['readings']:
            r.pop('books', None); r.pop('raw', None)
    nf = sum(len(r['fathers']) for s in secs for r in s['readings']); tot += nf
    day = {'date': d.isoformat(), 'coptic': {'year': cy, 'month': cm, 'monthName': MONTHS[cm - 1], 'day': cd},
           'title': title, 'about': desc, 'period': period, 'saints': saints(cm, cd), 'synaxarium': synax(cm, cd),
           'mainGospel': main['label'] if main else '', 'sections': secs}
    if d >= WRITE_FROM or not _os.path.exists(f'{OUT}/days/{d.isoformat()}.json'):
        json.dump(day, open(f'{OUT}/days/{d.isoformat()}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    idx.append({'d': d.isoformat(), 't': title or period, 'g': main['label'] if main else '', 'c': f"{MONTHS[cm-1]} {cd}"})
    d += dt.timedelta(1)
json.dump(idx, open(f'{OUT}/days/index.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print('days:', len(idx), 'fathers passages:', tot, 'avg/day', tot / len(idx))
