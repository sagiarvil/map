"""Pinned public organization directories, no person-level records. Python 3.11+."""
import csv,gzip,hashlib,io,json,os,re,urllib.request,zipfile,unicodedata,collections
from pathlib import Path
from urllib.parse import urlsplit
D=Path(__file__).resolve().parent
H=D.parent/'hosting'
C=Path(os.environ.get('SOURCE_CACHE',D.parent/'tmp'/'ghdata'))
C.mkdir(parents=True,exist_ok=True)
def raw(i,a):
    p=C/str(i)
    if not p.exists():
        with urllib.request.urlopen(a['url'],timeout=120) as r:
            b=r.read(a['length']+1)
    else: b=p.read_bytes()
    if len(b)!=a['length'] or hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest()!=a['git_blob']:
        raise ValueError('Git blob differs from sources.json, aborting: '+str(i))
    if not p.exists(): p.write_bytes(b)
    return p
def clean(v):return ' '.join(str(v or '').split()).strip()
def url(v):
    u=clean(v).split('; ')[0]
    try:
        o=urlsplit(u)
        return u if o.scheme in ('https','http') and o.hostname and not o.username and not o.password else ''
    except ValueError:return ''
def key(v):return re.sub('[^a-z0-9]','',unicodedata.normalize('NFKD',v.lower().replace('ı','i')))
def main():
    ps=[raw(i,a) for i,a in enumerate(json.loads((D/'sources.json').read_text()))]
    rows=[];keys=set()
    def add(source,code,name,sector,country,city,category,site='',details='',geo=''):
        values=list(map(clean,[source,code,name,sector,country,city,category,url(site),details,geo]))
        if not name or not country or (source,code) in keys: raise ValueError(values)
        keys.add((source,code));rows.append(values)
    def load(i):
        with open(ps[i],encoding='utf-8-sig',newline='') as f:yield from csv.DictReader(f)
    trcity={'Istanbul':'İstanbul','Izmir':'İzmir','Diyarbakir':'Diyarbakır','Bodrum':'Muğla','Izmit':'Kocaeli','Antakya':'Hatay','Ankara Province':'Ankara','Konya Province':'Konya','Adana Province':'Adana','Kayseri Province':'Kayseri','İzmit':'Kocaeli','Afyonkarahisar Province':'Afyonkarahisar','Urfa':'Şanlıurfa','Adapazarı':'Sakarya','Trabzon Province':'Trabzon','Istanbul Province':'İstanbul'}
    for r in load(0):
        a=r['province'];n=r['name']
        stable=hashlib.sha256((n+'|'+a+'|'+r['district']+'|'+r['address']).encode()).hexdigest()[:18]
        add('TR',stable,n,'dent' if 'dental' in r['type_en'] else 'health','TR',a,r['type'],'',' • '.join(x for x in [r['district'],r['address']] if x))
    names='China|Vietnam|South Korea|Saudi Arabia|Pakistan|Jordan|United Arab Emirates|Malaysia|Cambodia|Uzbekistan|Qatar|Japan|Oman|Türkiye|Bahrain|Laos|Mongolia|Israel|Bangladesh|Sri Lanka|Myanmar|Taiwan|Indonesia|Nepal|Kazakhstan|Maldives|Thailand|Hong Kong|Kuwait|Lebanon|Bhutan|Philippines|Singapore|India'
    cc=dict(zip(names.split('|'),'CN VN KR SA PK JO AE MY KH UZ QA JP OM TR BH LA MN IL BD LK MM TW ID NP KZ MV TH HK KW LB BT PH SG IN'.split(),strict=True))
    for r in load(1):
        if r['status']!='open': continue
        city=trcity.get(r['city'],r['city']) if r['country']=='Türkiye' else r['city']
        add('ET',r['id'],r['name_en'] or r['name_zh'],'hotel',cc[r['country']],city,r['star_rating']+' yıldız • '+r['brand_group'],r['website'],r['address_en'] or r['name_zh'])
    venue={'商场':('mall','AVM'),'展览馆/会展中心':('venue','Fuar ve kongre merkezi'),'会展中心':('venue','Kongre merkezi'),'会议中心':('venue','Toplantı merkezi'),'体育馆':('sport','Spor tesisi'),'体育场馆':('sport','Spor tesisi'),'体育场':('sport','Stadyum')}
    for r in load(2):
        if r['status']=='closed' or r['sub_type'] not in venue: continue
        sec,typ=venue[r['sub_type']]
        add('EV',r['master_id'],r['name_en'] or r['name_zh'],sec,'CN',r['city'],typ+(' · durum teyitsiz' if r['status']!='open' else ''),r['source_url'],r['address'])
    for r in load(3):
        if r['type'] in ('large_airport','medium_airport') and r['scheduled_service']=='yes':
            add('OA',r['ident'],r['name'],'airport',r['iso_country'],r['municipality'],'Tarifeli havalimanı • '+(r['iata_code'] or r['ident']),r['home_link'],'İşletmeci ve lounge ihalesini doğrulayın.',r['latitude_deg']+','+r['longitude_deg'])
    rules=[('pharma',r'pharma|farma(c|s|z)|pharmaceut|biotherapeutics|biopharm|ilaç|ilac san|biologics|therapeutics|vaccine|biotech|drug development|drug discovery'),
           ('med',r'medical device|medtech|medikal|dental|diagnostics|medtronic|medical systems|laboratory equipment|medical technology|medical technologies|medical instruments|medical equipment|orthop(ae|e)dics|biomedical|medizintechnik|surgical systems'),
           ('auto',r'automotive|automobil|otomotiv|motor company|motor corporation|volkswagen|mercedes-benz|renault|stellantis|motors corporation'),
           ('airline',r'airlines|airways|air lines|havayolları|airports group'),
           ('factory',r'industrial automation|industrial machinery|maschinenbau|kimya|chemicals|aerospace|savunma|industrial systems|mechatronics|robotics|packaging|automatisation|automation systems'),
           ('energy',r'petroleum|petrol ofisi|petrol tic|filling station|fuel retail'),
           ('interior',r'interior design|architekten|architects|architecture studio|mimarlık'),
           ('beauty',r'cosmetics|cosmétique|kozmetik|beauty products|fragrances|cosméticos'),
           ('tech',r'\bsoftware\b|\byazılım\b|semiconductor|microelectronics|telecommunications|information technology|sistemas informaticos')]
    rxc=[(i,re.compile(expr,re.I)) for i,expr in rules]
    archive=zipfile.ZipFile(ps[4]); csv.field_size_limit(10**7)
    with archive.open(next(k for k in archive.namelist() if k.endswith('.csv'))) as f:
        for r in csv.DictReader(io.TextIOWrapper(f,'utf-8-sig')):
            if r['status']!='active':continue
            typ=r['types'].split('; ');n=r['names.types.ror_display'];iso=r['locations.geonames_details.country_code'].split('; ')[0];city=r['locations.geonames_details.name'].split('; ')[0]
            if not iso or not n:continue
            if iso=='TR':city=trcity.get(city,city)
            if 'healthcare' in typ:sec='dent' if re.search(r'dental|dentistry|diş hast|zahnklinik',n,re.I) else 'health';cat='Sağlık kuruluşu'
            elif 'company' in typ:
                sec=next((k for k,rx in rxc if rx.search(n)),None)
                if not sec:continue
                cat='Şirket · ad eşleşmesi'
            elif 'education' in typ and re.search('univer|universit|hochschule|üniversite|polytechni|teknik enstitüsü|institute of technology',n,re.I):
                sec='campus';cat='Üniversite / yükseköğretim'
            else:continue
            add('ROR',r['id'].split('/')[-1],n,sec,iso,city,cat,r['links.type.website'],r['locations.geonames_details.country_subdivision_name'].split('; ')[0])
    assert sum(1 for r in rows if r[0]=='TR')==680
    assert len({r[5] for r in rows if r[0]=='TR'})==55
    def pack(x):return gzip.compress(json.dumps(x,ensure_ascii=False,separators=(',',':')).encode(),compresslevel=8,mtime=0)
    meta=[]
    def write(batch):
        blob=pack(batch)
        if len(blob)>420000:
            m=len(batch)//2;write(batch[:m]);write(batch[m:]);return
        digest=hashlib.sha256(blob).hexdigest()
        name='satis-'+digest[:12]+'.json.gz'
        (H/name).write_bytes(blob)
        meta.append([name,digest,len(batch),len(blob)])
    write(rows)
    (D/'manifest.json').write_text(json.dumps(meta,indent=1)+'\n')
    print(len(rows),len(set(x[4] for x in rows)),len(meta),sum(m[-1] for m in meta),collections.Counter(x[0] for x in rows),collections.Counter(x[3] for x in rows))
    print('TR',len([x for x in rows if x[4]=='TR']),collections.Counter(x[3] for x in rows if x[4]=='TR'))
if __name__=='__main__': main()
