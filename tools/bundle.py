"""Bundle per-day JSON files (WORK/days/YYYY-MM-DD.json) into public/months/YYYY-MM.json and copy days/index.json."""
import json, glob, os, sys, shutil
work = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else 'public'
months = {}
for f in sorted(glob.glob(os.path.join(work, 'days', '20*.json'))):
    d = os.path.basename(f)[:-5]
    months.setdefault(d[:7], {})[d] = json.load(open(f))
os.makedirs(os.path.join(out, 'months'), exist_ok=True)
for m, obj in months.items():
    json.dump(obj, open(os.path.join(out, 'months', m + '.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
shutil.copy(os.path.join(work, 'days', 'index.json'), os.path.join(out, 'days', 'index.json'))
print('months:', len(months))
