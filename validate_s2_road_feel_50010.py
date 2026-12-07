"""S2 raw, calm and restored-road-feel comparison; actual installed Rust engine. Only UDP 127.0.0.1:50010."""
import argparse,ast,copy,json,math,os,socket,struct,sys,threading,time
from pathlib import Path


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--data-server',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    rx=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);rx.bind(('127.0.0.1',50010));rx.settimeout(.1)
    print('Receiver ready; only destination: 127.0.0.1:50010/UDP',flush=True)
    packets=[];stop=threading.Event()
    def receive():
        while not stop.is_set():
            try:packets.append((time.perf_counter(),rx.recv(256)))
            except socket.timeout:pass
    thread=threading.Thread(target=receive,daemon=True);thread.start()
    os.environ.update(SIXDOF_UDP_HOST='127.0.0.1',SIXDOF_UDP_PORT='50010',SIXDOF_CSV='0',
        SIXDOF_PRINT_EVERY='0',SIXDOF_BACKEND='rust',SIXDOF_PACKET='legacy',SIXDOF_INTERP='1',
        SIXDOF_HZ='100',SIXDOF_ACC_PREFILTER='0',SIXDOF_HOLD='0',SCENARIO='A')
    from motion_link import profile_scales
    from s2_flat_road import S2FlatRoad
    from s2_road_feel import S2RoadFeel
    source=(Path(__file__).parent/'data-server-py/collector/carla_collector.py').read_text(encoding='utf-8')
    nodes=[n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name in ('MotionConditioner','AccelSpikeGuard')]
    ns={'DT':.04};exec(compile(ast.Module(body=nodes,type_ignores=[]),'<conditioners>','exec'),ns)
    sys.path.insert(0,str(args.data_server))
    from sender import udp_sender as sender
    assert sender.UDP_PORT==50010 and sender.UDP_IP=='127.0.0.1'
    assert sender._rs_engine.CONFIG['port']==50010
    def sample(i,bumps=True):
        t=i*.04
        # Straight -> sustained corner -> straight. Same manoeuvre in both inputs.
        yaw=0. if t<4 else min(t-4,6)*10
        yr=10. if 4<t<10 else 0.
        pulse=3. if bumps and any(a<=i<a+3 for a in (70,145,210,290,360)) else 0.
        lon=.5 + pulse
        lat=(1.3 if 4<t<10 else 0.) - .7*pulse
        c,s=math.cos(math.radians(yaw)),math.sin(math.radians(yaw))
        return dict(sim_time=t,acceleration=dict(x=lon*c-lat*s,y=lon*s+lat*c,z=pulse),
            rotation=dict(yaw=yaw,roll=pulse,pitch=-2*pulse),
            angular_velocity=dict(x=0.,y=0.,z=yr),speed_kmh=35.)
    results={}
    try:
        runs={}
        for mode in ('raw','calm','road-feel'):
            for bumps in (False,True):
                sender.reset_pipeline();guard=ns['AccelSpikeGuard']()
                transform={'raw':lambda x:x,'calm':S2FlatRoad(),'road-feel':S2RoadFeel()}[mode]
                outputs=[]
                for i in range(450):
                    data=sample(i,bumps);data['acceleration']=guard(data['acceleration'])
                    data=transform(data)
                    sender.process_and_send_6dof(data);outputs.append(tuple(sender._rs_engine.get().last[:6]))
                runs[mode,bumps]=outputs
        for k,name in enumerate(('surge','sway','heave','roll','pitch','yaw')):
            metrics={}
            for mode in ('raw','calm','road-feel'):
                seq=runs[mode,True];base=runs[mode,False]
                metrics[mode]=dict(bump_deviation=max(abs(a[k]-b[k]) for a,b in zip(seq,base)),
                    max_step=max(abs(b[k]-a[k]) for a,b in zip(seq,seq[1:])))
            results[name]=metrics
            a,b,c=[metrics[m]['bump_deviation'] for m in ('raw','calm','road-feel')]
            if name in ('surge','sway'):assert 0<b<c<a,(name,a,b,c)
            if name in ('heave','roll'):assert b==0 and 0<c<a*.8,(name,a,b,c)
            if name in ('pitch','yaw'):
                assert max(abs(x[k]-y[k]) for x,y in zip(runs['raw',True],runs['road-feel',True]))<1e-10
        # Weak road ripple, straight and steady speed: new feel is nonzero but reduced.
        ripple={}
        for mode in ('raw','calm','road-feel'):
            sender.reset_pipeline();cond={'raw':lambda x:x,'calm':S2FlatRoad(),'road-feel':S2RoadFeel()}[mode]
            values=[]
            for i in range(200):
                data=sample(i,False);data['rotation'].update(yaw=0.,roll=0.)
                data['angular_velocity']['z']=0.
                data['acceleration']=dict(x=.5,y=0.,z=.2*math.sin(2*math.pi*2*i*.04))
                sender.process_and_send_6dof(cond(data));values.append(sender._rs_engine.get().last[2])
            ripple[mode]=max(values[50:])-min(values[50:])
        assert ripple['calm']==0 and 0<ripple['road-feel']<ripple['raw']
        results['weak_heave_ripple_peak_to_peak']=ripple
        # Real 100 Hz packet output and the unchanged neutral exit, with fake input.
        cond=S2RoadFeel();marker=len(packets)
        for i in range(30):
            sender.process_and_send_6dof(cond(sample(200+i,True)));time.sleep(.04)
        assert len(packets)-marker>70
        sender.send_neutral();time.sleep(.15)
        packet=struct.Struct('<B8fi8f');assert all(len(p)==69 for _,p in packets)
        final=packet.unpack(packets[-1][1])[1:7];assert final==(0.,)*6
        count=len(packets);time.sleep(.15);assert len(packets)==count
        report=dict(destination='127.0.0.1:50010',input='synthetic; no CARLA or platform',
                    results=results,last_axes=list(final),no_packets_after_neutral=True)
        args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report,indent=2))
    finally:
        sender._rs_engine.close();stop.set();thread.join(1);rx.close()


if __name__=='__main__':main()
