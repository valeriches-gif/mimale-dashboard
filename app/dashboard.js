const $=s=>document.querySelector(s), root=$('#root'),modal=$('#modal'),tip=$('#tip');
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon=(name,size=18)=>`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name]||''}</svg>`;
const num=(v,d=0)=>v==null||!Number.isFinite(v)?'—':v.toLocaleString('ru-RU',{minimumFractionDigits:d,maximumFractionDigits:d});
const rub=(v,d=0)=>v==null||!Number.isFinite(v)?'—':num(v,d)+' ₽',pct=v=>v==null?'—':num(v*100,1)+'%',div=(a,b)=>b>0?a/b:null;
const sum=(a,f)=>a.reduce((s,x)=>s+(f(x)??0),0),money=v=>Math.round((v+Number.EPSILON)*100)/100;
const date=s=>new Date(s+'T00:00:00Z'),iso=d=>new Date(d).toISOString().slice(0,10),ms=86400000,shift=(s,k)=>iso(+date(s)+k*ms);
const months='янв фев мар апр май июн июл авг сен окт ноя дек'.split(' '),monthNames='Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь'.split(' ');
const dt=(s,year=true)=>s?date(s).toLocaleDateString('ru-RU',{day:'numeric',month:'short',...(year?{year:'numeric'}:{}),timeZone:'UTC'}).replace(' г.','').replace('.',''):'—';
const range=(a,b)=>a===b?dt(b):a.slice(0,7)===b.slice(0,7)?Number(a.slice(-2))+'–'+dt(b):dt(a,a.slice(0,4)!==b.slice(0,4))+' – '+dt(b);
const navs=[['home','Обзор','LayoutGrid'],['fin','Финансы','Wallet'],['goods','Товары','Package'],['stock','Остатки','Warehouse'],['prices','Цены Ozon','Tag'],['ads','Спрос и реклама','ChartNoAxesCombined'],['data','Данные и расчёты','Database'],['settings','Настройки','Settings2']];
const titles={home:'Обзор магазина',fin:'Финансы',goods:'Товары',stock:'Остатки',prices:'Цены Ozon',ads:'Спрос и реклама',data:'Данные и расчёты',settings:'Настройки'};
const palette={WB:'#a35295',Ozon:'#3e7ec9',both:'#814d38',result:'#337b62',units:'#975483',log:'#b96c45'};
const badge=m=>`<span class="badge ${m==='WB'?'wb':'oz'}">${m==='WB'?'WB':'Ozon'}</span>`;
let D,idx,all,view,compare,periodRows,groups,exportRows=[],exportName;
const S={page:'home',market:'both',from:null,to:null,metric:'turn',bin:'auto',term:'',filter:'any',sort:'result',desc:true,stockMode:'model',priceStatus:'live'};
function start(report,keep=false){
 const prior=D;
 if(report.access&&report.access.role!=='analyst'){D=report;window.showStaff(report);return}
 D=report;idx=new Map(D.items.map(i=>[i.m+i.id,i]));
 all=D.rows.map(([day,m,id,sold,ret,turn,log,ad,pay,fee,store,bank])=>{
   const units=sold-ret,cost=units*(idx.get(m+id)?.unit??0);
   return {day,m,id,sold,ret,units,turn,log,ad,pay,fee,store,bank,cost,result:pay-cost,common:id?0:-pay};
 });
 if(keep){
   if(S.to===prior.end)S.to=D.end;
   render();return
 }
 S.from=D.start;S.to=D.end;
 S.page=allowedNav().some(n=>n[0]===location.hash.slice(1))?location.hash.slice(1):'home';
 render();
}
const fields=['turn','result','units','sold','ret','log','cost','ad','bank','store','fee','pay','common'];
function stats(rows){
 const a=Object.fromEntries(fields.map(k=>[k,0]));
 for(const r of rows)for(const k of fields)a[k]+=r[k];
 for(const k of fields)a[k]=money(a[k]);a.margin=div(a.result,a.turn);a.mean=div(a.turn,a.units);a.per=div(a.result,a.units);
 a.other=money(a.turn-a.pay-a.log-a.ad-a.bank-a.store-a.fee);
 return a
}
function by(a,key){const map=new Map();for(let x of a){let k=key(x);if(!map.has(k))map.set(k,[]);map.get(k).push(x)}return map}
function calc(){
 const match=x=>S.market==='both'||S.market===x.m;
 periodRows=all.filter(x=>match(x)&&x.day>=S.from&&x.day<=S.to);
 view=stats(periodRows);groups=by(periodRows.filter(x=>x.id),x=>x.m+x.id);
 const n=(date(S.to)-date(S.from))/ms+1;
 let prevFrom=shift(S.from,-n),prevTo=shift(S.from,-1);
 if(S.from.endsWith('-01')&&S.from.slice(0,7)===S.to.slice(0,7)){
  prevFrom=prevTo.slice(0,7)+'-01';
  if(!shift(S.to,1).endsWith('-01'))prevTo=shift(prevFrom,Math.min(n,+prevTo.slice(-2))-1)
 }
 compare=prevFrom<(S.market==='Ozon'?D.extra.ozonFirst:D.start)?null:{...stats(all.filter(x=>match(x)&&x.day>=prevFrom&&x.day<=prevTo)),label:range(prevFrom,prevTo)};
}
function timeSeries(rows,mode,from=S.from,to=S.to){
 let n=(date(to)-date(from))/ms+1;
 if(mode==='auto')mode=n>100?'months':n>34?'weeks':'days';
 const days=by(rows,x=>x.day),out=[];
 for(let day=from;day<=to;){
   const a=day;let b=mode==='days'?a:mode==='weeks'?shift(a,6):iso(Date.UTC(+a.slice(0,4),+a.slice(5,7),0));if(b>to)b=to;
   let bucket=[];for(;day<=b;day=shift(day,1))bucket.push(...(days.get(day)||[]));
   out.push({a,b,label:mode==='months'?months[+a.slice(5,7)-1]:a.slice(8)+'.'+a.slice(5,7),...stats(bucket)})
 }return out
}
const allowedNav=()=>D.access?navs.filter(n=>n[0]!=='settings'):navs;
function choosePage(page,filter='any'){
 if(!allowedNav().some(n=>n[0]===page)||D.access&&D.access.role!=='analyst')return;
 const leavingSettings=S.page==='settings'&&page!=='settings';
 Object.assign(S,{page,term:'',filter,sort:'result',desc:true,priceStatus:filter==='changed'?'changed':'live'});
 history.replaceState(null,'','#'+page);if(modal.open)modal.close();render();window.scrollTo(0,0)
 if(leavingSettings)window.dispatchEvent(new Event('checkReport'))
}
window.addEventListener('hashchange',()=>{if(D&&!modal.open)choosePage(location.hash.slice(1)||'home')});
const timed=()=>['home','fin','goods'].includes(S.page);
function shell(){
 let side=allowedNav().map(([id,label,ico],j)=>`${j===4?'<span class="navLabel">Продажи</span>':j===6?'<div class="divider"></div>':''}<button data-page="${id}" class="navBtn ${S.page===id?'on':''}" ${S.page===id?'aria-current="page"':''}>${icon(ico,19)}${label}</button>`).join('');
 return `<div class="layout"><div id="shade"></div><aside>${brand}<div class="navLabel">Мой магазин</div><nav>${side}</nav>
 <div class="sideFoot"><button data-page="data" class="sync"><i></i><span>Финансы по<br><strong>${dt(D.end)}</strong></span>${icon('ChevronRight',15)}</button>
 <div class="account"><span class="avatar">${stitchStar}</span><div><b>${esc(D.access?.name||'Mimale Baby')}</b><small>${D.access?'Аналитик':'Владелец'}</small></div>${payload.plain?'':`<button class="iconBtn" data-lock aria-label="Выйти" title="Выйти">${icon('LockKeyhole',16)}</button>`}</div></div></aside>
 <section class="workspace"><div class="mobileBrand"><button id="burger" aria-label="Открыть меню" class="iconBtn">${icon('Menu',22)}</button>${brand}${payload.plain?'<span class="slot"></span>':`<button class="iconBtn" data-lock aria-label="Выйти">${icon('LockKeyhole')}</button>`}</div><header class="topbar"><h1>${titles[S.page]}</h1><div class="actions">
 ${timed()?`<button id="calendar" class="btn">${icon('CalendarDays',17)}${range(S.from,S.to)}${icon('ChevronDown',14)}</button>`:''}
 ${['ads','data','settings'].includes(S.page)?'':`<button class="btn primary" id="export" title="Скачать CSV" aria-label="Скачать CSV">${icon('Download',16)}<span>Экспорт</span></button>`}
</div></header>
 ${timed()?`<div class="filters"><div class="seg" id="market">${[['both','Все площадки'],['WB','Wildberries'],['Ozon','Ozon']].map(([key,title])=>`<button class="${key===S.market?'active':''}" data-market="${key}">${key!=='both'?`<i class="dot" style="background:${palette[key]}"></i>`:''}${title}</button>`).join('')}</div>
 <span class="caption">${compare?'Сравнение с '+compare.label:'По датам финансовых отчётов'}</span></div>`:''}
 ${S.page==='home'?syncStatus():''}<div id="content" class="stack"></div><footer><span>Mimale Baby</span><button class="link openPhone" data-phone>Открыть на телефоне</button><button class="link" data-page="data">Как считаются показатели ${icon('CircleHelp',14)}</button></footer></section></div>`
}
function render(){
 tip.hidden=true;graphs=[];calc();exportRows=[];root.innerHTML=shell();
 $('#content').innerHTML=({home:overview,fin:finance,goods:products,stock:inventory,prices:pricing,ads:()=>window.marketingView(D),data:sources,settings:settingsPage})[S.page]();
 $('#burger').onclick=()=>$('.layout').classList.add('showNav');$('#shade').onclick=()=>$('.layout').classList.remove('showNav');
 if($('#calendar'))$('#calendar').onclick=calendar;
 if($('#export'))$('#export').onclick=()=>saveCsv(exportRows,exportName);
 if(S.page==='ads')window.bindMarketing(D);
 if(['stock','prices','goods'].includes(S.page))bindCatalog();
 if(S.page==='fin')bindScenario();
 if(S.page==='settings')bindSettings();
 wireCharts();
}
function saveCsv(rows,name){
 if(!rows.length)return;
 const cell=v=>{let s=typeof v==='number'?String(money(v)).replace('.',','):String(v??'');if(typeof v!=='number'&&/^[\s]*[=@+\-]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'};
 const a=document.createElement('a'),url=URL.createObjectURL(new Blob(['\ufeff'+rows.map(r=>r.map(cell).join(';')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
 a.href=url;a.download='Mimale_'+name+'.csv';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000)
}
function popup(title,body,wide=false){
 modal.className=wide?'wide':'';modal.innerHTML=`<div class="row modalHead"><h2>${esc(title)}</h2><button class="iconBtn" aria-label="Закрыть" data-close>${icon('X',20)}</button></div>${body}`;modal.showModal()
}
modal.addEventListener('click',e=>{if(e.target===modal){let r=modal.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)modal.close()}});
function calendar(){
 let picks=[['Весь период',D.start,D.end],...([7,30,90].map(n=>['За '+n+' дней',shift(D.end,1-n),D.end]))];
 for(let d=D.end;d>=D.start;d=shift(d.slice(0,7)+'-01',-1))picks.push([monthNames[+d.slice(5,7)-1]+' '+d.slice(0,4),d.slice(0,7)+'-01',d]);
 popup('Период отчёта',`<p class="muted">Последняя выгрузка по ${dt(D.end)} включительно.</p><div class="picks">${picks.filter(x=>x[1]>=D.start).map(([label,a,b])=>`<button class="btn ${a===S.from&&b===S.to?'sel':''}" data-dates="${a},${b}">${label}</button>`).join('')}</div>
 <form id="dates"><div class="dateInputs">${[['С',S.from],['По',S.to]].map(([l,v],i)=>`<label>${l}<input id="date${i}" type="date" min="${D.start}" max="${D.end}" value="${v}" required></label>`).join('')}</div><button class="btn primary">Применить</button></form>`);
 const apply=(a,b)=>{if(a>b){$('#date1').setCustomValidity('Укажите дату не раньше начала периода');$('#date1').reportValidity();return}S.from=a;S.to=b;S.bin='auto';modal.close();render()};
 modal.querySelectorAll('[data-dates]').forEach(x=>x.onclick=()=>apply(...x.dataset.dates.split(',')));
 $('#dates').oninput=()=>$('#date1').setCustomValidity('');
 $('#dates').onsubmit=e=>{e.preventDefault();apply($('#date0').value,$('#date1').value)}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.hasAttribute('data-close'))modal.close();
 if(b.hasAttribute('data-phone'))popup('Открыть на телефоне',$('#qr').innerHTML);
 if(b.hasAttribute('data-lock'))location.reload();
 if(b.dataset.page)choosePage(b.dataset.page);
 if(b.dataset.jump)choosePage(b.dataset.jump,b.dataset.filter);
 if(b.dataset.market){S.market=b.dataset.market;render()}
 if(b.dataset.metric){S.metric=b.dataset.metric;render()}
 if(b.dataset.sku)showItem(b.dataset.sku);
 if(b.dataset.price)priceModal(b.dataset.price);
});
