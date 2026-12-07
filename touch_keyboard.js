/* Offline Korean composition / English / Chinese Pinyin input. */
(()=>{
'use strict';
const labels={ko:['터치 키보드','입력 완료','띄어쓰기','지우기','다음 후보','병음을 누른 뒤 한자를 선택하세요.'],en:['Touch keyboard','Done','Space','Backspace','More','Type Pinyin, then select a character.'],zh:['触屏键盘','完成输入','空格','退格','更多','输入拼音后选择汉字。']};
const tr=i=>(labels[window.HongikLocale?.lang]||labels.ko)[i];
const modal=document.createElement('dialog');modal.id='touch-keyboard';modal.dataset.noTranslate='';
modal.innerHTML='<header><strong></strong><button type="button" id="touch-keyboard-done"></button></header><nav></nav><textarea id="touch-keyboard-editor" rows="2" inputmode="none" spellcheck="false"></textarea><p id="touch-keyboard-pinyin"></p><div id="touch-keyboard-candidates"></div><div id="touch-keyboard-keys"></div><small></small>';
modal.setAttribute('aria-label','Touch keyboard');document.body.append(modal);
const style=document.createElement('style');
style.textContent='#touch-keyboard{box-sizing:border-box;width:min(900px,98vw);max-height:94dvh;padding:14px;border:1px solid #bccbdc;border-radius:16px;overflow:auto;background:#f4f7fb;color:#162635;font:18px system-ui}#touch-keyboard::backdrop{background:#10203066}#touch-keyboard header,#touch-keyboard nav,#touch-keyboard-candidates{display:flex;gap:8px;align-items:center;flex-wrap:wrap}#touch-keyboard header{justify-content:space-between}#touch-keyboard textarea{box-sizing:border-box;width:100%;min-height:64px;margin:10px 0;font:20px system-ui}#touch-keyboard button{font:inherit;min-height:44px;min-width:38px;touch-action:manipulation;border:1px solid #b7c6d8;border-radius:8px;background:white;color:#142d45;padding:8px;cursor:pointer}#touch-keyboard button[aria-pressed=true],#touch-keyboard-done{background:#245bc5;color:white}#touch-keyboard nav{margin-top:10px}#touch-keyboard-keys .key-row{display:flex;gap:5px;margin-top:6px}#touch-keyboard-keys button{flex:1;padding:8px 2px}#touch-keyboard-pinyin{min-height:24px;margin:3px 0}#touch-keyboard-candidates{min-height:44px}#touch-keyboard-candidates button{font-size:23px}.touch-keyboard-open{font:inherit;min-height:44px;padding:10px;border-radius:8px}@media(max-width:480px){#touch-keyboard{padding:8px;font-size:15px}#touch-keyboard-keys .key-row{gap:2px}#touch-keyboard-keys button{min-width:0;font-size:17px}}';
document.head.append(style);
const editor=modal.querySelector('textarea'),keys=modal.querySelector('#touch-keyboard-keys'),candidates=modal.querySelector('#touch-keyboard-candidates');
let target=null,lang='ko',shift=false,buffer='',page=0,suppress=false,sel=[0,0];
const attached=new WeakSet();
function remember(){sel=[editor.selectionStart,editor.selectionEnd]}
for(const e of ['select','keyup','click'])editor.addEventListener(e,remember);
function sync(){if(target?.isConnected){target.value=editor.value;target.dispatchEvent(new Event('input',{bubbles:true}))}}
editor.oninput=()=>{remember();buffer='';page=0;showCandidates();sync()};
function replace(value,a=sel[0],b=sel[1]){
 if(!target)return;
 if(editor.value.length-b+a+value.length>(target.maxLength>0?target.maxLength:1000))return;
 editor.value=editor.value.slice(0,a)+value+editor.value.slice(b);sel=[a+value.length,a+value.length];editor.setSelectionRange(...sel);sync();
}
function insert(value){
 const [a,b]=sel,prev=editor.value[a-1];
 if(lang==='ko'&&a===b&&a&&/[ㄱ-ㅎㅏ-ㅣ]/.test(value)&&/[가-힣ㄱ-ㅎㅏ-ㅣ]/.test(prev)&&window.Hangul)replace(Hangul.assemble([...Hangul.disassemble(prev),value]),a-1,b);
 else replace(value);
}
function button(label,click,key){
 const b=document.createElement('button');b.type='button';b.textContent=label;if(key)b.dataset.key=key;
 b.onpointerdown=e=>e.preventDefault();b.onclick=click;return b;
}
function showCandidates(){
 modal.querySelector('#touch-keyboard-pinyin').textContent=buffer;candidates.replaceChildren();
 const dict=window.HongikPinyin||{},prefix=Object.keys(dict).filter(k=>buffer.startsWith(k)).sort((a,b)=>b.length-a.length)[0],items=prefix?dict[prefix]:[];
 for(const value of items.slice(page*9,page*9+9))candidates.append(button(value,()=>{replace(value);buffer=buffer.slice(prefix.length);page=0;showCandidates()},'candidate'));
 if(items.length>9)candidates.append(button(tr(4),()=>{page=(page+1)%Math.ceil(items.length/9);showCandidates()},'more'));
 modal.querySelector('small').textContent=lang==='zh'?tr(5):'';
}
function press(value){
 if(value==='back'){
  if(buffer){buffer=buffer.slice(0,-1);page=0;showCandidates();return}
  const [a,b]=sel;if(a!==b){replace('');return}if(!a)return;
  const prev=Array.from(editor.value.slice(0,a)).pop();
  if(lang==='ko'&&window.Hangul&&/[가-힣]/.test(prev)){const j=Hangul.disassemble(prev);j.pop();replace(Hangul.assemble(j),a-prev.length,b)}else replace('',a-prev.length,b);
  return;
 }
 if(value==='shift'){shift=!shift;renderKeys();return}
 if(lang==='zh'&&/^[a-z]$/.test(value)){buffer+=value;page=0;showCandidates();return}
 if(buffer){replace(buffer);buffer='';showCandidates()}
 insert(value==='space'?' ':value==='enter'?'\n':value);
}
function renderKeys(){
 keys.replaceChildren();
 const en=['1234567890','qwertyuiop','asdfghjkl','zxcvbnm'];
 const ko=['1234567890',shift?'ㅃㅉㄸㄲㅆㅛㅕㅑㅒㅖ':'ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔ','ㅁㄴㅇㄹㅎㅗㅓㅏㅣ','ㅋㅌㅊㅍㅠㅜㅡ'];
 const rows=lang==='ko'?ko:en.map(s=>lang==='en'&&shift?s.toUpperCase():s);
 for(const row of rows){const div=document.createElement('div');div.className='key-row';for(const c of row)div.append(button(c,()=>press(c),c));keys.append(div)}
 const row=document.createElement('div');row.className='key-row';
 for(const [v,t] of [['shift','⇧'],['space',tr(2)],['.','.'],[',',','],['?','?'],["'","'"],['enter','↵'],['back',tr(3)]])row.append(button(t,()=>press(v),v));
 keys.append(row);showCandidates();
}
function render(){
 modal.querySelector('strong').textContent=tr(0);modal.querySelector('#touch-keyboard-done').textContent=tr(1);
 const nav=modal.querySelector('nav');nav.replaceChildren();
 for(const [value,title] of [['ko','한국어'],['en','English'],['zh','中文']]){
  const b=button(title,()=>{if(buffer){replace(buffer);buffer=''}lang=value;shift=false;render()},value);
  b.setAttribute('aria-pressed',String(lang===value));nav.append(b);
 }
 renderKeys();
}
function open(input){
 if(suppress||input.disabled||input.readOnly||modal.open&&target===input)return;
 if(modal.open)close();
 target=input;lang=labels[window.HongikLocale?.lang]?window.HongikLocale.lang:'ko';shift=false;buffer='';page=0;
 editor.value=input.value;editor.maxLength=input.maxLength>0?input.maxLength:1000;editor.setAttribute('aria-label',input.getAttribute('aria-label')||input.placeholder||tr(0));
 sel=[input.selectionStart??input.value.length,input.selectionEnd??input.value.length];render();modal.showModal();editor.focus();editor.setSelectionRange(...sel);
}
function close(){
 if(buffer){replace(buffer);buffer=''}sync();const old=target;target=null;suppress=true;modal.close();
 if(old?.isConnected){suppress=true;old.focus({preventScroll:true});old.setSelectionRange(...sel);}queueMicrotask(()=>suppress=false)
}
modal.querySelector('#touch-keyboard-done').onclick=close;modal.addEventListener('cancel',e=>{e.preventDefault();close()});
function attach(input){
 if(!input||attached.has(input))return;attached.add(input);input.inputMode='none';input.addEventListener('focus',()=>open(input));input.addEventListener('click',()=>open(input));
 const b=button(tr(0),()=>open(input));b.className='touch-keyboard-open';b.dataset.noTranslate='';input.after(b);
 addEventListener('hongik-language-changed',()=>{b.textContent=tr(0);if(modal.open)render()});
}
window.HongikTouchKeyboard={attach,open,close,press};
new MutationObserver(()=>{if(target&&(!target.isConnected||target.disabled))close()}).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled']});
})();