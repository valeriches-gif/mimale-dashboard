const brand = `<div class="brand"><svg viewBox="0 0 42 39" width="38" height="38" fill="none" aria-hidden="true"><path stroke="currentColor" stroke-linecap="round" stroke-width="5.6" d="M5 31V18a8 8 0 0 1 16 0v12-12a8 8 0 0 1 16 0v13"/><path fill="#f69776" d="M21 7C11 1 20-2 21 2c2-4 10-1 0 5Z"/></svg><span>mimale <b>baby</b></span></div>`;
function garment(){
return `<svg class="garment" viewBox="0 0 410 385" fill="none" aria-hidden="true">
<defs><pattern id="dots" width="47" height="46" patternUnits="userSpaceOnUse"><path d="M23 27c-20-11-6-21 0-13 6-8 20 2 0 13Z" fill="#ec9077"/></pattern></defs>
<circle cx="205" cy="197" r="152" fill="#3356b1"/>
<circle cx="205" cy="197" r="175" stroke="#718ddc" stroke-dasharray="3 7"/>
<g transform="rotate(-9 207 190)">
<path d="M182 46a22 22 0 1 1 32 19q-10 5-10 20l102 54q15 13-1 17H105q-18-6-2-17l101-54" stroke="#ffcca7" stroke-width="7" stroke-linecap="round"/>
<path id="onesie" d="M149 99l29-8q26 35 55 0l30 8q28 10 54 44l-35 36-23-18v94q-31 6-37 47h-36q-5-41-38-47v-94l-23 18-34-36q26-35 58-44Z" fill="#fffbf6"/>
<use href="#onesie" style="fill:url(#dots)" opacity="0"/>
<clipPath id="bodyCut"><use href="#onesie"/></clipPath><rect x="90" y="90" width="230" height="215" clip-path="url(#bodyCut)" fill="url(#dots)"/>
<g stroke="#ffcebd" stroke-width="7"><path d="M165 94q39 64 79 0M97 137l36 36m141 0 37-36M149 245q35 7 46 56m19 0q9-49 45-56"/></g>
<path d="M156 99q42 72 95 0M149 235q42 10 51 60m8 0q8-50 52-60" stroke="#e8aa92" stroke-dasharray="3 4" stroke-width="1.6"/>
<circle cx="196" cy="293" r="3" fill="#98908d"/><circle cx="213" cy="293" r="3" fill="#98908d"/>
</g><g stroke="#fdd68a" stroke-linecap="round" stroke-width="4"><path d="M75 58v25M63 70h25M314 273v30m-15-15h30M79 230v14m-7-7h14"/></g><path fill="#95d7d4" d="M320 84c30-16 32 19 10 17-11 0-29-8-10-17Z"/><circle cx="124" cy="317" r="8" fill="#f59379"/></svg>`;
}
async function unpack(bytes){
  const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
  const d=await new Response(stream).json();
  if(!Array.isArray(d.rows)||!d.items||!d.start||!d.end)throw Error('format');
  return d;
}
function decode(s){return Uint8Array.from(atob(s),x=>x.charCodeAt(0))}
function showGate(){
  root.innerHTML=`<div class="gate"><section class="intro">${brand}<div>${garment()}<h1>Магазин в цифрах</h1><p>Продажи, прибыль и запасы Mimale Baby<br>на Wildberries и Ozon</p></div><div class="signature">MIMALE BABY &nbsp; / &nbsp; АНАЛИТИКА</div></section>
  <section class="auth"><form id="unlock">${brand}<span class="lock">${icon('LockKeyhole')}</span><h2>Вход в аналитику</h2><p>Введите пароль магазина, чтобы открыть отчёт.</p>
  <label for="key">Пароль</label><div class="secret"><input type="password" id="key" autocomplete="current-password" spellcheck="false" autocapitalize="off" placeholder="Пароль магазина" required><button type="button" class="iconBtn" aria-label="Показать пароль" id="showKey">${icon('Eye')}</button></div>
  <div id="msg" role="alert"></div><button class="btn primary" type="submit">Открыть отчёт ${icon('ArrowRight')}</button>
  <div class="muted footnote">${icon('ShieldCheck')}<span>Данные расшифровываются в вашем браузере. Пароль остаётся на устройстве.</span></div></form></section></div>`;
  const key=$('#key'),form=$('#unlock'),msg=$('#msg'),btn=form.querySelector('[type=submit]');
  $('#showKey').onclick=e=>{let b=e.currentTarget,hide=key.type==='text';key.type=hide?'password':'text';b.innerHTML=icon(hide?'Eye':'EyeOff');b.ariaLabel=hide?'Показать пароль':'Скрыть пароль'};
  if(!window.crypto?.subtle||!window.DecompressionStream){msg.textContent='Откройте ссылку HTTPS в свежей версии Chrome, Safari или Edge.';btn.disabled=true}
  form.onsubmit=async e=>{
    e.preventDefault();btn.disabled=true;msg.textContent='Открываем данные…';
    let report;
    try{
      const enc=new TextEncoder(),c=crypto.subtle;
      const base=await c.importKey('raw',enc.encode(key.value.trim()),'PBKDF2',false,['deriveKey']);
      const aes=await c.deriveKey({name:'PBKDF2',hash:'SHA-256',salt:decode(payload.salt),iterations:payload.rounds},base,{name:'AES-GCM',length:256},false,['decrypt']);
      const raw=await c.decrypt({name:'AES-GCM',iv:decode(payload.iv),additionalData:enc.encode('mimale-dashboard-v1')},aes,decode(payload.cipher));
      report=await unpack(raw);
    }catch{msg.textContent='Не удалось открыть отчёт. Проверьте пароль.';btn.disabled=false;key.focus();return}
    key.value='';start(report)
  };
}
if(payload.plain)unpack(decode(payload.plain)).then(start).catch(()=>{root.textContent='Откройте файл в обновлённом браузере Chrome или Edge.'});
else showGate();
