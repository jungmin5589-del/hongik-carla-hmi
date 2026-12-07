/* Shared current-PC pairing card. */
(()=>{

const $=id=>document.getElementById(id);let stamp='',expires=0,busy=false;
async function pairing(){if(busy)return;busy=true;try{const r=await fetch('http://127.0.0.1:8776/pc/state',{cache:'no-store',signal:AbortSignal.timeout(3500)});if(!r.ok)throw Error();const d=await r.json();if(!d.address||!/^\d{6}$/.test(d.pin))throw Error();const next=d.address+':'+d.pin+':'+d.expires;if(next!==stamp){stamp=next;$('qr').src='http://127.0.0.1:8776/qr.png?tablet=1&v='+encodeURIComponent(stamp)}expires=d.expires;$('qr').hidden=false;$('url').href='http://'+d.address+':8776/m/navigation';$('url').textContent=$('url').href;$('pin').textContent=d.pin;$('device-state').textContent=d.paired?'연결 등록됨 · 다른 기기에서 화면을 확인하세요':'연결 대기 · QR을 스캔하세요';}catch{expires=0;stamp='';$('qr').hidden=true;$('qr').removeAttribute('src');$('url').removeAttribute('href');$('url').textContent='';$('pin').textContent='';$('device-state').textContent='연결 서버 확인 필요 · 앱 실행 로그를 확인하세요';}finally{busy=false}}
$('refresh').onclick=pairing;pairing();setInterval(pairing,3000);setInterval(()=>{$('expiry').textContent=expires?'코드 유효 시간 '+Math.max(0,Math.ceil((expires*1000-Date.now())/1000))+'초 · 만료 시 자동 갱신':''},1000);

})();
