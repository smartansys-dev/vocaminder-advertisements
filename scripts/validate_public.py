"""Independent public feed gate; no private repository or credentials needed."""
import json, re, sys, subprocess, math
from pathlib import Path
from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import urlsplit
FIELDS='id enabled adType priority advertiser advertiserId category subcategory image logo actionUrl phone whatsapp startDate endDate'.split()
NESTED={'contact':'website instagram whatsapp phone facebook youtube email','location':'address city district state country postalCode latitude longitude localAddress localCity localState mapsUrl','event':'date day endDate startTime endTime zone startDateTime endDateTime ticketUrl freeEntry','pricing':'amount originalPrice currency unit advance negotiable discountPercent','property':'propertyType bedrooms bathrooms areaSqFt furnishing','businessHours':'days localDays openTime closeTime zone','categoryDetails':'en ta','verification':'isVerified verifiedDate'}
PREFIX='https://raw.githubusercontent.com/smartansys-dev/vocaminder-advertisements/main/'

# One-time transition, pinned to the audited legacy combined records.
LEGACY_DIGEST = '98cac7da71594ab4c8f3951f3e1c15ee9fba182609658514de3ef78189ec6cda'
def legacy_snapshot(rows):
    import hashlib
    data=sorted(rows,key=lambda x:(x[0],x[1]['id']))
    return len(data)==86 and all(a.get('verification',{}).get('isVerified') is not True for _,a in data) and hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()==LEGACY_DIGEST

def require(ok,msg):
    if not ok: raise ValueError(msg)
def unique(pairs):
    d={}
    for k,v in pairs:
        require(k not in d,'Duplicate JSON key'); d[k]=v
    return d
def read(p):
    require(p.is_file() and not p.is_symlink(),'Missing or unsafe file: '+p.name)
    return json.loads(p.read_text(encoding='utf-8'),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid number')))
def district_scopes():
    # Read only the catalog shipped with this trusted validator, never a
    # proposed publication's reference. Retain the legacy TN list in the
    # already allowlisted reference file so this maintenance PR can pass the
    # previous trusted-base router.
    doc = read(Path(__file__).parent/'reference/districts.json')
    require(type(doc['schemaVersion']) is int and doc['schemaVersion']==1
            and doc['countryId']=='india', 'invalid India location catalog')
    states = doc['districtsByState']
    require(type(states) is dict and bool(states), 'missing state catalog')
    scopes = set()
    def slug(value):
        return isinstance(value, str) and len(value)<=80 and re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',value)
    for state,districts in states.items():
        require(slug(state) and type(districts) is list and bool(districts),'invalid state catalog')
        seen=set()
        for district in districts:
            require(slug(district) and district not in seen,'invalid/duplicate district ID')
            seen.add(district)
            scopes.add(f'india/{state}/{district}')
    legacy={'india/tamil-nadu/'+row['id'] for row in doc['districts']}
    require(doc['stateId']=='tamil-nadu' and legacy<=scopes,'legacy district missing from India catalog')
    return scopes

def publication_scopes():
    return {'general','online'} | district_scopes()

def keys(d,allowed):
    require(type(d) is dict,'Expected JSON object')
    require(set(d)<=set(allowed),'Unexpected public fields: '+', '.join(sorted(set(d)-set(allowed))))
def scalar(d):
    require(all(type(v) in (str,int,float,bool) and (type(v) is not float or math.isfinite(v)) for v in d.values()),'Invalid scalar')
def text(v): return isinstance(v,str) and bool(v.strip())
def day(v):
    require(isinstance(v,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',v),'Invalid date'); return date.fromisoformat(v)
def https(v):
    u=urlsplit(v); require(u.scheme=='https' and u.hostname and not u.username and not u.password and not any(c.isspace() for c in v),'invalid HTTPS URL')

def clock(v):
    require(isinstance(v,str) and re.fullmatch(r'(?:0?[1-9]|1[0-2])(?::[0-5][0-9])?\s*(?:AM|PM)',v,re.I),'invalid event/business time')

PUBLIC_OPTIONAL = {
    '': 'subcategory image logo actionUrl phone whatsapp',
    'contact': 'website instagram whatsapp phone facebook youtube email',
    'location': 'address city district state country postalCode latitude longitude localAddress localCity localState mapsUrl',
    'event': 'date day endDate startTime endTime zone startDateTime endDateTime ticketUrl freeEntry',
    'pricing': 'amount originalPrice currency unit advance negotiable discountPercent',
    'property': 'propertyType bedrooms bathrooms areaSqFt furnishing',
    'businessHours': 'days localDays openTime closeTime zone',
    'categoryDetails': 'en ta',
}
NUMERIC = {'location.latitude','location.longitude','pricing.amount','pricing.originalPrice','pricing.advance','pricing.discountPercent','property.bedrooms','property.bathrooms','property.areaSqFt'}
FLAGS = {'event.freeEntry','pricing.negotiable'}
URLS = {'actionUrl','location.mapsUrl','event.ticketUrl'}

def optional_public_fields(a):
    for section, fields in PUBLIC_OPTIONAL.items():
        obj = a.get(section,{}) if section else a
        require(isinstance(obj,dict), f'{section} must be an object')
        for key in fields.split():
            v=obj.get(key)
            if v is None: continue
            name=f'{section}.{key}' if section else key
            if name in NUMERIC:
                require(type(v) in (int,float) and math.isfinite(v), f'invalid {name}: finite number required')
                if name == 'location.latitude': require(-90<=v<=90,f'invalid {name}')
                if name == 'location.longitude': require(-180<=v<=180,f'invalid {name}')
            elif name in FLAGS: require(type(v) is bool,f'invalid {name}: boolean required')
            else:
                require(text(v),f'invalid {name}: nonempty text required')
                if name in URLS: https(v)
                if name in ('phone','whatsapp'): require(re.fullmatch(r'\+[1-9]\d{7,14}',v),f'invalid {name}')
    for lang in ('en','ta'):
        v=a['content'][lang].get('buttonText')
        require(v is None or text(v),f'invalid content.{lang}.buttonText')


IST=timezone(timedelta(hours=5,minutes=30))
def ad(a,cats,now=None):
    now=now or datetime.now(IST)
    today=now.astimezone(IST).date()
    keys(a,FIELDS+list(NESTED)+['content']); scalar({k:v for k,v in a.items() if k in FIELDS})
    require(isinstance(a['id'],str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',a['id']),'Invalid advertisement ID')
    require(not a['id'].upper().startswith('QA-'),'QA advertisement prohibited')
    require(a['enabled'] is True and a['category'] in cats,'Disabled ad or category')
    require(a['adType'] in ('native','banner') and type(a['priority']) is int and a['priority']>=0,'Invalid type/priority')
    require(text(a['advertiser']) and text(a['advertiserId']),'Missing advertiser')
    require(day(a['startDate'])<=day(a['endDate']),'Invalid campaign dates')
    require(day(a['startDate'])<=today<=day(a['endDate']),'Inactive campaign')
    keys(a['content'],['en','ta'])
    for lang in ('en','ta'):
        c=a['content'][lang]; keys(c,['title','description','buttonText']); scalar(c); require(text(c['title']) and text(c['description']),'Missing content')
    for k,fields in NESTED.items():
        if k in a: keys(a[k],fields.split()); scalar(a[k])
    optional_public_fields(a)
    for k,v in a.get('contact',{}).items():
        if k in ('phone','whatsapp'): require(re.fullmatch(r'\+[1-9]\d{7,14}',v),'Invalid contact.'+k)
        elif k=='email': require(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v),'Invalid contact.email')
        else: https(v)
    for k in NUMERIC-{'location.latitude','location.longitude'}:
        section,key=k.split('.'); value=a.get(section,{}).get(key)
        if value is not None: require(value>=0 and (key!='discountPercent' or value<=100),'Invalid '+k)
    e=a.get('event')
    if e:
        if 'date' in e:
            last=day(e.get('endDate',e['date'])); require(day(e['date'])<=last,'Invalid event dates')
            for k in ('startTime','endTime'):
                if k in e: clock(e[k])
            if 'endTime' in e:
                raw=e['endTime'].replace(' ','').upper(); end=datetime.combine(last,datetime.strptime(raw,'%I:%M%p' if ':' in raw else '%I%p').time(),IST)
            else: end=datetime.combine(last+timedelta(days=1),time.min,IST)
            require(now<end,'Completed event')
        else:
            start=datetime.fromisoformat(e['startDateTime']); require(start.tzinfo is not None,'Event offset required')
            if 'endDateTime' in e:
                end=datetime.fromisoformat(e['endDateTime']); require(end.tzinfo is not None and end>=start and now<end,'Completed or invalid event')
    for k in ('openTime','closeTime'):
        if k in a.get('businessHours',{}): clock(a['businessHours'][k])
    v=a['verification']; require(v['isVerified'] is True and datetime.fromisoformat(v['verifiedDate']).tzinfo is not None,'Verification required')
    for k in ('image','logo','actionUrl'):
        if k in a:
            s=a[k]; require(text(s),'Invalid URL/path')
            if '://' in s or k=='actionUrl':
                u=urlsplit(s); require(u.scheme=='https' and u.hostname and not u.username and not u.password and not any(c.isspace() for c in s),'Invalid HTTPS URL')
            else: require(all(re.fullmatch(r'[A-Za-z0-9_.-]+',p) and p not in ('.','..') for p in s.split('/')),'Unsafe relative path')
def feed(p,category=None):
    d=read(p); keys(d,['schemaVersion','enabled','advertisements']+(['categoryId'] if category else [])); require(type(d['schemaVersion']) is int and d['schemaVersion']==1 and type(d['enabled']) is bool and type(d['advertisements']) is list,'Invalid feed')
    if category: require(d['categoryId']==category,'Category mismatch')
    return d['advertisements']
def validate(base,head,changed,now=None):
    scopes=sorted(publication_scopes())
    cats={c['id'] for c in read(base/'categories.json')['categories'] if c['enabled'] is True}
    allowed={s+'/'+f for s in scopes for f in ['advertisements.json','index.json']+['categories/'+c+'.json' for c in cats]}
    require(bool(changed) and set(changed)<=allowed,'Unauthorized file changes: '+', '.join(sorted(set(changed)-allowed)))
    errors=[]
    def report(scope, exc, record=None):
        ident=record.get('id','<missing>') if isinstance(record,dict) else '<unknown>'
        reason=f'Missing mandatory field: {exc.args[0]}' if isinstance(exc,KeyError) else str(exc)
        errors.append(f'{scope} | advertisement {ident}: {reason}' if record is not None else f'{scope}: {reason}')
    old=set(); old_rows=[]; new=set(); total=0
    for s in scopes:
        p=base/s/'advertisements.json'
        if p.exists():
            for a in feed(p): old.add((s,a['id'])); old_rows.append([s,a])
        p=head/s/'advertisements.json'
        if not p.exists():
            if (head/s/'index.json').exists() or any((head/s/'categories').glob('*.json')): report(s,ValueError('Orphan derived feed'))
            if (base/s/'advertisements.json').exists(): report(s,ValueError('Combined feed deletion blocked'))
            continue
        try:
            rows=feed(p)
        except (ValueError,KeyError,TypeError,OSError) as e:
            report(s,e); continue
        groups={}
        for a in rows:
            try:
                ad(a,cats,now); require(a['id'] not in new,'Duplicate advertisement ID'); new.add(a['id']); total+=1; groups.setdefault(a['category'],[]).append(a)
            except (ValueError,KeyError,TypeError,OSError) as e:
                report(s,e,a)
        if sum(map(len,groups.values())) != len(rows):
            continue  # avoid misleading derived-feed errors for invalid records
        try:
            idx=read(head/s/'index.json'); keys(idx,['schemaVersion','enabled','updatedAt','categories']); require(idx['schemaVersion']==1 and type(idx['enabled']) is bool and datetime.fromisoformat(idx['updatedAt']).tzinfo is not None,'Invalid index')
            require(idx['enabled']==read(p)['enabled'],'Index enabled mismatch')
            expected=[{'id':c,'file':'categories/'+c+'.json','count':len(v)} for c,v in sorted(groups.items())]; require(idx['categories']==expected,'Index mismatch')
            actual={f.name for f in (head/s/'categories').glob('*.json')}; require(actual=={c+'.json' for c in groups},'Category files mismatch')
            for c,rows in groups.items():
                expected=[]
                for a in rows:
                    b=dict(a)
                    for k in ('image','logo'):
                        if k in b and '://' not in b[k]: b[k]=PREFIX+s+'/'+b[k]
                    expected.append(b)
                require(read(head/s/'categories'/f'{c}.json')['enabled']==read(p)['enabled'],'Category enabled mismatch')
                require(feed(head/s/'categories'/f'{c}.json',c)==expected,'Category feed content mismatch')
        except (ValueError,KeyError,TypeError,OSError) as e:
            report(s,e)
    if errors:
        raise ValueError(f'{len(errors)} validation error(s):\n'+'\n'.join(errors[:100])+(f'\n... {len(errors)-100} more' if len(errors)>100 else ''))
    if total==0 and legacy_snapshot(old_rows):
        require(all((head/s/'advertisements.json').exists() for s,_ in old),'Legacy combined feed missing')
        print('Pinned legacy withdrawal: manual review required'); return
    from expiry import expired
    now=now or datetime.now(IST)
    removed=[(s,a) for s,a in old_rows if not any(b['id']==a['id'] for b in feed(head/s/'advertisements.json'))]
    require(all(expired(a,now) for s,a in removed),'Advertisement removal blocked: active record')
    # One-time, additive bootstrap only; no other changed paths or records.
    bootstrap = (set(changed)=={'online/advertisements.json','online/index.json'}
                 and not (base/'online').exists() and not old_rows
                 and total==0 and read(head/'online/advertisements.json')['enabled'] is True
                 and not any((head/'online/categories').glob('*.json')))
    require(total>0 or bool(removed) or bootstrap,'Empty publication')
    require(not any(a['id'] in new for s,a in removed),'Scope move blocked')
    print(f'Public validation passed: {total} records')
if __name__=='__main__':
    base,head=map(Path,sys.argv[1:3]); changed=subprocess.check_output(['git','diff','--name-only','-z','HEAD',sys.argv[3]],cwd=base).decode().split('\0')[:-1]
    try: validate(base,head,changed)
    except (ValueError,KeyError,TypeError,OSError) as e: print('Public validation failed:',e,file=sys.stderr); sys.exit(1)
