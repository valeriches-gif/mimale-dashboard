function productStats(){
 return D.items.filter(x=>S.market==='both'||x.m===S.market).map(x=>{
   let key=x.m+x.id,rows=groups.get(key)||[];
   return {...x,...stats(rows),key,active:rows.length>0}
 })
}
function swatch(x){
 const theme=x.n.includes('pink')?['#f7e5df','#ba7662']:x.n.includes('дино')?['#ddf3e8','#528477']:x.n.includes('мишки')?['#fbead6','#a87e54']:x.n.includes('цветы')?['#f0e2ed','#aa7e9f']:['#e3edf6','#6a89a0'];
 const body=x.n.includes('ползунки')?'<path d="M9 5h14l2 21h-7l-2-11-2 11H7Z"/><path d="M9 9h14"/>':'<path d="M10 5 4 10l4 4 2-1v9l4 4h4l4-4v-9l2 1 4-4-6-5h-3q-3 6-6 0Z"/><path d="M10 20q4 0 4 6m4 0q1-6 4-6"/>';
 return `<span class="swatch" style="background:${theme[0]};color:${theme[1]}"><svg width="26" height="26" viewBox="0 0 32 32" stroke="currentColor" fill="#ffffffc9" stroke-width="1.5" stroke-linejoin="round">${body}<path d="M16 15c-5-3-1-5 0-3 1-2 5 0 0 3Z" fill="currentColor" stroke="none"/></svg></span>`
}
const productLink=(m,id)=>m==='WB'?'https://www.wildberries.ru/catalog/'+encodeURIComponent(id)+'/detail.aspx':'https://www.ozon.ru/product/'+encodeURIComponent(id)+'/';
const outside=(url,text)=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="link">${text}${icon('ExternalLink',14)}</a>`;
const numClass=v=>v<0?'neg':v>0?'pos':'';
function showItem(key){
 const item=idx.get(key);if(!item)return;
 let source=all.filter(r=>r.day>=S.from&&r.day<=S.to&&r.m+r.id===key),x=stats(source);
 const price=item.m==='Ozon'&&D.prices.rows.find(p=>p.id===item.id);
 const vals=timeSeries(source,'months').filter(r=>item.m!=='Ozon'||r.b>=D.extra.ozonFirst);
 const lines=[['Продажи за вычетом возвратов',rub(x.turn,2)],['Логистика',rub(x.log,2)],['Прочие удержания и комиссии',rub(x.turn-x.pay-x.log,2)],['Осталось до себестоимости',rub(x.pay,2)],['Себестоимость единицы',rub(item.unit)],['Себестоимость продаж',rub(x.cost)],['Вклад до общих расходов',rub(x.result,2)],['Вклад на единицу',rub(x.per,2)]];
 popup(item.n,`<div class="row"><span>${badge(item.m)} &nbsp; ${esc(item.id)}</span>${outside(productLink(item.m,item.id),'Открыть товар')}</div><p class="muted hint">${esc(item.t)} · ${range(S.from,S.to)}</p>
 <div class="grid2 skuDetails"><div class="bridge">${lines.map(([k,v],i)=>`<div class="${i===6?'strong':''}"><span>${k}</span><b>${v}</b></div>`).join('')}</div>
 <div class="panel"><h3>Вклад по месяцам</h3>${vals.length?plot([{title:channelName(item.m),key:item.m,color:palette[item.m],values:vals}],'result',true):'<p>До запуска Ozon</p>'}
 <div class="bridge"><div>Продано / возвраты<b>${x.sold} / ${x.ret}</b></div><div>Склад площадки / FBS<b>${num(item.fbo)} / ${num(item.fbs)}</b></div><div>По пересчёту<b>${num(item.actual)}</b></div></div></div></div>
 <div class="note">${icon('Info')}<span>Общие расходы и реклама кабинета не распределены на артикулы. Расчёт за весь выбранный период может включать логистику отказов и возвратов.</span></div>
 ${price?`<button class="btn primary" data-price="${esc(item.id)}">Рассчитать цену</button>`:''}`,true);
 wireCharts()
}
function gridHead(columns){
 return '<thead><tr>'+columns.map(([key,label])=>`<th><button data-sort="${key}">${label} ${icon(S.sort===key?S.desc?'ArrowDown':'ArrowUp':'ArrowUpDown',12)}</button></th>`).join('')+'</tr></thead>'
}
function order(items){
 let key=S.sort;
 return items.sort((a,b)=>{if(a[key]==null||b[key]==null)return Number(a[key]==null)-Number(b[key]==null);return (S.desc?-1:1)*(typeof a[key]==='string'?a[key].localeCompare(b[key],'ru',{numeric:true}):a[key]-b[key])});
}
function controls(opts,chosen){
 return `<div class="row"><label class="search">${icon('Search',17)}<input type="search" id="query" placeholder="Артикул или SKU" aria-label="Артикул или SKU" value="${esc(S.term)}"></label><select aria-label="Показать товары" id="status">${opts.map(([id,n])=>`<option value="${id}" ${chosen===id?'selected':''}>${n}</option>`).join('')}</select><span class="muted" id="matches"></span></div><div class="tablewrap tall" id="list"></div>`;
}
const matchesSearch=x=>(x.n+' '+x.id+' '+(x.t||'')).toLocaleLowerCase('ru').includes(S.term.toLocaleLowerCase('ru').trim());
function products(){
 const data=productStats(),active=data.filter(x=>x.active),loss=active.filter(x=>x.result<0);
 return `<div class="kpis">${kpi('С движением',num(active.length),'Из '+num(data.length)+' артикулов')+kpi('Вклад товаров',rub(sum(active,x=>x.result)),'До общих расходов')+kpi('Общие расходы',rub(view.common),'По выбранным кабинетам')+kpi('Убыточные позиции',num(loss.length),rub(sum(loss,x=>x.result))+' суммарно')}</div>
 <article class="panel"><h2>Экономика артикула</h2><p class="muted hint">Нажмите на название, чтобы увидеть расчёт. Вклад учитывает прямые удержания и себестоимость. Реклама WB входит в общие расходы.</p>
 ${controls([['any','С движением'],['loss','Убыточные'],['gain','В плюсе'],['empty','Нет движений'],['all','Весь справочник']],S.filter)}</article>`
}
function drawGoods(){
 const list=order(productStats().filter(x=>matchesSearch(x)&&({any:x.active,loss:x.result<0,gain:x.result>0,empty:!x.active,all:true})[S.filter]));
 let cols=[['n','Артикул'],['m','Канал'],['units','Выкупы'],['turn','Продажи'],['result','Вклад'],['per','₽/шт.'],['margin','Доля'],['ret','Возвраты'],['unit','Себест./шт.'],['log','Логистика'],['fbo','FBO / FBW'],['fbs','FBS']];
 exportName='Товары_'+S.from+'_'+S.to;
 exportRows=[['SKU',...cols.map(c=>c[1]),'Ссылка'],...list.map(x=>[x.id,...cols.map(([k])=>k==='margin'?pct(x[k]):x[k]),productLink(x.m,x.id)])];
 $('#matches').textContent=num(list.length)+' поз.';
 $('#list').innerHTML=`<table>${gridHead(cols)}<tbody>${list.map(x=>`<tr><td><button class="skuTitle" data-sku="${x.key}">${swatch(x)}<span>${esc(x.n)}<small>${esc(x.id)}</small></span></button></td><td>${badge(x.m)}</td><td>${num(x.units)}</td><td>${rub(x.turn)}</td><td class="${numClass(x.result)}">${rub(x.result,2)}</td><td>${rub(x.per)}</td><td>${pct(x.margin)}</td><td>${num(x.ret)}</td><td>${rub(x.unit)}</td><td>${rub(x.log)}</td><td>${num(x.fbo)}</td><td>${num(x.fbs)}</td></tr>`).join('')}</tbody></table>`+(!list.length?'<p class="muted hint">Нет совпадений. Измените запрос или фильтр.</p>':'')
}
function pricing(){
 const prices=D.prices,live=prices.rows.filter(x=>x.stage==='live'),changed=prices.rows.filter(x=>x.previous),low=live.filter(x=>x.guard!=null&&x.limit!=null&&x.limit<x.guard);
 return `<div class="kpis">${kpi('В продаже',num(live.length),'Снимок на '+dt(prices.date))+kpi('Новая цена',num(changed.filter(x=>x.seller!==x.previous[0]).length),'Артикулы с изменением')+kpi('Новый лимит',num(changed.filter(x=>x.limit!==x.previous[1]).length),'Для акций и стратегий')+kpi('Лимит ниже порога',num(low.length),'Среди активных товаров')}</div>
 <div class="panel"><h2>Цены и расчёт на единицу</h2><p class="hint muted">Проверка цен на ${dt(prices.date)}. Если данные старше, под значением стоит дата среза. Нажмите на артикул для расчёта. «При цене» и «При лимите» — оценка после себестоимости и расходов площадки. Цена покупателя может отличаться.</p>
 ${controls([['live','В продаже'],['changed','Изменённые'],['risk','Лимит ниже порога'],['off','Сняты с продажи'],['ready','Без запаса'],['all','Весь каталог']],S.priceStatus)}</div>
 <div class="note">${icon('Calculator')}<span>Модель на основе начислений Ozon по ${dt(D.baseline)}. В базовом сценарии остаётся ${pct(prices.rate)} от цены до логистики и прочих расходов, в стрессовом — ${pct(prices.stressRate)}. Это оценка, фактическое начисление зависит от заказа. Настройки в Ozon приложение не меняет.</span></div>`
}
function projected(x,price,log,stress=false){
 if(x.unit==null||price==null||log==null)return null;const p=D.prices;
 return price*(stress?p.stressRate:p.rate)-x.unit-log-p.extra-(stress?p.stress:p.common)
}
function drawPrices(){
 let list=D.prices.rows.filter(x=>matchesSearch(x)&&({live:x.stage==='live',all:true,changed:!!x.previous,risk:x.stage==='live'&&x.guard!=null&&x.limit!=null&&x.limit<x.guard,off:x.stage==='off',ready:x.stage==='ready'})[S.priceStatus]).map(x=>({...x,result:projected(x,x.seller,x.risk),low:projected(x,x.limit,x.risk)}));
 order(list);
 const cols=[['n','Артикул'],['seller','Цена'],['limit','Лимит'],['guard','Порог'],['result','При цене'],['low','При лимите'],['unit','Себест.'],['fbo','FBO'],['fbs','FBS']];
 exportName='Ozon_'+D.prices.date;exportRows=[['SKU',...cols.map(c=>c[1]),'Старая цена','Старый лимит','Ссылка'],...list.map(x=>[x.id,...cols.map(c=>x[c[0]]),...(x.previous||['','']),productLink('Ozon',x.id)])];
 $('#matches').textContent=list.length+' поз.';
 const amount=(x,i)=>{const at=i?x.limitDate:x.priceDate;return `${rub(i?x.limit:x.seller)}${x.previous&&x.previous[i]!==[x.seller,x.limit][i]?`<small>было ${rub(x.previous[i])}</small>`:''}${at&&at!==D.prices.date?`<small>на ${dt(at)}</small>`:''}`};
 $('#list').innerHTML=`<table>${gridHead(cols)}<tbody>${list.map(x=>`<tr><td><button data-price="${esc(x.id)}" class="skuTitle">${swatch(x)}<span>${esc(x.n)}<small>${esc(x.id)} ${x.previous?' · изменено':''}</small></span></button></td><td>${amount(x,0)}</td><td>${amount(x,1)}</td><td>${rub(x.guard)}</td><td class="${numClass(x.result)}">${rub(x.result,2)}</td><td class="${numClass(x.low)}">${rub(x.low,2)}</td><td>${rub(x.unit)}</td><td>${num(x.fbo)}</td><td>${num(x.fbs)}</td></tr>`).join('')}</tbody></table>`+(!list.length?'<p class="hint muted">Нет позиций по этому фильтру.</p>':'')
}
function priceModal(id){
 const p=D.prices,x=p.rows.find(y=>y.id===id);if(!x)return;
 if(modal.open)modal.close();
 popup(x.n,`<div class="row">${outside(productLink('Ozon',x.id),'Карточка товара')}${x.route?outside('https://seller.ozon.ru/app/prices/manager/'+encodeURIComponent(x.route)+'/prices','Открыть в Ozon Seller'):''}</div>
 <div class="bridge"><div>Цена продавца<b>${x.previous&&x.previous[0]!==x.seller?rub(x.previous[0])+' → ':''}${rub(x.seller)}</b></div><div>Ограничение для акций<b>${x.previous?rub(x.previous[1])+' → ':''}${rub(x.limit)}</b></div></div>
 ${!x.unit?'<p class="hint muted">Нужна себестоимость для расчёта.</p>':`<div class="dateInputs"><label>Цена для расчёта, ₽<input type="number" min="1" value="${x.seller}" id="trial"></label><label>Логистика<select id="scheme"><option value="risk">Осторожная</option><option value="0">FBO</option><option value="1">FBS</option></select></label></div>
 <div class="bridge" id="estimate"></div><p class="muted hint">Порог округлён вверх до 10 ₽. Цель — минимум 100 ₽ в базовом сценарии и отсутствие убытка в стрессовом. Расчёт не меняет цену на площадке.</p>`}`);
 if(!x.unit)return;
 const draw=()=>{let v=$('#trial').valueAsNumber,s=$('#scheme').value,log=s==='risk'?x.risk:x.costs[+s],cost=x.unit+log+p.extra;
 const threshold=Math.ceil(Math.max((cost+p.common+100)/p.rate,(cost+p.stress)/p.stressRate)/10)*10;
 $('#estimate').innerHTML=!(v>0)?'<p>Введите положительную цену</p>':[['К начислению до логистики',v*p.rate],['Логистика',-log],['Прочие и общие расходы',-p.extra-p.common],['Себестоимость',-x.unit],['Останется на единицу',projected(x,v,log)],['При стрессовом сценарии',projected(x,v,log,true)],['Порог для акций',threshold]].map(([k,a],i)=>`<div class="${i===4?'strong':''}"><span>${k}</span><b class="${[4,5].includes(i)?numClass(a):''}">${rub(a,2)}</b></div>`).join('')};
 $('#trial').oninput=draw;$('#scheme').onchange=draw;draw();
}
function bindCatalog(){
 if(S.page==='stock')return bindInventory();
 const price=S.page==='prices',draw=price?drawPrices:drawGoods;
 $('#query').oninput=e=>{S.term=e.target.value;draw()};
 $('#status').onchange=e=>{S[price?'priceStatus':'filter']=e.target.value;draw()};
 $('#list').onclick=e=>{let btn=e.target.closest('[data-sort]');if(!btn)return;let k=btn.dataset.sort;S.desc=S.sort===k?!S.desc:!['n','m'].includes(k);S.sort=k;draw()};
 draw()
}
