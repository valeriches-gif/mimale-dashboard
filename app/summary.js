const measures={
 turn:['Продажи','BadgeRussianRuble','#986048'],result:['Результат','TrendingUp','#397964'],units:['Выкуплено, шт.','ShoppingBag','#9b567a'],log:['Логистика','Truck','#b06a38']
};
const value=(v,k)=>k==='units'?num(v):rub(v);
function ribbon(values,color){
 let min=Math.min(...values),delta=Math.max(...values)-min||1;
 if(values.length<2)return '';
 let pts=values.map((v,i)=>[i*76/(values.length-1),23-19*(v-min)/delta]);
 let d=curve(pts);
 return `<svg class="ribbon" viewBox="-1 0 78 28" aria-hidden="true"><path d="${d} L76 28 L0 28Z" fill="${color}" opacity=".10"/><path d="${d}" fill="none" stroke="${color}" stroke-width="1.9" stroke-linecap="round"/></svg>`;
}
function curve(pts){
 let d='M'+pts[0].join(' ');
 for(let i=1;i<pts.length;i++){
   let [a,b]=pts[i-1],[x,y]=pts[i],t=(x-a)*.37;
   d+=` C${a+t} ${b},${x-t} ${y},${x} ${y}`
 }return d
}
function change(k){
 if(!compare||compare[k]<=0)return '';
 const v=view[k]/compare[k]-1;
 return `<span class="delta ${(k==='log'?-1:1)*v<0?'negative':''}">${v>0?'↗':v<0?'↘':'='} ${pct(Math.abs(v))}</span>`
}
function metrics(){
 let note={turn:'После возвратов',result:'Маржа '+pct(view.margin),units:num(view.ret)+' возвр. из '+num(view.sold),log: pct(div(view.log,view.turn))+' от продаж'};
 const groups=timeSeries(periodRows,'auto');
 return `<div class="kpis">${Object.entries(measures).map(([k,[label,ic,col]])=>`<button class="kpi metric ${k===S.metric?'selected':''}" data-metric="${k}" aria-pressed="${k===S.metric}" style="--tint:${col}"><div class="metricTop"><span class="bubble">${icon(ic,17)}</span>${label}</div><strong class="${view[k]<0?'neg':''}">${value(view[k],k)}</strong><div class="bottom"><small>${change(k)||note[k]}</small>${ribbon(groups.map(x=>x[k]),col)}</div></button>`).join('')}</div>`
}
const short=v=>Math.abs(v)>=1e6?num(v/1e6,v%1e6?1:0)+' млн':Math.abs(v)>=1000?num(v/1000,v%1000?1:0)+' тыс.':num(v,v%1?1:0);
const channelName=m=>m==='WB'?'Wildberries':'Ozon';
const keyLabel=(m,label)=>`<span class="legend"><i class="dot" style="background:${palette[m]}"></i>${label??channelName(m)}</span>`;
const channels=()=>S.market==='both'?['WB','Ozon']:[S.market];
let graphs=[];
function plot(series,metric,small=false){
 const id=graphs.push({series,metric})-1;
 return `<div class="plot ${small?'mini':''}" data-graph="${id}"></div>`
}
function drawGraph(el){
 let id=+el.dataset.graph,spec=graphs[id];if(!spec)return;
 let {series,metric}=spec,w=el.clientWidth,h=el.clientHeight;
 if(!w||!h)return;
 let mobile=w<420, left=mobile?64:72,right=w-21,top=13,bot=h-30;
 let values=series.flatMap(s=>s.values.map(o=>o[metric])),n=series[0].values.length;
 let mx=Math.max(0,...values),mn=Math.min(0,...values);
 let unit=10**Math.floor(Math.log10((mx-mn||4)/4)),step=[1,1.25,1.5,2,2.5,3,4,5,6,8,10].find(a=>a*unit>=(mx-mn||4)/4)*unit;
 if(metric==='units')step=Math.max(1,Math.ceil(step));
 let upper=Math.ceil(mx/step)*step,lower=Math.floor(mn/step)*step;if(upper===lower)upper=4*step;
 const X=i=>left+(right-left)*(n===1?.5:i/(n-1)),Y=v=>bot-(bot-top)*(v-lower)/(upper-lower);
 let svg='';
 for(let k=lower;k<=upper+step*.001;k+=step){
  svg+=`<path d="M${left} ${Y(k)}H${right}" stroke="${k===0?'#dfd7ce':'#e8e1da'}" stroke-dasharray="${k===0?'none':'3 4'}"/><text x="${left-12}" y="${Y(k)+4}" text-anchor="end">${short(k)}</text>`
 }
 let gap=Math.ceil(n/Math.max(3,Math.floor((right-left)/52)));
 series[0].values.forEach((v,i)=>{if(i%gap===0&&(n-i>gap*.65||i===n-1)||i===n-1)svg+=`<text x="${X(i)}" y="${h-6}" text-anchor="middle">${v.label}</text>`});
 for(let [j,s] of series.entries()){
  let pts=s.values.map((o,i)=>[X(i),Y(o[metric]),o.b]).filter(o=>s.key!=='Ozon'||o[2]>=D.extra.ozonFirst);
  if(!pts.length)continue;
  const path=curve(pts.map(([x,y])=>[x,y])),gid='shade'+id+'-'+j;
  svg+=`<defs><linearGradient x1="0" x2="0" y1="0" y2="1" id="${gid}"><stop offset="0" stop-color="${s.color}" stop-opacity=".16"/><stop offset="1" stop-color="${s.color}" stop-opacity=".015"/></linearGradient></defs>
  <path d="${path} L${pts.at(-1)[0]} ${Y(0)} H${pts[0][0]} Z" fill="url(#${gid})"/>
  <path d="${path}" fill="none" stroke="${s.color}" stroke-width="3" stroke-linejoin="round"/>`;
  if(n<=16)for(let [x,y] of pts)svg+=`<circle cx="${x}" cy="${y}" r="3.7" stroke="${s.color}" stroke-width="2" fill="white"/>`;
 }
 el.innerHTML=`<svg role="img" aria-label="Динамика показателя по периодам" width="${w}" height="${h}">${svg}<path class="hair" stroke="#9b8270" stroke-dasharray="4 3" visibility="hidden"/></svg>`;
 let hair=el.querySelector('.hair'),focus=n-1;
 const show=i=>{
   const period=series[0].values[i],r=el.getBoundingClientRect();focus=i;
   hair.setAttribute('d',`M${X(i)} ${top}V${bot}`);hair.setAttribute('visibility','visible');
   tip.innerHTML=`<b>${range(period.a,period.b)}</b>`+series.map(s=>`<div>${keyLabel(s.key,s.title)}<strong>${s.key==='Ozon'&&period.b<D.extra.ozonFirst?'до запуска':value(s.values[i][metric],metric)}</strong></div>`).join('');
   tip.hidden=false;tip.style.left=Math.max(6,Math.min(innerWidth-tip.offsetWidth-8,r.left+X(i)-tip.offsetWidth/2))+'px';tip.style.top=Math.max(6,r.top-tip.offsetHeight+44)+'px';
 };
 el.tabIndex=0;el.onpointermove=e=>show(Math.max(0,Math.min(n-1,Math.round((e.clientX-el.getBoundingClientRect().left-left)/(right-left)*(n-1)))));
 el.onblur=el.onpointerleave=()=>{tip.hidden=true;hair.setAttribute('visibility','hidden')};
 el.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(Math.min(n-1,Math.max(0,focus+(e.key==='ArrowLeft'?-1:1))))}if(e.key==='Escape')el.onblur()};
}
const resizeGraph=new ResizeObserver(es=>es.forEach(e=>drawGraph(e.target)));
function wireCharts(){
 resizeGraph.disconnect();document.querySelectorAll('.plot').forEach(el=>{drawGraph(el);resizeGraph.observe(el)});
 if($('#bin'))$('#bin').onchange=e=>{S.bin=e.target.value;render()};
}
window.addEventListener('scroll',()=>tip.hidden=true,{passive:true});
function trend(){
 const series=channels().map(m=>({key:m,color:palette[m],title:channelName(m),values:timeSeries(periodRows.filter(r=>r.m===m),S.bin)}));
 const bars={turn:'Динамика продаж',units:'Выкупы после возвратов',result:'Динамика результата',log:'Расходы на логистику'};
 return `<article class="panel trend"><div class="row"><h2>${bars[S.metric]}</h2><select id="bin" aria-label="Группировка">${[['auto','Авто'],['days','По дням'],['weeks','По неделям'],['months','По месяцам']].map(([key,l])=>`<option value="${key}" ${key===S.bin?'selected':''}>${key==='auto'?'Авто · '+((date(S.to)-date(S.from))/ms>=100?'месяцы':(date(S.to)-date(S.from))/ms>=34?'недели':'дни'):l}</option>`).join('')}</select></div>
 <div class="chartLegend">${series.map(s=>keyLabel(s.key)).join('')}<span>${S.metric==='units'?'шт.':'₽'}</span></div>${plot(series,S.metric)}</article>`
}
function splitCard(){
 let amounts=channels().map(m=>[m,stats(periodRows.filter(r=>r.m===m))]);
 let data=S.market==='both'?amounts.map(([m,r])=>[channelName(m),r.turn,palette[m]]):[['Себестоимость',view.cost,'#9279a1'],['Удержания',view.turn-view.pay,'#d6a177'],['Результат',view.result,'#3c8d70']];
 let total=sum(data,x=>Math.max(0,x[1])),a=0;
 let segments=data.map(([m,v,col])=>{let b=a;a+=Math.max(0,v)*100/(total||1);return `<circle cx="74" cy="74" r="60" pathLength="100" stroke="${col}" fill="none" stroke-width="18" stroke-dasharray="${Math.max(0,a-b-(a-b<100?.5:0))} 100" stroke-dashoffset="${-b}" transform="rotate(-90 74 74)"/>`}).join('');
 return `<article class="panel split"><h2>${S.market==='both'?'Доли продаж':'Структура продаж'}</h2><div class="pieWrap"><div class="donut"><svg viewBox="0 0 148 148"><circle cx="74" cy="74" r="60" fill="none" stroke="#f1ece6" stroke-width="18"/>${segments}</svg><div><b>${short(view.turn)}</b><small>продажи, ₽</small></div></div></div>
 <div class="splitRows">${data.map(([m,v,c])=>`<div><span class="legend"><i class="dot" style="background:${c}"></i>${m}</span><b>${rub(v)}</b><span>${v<0||total-view.turn>.01?'—':pct(div(v,view.turn))}</span></div>`).join('')}</div></article>`
}
function periodExport(series){
 exportRows=[['С','По','Площадка','Продажи, ₽','Выкупы с учётом возвратов','Возвраты','Логистика','Реклама WB','Хранение','Штрафы','Эквайринг','Прочие удержания и комиссии','До себестоимости','Себестоимость','Результат','Маржа, %']];
 for(let m of channels())for(let x of timeSeries(periodRows.filter(r=>r.m===m),series)){
  if(m==='Ozon'&&x.b<D.extra.ozonFirst)continue;
  exportRows.push([x.a,x.b,m,x.turn,x.units,x.ret,x.log,x.ad,x.store,x.fee,x.bank,x.other,x.pay,x.cost,x.result,x.margin===null?'':x.margin*100])
 }
 exportName=S.page+'_'+S.from+'_'+S.to;
}
const go=(page,label)=>`<button class="link" data-page="${page}">${label} ${icon('ArrowRight',15)}</button>`;
function overview(){
 periodExport(S.bin);
 const results=productStats().filter(x=>x.turn>0||x.pay!==0),best=results.slice().sort((a,b)=>b.result-a.result).slice(0,5),low=results.filter(x=>x.result<-.01);
 const picks=best.map((x,j)=>`<tr><td><button data-sku="${x.key}" class="skuTitle">${swatch(x)}${esc(x.n)}</button></td><td>${badge(x.m)}</td><td>${num(x.units)}</td><td class="${x.result<0?'neg':'pos'}">${rub(x.result)}</td></tr>`).join('');
 const risks=stockDiff(),below=D.prices.rows.filter(x=>x.stage==='live'&&x.limit!=null&&x.limit<x.guard);
 return metrics()+`<div class="major">${trend()}${splitCard()}</div>
 <div class="major"><section class="panel"><div class="row"><h2>Лидеры по вкладу</h2>${go('goods','Все товары')}</div>
 <p class="muted hint">После себестоимости, до общих расходов кабинета</p>
 <div class="tablewrap"><table class="leaders"><thead><tr><th>Товар</th><th>Канал</th><th>Шт.</th><th>Вклад</th></tr></thead><tbody>${picks||'<tr><td colspan="4">Нет продаж в этом периоде</td></tr>'}</tbody></table></div></section>
 <section class="panel"><h2>Что проверить</h2><div class="alerts">
 ${alertLink('goods','TrendingDown','Результат по товарам',low.length?num(low.length)+' поз. в минусе на '+rub(-sum(low,x=>x.result)):'Нет позиций с убытком','red','loss')}
 ${alertLink('stock','Boxes','Общий остаток FBS',num(risks)+' моделей с риском нехватки','orange','risk')}
 ${alertLink('prices','Tag','Ограничения Ozon',below.length?num(below.length)+' ниже расчётного порога':'Сверить изменения по '+D.prices.rows.filter(x=>x.previous).length+' позициям','blue','changed')}
 </div><div class="hint muted">Остатки и цены по датам снимков</div></section></div>
 <div class="note">${icon('Info',17)}<span>Результат учитывает себестоимость и расходы площадок. Налоги, внешние расходы и финансирование исключены. ${D.extra.wbPreliminaryFrom&&S.to>=D.extra.wbPreliminaryFrom&&S.market!=='Ozon'?'Данные WB с '+dt(D.extra.wbPreliminaryFrom)+' предварительные.':''} ${S.from<D.extra.ozonFirst&&S.market!=='WB'?'Ozon работает с августа.':''}</span></div>`
}
function alertLink(page,ic,title,txt,cls,filter){return `<button data-jump="${page}" data-filter="${filter}" class="alert"><span class="bubble ${cls}">${icon(ic)}</span><span><b>${title}</b><small>${txt}</small></span>${icon('ChevronRight',16)}</button>`}
function stockDiff(){return D.items.filter(i=>i.m==='WB'&&i.actual!=null&&i.fbs!=null&&i.fbs+sum(D.items.filter(x=>x.m==='Ozon'&&x.parent===i.id),x=>x.fbs)>i.actual).length}
function finance(){
 periodExport('months');const x=view;
 const charges=[['Комиссии, корректировки и прочие услуги',x.other,'#805b49'],['Логистика',x.log,'#d58d60'],['Реклама WB',x.ad,'#a3659a'],['Эквайринг',x.bank,'#5b969e'],['Хранение',x.store,'#877b69'],['Штрафы',x.fee,'#c36461']];
 let lines=[['Продажи после возвратов',x.turn],...charges.map(([name,v])=>[name,-v]),['После расходов площадок',x.pay],['Себестоимость',-x.cost],['Результат до налогов',x.result]];
 const credit=D.extra.credit.filter(r=>S.market!=='Ozon'&&r[0]>=S.from&&r[0]<=S.to);
 return `<div class="kpis">${[['Продажи',rub(x.turn),'В ценах продавца'],['После удержаний',rub(x.pay),pct(div(x.pay,x.turn))+' от продаж'],['Себестоимость',rub(x.cost),num(x.units)+' шт. нетто'],['Результат',rub(x.result),'Маржа '+pct(x.margin)]].map(([l,v,h])=>kpi(l,v,h)).join('')}</div>
 <div class="grid2"><article class="panel"><h2>От продаж до результата</h2><div class="bridge">${lines.map(([k,v],i)=>`<div class="${[0,7,9].includes(i)?'strong':''}"><span>${k}</span><b class="${i===9?(v<0?'neg':'pos'):''}">${rub(v,2)}</b></div>`).join('')}</div></article>
 <article class="panel"><h2>Расходы площадок</h2><p class="hint muted">Доля от продаж в ценах продавца</p><div class="expenses">${charges.map(([name,v,col])=>`<div><div class="row"><span>${name}</span><b>${pct(div(v,x.turn))}</b></div><div class="bar"><i style="width:${Math.min(100,Math.max(0,100*(div(v,x.turn)||0)))}%;background:${col}"></i></div></div>`).join('')}</div><p class="hint muted">Комиссии и прочие услуги включают разницу между ценой продавца и начислениями с учётом компенсаций.</p></article></div>
 <section class="panel"><h2>Финансы по месяцам</h2><div class="tablewrap"><table><thead><tr><th>Месяц</th><th>Шт.</th><th>Продажи</th><th>Удержания</th><th>Себестоимость</th><th>Результат</th><th>Маржа</th></tr></thead><tbody>${timeSeries(periodRows,'months').map(a=>`<tr><td>${range(a.a,a.b)}</td><td>${num(a.units)}</td><td>${rub(a.turn,2)}</td><td>${rub(a.turn-a.pay,2)}</td><td>${rub(a.cost)}</td><td class="${a.result<0?'neg':'pos'}">${rub(a.result,2)}</td><td>${pct(a.margin)}</td></tr>`).join('')}</tbody></table></div></section>
 <div class="grid2"><article class="panel"><h2>Сценарий расходов</h2><p class="muted hint">Введите суммы за выбранный период. Они действуют только в этом расчёте.</p><div class="dateInputs"><label>Налог, ₽<input min="0" step="0.01" value="0" type="number" id="tax"></label><label>Прочие расходы, ₽<input min="0" step="0.01" type="number" value="0" id="outside"></label></div><div class="row"><b>Останется</b><strong id="remaining"></strong></div></article>
 <article class="panel"><h2>Финансирование WB</h2><div class="bridge"><div>Погашение долга <b>${rub(sum(credit,r=>r[1]),2)}</b></div><div>Проценты <b>${rub(sum(credit,r=>r[2]),2)}</b></div></div><p class="muted hint">Эти удержания показаны отдельно от результата магазина. Расходы на рекламу отражены по финансовым списаниям WB.</p></article></div>`
}
function kpi(label,v,sub){return `<div class="kpi"><div class="muted">${label}</div><strong>${v}</strong><small>${sub}</small></div>`}
function bindScenario(){
 const calc=()=>{let values=[$('#tax'),$('#outside')].map(e=>e.valueAsNumber);$('#remaining').textContent=values.every(x=>Number.isFinite(x)&&x>=0)?rub(view.result-values[0]-values[1],2):'Проверьте суммы'};
 $('#tax').oninput=$('#outside').oninput=calc;calc();
}
function sources(){
 const e=D.extra;
 return `<article class="panel"><h2>Покрытие данных</h2><div class="bridge">${[['Финансы Wildberries',range(D.start,e.wbEnd)],['Финансы Ozon с запуска',range(e.ozonFirst,e.ozonEnd)],['WB · воронка по',dt(D.marketingDates?.wbFunnel||D.baseline)],['WB · реклама по',dt(D.marketingDates?.wbAds||D.baseline)],['WB · отзывы по',dt(D.marketingDates?.wbReviews||D.baseline)],['Ozon · заказы по',dt(D.marketingDates?.ozOrders||D.baseline)],['Остатки WB / Ozon',dt(D.stockDates.WB)+' / '+dt(D.stockDates.Ozon)],['Пересчёт инвентаризации · снимок',dt(D.inventoryDate)],['Последняя проверка цен Ozon',dt(D.prices.date)],['Себестоимость · неделя',D.costWeek]].map(([l,v])=>`<div><span>${l}</span><b>${v}</b></div>`).join('')}</div>
 <p class="hint muted">Используется сохранённая выгрузка. Общий финансовый период заканчивается ${dt(D.end)}. ${e.wbPreliminaryFrom?'WB с '+dt(e.wbPreliminaryFrom)+' предварительный.':''} Физический пересчёт и себестоимость обновляются вручную.</p>
 ${e.warnings.map(x=>`<p class="neg">${esc(x)}</p>`).join('')}</article>
 <div class="grid2"><section class="panel prose"><h2>Как читать отчёт</h2>
 <h3>Продажи и выкупы</h3><p>Продажи в ценах продавца и выкупленные единицы показаны за вычетом возвратов по дате начисления. Отказы до выкупа видны в воронке WB. Неполные месяцы включают только выбранные дни.</p>
 <h3>Результат магазина</h3><p>Начисления после расходов маркетплейсов минус себестоимость проданных единиц. Маржа — отношение результата к продажам. Для каждого артикула вклад считается до общих расходов, включая продвижение WB. Удержания кабинетов целиком относятся к Mimale Baby.</p>
 <h3>Сравнение</h3><p>Для целого месяца используем предыдущий месяц, для начала месяца — те же дни предыдущего месяца. В остальных случаях берём предшествующий период той же длины. Процент не показываем при неполной базе или неположительном исходном значении.</p>
 <h3>Обновление</h3><p>${D.updatedAt?'Последняя автоматическая сборка '+syncTime()+'.':'Показан отчёт ручной сборки.'} После подключения обоих кабинетов компьютер проверяет выгрузки в 08:00 МСК или после входа в Windows. Если сверка не пройдена, остаётся последняя полная версия. Открытая страница проверяет наличие новой версии при возврате на вкладку и каждые 10 минут.</p></section>
 <section class="panel prose"><h2>Ограничения источников</h2><h3>Начисления</h3><p>${esc(e.expenseNote)} ${e.mixedCount?'Смешанных записей Ozon без контрольного итога — '+num(e.mixedCount)+'. Включены товарные строки на '+rub(e.mixedAmount,2)+'.':''}</p>
 <h3>Себестоимость</h3><p>Единая стоимость за неделю ${D.costWeek} действует на обеих площадках за весь период. Внешние платежи и налоги не включены. В разделе финансов можно оценить их влияние.</p>
 <h3>Спрос</h3><p>Ранние заказы и отзывы Ozon недоступны в выгрузке. Данные по рекламным кампаниям WB могут отличаться от финансового отчёта из-за дат списания.</p>
 <h3>Запасы</h3><p>Склад продавца может одновременно обслуживать несколько площадок. Остатки FBS показаны отдельно от физического пересчёта. Пустое значение означает отсутствие подтверждённых данных.</p></section></div>`
}
