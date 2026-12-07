"""Synthetic bumps versus a flat-road reference. Only UDP 127.0.0.1:50010."""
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
    source=(Path(__file__).parent/'data-server-py/collector/carla_collector.py').read_text(encoding='utf-8')
    nodes=[n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name in ('MotionConditioner','AccelSpikeGuard')]
    ns={'DT':.04};exec(compile(ast.Module(body=nodes,type_ignores=[]),'<conditioners>','exec'),ns)
    sys.path.insert(0,str(args.data_server))
    from sender import udp_sender as sender
    assert sender.UDP_PORT==50010 and sender.UDP_IP=='127.0.0.1'
    assert sender._rs_engine.CONFIG['port']==50010
    def sample(i,turning):
        t=i*.04
        z=2.5*math.sin(t*7) if i>100 else 0.
        return dict(acceleration=dict(x=.8*math.sin(t),y=.4*math.cos(t),z=z),
            rotation=dict(yaw=t*8 if turning else 0.,roll=.1*math.sin(t),pitch=-.2),
            angular_velocity=dict(x=0.,y=0.,z=8. if turning else 0.),speed_kmh=35.)
    results=[]
    try:
        for turning in [False,True]:
            runs=[]
            for mode in ['original','flat_reference','s2_flat']:
                sender.reset_pipeline();guard=ns['AccelSpikeGuard']();cond=ns['MotionConditioner'](**profile_scales('night'));outputs=[]
                for i in range(450):
                    data=sample(i,turning)
                    if mode=='flat_reference':data['acceleration']['z']=0.
                    data['acceleration']=guard(data['acceleration'])
                    if mode=='s2_flat':data=cond(data)
                    sender.process_and_send_6dof(data);outputs.append(tuple(sender._rs_engine.get().last[:6]))
                runs.append(outputs)
            old,flat,new=runs
            assert max(abs(a-b) for x,y in zip(old,new) for k,(a,b) in enumerate(zip(x,y)) if k!=2)<1e-10
            reference_error=max(abs(x[2]-y[2]) for x,y in zip(flat,new));assert reference_error<1e-10
            old_z=[v[2] for v in old[150:]];new_z=[v[2] for v in new[150:]]
            assert max(old_z)-min(old_z)>.1
            assert max(new_z)-min(new_z)<1e-7
            results.append(dict(turning=turning,original_heave_min=min(old_z),original_heave_max=max(old_z),
                new_heave_min=min(new_z),new_heave_max=max(new_z),flat_reference_max_error=reference_error,
                other_five_axes_unchanged=True))
        # Real 100 Hz packet output and the unchanged neutral exit, with fake input.
        cond=ns['MotionConditioner'](**profile_scales('night'));marker=len(packets)
        for i in range(30):
            sender.process_and_send_6dof(cond(sample(200+i,False)));time.sleep(.04)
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
