#!/usr/bin/env python3
"""Collects dictation passages from Press Information Bureau releases.

  collect.py fetch CACHE [seconds]   sample releases into CACHE, slowly; safe to stop and rerun
  collect.py speeches CACHE [secs]   the same for official speeches, found through PIB's search form
  collect.py update OUTDIR [secs] [n] add new speeches and n other new releases to the library in OUTDIR
  collect.py build CACHE OUTDIR      write OUTDIR/en.json and OUTDIR/hi.json

PIB allows free reproduction if the text is accurate and the source is acknowledged, so passages are
unbroken extracts, never reworded, and each keeps its release number for the source link.
"""
import concurrent.futures as cf, html, json, os, random, re, sys, tempfile, threading, time, urllib.parse, urllib.request
from html.parser import HTMLParser
URL = 'https://www.pib.gov.in/PressReleasePage.aspx?PRID=%d&reg=3&lang=1'
LO, HI = 2100000, 2353500           # February 2025 to December 2026
WORKERS, PAUSE = 3, .5

def path(cache, i): return os.path.join(cache, f'{i}.html')

def get(cache, i):
    f = path(cache, i)
    if os.path.exists(f): return open(f, encoding='utf-8').read()
    req = urllib.request.Request(URL % i, headers={'User-Agent': 'Mozilla/5.0 (compatible; DictationLibrary/1.0)'})
    with urllib.request.urlopen(req, timeout=25) as r: s = r.read().decode('utf-8', 'ignore')
    a = s.find('id="MinistryName"'); s = s[a - 5:] if a > 0 else ''
    b = s.find('id="PdfDiv"'); s = s[:b] if b > 0 else s       # keep only the release itself
    with open(f, 'w', encoding='utf-8') as o: o.write(s)
    time.sleep(PAUSE)
    return s

def versions(s):
    """Release numbers of the English and Hindi versions linked from a release."""
    k = s.find('ReleaseLang'); out = {}
    for n, name in re.findall(r'PRID=(\d+)[^>]*>\s*([^<]+?)\s*<', s[k:]) if k > 0 else []:
        name = html.unescape(name).strip().lower()
        if name in ('english', 'अंग्रेजी'): out['en'] = int(n)
        if name in ('hindi', 'हिन्दी', 'हिंदी'): out['hi'] = int(n)
    return out

def fetch(cache, seconds):
    os.makedirs(cache, exist_ok=True)
    ids = random.Random(7).sample(range(LO, HI), 6000); end = time.time() + seconds; bad = [0]; lock = threading.Lock()
    def one(i):
        if time.time() > end or bad[0] > 15: return
        try:
            for n in versions(get(cache, i)).values(): get(cache, n)
        except Exception:
            with lock: bad[0] += 1
            time.sleep(2)
    with cf.ThreadPoolExecutor(WORKERS) as ex: list(ex.map(one, ids))
    print(len(os.listdir(cache)), 'releases saved,', bad[0], 'failed')

LIST = 'https://www.pib.gov.in/allRel.aspx?reg=3&lang=1'
OFFICES = {1: 'President', 2: 'Vice President', 3: 'Prime Minister'}
TALK = re.compile(r"\b(address|speech|remarks|text of|rendering)\b", re.I)

def listing(office, month, year):
    """(release number, title) for one office and month, through PIB's own search form."""
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())
    op.addheaders = [('User-Agent', 'Mozilla/5.0 (compatible; DictationLibrary/1.0)')]
    s = op.open(LIST, timeout=30).read().decode('utf-8', 'ignore'); C = 'ctl00$ContentPlaceHolder1$'
    for step in ('ddlday', 'ddlMonth', 'ddlYear', 'ddlMinistry'):       # the form reloads after each choice
        d = {n: html.unescape(v) for n, v in re.findall(r'<input type="hidden" name="([^"]+)"[^>]*value="([^"]*)"', s)}
        for sel in re.findall(r'<select name="([^"]+)".*?</select>', s, re.S):
            body = re.search(r'<select name="%s".*?</select>' % re.escape(sel), s, re.S).group(0)
            m = re.search(r'<option selected="selected" value="([^"]*)"', body); d[sel] = m.group(1) if m else ''
        d.update({C + k: str(v) for k, v in {'ddlday': 0, 'ddlMonth': month, 'ddlYear': year, 'ddlMinistry': office}.items() if k == step})
        d['__EVENTTARGET'] = C + step; time.sleep(.3)
        s = op.open(urllib.request.Request(LIST, urllib.parse.urlencode(d).encode()), timeout=40).read().decode('utf-8', 'ignore')
    return list(dict.fromkeys((int(i), re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', '', t))).strip()) for i, t in re.findall(r'PRID=(\d+)[^>]*>(.*?)</a>', s, re.S)))

def speeches(cache, seconds):
    """Finds official speeches, which are long flowing prose, and saves them with their Hindi versions."""
    os.makedirs(cache, exist_ok=True); end = time.time() + seconds
    months = [(o, m, y) for y in (2025, 2026) for m in range(1, 13) for o in OFFICES]; random.Random(3).shuffle(months); found = [0, 0]
    def one(a):
        if time.time() > end: return
        try: rows = listing(*a)
        except Exception: found[1] += 1; return
        for i, t in rows:
            if TALK.search(t) and time.time() < end:
                try:
                    v = versions(get(cache, i)); found[0] += 1
                    if 'hi' in v: get(cache, v['hi'])
                except Exception: found[1] += 1
    with cf.ThreadPoolExecutor(WORKERS) as ex: list(ex.map(one, months))
    print(found[0], 'speeches,', found[1], 'failed,', len(os.listdir(cache)), 'releases saved')

class Body(HTMLParser):
    """Paragraph text, with a None wherever something that is not plain prose (list, table, quote box) breaks the flow."""
    SKIP = {'table', 'ul', 'ol', 'script', 'style', 'blockquote', 'iframe', 'h1', 'h2', 'h3', 'h4'}
    def __init__(self): super().__init__(convert_charrefs=True); self.out = []; self.buf = ''; self.skip = 0
    def flush(self):
        t = re.sub(r'\s+', ' ', self.buf.replace('\u200b', '').replace('\ufeff', '')).strip(); self.buf = ''
        t = re.sub(r'([a-z]{2}[.?!])([A-Z][a-z])', r'\1 \2', t); t = re.sub(r'([\u0900-\u097F]।)(?=[\u0900-\u097F])', r'\1 ', t)    # missing space after a full stop
        if t: self.out.append(t)
    def handle_starttag(self, t, a):
        if t in self.SKIP:
            if not self.skip: self.flush(); self.out.append(None)
            self.skip += 1
        elif t in ('p', 'div', 'br') and not self.skip: self.flush()
    def handle_endtag(self, t):
        if t in self.SKIP: self.skip = max(0, self.skip - 1)
        elif t in ('p', 'div') and not self.skip: self.flush()
    def handle_data(self, d):
        if not self.skip: self.buf += d

END = {'en': re.compile(r'[.?!]["”’\')]*$'), 'hi': re.compile(r'[।?!|]["”’\')]*$')}
SENT = re.compile(r'(?<=[.?!।])["”’\')]*\s+')
WORD = re.compile(r'\S*[A-Za-z0-9\u0900-\u097F]\S*')
def count(t): return len(WORD.findall(t))
SAD = re.compile(r'condol|demise|passed away|grief|killed|casualt|terror|mourn|mishap|martyr|निधन|शोक|आतंक|दुर्घटना|शहीद|मृत्यु', re.I)

# party politics has no place in exam practice; note that "Science Congress" and the like are fine
PARTY = re.compile(r'\bBJP\b|\bNDA\b|\bUPA\b|Bharatiya Janata|Congress (?:party|govern|leader|people|rule|has|had|was|did|kept|never)|\bthe Congress\b|opposition|Assembly elections?|विधानसभा चुनाव|\bvot(?:e|es|ed|ing) (?:for|bank)|election campaign|\bRJD\b|\bTMC\b|Trinamool|Samajwadi|Aam Aadmi|Left Front|double[- ]engine|previous governments?|earlier governments?|डबल इंजन|पिछली सरकार|पहले की सरकार|भाजपा|एनडीए|राजग|यूपीए|कांग्रेस|विपक्ष|वोट बैंक|आरजेडी|टीएमसी|तृणमूल|समाजवादी पार्टी', re.I)

# "Friends," on a line of its own is part of a speech
HAIL = re.compile(r"^[\w\s'’\u0900-\u097F]{3,45}[,!.।]$")
def hail(t): return count(t) <= 5 and bool(HAIL.match(t))
COMMON = re.compile(r'\b(?:the|of|and|to|in|a|is|for|that|with|on|has|are|this|we|by|it|as)\b', re.I)

def prose(t, lang):
    if PARTY.search(t): return False
    w = count(t)
    if lang == 'en' and w >= 12 and len(COMMON.findall(t)) < w * .15: return False      # another language in Latin letters
    if w < 5 or not END[lang].search(t): return False
    deva = len(re.findall(r'[\u0900-\u097F]', t)); latin = len(re.findall(r'[A-Za-z]', t))
    if (lang == 'en') != (latin > deva) or (lang == 'en' and deva > 3) or (lang == 'hi' and latin > len(t) * .04): return False
    if re.search(r'https?:|www\.|@|#|\*|_{3}|[A-Za-z]/[A-Za-z]{2}|^\W*(\(?[a-zA-Z0-9\u0900-\u097F]{1,3}[).]|[•\-–▪●➢*])\s', t): return False
    if len(re.findall(r'\S*\d\S*', t)) > w * .045 or len(re.findall(r'\b[A-Z]{3,}\b', t)) > w * .05: return False
    if len(re.findall(r'[()\[\]]', t)) > max(2, w * .05): return False
    return max(count(x) for x in SENT.split(t)) <= 60

THEMES = [('Speech', r"address|speech|remarks|संबोधन|भाषण|मूल पाठ"), ('Farming', r'farm|agri|crop|fisher|dairy|rural|कृषि|किसान|ग्रामीण|मत्स्य|पशु'),
    ('Education and youth', r'educat|school|universit|youth|sport|student|skill|शिक्षा|विद्यालय|विश्वविद्यालय|युवा|खेल|कौशल'),
    ('Health', r'health|medic|hospital|ayush|yoga|disease|स्वास्थ्य|चिकित्सा|आयुष|योग'),
    ('Science and environment', r'scien|space|research|technolog|environment|climate|forest|energy|solar|water|विज्ञान|अंतरिक्ष|अनुसंधान|प्रौद्योगिकी|पर्यावरण|जल|ऊर्जा|वन'),
    ('Economy and industry', r'econom|industr|trade|commerce|tax|bank|export|financ|msme|steel|coal|उद्योग|व्यापार|वाणिज्य|अर्थव्यवस्था|वित्त|इस्पात|कोयला'),
    ('Culture and people', r'cultur|heritage|festival|tribal|women|museum|film|संस्कृति|विरासत|महिला|जनजाति|उत्सव|फिल्म')]
def theme(t):
    for n, r in THEMES:
        if re.search(r, t, re.I): return n
    return 'Government'

def field(s, i):
    m = re.search(r'id="%s"[^>]*>(.*?)</(?:h1|h3|div)>' % i, s, re.S)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', m.group(1)))).strip() if m else ''

def passage(i, s):
    """One release as a (language, passage) pair, or None if it is not suitable."""
    title = field(s, 'Titleh2').replace('\u00ac', '')
    d = re.search(r'(\d{1,2}) ([A-Z]{3}) (20\d\d)', field(s, 'PrDateTime'))
    a = s.find('id="PrDateTime"'); z = s.find('ReleaseLang')
    if not title or not d or a < 0 or SAD.search(title): return None
    lang = 'hi' if re.search(r'[\u0900-\u097F]', title) else 'en'
    b = Body(); b.feed(s[s.find('</div>', a):z if z > 0 else None]); b.flush()
    if sum(bool(t and PARTY.search(t)) for t in b.out) >= 3: return None              # a party-political speech
    runs, run = [], []
    for t in b.out + [None]:
        if t and (hail(t) or prose(t, lang)) and not SAD.search(t): run.append(t)
        else:
            while run and not END[lang].search(run[-1]): run.pop()
            if run: runs.append(run)
            run = []
    if not runs: return None
    keep, n = [], 0
    for t in max(runs, key=lambda r: sum(map(count, r))):                             # stop near 1,300 words, at a paragraph end
        if n >= 1300: break
        keep.append(t); n += count(t)
    while keep and not END[lang].search(keep[-1]): n -= count(keep.pop())
    if n < 150: return None
    if lang == 'hi' and not re.search(r'(?<!\S)(का|की|के|है|हैं|में)(?!\S)', ' '.join(keep)): return None   # other languages share the script
    return lang, {'id': i, 't': title, 'd': f'{int(d[1])} {d[2].title()} {d[3]}', 'k': theme(title), 'n': n, 'p': '\n\n'.join(keep)}

def key(x): return re.sub(r'\W', '', max(x['p'].split('\n\n'), key=len))[:60]

def write(out, lib):
    os.makedirs(out, exist_ok=True)
    for l, v in lib.items():
        v.sort(key=lambda x: x['id'])
        with open(os.path.join(out, l + '.json'), 'w', encoding='utf-8') as o:
            o.write('[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False) for x in v) + '\n]\n')
        N = [x['n'] for x in v]
        print(l, len(v), 'passages,', *[f'{sum(n >= m for n in N)} of {m}+ words;' for m in (240, 400, 800, 1000)])
    with open(os.path.join(out, 'version.json'), 'w') as o:
        json.dump({'stamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **{l: len(v) for l, v in lib.items()}}, o); o.write('\n')

def build(cache, out):
    lib = {'en': [], 'hi': []}; seen = set()
    for f in sorted(os.listdir(cache)):
        r = passage(int(f[:-5]), open(os.path.join(cache, f), encoding='utf-8').read())
        if r and key(r[1]) not in seen: seen.add(key(r[1])); lib[r[0]].append(r[1])
    write(out, lib)

MOST = 600      # passages kept per language; the oldest make way for new ones

def update(out, seconds, others=80):
    """Adds this month's speeches and a sample of other releases to an existing library."""
    lib = {l: json.load(open(os.path.join(out, l + '.json'), encoding='utf-8')) for l in ('en', 'hi')}
    done = os.path.join(out, 'looked.json'); looked = set(json.load(open(done))) if os.path.exists(done) else set()
    looked |= {x['id'] for v in lib.values() for x in v}; seen = {key(x) for v in lib.values() for x in v}
    now = time.gmtime(); months = [(now.tm_mon, now.tm_year)]
    if now.tm_mday <= 10: months.append((now.tm_mon - 1 or 12, now.tm_year - (now.tm_mon == 1)))
    talk, rest, failed = [], [], 0
    for m, y in months:
        for o in (*OFFICES, 0):
            rows = None
            for wait in (0, 5, 20):                                    # PIB is sometimes briefly unavailable
                time.sleep(wait)
                try: rows = listing(o, m, y); break
                except Exception as e: why = e
            if rows is None: print('list failed:', o, m, y, why); failed += 1; continue
            (rest if o == 0 else talk).extend(i for i, t in rows if i not in looked and (o == 0 or TALK.search(t)))
    if failed == len(months) * (len(OFFICES) + 1): sys.exit('PIB could not be reached, so nothing was changed')
    rest = [i for i in dict.fromkeys(rest) if i not in talk]; random.shuffle(rest); added = {'en': 0, 'hi': 0}
    print(len(set(talk)), 'speeches and', len(rest), 'other releases not looked at yet'); end = time.time() + seconds
    with tempfile.TemporaryDirectory() as cache:
        for i in [*dict.fromkeys(talk), *rest[:others]]:
            if time.time() > end: break
            try:
                s = get(cache, i); ids = [(i, s)]; h = versions(s).get('hi')
                if h and h not in looked: ids.append((h, get(cache, h)))
            except Exception as e: print('skipped', i, e); continue
            for n, s in ids:
                looked.add(n); r = passage(n, s)
                if r and key(r[1]) not in seen: seen.add(key(r[1])); lib[r[0]].append(r[1]); added[r[0]] += 1
    print('added', added)
    if any(added.values()): write(out, {l: sorted(v, key=lambda x: x['id'])[-MOST:] for l, v in lib.items()})
    with open(done, 'w') as o: json.dump(sorted(looked)[-6000:], o); o.write('\n')

if __name__ == '__main__':
    if sys.argv[1] == 'fetch': fetch(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 240)
    elif sys.argv[1] == 'speeches': speeches(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 240)
    elif sys.argv[1] == 'update': update(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 900, int(sys.argv[4]) if len(sys.argv) > 4 else 80)
    else: build(sys.argv[2], sys.argv[3])
