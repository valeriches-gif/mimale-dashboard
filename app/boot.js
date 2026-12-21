const brand = $('#brand').innerHTML;
const stitchStar = '<svg aria-hidden="true" width="22" height="22" viewBox="0 0 32 32"><path fill="currentColor" d="M16 1Q17.2 14.8 31 16Q17.2 17.2 16 31Q14.8 17.2 1 16Q14.8 14.8 16 1"/></svg>';

function nightSky(){
 return `<svg class="sky" viewBox="0 0 480 402" aria-hidden="true" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
   <path id="st" d="M0 -16Q1 -2 16 0Q1 2 0 16Q-1 2 -16 0Q-1 -2 0 -16Z"/>
   <pattern id="rib" width="6" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(-15)"><path d="M1 0Q1 3 3 5Q5 3 5 0" stroke="#996746" stroke-width=".8" opacity=".21"/></pattern>
   <linearGradient id="moon" x1="0" x2="0.8" y1="0" y2="1"><stop stop-color="#f8d7a2"/><stop offset="1" stop-color="#d49263"/></linearGradient>
   <radialGradient id="fur" cx="30%" cy="20%" r="82%"><stop stop-color="#f1ca9f"/><stop offset="1" stop-color="#c88a5f"/></radialGradient>
   <path id="crescent" d="M209 34C100 59 59 218 146 313C221 395 367 381 408 268C413 255 403 252 394 260C316 321 210 285 178 213C149 150 163 89 216 48C227 40 220 31 209 34Z"/>
   <g id="ear"><circle r="33" fill="#b87953" stroke="#905b3d" stroke-width="1.6"/><circle cy="-2" r="30" fill="url(#fur)"/><circle cy="2" r="21" fill="#a86747"/><ellipse cy="6" rx="18" ry="15" fill="#d78c75"/></g>
   <g id="paw"><path d="M-30 0Q-28-28 1-27Q28-26 30 1C32 31-31 34-30 0Z" fill="url(#fur)" stroke="#ae744f" stroke-width="1.4"/><path d="M-12 9l-3 9M-2 12l-1 9M8 11l1 8" stroke="#aa6e4a" stroke-linecap="round" stroke-width="2"/></g>
   <filter id="felt" x="-10%" y="-10%" width="120%" height="120%" color-interpolation-filters="sRGB">
    <feTurbulence type="fractalNoise" baseFrequency=".57" numOctaves="3" stitchTiles="stitch"/>
    <feColorMatrix type="saturate" values="0"/>
    <feComponentTransfer result="fibers"><feFuncA type="linear" slope=".28"/></feComponentTransfer>
    <feComposite in="fibers" in2="SourceGraphic" operator="in" result="yarn"/>
    <feBlend in="SourceGraphic" in2="yarn" mode="soft-light"/>
   </filter>
  </defs>
  <g stroke="#ad8166" stroke-dasharray="3 5" stroke-linecap="round"><path d="M72 12v105M386 8v132M285 0v67M117 292v62M315 338v40"/></g>
  <g fill="#bc7f63"><use href="#st" transform="translate(72 117) scale(1.45)"/><use href="#st" transform="translate(386 140) scale(1.65)"/><use href="#st" transform="translate(285 67)"/><use href="#st" transform="translate(117 354) scale(.8)"/><use href="#st" transform="translate(315 378) scale(.8)"/></g>
  <g fill="#fffdf6"><use href="#st" transform="translate(117 67) scale(.7)"/><use href="#st" transform="translate(348 86)"/><use href="#st" transform="translate(425 204) scale(.8)"/><use href="#st" transform="translate(69 271) scale(1.4)"/><use href="#st" transform="translate(239 106) scale(.65)"/><circle cx="192" cy="111" r="3"/><circle cx="252" cy="34" r="5"/><circle cx="51" cy="183" r="4"/><circle cx="369" cy="353" r="5"/></g>
  <g filter="url(#felt)">
    <path d="M293 221C314 194 375 197 380 246Q385 290 349 304L230 295Q230 233 293 221Z" fill="#bf815c" stroke="#9e6846" stroke-width="2"/>
    <path d="M299 214C353 193 385 216 391 258L359 301L306 297Q328 257 299 214Z" fill="#9da68b" stroke="#748369" stroke-width="1.5"/>
    <path d="M299 214C353 193 385 216 391 258L359 301L306 297Q328 257 299 214Z" fill="url(#rib)"/>
    <path d="M306 219Q339 250 314 298" stroke="#f8efdc" stroke-width="2" stroke-dasharray="3 5" stroke-linecap="round"/>
    <g transform="translate(257 199) rotate(13)">
     <use href="#ear" x="-61" y="-44"/><use href="#ear" x="61" y="-44"/>
     <path d="M-82 1C-77-48-47-70-1-70S78-45 82 0C87 45 42 73 0 71C-44 72-87 47-82 1Z" fill="url(#fur)" stroke="#ae704d" stroke-width="1.7"/>
     <path d="M-59-38Q-22-75 31-56" stroke="#ffe0bd" stroke-width="2.6" stroke-dasharray="2 5" stroke-linecap="round"/>
     <path d="M-49-2q10 13 22 0M27-2q12 13 22 0" stroke="#613b2b" stroke-width="4" stroke-linecap="round"/>
     <ellipse cx="-55" cy="18" rx="12" ry="7" fill="#d6826f"/><ellipse cx="55" cy="18" rx="12" ry="7" fill="#d6826f"/>
     <ellipse cy="26" rx="34" ry="25" fill="#f8e3c6"/>
     <path d="M-11 13C-12 5 12 5 11 13Q10 19 0 23Q-10 19-11 13Z" fill="#573627"/>
     <path d="M0 22v8m-11 1q6 8 11-2 5 10 11 2" stroke="#654130" stroke-width="2.3" stroke-linecap="round"/>
    </g>
    <use href="#crescent" y="6" fill="#b67e58"/>
    <use href="#crescent" fill="url(#moon)" stroke="#c2885f" stroke-width="1.8"/>
    <use href="#crescent" fill="url(#rib)"/>
    <path d="M201 46C107 85 77 219 154 305C229 386 366 359 396 270C323 329 208 304 168 218C141 155 150 90 201 46Z" stroke="#fff0d6" stroke-width="2.1" stroke-dasharray="4.5 5" stroke-linecap="round"/>
    <use href="#paw" transform="translate(210 254) rotate(27)"/><use href="#paw" transform="translate(296 283) rotate(-8)"/>
  </g>
  <g fill="#fff9ee"><use href="#st" transform="translate(140 208) scale(1.25)"/><use href="#st" transform="translate(195 305) scale(1.1)"/><use href="#st" transform="translate(262 326) scale(.66)"/><use href="#st" transform="translate(342 319) scale(.75)"/></g>
 </svg>`;
}

async function unpack(bytes){
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  const d=await new Response(stream).json();
  if((!Array.isArray(d.rows)&&d.access?.role!=='stock')||!d.items||!d.start||!d.end)throw Error('format');
  return d;
}
function decode(s){return Uint8Array.from(atob(s),x=>x.charCodeAt(0))}
function staffBox(bundle,selector){return selector?bundle.members?.[selector]:bundle}
async function decryptReport(base,box){
 if(!box||box.rounds!==600000)throw Error('format');
 const aes=await crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt:decode(box.salt),iterations:box.rounds},base,{name:'AES-GCM',length:256},false,['decrypt']);
 const raw=await crypto.subtle.decrypt({name:'AES-GCM',iv:decode(box.iv),additionalData:new TextEncoder().encode('mimale-dashboard-v1')},aes,decode(box.cipher));
 return unpack(raw)
}
function showGate(){
  root.innerHTML=`<div class="gate"><section class="intro"><div class="vignette">${nightSky()}<h1>Магазин в цифрах</h1><p>Продажи, прибыль и запасы Mimale Baby<br>на Wildberries и Ozon</p></div></section>
  <section class="auth"><form id="unlock">${brand}<h2>Вход в аналитику</h2><p>Введите пароль владельца или сотрудника.</p>
  <input type="text" name="username" value="Mimale Baby" autocomplete="username" hidden><label for="key">Пароль</label><div class="secret">${icon('LockKeyhole',17)}<input type="password" id="key" name="password" autocomplete="current-password" spellcheck="false" autocapitalize="off" placeholder="Ваш пароль" required><button type="button" class="iconBtn" aria-label="Показать пароль" id="showKey">${icon('Eye')}</button></div>
  <div id="msg" role="alert"></div><button class="btn primary" type="submit">Открыть отчёт ${icon('ArrowRight')}</button>
  <div class="muted footnote">${icon('ShieldCheck')}<span>Данные расшифровываются в вашем браузере. Пароль остаётся на устройстве.</span></div><button type="button" class="link openPhone" data-phone>Открыть на телефоне</button></form></section></div>`;
  const key=$('#key'),form=$('#unlock'),msg=$('#msg'),btn=form.querySelector('[type=submit]');
  $('#showKey').onclick=e=>{let b=e.currentTarget,hide=key.type==='text';key.type=hide?'password':'text';b.innerHTML=icon(hide?'Eye':'EyeOff');b.ariaLabel=hide?'Показать пароль':'Скрыть пароль'};
  if(!window.crypto?.subtle||!window.DecompressionStream){msg.textContent='Откройте ссылку HTTPS в свежей версии Chrome, Safari или Edge.';btn.disabled=true}
  form.onsubmit=async e=>{
    e.preventDefault();btn.disabled=true;msg.textContent='Открываем данные…';
    let report,base;
    const selector=key.value.trim().match(/^MB-([A-HJ-NP-Z2-9]{8})(?:-[A-HJ-NP-Z2-9]{6}){5}$/)?.[1];
    try{
      const enc=new TextEncoder(),c=crypto.subtle;
      base=await c.importKey('raw',enc.encode(key.value.trim()),'PBKDF2',false,['deriveKey']);
      report=await decryptReport(base,staffBox(payload,selector));
      if(!!report.access!==!!selector)throw Error('role');
      if(!selector)settingsAccess(base);
    }catch{msg.textContent='Не удалось открыть отчёт. Проверьте пароль.';btn.disabled=false;key.focus();return}
    key.value='';start(report);watchReport(base,selector)
  };
}
function syncTime(){
 return dt(D.updatedAt.slice(0,10))+' в '+D.updatedAt.slice(11,16)+' МСК'
}
function syncStatus(){
 const today=iso(Date.now()+3*3600000),late=shift(today,-1)>D.end;
 const when=D.updatedAt?'Обновлено '+syncTime():'Сохранённая выгрузка';
 return `<button class="freshness ${late?'lag':''}" data-page="data"><i></i><span>Финансы по ${dt(D.end)} · ${when}</span>${icon('ChevronRight',14)}</button>`
}
function watchReport(base,selector){
 if(location.protocol!=='https:'&&location.origin!==localSettingsOrigin)return;
 let last=0,busy=false,current=payload.iv;
 async function check(){
   if(document.hidden||busy||Date.now()-last<60000||modal.open||S.page==='settings')return;
   if(document.activeElement.matches('input,select,textarea')||
      (S.page==='fin'&&['#tax','#outside'].some(id=>$(id)?.value)))return;
   busy=true;last=Date.now();
   try{
     const url=new URL('./',location.href);
     url.searchParams.set('check',Math.floor(last/600000));
     const r=await fetch(url,{cache:'no-store',mode:'same-origin',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(20000)});
     if(!r.ok)return;
     // Never execute another document. Accept only the authenticated data block.
     const line=(await r.text()).match(/^const payload=(\{[^\n]+\});$/m);
     if(!line)return;
     const next=JSON.parse(line[1]);
     if(next.iv===current||next.rounds!==payload.rounds||!next.cipher)return;
     const box=staffBox(next,selector);
     if(!box){if(selector&&next.members?.[selector]===undefined){root.replaceChildren();location.reload()}return}
     const data=await decryptReport(base,box);
     if(!!data.access!==!!selector||S.page==='settings')return;
     if(modal.open||data.end<D.end||(D.updatedAt&&(!data.updatedAt||data.updatedAt<=D.updatedAt)))return;
     if(document.activeElement.matches('input,select,textarea'))return;
     current=next.iv;start(data,true);
   }catch{/* Keep the last authenticated data when the connection is unavailable. */}
   finally{busy=false}
 }
 document.addEventListener('visibilitychange',check);
 window.addEventListener('online',check);
 window.addEventListener('checkReport',()=>{last=0;check()});
 setInterval(check,600000);
 check()
}
if(payload.plain)unpack(decode(payload.plain)).then(start).catch(()=>{root.textContent='Откройте файл в обновлённом браузере Chrome или Edge.'});
else showGate();
