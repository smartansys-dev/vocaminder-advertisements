"""Independent public feed gate; no private repository or credentials needed."""
import json, re, sys, subprocess, math
from pathlib import Path
from datetime import date, datetime
from urllib.parse import urlsplit
FIELDS='id enabled adType priority advertiser advertiserId category subcategory image logo actionUrl phone whatsapp startDate endDate'.split()
NESTED={'contact':'website instagram whatsapp phone facebook youtube email','location':'address city district state country postalCode latitude longitude localAddress localCity localState mapsUrl','event':'date day endDate startTime endTime zone startDateTime endDateTime ticketUrl freeEntry','pricing':'amount originalPrice currency unit advance negotiable discountPercent','property':'propertyType bedrooms bathrooms areaSqFt furnishing','businessHours':'days localDays openTime closeTime zone','categoryDetails':'en ta','verification':'isVerified verifiedDate'}
PREFIX='https://raw.githubusercontent.com/smartansys-dev/vocaminder-advertisements/main/'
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
def keys(d,allowed):
    require(type(d) is dict,'Expected JSON object')
    require(set(d)<=set(allowed),'Unexpected public fields: '+', '.join(sorted(set(d)-set(allowed))))
def scalar(d):
    require(all(type(v) in (str,int,float,bool) and (type(v) is not float or math.isfinite(v)) for v in d.values()),'Invalid scalar')
def text(v): return isinstance(v,str) and bool(v.strip())
def day(v):
    require(isinstance(v,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',v),'Invalid date'); return date.fromisoformat(v)
def ad(a,cats):
    keys(a,FIELDS+list(NESTED)+['content']); scalar({k:v for k,v in a.items() if k in FIELDS})
    require(isinstance(a['id'],str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}',a['id']),'Invalid advertisement ID')
    require(not a['id'].upper().startswith('QA-'),'QA advertisement prohibited')
    require(a['enabled'] is True and a['category'] in cats,'Disabled ad or category')
    require(a['adType'] in ('native','banner') and type(a['priority']) is int and a['priority']>=0,'Invalid type/priority')
    require(text(a['advertiser']) and text(a['advertiserId']),'Missing advertiser')
    require(day(a['startDate'])<=day(a['endDate']),'Invalid campaign dates')
    keys(a['content'],['en','ta'])
    for lang in ('en','ta'):
        c=a['content'][lang]; keys(c,['title','description','buttonText']); scalar(c); require(text(c['title']) and text(c['description']),'Missing content')
    for k,fields in NESTED.items():
        if k in a: keys(a[k],fields.split()); scalar(a[k])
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
def validate(base,head,changed):
    districts=read(Path(__file__).parent/'reference/districts.json')['districts']; scopes=['general']+['india/tamil-nadu/'+d['id'] for d in districts]
    cats={c['id'] for c in read(base/'categories.json')['categories'] if c['enabled'] is True}
    allowed={s+'/'+f for s in scopes for f in ['advertisements.json','index.json']+['categories/'+c+'.json' for c in cats]}
    require(bool(changed) and set(changed)<=allowed,'Unauthorized file changes: '+', '.join(sorted(set(changed)-allowed)))
    errors=[]
    def report(scope, exc, record=None):
        ident=record.get('id','<missing>') if isinstance(record,dict) else '<unknown>'
        reason=f'Missing mandatory field: {exc.args[0]}' if isinstance(exc,KeyError) else str(exc)
        errors.append(f'{scope} | advertisement {ident}: {reason}' if record is not None else f'{scope}: {reason}')
    old=set(); new=set(); total=0
    for s in scopes:
        p=base/s/'advertisements.json'
        if p.exists():
            for a in feed(p): old.add((s,a['id']))
        p=head/s/'advertisements.json'
        if not p.exists(): continue
        try:
            rows=feed(p)
        except (ValueError,KeyError,TypeError,OSError) as e:
            report(s,e); continue
        groups={}
        for a in rows:
            try:
                ad(a,cats); require(a['id'] not in new,'Duplicate advertisement ID'); new.add(a['id']); total+=1; groups.setdefault(a['category'],[]).append(a)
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
                require(feed(head/s/'categories'/f'{c}.json',c)==expected,'Category feed content mismatch')
        except (ValueError,KeyError,TypeError,OSError) as e:
            report(s,e)
    if errors:
        raise ValueError(f'{len(errors)} validation error(s):\n'+'\n'.join(errors[:100])+(f'\n... {len(errors)-100} more' if len(errors)>100 else ''))
    require(total>0,'Empty publication'); require(all((head/s/'advertisements.json').exists() and any(a['id']==i for a in feed(head/s/'advertisements.json')) for s,i in old),'Advertisement removal blocked')
    print(f'Public validation passed: {total} records')
if __name__=='__main__':
    base,head=map(Path,sys.argv[1:3]); changed=subprocess.check_output(['git','diff','--name-only','-z','HEAD',sys.argv[3]],cwd=base).decode().split('\0')[:-1]
    try: validate(base,head,changed)
    except (ValueError,KeyError,TypeError,OSError) as e: print('Public validation failed:',e,file=sys.stderr); sys.exit(1)
