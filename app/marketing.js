// Separate marketing snapshot. Its coverage is independent of the financial ledger.
(() => {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g,c => (
    {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]
  ));
  const n = (v, d=0) => Number.isFinite(v) ? v.toLocaleString('ru-RU',{maximumFractionDigits:d}) : '—';
  const pct = v => Number.isFinite(v) ? n(100*v,2)+'%' : '—';
  const rub = (v, d=0) => Number.isFinite(v) ? n(v,d)+' ₽' : '—';
  const div = (a,b) => Number.isFinite(a) && b>0 ? a/b : null;
  const sum = (rows,key) => rows.reduce((a,b) => a+(b[key]||0),0);
  const width = v => 'width:'+Math.max(0,Math.min(100,(v||0)*100)).toFixed(3)+'%';
  const diff = (a,b) => b>0 && Number.isFinite(a) ? (a>b?'+':'')+pct((a-b)/b) : '—';
  const option = (v,t,selected) => '<option value="'+esc(v)+'"'+(selected?' selected':'')+'>'+esc(t)+'</option>';
  const card = (k,v,t) => '<div class="kpi"><div class="muted">'+esc(k)+'</div><strong>'+esc(v)+'</strong><small>'+esc(t)+'</small></div>';
  const product = (m,id,text) => {
    if (!/^\d+$/.test(id)) return esc(text);
    const url = m==='WB' ? 'https://www.wildberries.ru/catalog/'+id+'/detail.aspx' : 'https://www.ozon.ru/product/'+id+'/';
    return '<a class="mk-link" href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(text)+' ↗</a>';
  };
  const periods = {
    may_december_18:'1 мая — 18 декабря', may_november:'Май — ноябрь',
    '2026-12':'1–18 декабря', november_1_18:'1–18 ноября', '2026-11':'Ноябрь', '2026-10':'Октябрь',
    '2026-09':'Сентябрь', '2026-08':'Август', '2026-07':'Июль', '2026-06':'Июнь', '2026-05':'Май'
  };
  const asDate = day => day.split('-').reverse().join('.');
  function interval(start,end) {
    if(start===end) return asDate(end);
    if(start.slice(0,7)===end.slice(0,7)) return start.slice(8)+'–'+asDate(end);
    return asDate(start)+' — '+asDate(end);
  }
  const orderLabel = label => interval(...label.split(' / '));
  function periodOptions(D,wb) {
    if(!wb) return D.ozorders.map(r=>r.label).sort().reverse().map(k=>[k,orderLabel(k)]);
    const active=D.flow.filter(r=>r.start && r.end).sort((a,b)=>b.end.localeCompare(a.end))
      .map(r=>[r.period,interval(r.start,r.end)+(r.ads==null?' · воронка':'')]);
    const archive=Object.entries(periods).filter(([k])=>D.flow.some(x=>x.period===k))
      .map(([k,t])=>[k,t+' 2026']);
    return [...active,...archive];
  }
  const css = `<style>
    .mk-root{--mk-color:#954987;--mk-light:#f8eff5;min-width:0}
    .mk-root.mk-oz{--mk-color:#386fae;--mk-light:#edf4fb}
    .mk-root .grid2>*,.mk-root .panel,.mk-root .stack{min-width:0}
    .mk-root .mk-filters{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
    .mk-filters select,.mk-filters input{min-height:40px;max-width:100%;min-width:0}
    .mk-filters input{color:inherit;background:white;font:inherit;font-size:14px;padding:8px 12px;border:1px solid #e5dbd1;border-radius:10px;width:205px}
    .mk-root .mk-copy{font-size:13px;line-height:1.55;margin:12px 0 0}
    .mk-list{display:grid;gap:14px;margin-top:17px}
    .mk-line{display:flex;align-items:baseline;gap:8px;font-size:14px;flex-wrap:wrap}
    .mk-line b{margin-left:auto;font-variant-numeric:tabular-nums}
    .mk-line .muted{font-size:12px}
    .mk-track{background:#f3eee9;border-radius:8px;height:7px;overflow:hidden;display:flex;margin-top:6px}
    .mk-track i{height:100%;display:block;background:var(--mk-color)}
    .mk-track.mk-split{margin:18px 0 12px;height:14px}
    .mk-key{border-radius:3px;display:inline-block;width:10px;height:10px;flex:none}
    .mk-split i:nth-child(2),.mk-key.mk-k1{background:#83543e}
    .mk-split i:nth-child(3),.mk-key.mk-k2{background:#377c64}
    .mk-key.mk-k0{background:var(--mk-color)}
    .mk-call{background:var(--mk-light);padding:11px 14px;border-radius:12px;font-size:13px;line-height:1.5;margin:16px 0 0}
    .mk-chip{color:var(--mk-color);background:var(--mk-light);border-radius:9px;font-size:12px;font-weight:600;display:inline-block;padding:6px 9px}
    .mk-root .mk-link{color:#83543e;text-decoration:none}
    .mk-root .mk-link:hover{text-decoration:underline}
    .mk-root .mk-table{max-height:490px;margin-top:14px;overflow:auto;max-width:100%}
    .mk-root .mk-table table{min-width:100%;width:max-content;white-space:nowrap}
    .mk-root .mk-table th{position:sticky;top:0;background:#f7f3ef;z-index:1}
    .mk-root .mk-table tr>*:first-child{position:sticky;left:0;max-width:220px;white-space:normal;overflow-wrap:anywhere;box-shadow:1px 0 #f3eee9;background:white}
    .mk-root .mk-table th:first-child{z-index:2;background:#f7f3ef}
    .mk-table .mk-sort{color:inherit;cursor:pointer;font:inherit;background:transparent;border:0;text-transform:inherit;padding:5px 0}
    .mk-table .mk-sort:hover,.mk-table .mk-sort.mk-current{color:#83543e}
    .mk-root .mk-empty{padding:18px 4px;line-height:1.5}
    .mk-root .mk-toolbar{margin-top:12px}
    .mk-root .mk-nowrap{white-space:nowrap}
    @media(max-width:680px){
      .mk-root .mk-filters{gap:8px}
      .mk-root .mk-filters input{width:100%}
      .mk-root .mk-table tr>*:first-child{max-width:135px}
      .mk-root .mk-line{font-size:13px;gap:5px}
      .mk-root .kpi strong{font-size:clamp(16px,4.35vw,22px);white-space:normal}
    }
  </style>`;

  // WB provides monthly rows and overlapping comparative periods. Select one basis.
  function skuRows(D,period,names) {
    const groups = new Map();
    for (const r of D.detail) {
      if (period==='may_december_18' || period==='may_november') {
        if (!/^2026-(0[5-9]|1[0-2])$/.test(r.period) || (period==='may_november' && r.period==='2026-12')) continue;
      } else if (r.period!==period) continue;
      const id = String(r.sku);
      if (!groups.has(id)) groups.set(id,[]);
      groups.get(id).push(r);
    }
    return Array.from(groups,([id,rows])=>{
      const s={id,name:names.get(id)||id};
      for (const k of ['opens','carts','orders','buyouts','cancels','pending','amount','ads','ad_orders','ad_amount','ad_direct_amount','ad_views','ad_clicks']) {
        s[k]=rows.every(x=>Number.isFinite(x[k]))?sum(rows,k):null;
      }
      s.cart=div(s.carts,s.opens); s.conv=div(s.orders,s.opens); s.buy=div(s.buyouts,s.buyouts+s.cancels);
      s.drr=div(s.ads,s.amount); s.ad_drr=div(s.ads,s.ad_amount); s.ad_ctr=div(s.ad_clicks,s.ad_views);
      return s;
    });
  }
  function wbSummary(r,prev) {
    const compare=(k,alt)=>prev ? diff(r[k],prev[k])+' к 1–18 ноября':alt;
    const labels=['Прямые','Ассоциированные','В общей карточке'];
    const values=[r.ad_direct_amount,r.ad_associated_amount,r.ad_multicard_amount];
    const stages=[
      ['Открыли карточку',r.opens,1,'переходов'],
      ['Добавили в корзину',r.carts,r.cart_rate,'от открытий'],
      ['Заказали',r.orders,r.order_rate,'из корзины'],
      ['Выкупили',r.buyouts,r.buyout_rate,'из завершённых']
    ];
    return `<div class="kpis">
      ${card('Открытия',n(r.opens),compare('opens',pct(r.open_order_rate)+' в заказ'))}
      ${card('Заказано, шт.',n(r.orders),compare('orders','На сумму '+rub(r.amount)))}
      ${card('Расход на рекламу',rub(r.ads),r.ads==null?'Нет данных за период':compare('ads',pct(r.drr)+' от всех заказов'))}
      ${card('Рекламная ДРР',pct(r.ad_drr),rub(div(r.ads,r.ad_orders),2)+' за заказ из рекламы')}
    </div>
    <div class="grid2">
      <section class="panel">
        <div class="row"><h3>Воронка заказов</h3><span class="mk-chip">${pct(r.open_order_rate)} в заказ</span></div>
        <div class="mk-list">${stages.map(([label,count,rate,base],i)=>`
          <div><div class="mk-line">${label}<b>${n(count)}</b><span class="muted">${i?pct(rate)+' ':''}${base}</span></div>
          <div class="mk-track"><i style="${width(rate)}"></i></div></div>`).join('')}</div>
        <p class="mk-copy muted">Отменили ${n(r.cancels)} шт. Ещё ${n(r.pending)} шт. без исхода. Выкуп рассчитан среди заказов с известным исходом.</p>
        <p class="mk-call">Заказано на <b>${rub(r.amount)}</b>, выкуплено на <b>${rub(r.buyout_amount)}</b>. Суммы отнесены к датам заказов.</p>
      </section>
      <section class="panel">
        <div class="row"><h3>Заказы из рекламы</h3><span class="mk-chip">${rub(r.ad_amount)}</span></div>
        ${r.ads==null?'<p class="mk-call">Статистика кампаний за этот период недоступна. Последний отчёт с рекламой можно выбрать в списке периодов.</p>':''}
        <div class="mk-track mk-split">${values.map(v=>'<i style="'+width(div(v,r.ad_amount))+'"></i>').join('')}</div>
        <div class="mk-list">${values.map((v,i)=>`<div class="mk-line"><i class="mk-key mk-k${i}"></i>${labels[i]}<b>${rub(v)}</b><span class="muted">${pct(div(v,r.ad_amount))}</span></div>`).join('')}</div>
        <p class="mk-copy muted">Показы ${n(r.ad_views)} · клики ${n(r.ad_clicks)} · CTR ${pct(r.ad_ctr)} · цена клика ${rub(r.ad_cpc,2)}.</p>
        <p class="mk-call">Расход к прямым заказам <b>${pct(div(r.ads,r.ad_direct_amount))}</b>, ко всем заказам магазина <b>${pct(r.drr)}</b>. Рекламная ДРР включает все три типа заказов, которые WB связал с рекламой.</p>
      </section>
    </div>`;
  }

  const adCols=[['ads','Расход, ₽','cash'],['ad_drr','Рекл. ДРР','pct'],['ad_orders','Заказы из рекламы'],['ad_amount','Из рекламы, ₽','cash'],['ad_direct_amount','Прямые, ₽','cash'],['ad_views','Показы'],['ad_clicks','Клики'],['ad_ctr','CTR','pct']];
  const wbCols=[['name','Артикул','item'],['orders','Заказано'],['opens','Открытия'],['cart','В корзину','pct'],['conv','В заказ','pct'],['buyouts','Выкуплено'],['buy','Выкуп','pct'],['amount','Заказы, ₽','cash'],['drr','Общая ДРР','pct'],...adCols,['id','Код WB','text']];
  function dataset(D,state,names,prices) {
    const {market,period,tab}=state;
    if(market==='Ozon') {
      if(tab==='orders') {
        const bySku=D.ozorders.find(r=>r.label===period).bySku;
        const labels=new Map(D.items.filter(x=>x.m==='Ozon').map(x=>[String(x.id),x.n]));
        return {
          rows:bySku.map(x=>({...x,name:labels.get(x.id)||x.id,average:div(x.amount,x.units)})),
          cols:[['name','Артикул','item'],['units','Заказано, шт.'],['amount','Заказы, ₽','cash'],['average','За штуку, ₽','cash'],['id','SKU','text']],
          note:'Заказы до возвратов за '+orderLabel(period)+'. В таблицу входят только артикулы из отчёта Ozon за этот период.'
        };
      }
      const rows=prices.filter(x=>(x.baselineStage||x.stage)==='live').map(x=>({...x,name:x.n,conv:div(x.orders,x.views)}));
      return {
        rows:tab==='empty'?rows.filter(x=>x.orders===0):rows,
        cols:[['name','Артикул','item'],['views','Показы'],['orders','Заказано, шт.'],['conv','В заказ','pct'],['id','SKU','text']],
        note:'Снимок за 12–18 декабря 2026 года. Конверсия равна числу заказанных единиц, делённому на показы.'
      };
    }
    if(tab==='sku') return {rows:skuRows(D,period,names),cols:wbCols,note:'Переходы в корзину и в заказ рассчитаны от открытий. Общая ДРР показывает долю рекламных расходов в сумме всех заказов артикула.'};
    const byPlace=tab==='placement';
    const rows=(byPlace?D.placements:D.campaigns).filter(r=>r.period===period).map(r=>({
      ...r,name:byPlace?({search:'Поиск',recommendation:'Рекомендации'}[r.placement]||r.placement):String(r.advertId)
    }));
    return {
      rows,cols:[['name',byPlace?'Размещение':'Кампания','text'],...adCols,['ad_cpc','За клик, ₽','cash'],['ad_drr_direct','Прямая ДРР','pct']],
      note:'Прямая ДРР учитывает в знаменателе только сумму прямых заказов. Расходы взяты из статистики кампаний. При расчёте прибыли используются фактические списания из финансового отчёта.'
    };
  }
  const fmt=(value,type)=>type==='pct'?pct(value):type==='cash'?n(value,2):['item','text'].includes(type)?String(value):n(value);
  function exportRows(rows,cols,filename) {
    const cell = v => {
      const s=typeof v==='number'?String(+v.toFixed(5)).replace('.',','):String(v??'');
      const prefix=typeof v==='string' && /^[\s]*[=@+\-]/.test(s) ? "'" : '';
      return '"'+prefix+s.replace(/"/g,'""')+'"';
    };
    const csv=[cols.map(c=>c[1]),...rows.map(r=>cols.map(([k,,type])=>type==='pct'&&r[k]!=null?pct(r[k]):r[k]))].map(row=>row.map(cell).join(';')).join('\r\n');
    const a=document.createElement('a');
    const url=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
    a.download=filename+'.csv'; a.href=url; document.body.append(a); a.click(); a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
  }

  window.marketingView=()=>css+`
    <div id="mk-root" class="mk-root stack">
      <div class="row">
        <div class="seg" aria-label="Маркетплейс">
          <button type="button" data-mk-market="WB">Wildberries</button>
          <button type="button" data-mk-market="Ozon">Ozon</button>
        </div>
        <div class="mk-filters">
          <label for="mk-period" class="muted">Заказы</label>
          <select id="mk-period"></select>
        </div>
      </div>
      <div id="mk-stamp" class="muted"></div>
      <div class="stack" id="mk-overview"></div>
      <section class="panel">
        <div class="row"><h3 id="mk-title"></h3><button class="btn" type="button" id="mk-download">Скачать CSV</button></div>
        <div class="row mk-toolbar">
          <div class="mk-filters">
            <select id="mk-tab" aria-label="Разрез таблицы"></select>
            <input id="mk-query" type="search" aria-label="Найти в таблице" autocomplete="off">
          </div>
          <span id="mk-count" aria-live="polite" class="muted"></span>
        </div>
        <div class="tablewrap mk-table" id="mk-list"></div>
        <p class="mk-copy muted" id="mk-note"></p>
      </section>
      <div id="mk-review"></div>
    </div>`;
  window.bindMarketing=D=>{
    const root=document.getElementById('mk-root');
    if(!root) return;
    const el=key=>root.querySelector('#mk-'+key);
    const prices=Array.isArray(D.prices)?D.prices:(D.prices?.rows||[]);
    const names=new Map(D.items.filter(x=>x.m==='WB').map(x=>[String(x.id),x.n]));
    const state={market:'WB',period:'',tab:'sku',sort:'orders',dir:-1};
    const marketButtons=root.querySelectorAll('[data-mk-market]');
    let rows=[],cols=[],selected=[];
    function renderTable() {
      const q=el('query').value.trim().toLowerCase();
      const {sort,dir}=state;
      selected=rows.filter(r=>!q || [r.name,r.id].some(k=>String(k??'').toLowerCase().includes(q)));
      selected.sort((a,b)=>{
        const x=a[sort],y=b[sort];
        if(x==null || y==null) return Number(x==null)-Number(y==null);
        return dir*(typeof x==='number'?x-y:String(x).localeCompare(String(y),'ru',{numeric:true}));
      });
      el('count').textContent=n(selected.length)+' из '+n(rows.length);
      el('download').disabled=!selected.length;
      const header=cols.map(([k,t])=>`
        <th scope="col" aria-sort="${sort===k?(dir<0?'descending':'ascending'):'none'}">
          <button type="button" class="mk-sort${sort===k?' mk-current':''}" data-mk-sort="${esc(k)}">${esc(t)}${sort===k?(dir<0?' ↓':' ↑'):''}</button>
        </th>`).join('');
      const body=selected.map(r=>'<tr>'+cols.map(([k,,type])=>'<td>'+(type==='item'?product(state.market,r.id,r[k]):esc(fmt(r[k],type)))+'</td>').join('')+'</tr>').join('');
      el('list').innerHTML=body?'<table><thead><tr>'+header+'</tr></thead><tbody>'+body+'</tbody></table>':'<div class="mk-empty muted">Нет подходящих строк. Измените период или запрос.</div>';
      el('list').scrollTop=0;
    }
    function updateData() {
      const data=dataset(D,state,names,prices);
      rows=data.rows; cols=data.cols;
      el('title').textContent=state.market==='WB'?'Воронка и реклама WB':state.tab==='orders'?'Заказы Ozon по артикулам':'Трафик карточек · 12–18.12.2026';
      el('note').textContent=data.note+(state.market==='WB'?' Удалённые товары могли не попасть в рекламную статистику. Прочерк означает отсутствие данных или нулевой знаменатель.':'');
      renderTable();
    }
    function setTab() {
      state.tab=el('tab').value;
      state.sort=state.market==='Ozon'?(state.tab==='orders'?'units':'views'):state.tab==='sku'?'orders':'ads';
      state.dir=-1;
      el('query').value='';
      el('query').placeholder=state.tab==='campaign'?'Номер кампании':state.tab==='placement'?'Место показа':'Артикул или код';
      el('list').scrollLeft=0;
      updateData();
    }
    function setPeriod() {
      state.period=el('period').value;
      let tabs;
      if(state.market==='WB'){
        const current=D.flow.find(x=>x.period===state.period);
        const prev=state.period==='2026-12'?D.flow.find(x=>x.period==='november_1_18'):null;
        el('overview').innerHTML=wbSummary(current,prev);
        tabs=current.ads==null?{sku:'По артикулам'}:{sku:'По артикулам',placement:'По местам показа',campaign:'По кампаниям'};
      }else {
        el('overview').innerHTML=ozSummary(D,state.period,prices);
        const bySku=D.ozorders.find(r=>r.label===state.period)?.bySku;
        tabs={...(bySku?{orders:'Заказы за период'}:{}),live:'Трафик · 12–18.12.2026',empty:'Без заказов · 12–18.12.2026'};
      }
      el('tab').innerHTML=Object.entries(tabs).map(([k,t])=>option(k,t,state.market==='WB' && k===state.tab)).join('');
      setTab();
    }
    function setMarket(m) {
      state.market=m;
      const wb=m==='WB';
      root.classList.toggle('mk-oz',!wb);
      marketButtons.forEach(b=>{
        const on=b.dataset.mkMarket===m;
        b.classList.toggle('active',on);b.setAttribute('aria-pressed',String(on));
      });
      const choices=periodOptions(D,wb);
      const selected=wb && !D.flow.some(r=>r.end)?'2026-12':choices[0]?.[0];
      el('period').innerHTML=choices.map(([k,t])=>option(k,t,k===selected)).join('');
      const stamp=key=>asDate(D.marketingDates?.[key]||D.baseline);
      el('stamp').textContent=wb?'Воронка по '+stamp('wbFunnel')+' · Реклама по '+stamp('wbAds'):'Заказы по '+stamp('ozOrders')+' · Трафик за 12–18.12.2026';
      el('review').hidden=!wb;
      el('review').innerHTML=wb?reviews(D.review[0],names,stamp('wbReviews')):'';
      if(!el('period').value){
        el('overview').innerHTML='<p class="mk-empty muted">Заказы за этот период недоступны.</p>';
        el('title').closest('section').hidden=true;
        return;
      }
      el('title').closest('section').hidden=false;
      setPeriod();
    }
    marketButtons.forEach(b=>b.addEventListener('click',()=>{if(state.market!==b.dataset.mkMarket)setMarket(b.dataset.mkMarket);}));
    el('tab').addEventListener('change',setTab);
    el('period').addEventListener('change',setPeriod);
    el('query').addEventListener('input',renderTable);
    el('list').addEventListener('click',event=>{
      const button=event.target.closest('button[data-mk-sort]');
      if(!button) return;
      const key=button.dataset.mkSort;
      state.dir=state.sort===key?-state.dir:key==='name'?1:-1;
      state.sort=key;renderTable();
      el('list').querySelector('.mk-current')?.focus({preventScroll:true});
    });
    el('download').addEventListener('click',()=>{
      const suffix=state.market==='WB'?state.period:state.tab==='orders'?state.period.replace(' / ','_'):'2026-12-12_18';
      exportRows(selected,cols,'Mimale_'+state.market+'_'+state.tab+'_'+suffix);
    });
    setMarket('WB');
  };
  function reviews(r,names,until) {
    if(!r) return '<div class="panel">Отзывы WB за этот период недоступны.</div>';
    return `<section class="panel">
      <div class="row"><h3>Отзывы WB за 01.05.2026 — ${esc(until)}</h3><span class="mk-chip">${n(r.avg,2)} из 5 · ${n(r.n)} оценок</span></div>
      <p class="mk-copy">Отзывов с оценками от 1 до 3 звёзд — ${n(r.low)} (${pct(div(r.low,r.n))}). Из них без ответа осталось ${n(r.unanswered)}.</p>
      <div class="grid2">
        <div class="mk-list">${r.themes.map(([k,v])=>`<div><div class="mk-line">${esc(k)}<b>${n(v)}</b></div><div class="mk-track"><i style="${width(div(v,r.low))}"></i></div></div>`).join('')}</div>
        <div class="mk-list">${r.top.map(([id,v])=>`<div class="mk-line">${product('WB',id,names.get(String(id))||id)}<b>${n(v)}</b></div>`).join('')}</div>
      </div>
      <p class="mk-copy muted">Темы определены по словам в отзывах с низкими оценками. Один отзыв может затрагивать несколько тем. Рядом показаны артикулы с наибольшим числом низких оценок. Фильтр заказов не влияет на период отзывов.</p>
    </section>`;
  }
  function ozSummary(D,period,prices) {
    const r=D.ozorders.find(x=>x.label===period);
    const prev=period==='2026-12-01 / 2026-12-18'?D.ozorders.find(x=>x.label==='2026-11-01 / 2026-11-18'):null;
    const days=Number(period.slice(-2))-Number(period.slice(8,10))+1;
    const compare=(k,alt)=>prev?diff(r[k],prev[k])+' к 1–18 ноября':alt;
    const monthly=[...new Map([...D.ozorders].sort((a,b)=>a.label.localeCompare(b.label))
      .map(x=>[x.label.slice(0,7),x])).values()];
    const peak=Math.max(...monthly.map(x=>x.units));
    const live=prices.filter(x=>(x.baselineStage||x.stage)==='live');
    const views=sum(live,'views'), orders=sum(live,'orders'), total=sum(prices,'week');
    return `<div class="kpis">
      ${card('Заказано, шт.',n(r.units),compare('units','По всему каталогу'))}
      ${card('Сумма заказов',rub(r.amount),compare('amount','По аналитике Ozon'))}
      ${card('В среднем за штуку',rub(div(r.amount,r.units)),'По заказам до возвратов')}
      ${card('Темп заказов',n(div(r.units,days),1)+' шт./день',n(days)+' дн. в периоде')}
    </div>
    <div class="grid2">
      <section class="panel">
        <h3>Заказы по месяцам</h3>
        <div class="mk-list">${monthly.map(x=>`
          <div><div class="mk-line">${esc(orderLabel(x.label))}<b>${n(x.units)} шт.</b><span class="muted">${rub(x.amount)}</span></div>
          <div class="mk-track"><i style="${width(div(x.units,peak))}"></i></div></div>`).join('')}</div>
        <p class="mk-copy muted">Заказы доступны с 20 сентября 2026 года. По каждому месяцу показан самый длинный подтверждённый период. Продажи по начислениям доступны с августа 2026 года в финансовом разделе.</p>
      </section>
      <section class="panel">
        <div class="row"><h3>Органический трафик</h3><span class="mk-chip">12–18.12.2026</span></div>
        <div class="mk-list">
          <div class="mk-line">Показы <b>${n(views)}</b></div>
          <div class="mk-line">Заказано по активным карточкам <b>${n(orders)} шт.</b></div>
          <div class="mk-line">Из показа в заказ <b>${pct(div(orders,views))}</b></div>
        </div>
        <p class="mk-call">В продаже на момент проверки было <b>${n(live.length)}</b> карточек. Всего за неделю по каталогу заказали <b>${n(total)} шт.</b>, в том числе ${n(total-orders)} шт. по остальным карточкам.</p>
        <p class="mk-copy muted">Платную рекламу на Ozon не запускали по данным продавца. Показатели карточек зафиксированы до изменения цен 19 декабря. API не предоставил доступ к отзывам Ozon.</p>
      </section>
    </div>`;
  }
})();
