from datetime import datetime, time, timedelta, timezone
IST=timezone(timedelta(hours=5,minutes=30))
def expired(a, now):
    from datetime import date
    if now.astimezone(IST).date()>date.fromisoformat(a['endDate']): return True
    e=a.get('event') or {}
    if e.get('date'):
        last=date.fromisoformat(e.get('endDate') or e['date'])
        raw=e.get('endTime')
        if raw:
            raw=raw.replace(' ','').upper()
            end=datetime.combine(last,datetime.strptime(raw,'%I:%M%p' if ':' in raw else '%I%p').time(),IST)
        else: end=datetime.combine(last+timedelta(days=1),time.min,IST)
        return now>=end
    if e.get('endDateTime'):
        end=datetime.fromisoformat(e['endDateTime'])
        if end.tzinfo is None: raise ValueError('Missing event offset')
        return now>=end
    return False
