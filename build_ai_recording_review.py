"""Build a private, portable review from actual successful recording results."""
import argparse,hashlib,json,shutil,uuid,zipfile
from pathlib import Path

ORDER=[(p,a) for p,actions in [('congestion',['horn','widen','merge','notify','maintain']),('night',['horn','widen','pass','notify','maintain'])] for a in actions]
LABELS={'horn':'경적 한 번 울려 줘','widen':'앞차와 거리 넓히기','merge':'왼쪽 1차로로 진입하기','pass':'안전할 때 앞질러 가기','notify':'상황이 바뀌면 알려 줘','maintain':'그냥 둘게요'}
DESCRIPTIONS={'horn':'한 번 재생한 뒤 추가 관찰 없이 회차 종료.','widen':'안내 후 감속해 간격을 확보하고, 결과를 관찰한 뒤 정차.','merge':'안전한 틈을 기다린 뒤 왼쪽으로 이동. 대기와 이동 상태를 구분해 표시.','pass':'안전한 틈을 기다린 뒤 왼쪽으로 이동해 앞차를 지나감.','notify':'감시를 시작하고 실제 조건을 충족하면 재알림. 변화가 없으면 최대 5분 유지.','maintain':'현재 주행을 계속 유지. 최대 5분 뒤 회차 종료.'}
STAGES={'ready':'출발 준비','departure':'출발','situation':'상황 알림','explanation_opened':'설명·선택지 열기','choice_clicked':'대응 버튼 클릭','completed':'회차 종료'}
PHASES={'queued':'안내·실행 대기','applying':'대응 적용 중','observing':'결과 관찰','stopping':'정차 중','complete':'완료'}

def write(path,text):
    if path.exists():shutil.copy2(path,path.with_name(path.name+'.'+uuid.uuid4().hex[:8]+'.backup'))
    path.write_text(text,encoding='utf-8')

def collect(root):
    rows={}
    for p in sorted(root.glob('*/result.json'),key=lambda p:p.stat().st_mtime):
        r=json.loads(p.read_text(encoding='utf-8'));key=(r.get('profile'),r.get('action'))
        if key not in ORDER or not r.get('complete') or r.get('errors'):continue
        if not all((p.parent/f).is_file() for f in ('navigation.mp4','road.mp4')):continue
        events=[]
        for e in r['events']:
            label=STAGES.get(e['kind'])
            if e['kind']=='state':
                label=('왼쪽 차로 이동 시작' if e.get('lane_started') and e.get('phase')=='applying' else '변화 감지·재알림' if e.get('notified') else PHASES.get(e.get('phase')))
            if label and not any(x['label']==label for x in events):events.append(dict(label=label,at_s=round(e['at_s'],2)))
        effect=next(('stage-'+str(i+1) for i,e in enumerate(r['events']) if e['kind']=='state' and e.get('phase')=='observing'),None)
        if effect is None:effect=next(('stage-'+str(i+1) for i,e in enumerate(r['events']) if e['kind']=='state' and e.get('completed')),None)
        if not effect or not (p.parent/'stills'/(effect+'-navigation.png')).is_file():effect='05-ended'
        click=next((e['at_s'] for e in r['events'] if e['kind']=='choice_clicked'),None)
        final=r['final'];summary=final.get('outcome',{}).get('summary') or ('주행을 유지하고 5분 제한으로 종료했어요.' if final.get('completion_reason')=='duration_end' else final.get('feedback',''))
        rows[key]=dict(profile=r['profile'],action=r['action'],title=('S1 정체·초보운전' if r['profile']=='congestion' else 'S2 졸음운전')+' · '+LABELS[r['action']],description=DESCRIPTIONS[r['action']],folder=p.parent.name,result_still=effect,duration_s=round(r['duration_s'],1),clicked_at_s=round(click,2) if click is not None else None,events=events,summary=summary,collisions=final.get('collision_count'),audio_peak=r['peak_audio_rms'],source_frames=r['source_frames'],runtime_revision=r['runtime_revision'])
    return [rows[k] for k in ORDER if k in rows]

def build(root,require_complete=False,make_zip=False):
    root=root.resolve(strict=True);rows=collect(root);failures=len(list(root.glob('*/failure.json')))
    if require_complete and len(rows)!=len(ORDER):raise RuntimeError('Successful recordings incomplete: '+str(len(rows))+'/10')
    data=json.dumps(rows,ensure_ascii=False).replace('</',r'<\/')
    doc='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>홍익이 · 대응별 내비·주행 기록</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f4f6fa;color:#172033;font-family:Pretendard,"Segoe UI",Arial,sans-serif;line-height:1.55}header{padding:34px max(24px,calc((100vw - 1440px)/2));background:white;border-bottom:1px solid #dfe5ef}h1{margin:8px 0;font-size:30px;letter-spacing:-.04em}h2{font-size:22px;margin:0 0 10px}p{margin:8px 0;color:#59677d}.pill{display:inline-block;border-radius:30px;padding:5px 12px;background:#eaf0ff;color:#3266d3;font-size:13px;font-weight:700}main{max-width:1488px;padding:24px;margin:auto}.layout{display:grid;grid-template-columns:280px 1fr;gap:24px}nav{display:flex;flex-direction:column;gap:8px}button{font:inherit;cursor:pointer}.case{background:white;border:1px solid #e1e6ef;border-radius:14px;padding:15px;text-align:left;color:#25344e}.case[aria-current=true]{border-color:#3e6ae1;background:#edf3ff;box-shadow:0 0 0 1px #3e6ae1}.case strong{display:block;font-size:15px}.case small{display:block;color:#6e7c91;margin-top:5px}.panel{background:white;border-radius:20px;padding:24px;border:1px solid #e1e6ef}.players{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:16px;align-items:start}video{width:100%;background:#161c28;border-radius:12px;display:block}figure{margin:0}figcaption{font-size:13px;font-weight:700;margin:0 0 8px;color:#64738a}.controls{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:18px 0}.primary,.jump{border:0;border-radius:10px;padding:10px 15px;background:#edf2ff;color:#3266d3;font-weight:650}.primary{background:#3e6ae1;color:white}.result{background:#f3f6fb;border-radius:12px;padding:15px;margin:16px 0}dl{display:flex;flex-wrap:wrap;gap:10px 26px;font-size:13px}dt{color:#748097}dd{margin:0;font-weight:700}.stills{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:16px 0}.stills img{width:100%;border:1px solid #e1e6ef;border-radius:10px}.stills small{font-size:12px;color:#64738a}details{margin-top:22px;border-top:1px solid #e1e6ef;padding-top:18px}a{color:#3266d3}#empty{padding:40px}#stamp{font-variant-numeric:tabular-nums}.note{font-size:13px}.links{display:flex;gap:16px;flex-wrap:wrap}@media(max-width:1050px){.layout{grid-template-columns:1fr}nav{display:grid;grid-template-columns:repeat(2,1fr)}.players{grid-template-columns:1fr}.panel{padding:16px}.stills{grid-template-columns:repeat(2,1fr)}}</style>
<header><span class="pill">2026.12.02 · AI ON · 모션 OFF · 개발 재현</span><h1>홍익이의 대응과 실제 차량 반응</h1><p>각 선택을 누르는 장면, 내비 안내, 실제 CARLA 주행을 함께 확인합니다. <strong id="count"></strong></p><p class="note" id="attempts"></p><div class="links"><a href="#lab">연구실 Pull·실행 안내</a><a href="RECORDING-NOTES-KO.md">녹화 방식·확인 범위</a></div></header>
<main><div class="layout"><nav id="cases" aria-label="대응별 녹화"></nav><section class="panel" id="detail"><div id="empty">녹화 결과를 준비 중입니다.</div><div id="content" hidden><h2 id="title"></h2><p id="description"></p><div class="players"><figure><figcaption>실제 내비 화면 · 음성 포함</figcaption><video id="navigation" controls playsinline preload="metadata"></video></figure><figure><figcaption>같은 회차의 실제 CARLA 전방 카메라 · 무음</figcaption><video id="road" muted playsinline preload="metadata"></video><p class="note">내비를 재생하면 도로 영상도 같은 시간으로 맞춰 재생됩니다. 화면 캡처 도착 시각 기준이며 연구용 프레임 동기 계측은 아닙니다.</p></figure></div><div class="controls"><button class="primary" id="play">함께 재생</button><button class="jump" id="choice">버튼 누르는 시점</button><span id="stamp"></span></div><div class="controls" id="events"></div><div class="result"><strong>실제로 끝난 상태</strong><p id="summary"></p><dl id="metrics"></dl></div><div class="stills" id="stills"></div><div class="links"><a id="nav-file" download>내비 MP4</a><a id="road-file" download>주행 MP4</a></div><details><summary>무엇을 녹화했나요?</summary><p>참가자 없이 실제 앱에서 출발·홍익이 열기·선택 버튼을 조작했습니다. 모의 상태나 합성 차량 움직임을 사용하지 않았습니다. 음성·경적은 앱 재생 경로에서 디지털로 녹음했으며 마이크·물리 스피커 녹음은 아닙니다.</p><p>저장 프레임을 실제 도착 시간대로 배치하고 30fps 파일 안에서 반복합니다. 프레임 보간이나 시뮬레이션 시간 가속을 하지 않았습니다. 파일의 30fps는 실제 렌더링 성능을 뜻하지 않습니다. 별도의 화면·음성 캡처가 노트북 부하에 영향을 줄 수 있습니다.</p><p>이는 개발 동작 기록이며 참가자 연구 결과·아이패드 기기·물리 6축 장비의 검증 자료가 아닙니다.</p></details></div></section></div><section class="panel" id="lab" style="margin-top:24px"><h2>12월 3일 연구실에서 실행하기</h2><p>기존 엔진·Python·음성 캐시가 있는 <strong>실제 실행용 live 폴더</strong>를 기준으로 합니다. 최신 공유 브랜치는 <code>codex/portable-motion-20261111</code>입니다. main만 받으면 이번 실행 코드와 다를 수 있습니다.</p><p>공유 브랜치를 사용하고 현장 수정분이 없는 상태에서 앱을 닫은 뒤 아래 순서로 진행하세요.</p><pre style="padding:16px;background:#f3f6fb;border-radius:12px;overflow:auto">git status --short
git branch --show-current
git pull --ff-only origin codex/portable-motion-20261111
..&#92;python&#92;python.exe lab_preflight.py
.&#92;64_START_EXPERIMENT.bat</pre><p>64번 → S1/S2 AI ON 선택 → 내비에서 안전벨트 확인·출발. 아이패드는 같은 Wi-Fi에서 PC의 새 QR을 사용합니다.</p><p><strong>64번은 모션 OFF입니다.</strong> 기존 현장 WebSocket·6축 보정 코드가 별도로 수정됐다면 먼저 보존·병합해야 합니다. 물리 6축의 현장 검증은 이번 노트북 녹화에 포함되지 않았습니다.</p><p class="note">Git이 별도 폴더에 있으면 Pull만으로 기존 live가 바뀌지 않습니다. 변경·충돌이 보이면 강제 초기화하지 말고 아래 상세 안내에 따라 현장 수정본을 보존하세요.</p><a href="LAB-RUN-KO.md">상세 실행 안내 파일</a></section></main>
<script>const records=__DATA__;const failedAttempts=__FAILURES__;const $=id=>document.getElementById(id),n=$('navigation'),r=$('road');let current=null;const mm=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');$('count').textContent=records.length+'/10개 저장 완료';$('attempts').textContent=failedAttempts?'완료하지 못한 녹화 시도 '+failedAttempts+'건은 별도 보존했고, 아래에는 완료 영상을 표시합니다.':'';
function seek(t){n.currentTime=t;r.currentTime=t}function sync(){if(!current||!n.readyState||!r.readyState)return;if(Math.abs(n.currentTime-r.currentTime)>.28)r.currentTime=n.currentTime;$('stamp').textContent=mm(n.currentTime)+' / '+mm(current.duration_s)}
n.onplay=()=>{sync();r.play().catch(()=>{});$('play').textContent='일시정지'};n.onpause=()=>{r.pause();$('play').textContent='함께 재생'};n.onseeking=sync;n.ontimeupdate=sync;n.onratechange=()=>r.playbackRate=n.playbackRate;n.onended=()=>r.pause();$('play').onclick=()=>n.paused?n.play().catch(()=>{}):n.pause();$('choice').onclick=()=>seek(Math.max(0,(current.clicked_at_s||0)-2));
function show(i){n.pause();current=records[i];$('empty').hidden=true;$('content').hidden=false;document.querySelectorAll('.case').forEach((b,j)=>b.setAttribute('aria-current',String(i===j)));$('title').textContent=current.title;$('description').textContent=current.description;n.src=current.folder+'/navigation.mp4';r.src=current.folder+'/road.mp4';$('summary').textContent=current.summary||'회차가 종료됐습니다.';$('metrics').replaceChildren();for(const [key,value] of [['전체 녹화',mm(current.duration_s)],['선택 시점',current.clicked_at_s==null?'—':mm(current.clicked_at_s)],['충돌 센서',current.collisions+'건'],['실행본',current.runtime_revision]]){const block=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=key;dd.textContent=value;block.append(dt,dd);$('metrics').append(block)}$('events').replaceChildren();for(const e of current.events){const b=document.createElement('button');b.className='jump';b.textContent=mm(e.at_s)+' '+e.label;b.onclick=()=>seek(Math.max(0,e.at_s-1));$('events').append(b)}$('stills').replaceChildren();for(const [file,label] of [['02-alert','상황 알림'],['03-options','상황 설명·선택지'],['04-chosen','선택 직후'],['05-ended','종료·설문']]){const f=document.createElement('figure'),im=document.createElement('img'),cap=document.createElement('small');im.src=current.folder+'/stills/'+file+'-navigation.png';im.alt=label;im.loading='lazy';cap.textContent=label;f.append(im,cap);$('stills').append(f)}for(const [suffix,label] of [['navigation.png','대응 후 내비 · 결과'],['road.jpg','대응 후 실제 차량·도로']]){const f=document.createElement('figure'),im=document.createElement('img'),cap=document.createElement('small');im.src=current.folder+'/stills/'+current.result_still+'-'+suffix;im.alt=label;im.loading='lazy';cap.textContent=label;f.append(im,cap);$('stills').append(f)}$('nav-file').href=n.src;$('road-file').href=r.src;location.hash=i+1;}
records.forEach((item,i)=>{const b=document.createElement('button');b.className='case';const title=document.createElement('strong'),s=document.createElement('small');title.textContent=item.title;s.textContent=mm(item.duration_s)+' · 내비·도로·소리';b.append(title,s);b.onclick=()=>show(i);$('cases').append(b)});if(records.length)show(Math.max(0,Math.min(records.length-1,(Number(location.hash.slice(1))||1)-1)));</script></html>'''.replace('__DATA__',data).replace('__FAILURES__',str(failures))
    write(root/'index.html',doc)
    write(root/'recording-overview.json',json.dumps(dict(successful=len(rows),expected=10,complete=len(rows)==10,failed_attempts=failures,recordings=rows),ensure_ascii=False,indent=2))
    if make_zip:
        if len(rows)!=10:raise RuntimeError('Do not label a partial suite as a final ZIP')
        dest=root/'Hongik-AI-Responses-20261202.zip'
        if dest.exists():dest=dest.with_name(dest.stem+'-'+uuid.uuid4().hex[:8]+'.zip')
        with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_STORED,allowZip64=True) as z:
            sums=[]
            def add(p,name):
                digest=hashlib.sha256()
                with p.open('rb') as source,z.open(name,'w',force_zip64=True) as target:
                    for block in iter(lambda:source.read(1024*1024),b''):
                        target.write(block);digest.update(block)
                sums.append(digest.hexdigest()+'  '+name)
            for name in ('index.html','recording-overview.json','LAB-RUN-KO.md','RECORDING-NOTES-KO.md'):
                if (root/name).is_file():add(root/name,name)
            for row in rows:
                folder=root/row['folder']
                for name in ('navigation.mp4','road.mp4'):add(folder/name,row['folder']+'/'+name)
                for p in sorted((folder/'stills').iterdir()):add(p,row['folder']+'/stills/'+p.name)
            manifest='\n'.join(sums)+'\n';write(root/'SHA256SUMS.txt',manifest);z.writestr('SHA256SUMS.txt',manifest)
        with zipfile.ZipFile(dest) as check:
            if check.testzip() is not None:raise RuntimeError('Archive CRC verification failed')
        print('ZIP',dest)
    print('REVIEW',root/'index.html',str(len(rows))+'/10')
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);p.add_argument('--require-complete',action='store_true');p.add_argument('--zip',action='store_true');a=p.parse_args();build(a.root,a.require_complete,a.zip)
