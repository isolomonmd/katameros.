import datetime as dt, json, sys
sys.path.insert(0,'.')
from coptic import to_coptic, from_coptic
def easter(year):
    A,B,C=year%19,year%4,year%7; X=(19*A+16)%30; Y=(2*B+4*C+6*X)%7
    return dt.date(year,3,31)+dt.timedelta(days=X+Y+3)  # Julian→Gregorian offset baked (valid 1900-2099)
start, end = dt.date(2026,12,22), dt.date(2029,12,31)
ev=[]
def add(d, name, kind, note='', end_d=None):
    if end_d and end_d < start: return
    if not end_d and not (start <= d <= end): return
    if d > end: return
    ev.append({'d':d.isoformat(),'e':end_d.isoformat() if end_d else None,'n':name,'k':kind,'note':note})
for y in (2027,2028,2029):
    e=easter(y); D=lambda n: e+dt.timedelta(n)
    add(D(-69),'Fast of Nineveh (Jonah)','fast','Three days of fasting',D(-67))
    add(D(-66),"Jonah's Passover",'minor')
    add(D(-55),'Great Lent begins','fast','55 days, through Holy Week',D(-1))
    add(D(-8),'Lazarus Saturday','minor')
    add(D(-7),'Palm Sunday','major','Entry of the Lord into Jerusalem')
    add(D(-6),'Holy Pascha Week','fast','Monday to Saturday of Holy Week',D(-1))
    add(D(-3),'Covenant Thursday','minor')
    add(D(-2),'Good Friday','minor')
    add(D(0),'Feast of the Resurrection (Easter)','major')
    add(D(1),'Sham El-Nessim','other','Easter Monday')
    add(D(7),'Thomas Sunday','minor')
    add(D(39),'Feast of the Ascension','major')
    add(D(49),'Feast of Pentecost','major')
    ap_end=from_coptic(to_coptic(dt.date(y,7,1))[0],11,4)
    add(D(50),"Apostles' Fast",'fast',"Ends on the eve of the Apostles' Feast",ap_end)
    cy=to_coptic(dt.date(y,6,1))[0]  # coptic year for Jan–Aug of y
    add(from_coptic(cy,5,6),'Feast of the Circumcision','minor')
    add(from_coptic(cy,5,11),'Feast of the Theophany (Epiphany)','major','Baptism of the Lord')
    add(from_coptic(cy,5,13),'Wedding at Cana of Galilee','minor')
    add(from_coptic(cy,6,8),'Entrance of the Lord into the Temple','minor')
    add(from_coptic(cy,7,10),'Feast of the Cross','minor','Second feast of the Cross')
    add(from_coptic(cy,7,29),'Feast of the Annunciation','major')
    add(from_coptic(cy,9,24),'Entry of the Lord into Egypt','minor')
    add(from_coptic(cy,11,5),'Feast of the Apostles (Sts. Peter and Paul)','other')
    add(from_coptic(cy,12,1),"St. Mary's Fast",'fast','Fifteen days',from_coptic(cy,12,15))
    add(from_coptic(cy,12,13),'Feast of the Transfiguration','minor')
    add(from_coptic(cy,12,16),'Assumption of St. Mary','other')
    add(dt.date(y,1,7),'Feast of the Nativity (Christmas)','major')
    ny=cy+1
    add(from_coptic(ny,1,1),'Coptic New Year (Feast of El-Nayrouz)','other','Coptic year %d begins'%ny)
    add(from_coptic(ny,1,17),'Feast of the Cross','minor','First feast of the Cross')
    nf=from_coptic(ny,3,16)
    add(nf,'Nativity Fast (Advent)','fast','43 days, through the eve of Christmas',dt.date(y+1,1,6))
# current Nativity fast (already running) and Christmas 2027 included above; add Advent 2026 running
add(dt.date(2026,11,25),'Nativity Fast (Advent)','fast','43 days, through the eve of Christmas',dt.date(2027,1,6))
ev.sort(key=lambda x:x['d'])
json.dump(ev,open('/home/claude/feasts.json','w'),ensure_ascii=False,indent=0)
for x in ev: print(x['d'],x['e'] or '','|',x['k'],'|',x['n'])
