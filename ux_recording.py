"""Allowlisted cockpit telemetry; no cookies, raw keystrokes or audio uploads."""
import math
import re

KINDS={'interaction','change','gesture','panel','media','visibility','connection','request','error'}


def number(value,limit=100000.):
    return round(float(value),3) if type(value) in (int,float) and math.isfinite(value) and abs(value)<=limit else None


def driving_context(bridge):
    sc=bridge.scenario
    if not sc:return {}
    state=bridge.state;study=getattr(sc,'study',None)
    result=dict(profile=bridge.profile,mode=bridge.command.get('mode'),phase=state.get('phase'),
        elapsed_s=number(sc.elapsed),speed_kph=number(state.get('speed_kph')),
        gap_m=number(getattr(sc,'gap',None)),desired_gap_m=number(getattr(sc,'desired_gap',None)),
        lane_error_m=number(state.get('lane_error_m')),onset=bool(sc.onset),completed=bool(sc.completed),
        collisions=getattr(sc,'collision_count',0),action=getattr(study,'action',None),request_phase=getattr(study,'phase','idle'))
    nav=getattr(getattr(bridge,'navigation',None),'state_cache',None) or {}
    result['map']=state.get('map')
    vehicles=getattr(bridge,'vehicles',[])
    if vehicles:
        result['steering_command']=number(vehicles[0].get('steer'))
        result['acceleration_command']=number(vehicles[0].get('acc'))
    result['actors']=clean_actors(nav.get('actors',[]))
    result['actor_frame']=nav.get('frame')
    result['source']='cached simulator state; receipt time, not gaze or perception'
    return result


def clean_actors(values):
    if not isinstance(values,list):return []
    result=[]
    for a in values[:32]:
        if not isinstance(a,dict):continue
        item={k:a[k] for k in ('kind','role','vehicle_type') if a.get(k) in ('vehicle','pedestrian','obstacle','lead','context','car','large')}
        for k in ('forward_m','right_m','yaw_deg','speed_kmh','length_m','width_m'):
            if number(a.get(k)) is not None:item[k]=number(a[k])
        result.append(item)
    return result


def clean_event(row):
    if not isinstance(row,dict) or row.get('kind') not in KINDS:raise ValueError('Invalid UX event')
    ident=row.get('event_id')
    if not isinstance(ident,str) or not re.fullmatch(r'[a-zA-Z0-9-]{8,80}',ident):raise ValueError('Invalid UX event ID')
    result={'kind':row['kind'],'event_id':ident}
    for k in ('control','label','operation','panel','surface','language','value'):
        if k not in row:continue
        value=row[k]
        if k=='value' and type(value) is bool:result[k]=value;continue
        if k=='value' and number(value) is not None:result[k]=number(value);continue
        if not isinstance(value,str):continue
        result[k]=''.join(c for c in value if ord(c)>=32)[:120]
    for k in ('client_ms','client_elapsed_s','sequence','duration_ms','status','delta_x','delta_y'):
        n=number(row.get(k),1e12)
        if n is not None:result[k]=n
    state=row.get('ui_drive')
    if isinstance(state,dict):
        result['ui_drive']={k:number(state[k]) for k in ('elapsed_s','speed_kph','gap_m','lane_error_m') if number(state.get(k)) is not None}
        for k in ('mode','request_phase','action'):
            if isinstance(state.get(k),str):result['ui_drive'][k]=state[k][:40]
        result['ui_drive']['actors']=clean_actors(state.get('actors',[]))
    return ident,result


def capture_request(bridge, body):
    with bridge.lock:
        sc = bridge.scenario
        if sc and body.get('session_id') == sc.session:
            return capture(bridge, body)
        store = bridge.research
    # Retried records for a stopped/replaced trial can wait for SQLite without
    # preventing the current trial from receiving vehicle controls.
    return capture_late(store, body)


def capture_late(store, body):
    session = body.get('session_id'); rows = body.get('events')
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise ValueError('Invalid UX batch')
    cleaned = [clean_event(row) for row in rows]
    with store.db() as db:
        trial = db.execute('SELECT id FROM trials WHERE id=?', (session,)).fetchone()
    if not trial:
        raise ValueError('현재 주행에서 다시 기록해 주세요.')
    from research_store import utc
    import time
    for _, event in cleaned:
        drive = dict(event.get('ui_drive') or {})
        drive['source'] = 'late UX batch; frozen display state, not new scene'
        entry = (session, 'ux_'+event['kind'], event.get('client_elapsed_s', 0.),
                 {'ux': event, 'driving': drive}, None, (utc(), time.monotonic()))
        if store.event_worker is not None:
            store.event_queue.put_nowait(entry)
        else:
            store.event(*entry)
    # The existing unique event index also deduplicates retried late batches.
    return dict(accepted=True, recording=True, count=len(cleaned))


def capture(bridge,body):
    sc=bridge.scenario;session=body.get('session_id')
    rows=body.get('events')
    if not isinstance(rows,list) or not 1<=len(rows)<=20:raise ValueError('Invalid UX batch')
    cleaned=[clean_event(row) for row in rows]
    late=not sc or session!=sc.session
    if late:return capture_late(bridge.research,body)
    if not getattr(sc,'research_participant_id',None):return dict(accepted=True,recording=False,count=0)
    receipts=getattr(bridge,'ux_receipts',None)
    if receipts is None:bridge.ux_receipts=receipts={}
    seen=receipts.setdefault(session,set());count=0
    for ident,event in cleaned:
        if ident in seen:continue
        sc.log('ux_'+event['kind'],ux=event)
        seen.add(ident);count+=1
    return dict(accepted=True,recording=True,count=count)
