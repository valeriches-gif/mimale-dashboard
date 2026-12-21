(() => {
  const has = x => x != null;
  const positive = x => x > 0;
  const stageLabel = x => ({live:'В продаже',off:'Снят с продажи',ready:'Вне продаж',archive:'В архиве'})[x] || '—';
  const address = ([place,box,qty]) => [place,box,num(qty)+' шт.'].filter(Boolean).join(' · ');
  const skuLink = i => i ? `<button class="link" data-sku="${esc(i.m+i.id)}">${esc(i.n)}</button>` : '—';
  const gap = n => !has(n) ? '—' : positive(n) ? `<b class="neg">+${num(n)}</b>` : num(n);
  const anySum = (a,f) => a.some(x=>has(f(x))) ? sum(a,f) : null;
  const excess = (a,key) => sum(a,x=>Math.max(0,x[key]||0));
  const card = (title,n,detail) => `<div class="kpi"><div class="muted">${title}</div><strong>${n}</strong><small>${detail}</small></div>`;
  function compute(){
    const wb=D.items.filter(x=>x.m==='WB'), oz=D.items.filter(x=>x.m==='Ozon');
    const stages=new Map(D.prices.rows.map(x=>[String(x.id),x.stage]));
    const stage = i => i?.archive ? 'archive' : stages.get(i?.id);
    const sizes=D.wh.rows.map(r=>({...r,w:idx.get('WB'+r.key),o:idx.get('Ozon'+r.sku)}));
    const known=new Set(sizes.map(x=>String(x.sku)));
    for(const o of oz)if(!known.has(o.id))sizes.push({w:idx.get('WB'+o.parent),o,size:o.size,places:[],actual:null});
    for(const x of sizes){
      x.stage=stage(x.o);x.fbs=x.o?.fbs;
      x.n=x.o?.n||x.w?.n||'';
      x.diff=has(x.actual)&&has(x.fbs)?x.fbs-x.actual:null;
      x.where=x.places.map(address).join(' / ');
      x.search=[x.n,x.size,x.o?.id,x.w?.id,x.w?.n,x.where].join(' ').toLowerCase();
    }
    const models=wb.map(w=>{
      const children=oz.filter(o=>o.parent===w.id);
      const live=children.filter(o=>stage(o)==='live');
      const active=anySum(live,o=>o.fbs), fbs=anySum(children,o=>o.fbs);
      const compare=v=>has(w.actual)&&has(w.fbs)?w.fbs+(v||0)-w.actual:null;
      return {w,n:w.n,actual:w.actual,active,fbs,wb:w.fbs,current:compare(active),diff:compare(fbs),
        value:has(w.actual)&&has(w.unit)?w.actual*w.unit:null,
        search:[w.n,w.id,...children.flatMap(o=>[o.n,o.id])].join(' ').toLowerCase()};
    });
    const places=sizes.flatMap(x=>x.places.map(([loc,box,qty,line])=>({...x,loc,box,line,actual:qty,
      value:has(x.w?.unit)?qty*x.w.unit:null,n:x.w?.n||x.n,
      search:[loc,box,x.w?.n,x.w?.id,x.size,x.o?.n,x.o?.id].join(' ').toLowerCase()})));
    return {models,sizes,places,wb,oz};
  }
  window.inventory=function(){
    const {models,sizes,places,wb,oz}=compute();
    if(S.filter==='risk')S.stockMode='model';
    const current=models.filter(x=>positive(x.current)),risk=models.filter(x=>positive(x.diff));
    const sizeRisk=sizes.filter(x=>positive(x.diff)),missing=sizes.filter(x=>positive(x.fbs)&&!has(x.actual));
    const count=sum(places,x=>x.actual),value=sum(places,x=>x.value);
    const item=(mode,kind,label,rows,key)=>`<button type="button" class="btn" data-inv-mode="${mode}" data-inv-filter="${kind}" style="height:auto;white-space:normal;text-align:left;padding:10px 12px;flex:1 1 190px;justify-content:space-between"><span>${label} · ${rows.length}</span><b class="neg" style="white-space:nowrap">+${num(excess(rows,key))} шт.</b></button>`;
    return `<div class="kpis">
      ${card('На своём складе',num(count)+' шт.',rub(value)+' по себестоимости')}
      ${card('На складах площадок',num(sum(D.items,x=>x.fbo))+' шт.','WB '+num(sum(wb,x=>x.fbo))+' · Ozon '+num(sum(oz,x=>x.fbo)))}
      ${card('Заявлено FBS на WB',num(anySum(wb,x=>x.fbs))+' шт.',dt(D.stockDates.WB))}
      ${card('Заявлено FBS на Ozon',num(anySum(oz,x=>x.fbs))+' шт.',num(sum(models,x=>x.active))+' шт. в продаже · '+dt(D.stockDates.Ozon))}
    </div>
    <section class="panel" id="invChecks"><h2>Где может не хватить товара</h2>
      <p class="muted">Сравниваем заявленные остатки FBS с пересчётом от ${dt(D.inventoryDate)}. Это три проверки одного запаса. Складывать расхождения нельзя.</p>
      <div class="row" style="flex-wrap:wrap;gap:10px">
      ${item('model','live','WB + Ozon в продаже',current,'current')}
      ${item('model','risk','WB + весь FBS Ozon',risk,'diff')}
      ${item('size','sizeRisk','Ozon по размерам',sizeRisk,'diff')}
      </div><p class="muted" style="margin-bottom:0">Среди размеров с превышением снято с продажи ${sizeRisk.filter(x=>x.stage==='off').length} из ${sizeRisk.length}. <button type="button" class="link" data-inv-mode="size" data-inv-filter="missing">Без пересчёта при положительном FBS Ozon · ${missing.length}</button></p>
    </section>
    <section class="panel" id="invTable" style="min-width:0"></section>`;
  };
  window.bindInventory=function(){
    const host=$('#invTable');if(!host)return;
    const {models,sizes,places}=compute();
    let mode=S.stockMode,filter=S.filter,term='',sort;
    const modes=[['model','Модели'],['size','Размеры'],['place','Адреса']];
    const sorters={diff:'По превышению',current:'Риск в продаже',actual:'По количеству',value:'По стоимости',n:'По артикулу',size:'По размеру',loc:'По адресу',fbs:'По FBS Ozon'};
    const pick=(key,label,selected)=>`<option value="${key}" ${key===selected?'selected':''}>${label}</option>`;
    const select=(id,label,options)=>`<select id="${id}" class="btn" style="max-width:100%" aria-label="${label}">${options}</select>`;
    function controls(){
      const model=mode==='model',size=mode==='size';
      const options=model?[['any','Все модели'],['live','Риск в продаже'],['risk','Риск по всему FBS'],['unchecked','Без пересчёта']]:size?[['any','Все размеры'],['sizeRisk','FBS выше пересчёта'],['missing','FBS без пересчёта'],['live','В продаже на Ozon'],['off','Сняты с продажи'],['counted','Есть пересчёт']]:[['any','Все адреса'],['empty','Нулевой остаток'],['positive','Есть на складе']];
      if(!options.some(x=>x[0]===filter))filter='any';
      const keys=model?['diff','current','actual','value','n']:size?['diff','actual','fbs','n','size']:['loc','actual','value','n','size'];
      sort=model&&filter==='live'?'current':keys[0];
      host.innerHTML=`<div class="seg" style="max-width:100%;overflow:auto">${modes.map(([v,title])=>`<button data-inv-mode="${v}" class="${mode===v?'active':''}">${title}</button>`).join('')}</div>
      <div class="row" style="margin:16px 0 10px;flex-wrap:wrap;gap:8px">
      <input type="search" aria-label="Поиск по остаткам" id="invTerm" class="btn" placeholder="${model?'Артикул или SKU':'Артикул, размер или адрес'}" style="flex:1 1 200px;min-width:0;cursor:text" value="${esc(term)}">
      ${select('invStatus','Фильтр',options.map(([k,l])=>pick(k,l,filter)).join(''))}
      ${select('invSort','Сортировка',keys.map(k=>pick(k,sorters[k],sort)).join(''))}</div>
      <p class="muted">${model?'Разница = FBS WB + FBS Ozon − пересчёт. В столбце «В продаже» учитываем только активные карточки Ozon. Плюс означает превышение.':size?'У WB известен общий FBS по модели. Здесь сравниваем с пересчётом только FBS Ozon. Прочерк означает отсутствие данных.':'Каждая строка соответствует месту хранения из пересчёта. Можно искать по номеру короба.'}</p>
      <div id="invList"></div>`;
      $('#invTerm').oninput=e=>{term=e.target.value;show()};
      $('#invStatus').onchange=e=>{filter=e.target.value;S.filter=filter;if(model&&['risk','live'].includes(filter))$('#invSort').value=sort=filter==='live'?'current':'diff';show()};
      $('#invSort').onchange=e=>{sort=e.target.value;show()};
      show();
    }
    function show(){
      const model=mode==='model',size=mode==='size';
      const filters={any:()=>true,risk:x=>positive(x.diff),sizeRisk:x=>positive(x.diff),missing:x=>positive(x.fbs)&&!has(x.actual),live:x=>model?positive(x.current):x.stage==='live',off:x=>x.stage==='off',unchecked:x=>!has(x.actual),counted:x=>has(x.actual),empty:x=>x.actual===0,positive:x=>positive(x.actual)};
      const base=model?models:size?sizes:places;
      const terms=term.trim().toLowerCase().split(/\s+/);
      const found=base.filter(x=>filters[filter](x)&&terms.every(t=>x.search.includes(t)));
      const collate=new Intl.Collator('ru',{numeric:true});
      found.sort((a,b)=>{if(!has(a[sort])||!has(b[sort]))return Number(has(b[sort]))-Number(has(a[sort]));
        return ['n','loc','size'].includes(sort)?collate.compare(a[sort],b[sort]):b[sort]-a[sort]});
      const cols=model?['Модель WB','Пересчёт','WB FBS','Ozon в продаже','Ozon весь FBS','Δ в продаже','Δ весь FBS','Стоимость, ₽']:size?['Артикул','Размер','Пересчёт','Ozon FBS','Разница','Статус Ozon','Место хранения']:['Артикул WB','Размер','Адрес','Короб','Количество','Стоимость, ₽','Строка листа'];
      const cells=x=>model?[x.n,x.actual,x.wb,x.active,x.fbs,x.current,x.diff,x.value]:size?[x.n,x.size,x.actual,x.fbs,x.diff,stageLabel(x.stage),x.where]:[x.n,x.size,x.loc,x.box,x.actual,x.value,x.line];
      exportName='Остатки';
      exportRows=[[...cols,'nmId WB',...(model?[]:['SKU Ozon'])],...found.map(x=>[...cells(x),x.w?.id,...(model?[]:[x.o?.id])])];
      const body=found.map(x=>{
        const values=cells(x).map(v=>typeof v==='number'?num(v):esc(v||'—'));
        values[0]=skuLink(size&&x.o?x.o:x.w);
        if(model){values[5]=gap(x.current);values[6]=gap(x.diff)}
        if(size)values[4]=gap(x.diff);
        return `<tr>${values.map((v,i)=>`<td ${size&&i===6?'style="white-space:normal;min-width:190px"':''}>${v}</td>`).join('')}</tr>`
      }).join('');
      $('#invList').innerHTML=`<p class="muted">Показано ${num(found.length)} из ${num(base.length)} · В пересчёте ${num(anySum(found,x=>x.actual))} шт.</p>`+(found.length?`<div class="tablewrap" style="overflow:auto;max-height:62vh"><table><thead><tr>${cols.map(c=>`<th>${c}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`:'<p>Совпадений нет. Измените запрос или фильтр.</p>');
    }
    function change(e){
      const b=e.target.closest('[data-inv-mode]');if(!b)return;
      S.stockMode=mode=b.dataset.invMode;S.filter=filter=b.dataset.invFilter||'any';term='';controls();
      if(b.dataset.invFilter)host.scrollIntoView({block:'start'});
    }
    $('#invChecks').onclick=change;host.onclick=change;controls();
  };
})();
