"""Synthetic installed-engine test. No CARLA connection; UDP restricted to 127.0.0.1:50010."""
import argparse
import ast
import copy
import json
import os
from pathlib import Path
import socket
import struct
import sys
import threading
import time


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data-server',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    rx=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    rx.bind(('127.0.0.1',50010));rx.settimeout(.1)
    print('Receiver ready; only destination: 127.0.0.1:50010/UDP',flush=True)
    packets=[];stop=threading.Event()
    def receive():
        while not stop.is_set():
            try:packets.append((time.perf_counter(),rx.recv(256)))
            except socket.timeout:pass
    thread=threading.Thread(target=receive,daemon=True);thread.start()
    os.environ.update(SIXDOF_UDP_HOST='127.0.0.1',SIXDOF_UDP_PORT='50010',SIXDOF_CSV='0',
                      SIXDOF_PRINT_EVERY='0',SIXDOF_BACKEND='rust',SIXDOF_PACKET='legacy',
                      SIXDOF_INTERP='1',SIXDOF_HZ='100',SIXDOF_ACC_PREFILTER='0',SIXDOF_HOLD='0',SCENARIO='A')
    from motion_link import PROFILE_SCALES
    from s1_motion_envelope import S1SurgeEnvelope
    src=(Path(__file__).parent/'data-server-py/collector/carla_collector.py').read_text(encoding='utf-8')
    classes=[n for n in ast.parse(src).body if isinstance(n,ast.ClassDef) and n.name in ('MotionConditioner','AccelSpikeGuard')]
    ns={'DT':.04};exec(compile(ast.Module(body=classes,type_ignores=[]),'<conditioners>','exec'),ns)
    sys.path.insert(0,str(args.data_server))
    from sender import udp_sender as sender
    assert sender.UDP_IP=='127.0.0.1' and sender.UDP_PORT==50010
    assert sender._rs_engine.CONFIG['port']==50010
    base=dict(acceleration=dict(x=2.,y=.7,z=.3),rotation=dict(yaw=0.,roll=.2,pitch=-2.),
              angular_velocity=dict(x=0.,y=0.,z=0.),speed_kmh=35.)
    results=[]
    try:
        for elapsed in [30.,60.,65.,70.,75.,80.,90.]:
            outputs=[]
            for enabled in [False,True]:
                sender.reset_pipeline()
                cond=ns['MotionConditioner'](**PROFILE_SCALES['congestion'])
                guard=ns['AccelSpikeGuard']()
                envelope=S1SurgeEnvelope(lambda:(elapsed,True))
                for _ in range(150):
                    data=copy.deepcopy(base);data['acceleration']=guard(data['acceleration']);data=cond(data)
                    if enabled:data=envelope(data)
                    sender.process_and_send_6dof(data)
                outputs.append(tuple(sender._rs_engine.get().last[:6]))
            before,after=outputs
            assert all(abs(a-b)<1e-10 for a,b in zip(before[1:],after[1:])),(elapsed,before,after)
            if elapsed>=80:assert before==after,(elapsed,before,after)
            results.append(dict(elapsed_s=elapsed,gain=envelope.status['gain'],baseline_surges=before[0],
                                boosted_surges=after[0],other_axes_unchanged=True))
        marker=len(packets)
        cond=ns['MotionConditioner'](**PROFILE_SCALES['congestion']);envelope=S1SurgeEnvelope(lambda:(30.,True))
        for _ in range(30):
            sender.process_and_send_6dof(envelope(cond(copy.deepcopy(base))));time.sleep(.04)
        live_packets=packets[marker:]
        assert len(live_packets)>70,len(live_packets)
        sender.send_neutral();time.sleep(.15)
        packet=struct.Struct('<B8fi8f')
        assert packets and all(len(p)==packet.size for _,p in packets)
        last=packet.unpack(packets[-1][1])[1:7];assert last==(0.,)*6,last
        count=len(packets);time.sleep(.15);assert len(packets)==count
        report=dict(destination='127.0.0.1:50010',input='synthetic; no CARLA session',
                    engine=str(args.data_server/'sixdof_rs.pyd'),comparison=results,
                    timed_packets=len(live_packets),last_axes=list(last),no_packets_after_neutral=True)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:
        sender._rs_engine.close();stop.set();thread.join(1);rx.close()


if __name__=='__main__':main()
