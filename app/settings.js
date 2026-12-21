/* Only the owner unlocks the local controls. No API credentials in web storage. */
const localSettingsOrigin='http://127.0.0.1:53217';
const settings = (()=>{
 const utf8=new TextEncoder(), bytes=s=>utf8.encode(s);
 const b64=raw=>btoa(String.fromCharCode(...new Uint8Array(raw)));
 const roles={
   analyst:['Аналитик','Все отчёты, включая прибыль, себестоимость и рекламу. Без управления доступом.'],
   manager:['Менеджер','Продажи, возвраты, выручка и остатки по товарам. Без затрат и прибыли.'],
   stock:['Склад','Только остатки по артикулам на WB и Ozon. Без цен и продаж.']
 };
 const markets={
  WB:{title:'Wildberries',label:'Токен WB',link:'https://seller.wildberries.ru/api-integrations',
    help:'Персональный токен «Только чтение». Выберите «Финансы» и «Аналитика». Для полной статистики добавьте «Продвижение» и «Вопросы и отзывы».'},
  Ozon:{title:'Ozon Seller',label:'API-ключ Ozon',link:'https://seller.ozon.ru/app/settings/api-keys',
    help:'В разделе Seller API создайте ключ с одной ролью Admin read only. Client ID указан на этой же странице.'}
 };
 const local=location.origin===localSettingsOrigin;
 let base,section='api',seq=0,poll=0,model,working=false;
 const active=()=>S.page==='settings'&&$('#mbSettings')&&!D.access;
 const btn=(name,label,ic='',primary=false,attrs='')=>`<button type="button" class="btn ${primary?'primary':''}" data-cmd="${name}" ${attrs}>${ic?icon(ic,16):''}${label}</button>`;
 const endpoint=async (path,body,timeout=12000)=>{
   const reply=await fetch(localSettingsOrigin+path,{method:'POST',mode:'cors',credentials:'omit',
      targetAddressSpace:'loopback',cache:'no-store',redirect:'error',referrerPolicy:'same-origin',
      headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(timeout)});
   if(!reply.ok)throw Error('offline');
   return reply.json()
 };
 async function call(data){
   if(!base||D.access)throw Error('offline');
   const {salt}=await endpoint('/challenge',{});
   if(!/^[a-zA-Z0-9+/]{32}$/.test(salt))throw Error('challenge');
   const key=await crypto.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',iterations:600000,
     salt:new Uint8Array([...bytes('mimale-settings-v1:'),...decode(salt)])},base,
     {name:'AES-GCM',length:256},false,['encrypt','decrypt']);
   const iv=crypto.getRandomValues(new Uint8Array(12));
   const cipher=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:bytes('mimale-settings-request-v1')},key,bytes(JSON.stringify(data)));
   const result=await endpoint('/settings',{salt,iv:b64(iv),cipher:b64(cipher)},data.action==='status'?15000:480000);
   const clear=await crypto.subtle.decrypt({name:'AES-GCM',iv:decode(result.iv),additionalData:bytes('mimale-settings-response-v1')},key,decode(result.cipher));
   const parsed=JSON.parse(new TextDecoder().decode(clear));
   if(parsed.error)throw Object.assign(Error('rejected'),{notice:parsed.error});
   return parsed
 }
 function page(){
   return `<section id="mbSettings"><div class="stNav"><div class="stTabs" aria-label="Настройки магазина">
     <button data-section="api">${icon('Layers',17)}Подключения</button><button data-section="team">${icon('ShieldCheck',17)}Команда</button></div>
     <span>${stitchStar}Владелец</span></div>
     <p id="stNotice" role="status" hidden></p>
     <div id="stMain" aria-live="polite"></div></section>`
 }
 function stamp(v){
   return v?dt(v.slice(0,10))+' в '+esc(v.slice(11,16))+' МСК':''
 }
 function printable(text){return esc(text).replace(/\n/g,'<br>')}
 function offline(){
   const phone=matchMedia('(max-width:680px)').matches;
   return `<article class="panel stOffline"><div class="stLock">${icon('LockKeyhole',24)}</div><div>
    <h2>Настройки доступны на компьютере владельца</h2>
    <p>Откройте «Настройки» на компьютере, где установлен Mimale Baby. Если браузер запросит доступ к локальной сети, разрешите его для этого сайта.</p>
    <div class="stActions">${btn('retry','Проверить подключение','RefreshCw',true)}
    ${local||phone?'':`<a href="${localSettingsOrigin}/#settings" class="btn">${icon('ExternalLink',16)}Открыть на этом ПК</a>`}</div>
    <p class="muted">Если программа не запустилась, откройте «Планировщик заданий» Windows и запустите «Mimale Baby - Settings».</p>
    </div></article>`
 }
 function marketCard(id){
   const item=model.connections[id],meta=markets[id],good=item.connected;
   const descriptor=good?'Подключено':item.expired?'Истёк токен':item.saved?'Проверьте ключ':'Нет ключа';
   return `<article class="panel stCard">
     <div class="stHead"><span class="stTag ${id}">${id}</span>
     <div><h2>${meta.title}</h2><span class="stFlag ${good?'on':item.saved?'warn':''}">${descriptor}</span></div></div>
     <p class="stHelp">${esc(meta.help)}</p>
     <a class="link stExternal" href="${meta.link}" target="_blank" rel="noopener noreferrer">Открыть настройки API ${icon('ExternalLink',15)}</a>
     ${item.saved?`<div class="stDetail">
       ${item.checked?`<div>Проверено <b>${stamp(item.checked)}</b></div>`:''}
       ${item.expires?`<div>Срок токена <b>${dt(item.expires)}</b></div>`:''}
       ${item.permissions.length?`<p>${esc(item.permissions.join(' · '))}</p>`:''}</div>`:''}
     <form data-connect="${id}" autocomplete="off">
       ${id==='Ozon'?`<label>Client ID<input name="client" type="text" inputmode="numeric" pattern="[0-9]+" maxlength="20" required value="${esc(item.client)}" placeholder="Из настроек Ozon" autocomplete="off"></label>`:''}
       <label>${meta.label}<input name="accessToken" type="password" maxlength="16000" autocomplete="off" autocapitalize="off" spellcheck="false" ${item.saved?'':'required'} placeholder="${item.saved?'Вставьте новый ключ для замены':'Вставьте ключ из кабинета'}"></label>
       <div class="stActions"><button type="submit" class="btn primary">${icon('ShieldCheck',16)}${item.saved?'Проверить доступ':'Проверить и подключить'}</button>
       ${item.saved?btn('disconnect','Отключить','',false,`data-id="${id}"`):''}</div>
     </form></article>`
 }
 function api(){
   const ready=model.connections.WB.connected&&model.connections.Ozon.connected,job=model.job;
   const count=Object.values(model.connections).filter(x=>x.connected).length;
   return `<div class="stCards">${marketCard('WB')}${marketCard('Ozon')}</div>
     <article class="panel stRun"><div><h2>Обновление в 08:00 МСК</h2>
       <p>${job.running?esc(job.step||'Собираем отчёты…'):ready?'Оба кабинета подключены. Если компьютер выключен, проверка пройдёт после входа в Windows.':`Подключено ${count} из 2. Для общей сверки нужны обе площадки.`}</p>
       ${job.last&&!job.running&&(!ready||!job.last.includes('Ожидается'))?`<small>${printable(job.last)}</small>`:''}
     </div>${btn('refresh',job.running?'Идёт обновление':'Обновить сейчас','RefreshCw',false,!ready||job.running?'disabled':'')}</article>
     <div class="stFoot">${icon('LockKeyhole',16)}<span>Windows хранит ключи в профиле владельца. Программа только читает данные. Цены, запасы и реклама в кабинетах не меняются.</span></div>`
 }
 const person=(name,role,id)=>`<div class="stPerson"><span class="stAvatar">${id?esc(Array.from(name)[0].toUpperCase()):stitchStar}</span>
    <div class="stName"><b>${esc(name)}</b><small>${id?roles[role][0]:'Владелец · полный доступ'}</small></div>
    ${id?btn('edit','Управлять','Settings2',false,`data-id="${esc(id)}"`):`<span class="muted">Вы</span>`}</div>`;
 function team(){
   return `${model.pending?`<div class="panel stRun"><p>Изменения сохранены на компьютере. На сайте остаётся предыдущий доступ до публикации.</p>${btn('publish','Повторить публикацию','RefreshCw',true)}</div>`:''}
   <article class="panel stTeam"><div class="stRun"><div><h2>Доступ к магазину</h2><p>Сотрудников ${model.team.length} из 10. У каждого свой пароль.</p></div>
    ${btn('add','Добавить сотрудника','LockKeyholeOpen',true,model.team.length>=10?'disabled':'')}</div>
    ${person('Mimale Baby')}\n${model.team.map(x=>person(x.name,x.role,x.id)).join('')}</article>
   <article class="panel stRoles"><h2>Что видит каждая роль</h2>
    ${Object.entries(roles).map(([key,[l,d]],i)=>`<div>${icon(['ChartNoAxesCombined','ShoppingBag','Warehouse'][i],19)}<b>${l}</b><p>${d}</p></div>`).join('')}</article>
    <div class="stFoot">${icon('ShieldCheck',16)}<span>Только владелец управляет доступом и API. При смене роли выдаётся новый пароль. Старые пароли по-прежнему открывают ранее сохранённые версии отчёта.</span></div>`
 }
 function paint(){
   if(!active())return;
   document.querySelectorAll('#mbSettings [data-section]').forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.section===section)));
   $('#stMain').innerHTML=model?(section==='api'?api():team()):offline()
 }
 function notice(text='',bad=false){
   const el=$('#stNotice');
   if(el){el.hidden=!text;el.textContent=text;el.classList.toggle('bad',bad)}
 }
 function schedule(){
   clearTimeout(poll);
   if(active()&&model?.job.running)poll=setTimeout(async()=>{
     if(!active())return;
     if(working||modal.open||document.activeElement.matches('#mbSettings input'))return schedule();
     await load()
   },10000)
 }
 async function load(){
   const ticket=++seq;
   if(!model){$('#stMain').innerHTML='<div class="panel stLoading">Подключаемся к компьютеру владельца…</div>'}
   try{
     const result=await call({action:'status'});
     if(ticket!==seq||!active())return;
     model=result;notice()
   }catch(e){
     if(ticket!==seq||!active())return;
     model=null;notice(e.notice||'',true)
   }
   paint();schedule()
 }

 function dialog(title,body){
   if(modal.open)modal.close();
   popup(title,`<div class="stDialog">${body}<p id="stFeedback" role="status" hidden></p></div>`)
 }
 function issue(password,error){
   dialog('Пароль сотрудника',`<p>Скопируйте пароль сейчас и передайте его сотруднику лично. Повторно посмотреть его нельзя.</p>
   <a class="link" href="https://valeriches-gif.github.io/mimale-dashboard/" target="_blank" rel="noopener noreferrer">Сайт для входа сотрудника ${icon('ExternalLink',15)}</a>
   <input id="stPass" readonly type="text" autocomplete="off" aria-label="Пароль сотрудника">
   <div class="stActions">${btn('copy','Скопировать пароль','Copy',true)}<button data-close class="btn">Закрыть</button></div>
   <p class="${error?'neg':'muted'}">${error?'Пока доступ сохранён только на компьютере. Повторите публикацию на вкладке «Команда».':'Вход по той же ссылке станет доступен после обновления сайта. Обычно это занимает несколько минут.'}</p>`);
   const field=$('#stPass');field.value=password;
   modal.addEventListener('close',function clear(){
     if(modal.open&&field.isConnected)return;
     field.value='';modal.removeEventListener('close',clear)
   });
   modal.querySelector('[data-cmd="copy"]').onclick=async e=>{
     const b=e.currentTarget;
     field.select();
     try{await navigator.clipboard.writeText(field.value);b.textContent='Пароль скопирован'}catch{b.textContent='Нажмите Ctrl + C'}
   }
 }
 function edit(person){
   const existing=!!person,init=person?.role||'stock';
   dialog(existing?'Доступ сотрудника':'Добавить сотрудника',`<form id="stEdit" autocomplete="off">
    ${existing?`<h3>${esc(person.name)}</h3>`:'<label>Имя сотрудника<input name="person" required maxlength="64" placeholder="Например, Анна" autocomplete="off"></label>'}
    <label>Роль<select name="role">${Object.entries(roles).map(([v,[n]])=>`<option value="${v}" ${v===init?'selected':''}>${n}</option>`).join('')}</select></label>
    <p class="muted" id="stScope"></p>
    <button class="btn primary" type="submit">${existing?'Сменить роль и пароль':'Создать доступ'}</button>
    ${existing?`<div class="stActions">${btn('reset','Новый пароль','RefreshCw')}${btn('delete','Закрыть доступ')}</div>`:''}</form>`);
   const form=$('#stEdit'),select=form.elements.role;
   select.onchange=()=>{
     $('#stScope').textContent=roles[select.value][1];
     form.querySelector('[type=submit]').disabled=existing&&select.value===init
   };
   select.onchange();
   form.onsubmit=e=>{
     e.preventDefault();
     if(!existing)return run({action:'create',name:form.elements.person.value.trim(),role:select.value});
     confirmAction({action:'role',role:select.value,id:person.id},'Сменить роль и пароль?',
       person.name+' получит роль «'+roles[select.value][0]+'». Старый пароль не откроет новые отчёты.')
   };
   if(existing){
     form.querySelector('[data-cmd="reset"]').onclick=()=>confirmAction({action:'reset',id:person.id},
      'Выдать новый пароль?',person.name+' сможет открыть следующие версии отчёта только с новым паролем.');
     form.querySelector('[data-cmd="delete"]').onclick=()=>confirmAction({action:'delete',id:person.id},
      'Закрыть доступ?',person.name+' потеряет доступ к новым версиям после публикации. Ранее сохранённые копии останутся доступны.')
   }
 }
 function confirmAction(command,title,text){
   dialog(title,`<p>${esc(text)}</p><div class="stActions">${btn('yes','Подтвердить','Check',true)}<button class="btn" data-close>Отмена</button></div>`);
   modal.querySelector('[data-cmd="yes"]').onclick=()=>run(command)
 }
 async function run(cmd){
   if(working)return;
   working=true;++seq;clearTimeout(poll);
   const inModal=modal.open;
   const text=cmd.action==='connect'?'Проверяем права и товары…':cmd.action==='refresh'?'Запускаем сверку…':cmd.action==='disconnect'?'Отключаем кабинет…':'Готовим зашифрованные отчёты и публикуем изменения…';
   const freeze=e=>e.preventDefault();
   const controls=[...document.querySelectorAll('#mbSettings button:not(:disabled),#mbSettings input:not(:disabled),#modal button:not(:disabled),#modal select:not(:disabled),#modal input:not(:disabled)')];
   controls.forEach(x=>x.disabled=true);
   if(inModal){modal.addEventListener('cancel',freeze);const f=$('#stFeedback');f.hidden=false;f.textContent=text;f.className='muted'}
   else notice(text);
   try{
     const result=await call(cmd);
     const {issued,publishError,...next}=result;
     model=next;
     if(inModal&&modal.open)modal.close();
     if(active()){
       paint();
       notice(publishError||({connect:'Ключ проверен и сохранён на этом ПК.',disconnect:'Ключ удалён с этого компьютера.',refresh:'Выгрузка началась. Можно закрыть вкладку.'}[cmd.action]||'Изменения отправлены на сайт. Обновление займёт несколько минут.'),!!publishError)
     }
     if(issued)issue(issued,publishError)
   }catch(e){
     const error=e.notice||'Нет ответа от компьютера владельца. Проверьте подключение и обновите список перед повтором.';
     if(inModal&&$('#stFeedback')){const f=$('#stFeedback');f.hidden=false;f.className='neg';f.textContent=error}
     else notice(error,true)
   }finally{
     modal.removeEventListener('cancel',freeze);
     controls.forEach(x=>x.disabled=false);
     working=false;schedule()
   }
 }
 function bind(){
   const el=$('#mbSettings');
   if(!el||D.access)return;
   model=null;
   el.onclick=e=>{
     const b=e.target.closest('button');
     if(!b||working)return;
     if(b.dataset.section){
       section=b.dataset.section;notice();paint();return
     }
     const id=b.dataset.id;
     switch(b.dataset.cmd){
      case 'retry':return load();
      case 'disconnect':return confirmAction({action:'disconnect',market:id},'Отключить '+markets[id].title+'?',
        'Ключ будет удалён с этого компьютера. Сверка остановится до повторного подключения. Сам ключ в кабинете останется действующим.');
      case 'refresh':return run({action:'refresh'});
      case 'publish':return run({action:'publish'});
      case 'add':return edit(null);
      case 'edit':return edit(model.team.find(x=>x.id===id))
     }
   };
   el.oninput=e=>{
     const f=e.target.closest('[data-connect]');
     if(f&&model.connections[f.dataset.connect].saved){
       const b=f.querySelector('[type=submit]');b.textContent=f.elements.accessToken.value?'Проверить и заменить':'Проверить доступ'
     }
   };
   el.onsubmit=e=>{
     e.preventDefault();
     const form=e.target;
     if(!form.dataset.connect||working)return;
     const key=form.elements.accessToken.value.trim();
     form.elements.accessToken.value='';
     run({action:'connect',market:form.dataset.connect,key,client:form.elements.client?.value.trim()||''})
   };
   if(!base){paint();return}
   load()
 }
 return {page,bind,access:key=>{base=key}}
})();
const settingsAccess=settings.access,settingsPage=settings.page,bindSettings=settings.bind;
