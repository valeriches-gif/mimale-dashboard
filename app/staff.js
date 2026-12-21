// Standalone employee view. Its input is the role-specific report, never the owner's data.
(() => {
  let state;
  const keyOf = (market, sku) => market + '/' + sku;
  const compareText = new Intl.Collator('ru', { numeric: true, sensitivity: 'base' });
  const normalized = value => String(value ?? '').toLowerCase().replace(/ё/g, 'е');
  const channels = [['both', 'Все площадки'], ['WB', 'Wildberries'], ['Ozon', 'Ozon']];
  const label = item => item.n || item.t || item.id;
  const itemUrl = item => item.m === 'WB'
    ? 'https://www.wildberries.ru/catalog/' + encodeURIComponent(item.id) + '/detail.aspx'
    : 'https://www.ozon.ru/product/' + encodeURIComponent(item.id) + '/';
  const availability = item => item.archive ? 'archive' :
    item.stock == null ? 'missing' : item.stock > 0 ? 'available' : 'empty';

  function choosePeriod(report, redraw) {
    const clamp = start => start < report.start ? report.start : start;
    const ends = report.end;
    const periods = [['7 дней', clamp(shift(ends, -6))], ['30 дней', clamp(shift(ends, -29))],
      ['90 дней', clamp(shift(ends, -89))], ['С начала месяца', clamp(ends.slice(0, 7) + '-01')],
      ['Весь период', report.start]];
    const input = (title, name) => `<label>${title}<input type="date" name="${name}" required
      value="${esc(state[name])}" min="${esc(report.start)}" max="${esc(ends)}"></label>`;
    popup('Период продаж', `<p class="muted">Последняя выгрузка по ${dt(ends)} включительно.</p>
      <div class="picks">${periods.map(([text, first], index) =>
        `<button data-st-period="${index}" class="btn ${state.from === first && state.to === ends ? 'sel' : ''}">${text}</button>`
      ).join('')}</div>
      <form><div class="dateInputs">${input('С', 'from')}${input('По', 'to')}</div>
      <button class="btn primary" type="submit">Применить</button></form>`);
    const apply = (from, to) => {
      state.from = from;
      state.to = to;
      modal.close();
      redraw();
    };
    modal.querySelectorAll('[data-st-period]').forEach(button => {
      button.onclick = () => apply(periods[button.dataset.stPeriod][1], ends);
    });
    const form = modal.querySelector('form');
    const {from, to} = form.elements;
    form.oninput = () => to.setCustomValidity('');
    form.onsubmit = event => {
      event.preventDefault();
      if (from.value > to.value) {
        to.setCustomValidity('Дата окончания не может быть раньше начала.');
        return to.reportValidity();
      }
      apply(from.value, to.value);
    };
  }

  function products(report, manager) {
    const items = report.items.filter(i => state.channel === 'both' || i.m === state.channel).map(i => ({
      ...i, article: label(i), availability: availability(i), sold: 0, returns: 0, revenue: 0, units: 0
    }));
    if (manager) {
      const byId = new Map(items.map(item => [keyOf(item.m, item.id), item]));
      for (const [day, market, id, sold, returned, turnover] of report.rows) {
        if (day < state.from || day > state.to) continue;
        const item = byId.get(keyOf(market, id));
        if (!item) continue;
        item.sold += sold;
        item.returns += returned;
        item.units += sold - returned;
        item.revenue += turnover;
      }
    }
    return items;
  }

  function metrics(items, manager) {
    const count = status => num(items.filter(i => i.availability === status).length);
    const total = field => items.reduce((sum, i) => sum + i[field], 0);
    const cards = manager ? [
      ['Продажи', rub(total('revenue'), 2), 'За вычетом возвратов', 'BadgeRussianRuble'],
      ['Выкуплено', num(total('units')), 'Штук после возвратов', 'ShoppingBag'],
      ['Возвраты', num(total('returns')), 'Штук за период', 'History'],
      ['Нет в наличии', count('empty'), 'Артикулов без запаса', 'PackageX']
    ] : [
      ['В наличии', count('available'), 'Есть запас', 'PackageCheck'],
      ['Нет в наличии', count('empty'), 'Нулевой остаток', 'PackageX'],
      ['Нет данных', count('missing'), 'Остаток неизвестен', 'CircleHelp'],
      ['В архиве', count('archive'), 'Архивные позиции', 'Layers']
    ];
    return cards.map(([title, value, note, image], i) => `
      <div class="kpi st-card"><div class="metricTop"><span class="bubble">${icon(image, 17)}</span>${title}</div>
        <strong>${value}</strong><small>${note}</small></div>`).join('');
  }

  function row(item, cols) {
    const description = item.t && item.t !== item.article ? `<small>${esc(item.t)}</small>` : '';
    const article = `<a href="${esc(itemUrl(item))}" target="_blank" rel="noopener noreferrer" class="link">
      ${esc(item.article)}${icon('ExternalLink', 14)}</a>${description}
      <small>${esc(item.id)}${item.archive ? ' · В архиве' : ''}</small>`;
    return '<tr>' + cols.map(([key, title]) => {
      if (key === 'article') return `<td>${article}</td>`;
      if (key === 'm') return `<td>${badge(item.m)}</td>`;
      const value = item[key];
      const css = value < 0 || (key === 'stock' && value === 0 && !item.archive) ? 'neg' : '';
      return `<td class="${css}" data-st-label="${title}">${key === 'revenue' ? rub(value, 2) : num(value)}</td>`;
    }).join('') + '</tr>';
  }

  function compare(a, b) {
    const field = state.sort;
    if (a[field] == null || b[field] == null) return Number(a[field] == null) - Number(b[field] == null);
    const byField = typeof a[field] === 'number' ? a[field] - b[field] : compareText.compare(a[field], b[field]);
    return (state.desc ? -byField : byField) || compareText.compare(a.article, b.article);
  }

  window.showStaff = function showStaff(report) {
    const {role, name} = report.access;
    const manager = role === 'manager';
    if (!manager && role !== 'stock') throw Error('Unsupported staff role');
    if (state?.role !== role || state.name !== name || !root.querySelector('.st-page')) {
      state = {role, name, channel: 'both', query: '', filter: 'all', from: report.start, to: report.end,
        sort: manager ? 'revenue' : 'article', desc: manager};
    } else if (state.to === state.end) {
      state.to = report.end;
    }
    state.end = report.end;
    const cols = [['article', 'Артикул'], ['m', 'Площадка'],
      ...(manager ? [['revenue', 'Продажи'], ['units', 'Выкуплено'], ['returns', 'Возвраты']] : []),
      ['fbo', 'FBW / FBO'], ['fbs', 'FBS'], ['stock', 'Остаток']];
    const options = [['all', 'Все позиции'], ...(manager ? [['activity', 'С продажами или возвратами']] : []),
      ['available', 'В наличии'], ['empty', 'Нет в наличии'], ['missing', 'Нет данных об остатке'], ['archive', 'В архиве']];
    const select = choices => choices.map(([key, title]) => `<option value="${key}">${title}</option>`).join('');
    const roleLabel = manager ? 'Менеджер' : 'Склад';
    root.innerHTML = `<div class="st-page"><header><div class="st-wrap row">${brand}
      <div class="st-name"><b>${esc(name)}</b><small>${roleLabel}</small></div>
      <button class="btn" data-lock aria-label="Выйти" title="Выйти">${icon('LockKeyhole', 16)}<span>Выйти</span></button>
      </div></header>
      <div class="st-wrap stack"><div class="row"><h1>${manager ? 'Продажи и остатки' : 'Остатки товаров'}</h1>
      ${manager ? '<button id="st-period" class="btn"></button>' : ''}</div>
      <div class="row st-bar"><div class="seg" role="group" aria-label="Площадка">
      ${channels.map(([value, title]) => `<button data-st-channel="${value}">${value === 'both' ? '' :
        `<i class="dot" style="background:${palette[value]}"></i>`}${title}</button>`).join('')}</div>
      <span class="muted" id="st-snapshot"></span></div>
      <div class="kpis" id="st-cards"></div>
      <section class="panel"><div class="row"><h2>Товары</h2><span class="muted" role="status" id="st-count"></span></div>
      <div class="st-tools"><label class="search">${icon('Search', 17)}<input type="search" id="st-search" autocomplete="off"
        placeholder="Артикул, название или SKU" aria-label="Поиск по товарам"></label>
      <select aria-label="Фильтр товаров" id="st-filter">${select(options)}</select>
      <div class="st-order"><select aria-label="Сортировка" id="st-order">${select(cols)}</select>
        <button class="btn" id="st-direction"></button></div></div>
      <div class="st-list" id="st-list"></div></section>
      <p class="note">${icon('Info', 17)}<span>FBW и FBO показывают запас на складах площадок, FBS — заявленный остаток продавца.
      Один и тот же товар может быть заявлен на обеих площадках. Прочерк означает, что количество не подтверждено.</span></p>
      </div></div>`;
    const el = key => root.querySelector('#st-' + key);
    let items;
    const draw = () => {
      const words = normalized(state.query).trim().split(/\s+/);
      const found = items.filter(i => {
        if (state.filter === 'activity' && !i.sold && !i.returns) return false;
        if (!['all', 'activity'].includes(state.filter) && state.filter !== i.availability) return false;
        const text = normalized([i.article, i.id, i.t].join(' '));
        return words.every(w => text.includes(w));
      }).sort(compare);
      el('count').textContent = 'Показано ' + num(found.length) + ' из ' + num(items.length);
      el('order').value = state.sort;
      el('direction').innerHTML = icon(state.desc ? 'ArrowDown' : 'ArrowUp');
      el('direction').setAttribute('aria-label', state.desc ? 'По возрастанию' : 'По убыванию');
      const head = cols.map(([key, title]) => {
        const selected = key === state.sort;
        const direction = selected ? (state.desc ? 'descending' : 'ascending') : 'none';
        const arrow = selected ? (state.desc ? 'ArrowDown' : 'ArrowUp') : 'ArrowUpDown';
        return `<th scope="col" aria-sort="${direction}"><button data-st-sort="${key}">${title}${icon(arrow, 13)}</button></th>`;
      }).join('');
      el('list').innerHTML = found.length ? `<table><thead><tr>${head}</tr></thead>
        <tbody>${found.map(item => row(item, cols)).join('')}</tbody></table>` :
        '<p class="muted st-empty">Совпадений нет. <button class="link" data-st-reset>Сбросить фильтры</button></p>';
    };
    const redraw = () => {
      items = products(report, manager);
      if (manager) el('period').innerHTML = icon('CalendarDays', 17) + range(state.from, state.to) + icon('ChevronDown', 15);
      root.querySelectorAll('[data-st-channel]').forEach(btn => {
        const on = btn.dataset.stChannel === state.channel;
        btn.classList.toggle('active', on);
        btn.setAttribute('aria-pressed', String(on));
      });
      el('snapshot').textContent = 'Остатки на ' + channels.slice(1).filter(([v]) => state.channel === 'both' || state.channel === v)
        .map(([v]) => v + ' · ' + dt(report.stockDates?.[v])).join('  /  ');
      el('cards').innerHTML = metrics(items, manager);
      el('search').value = state.query;
      el('filter').value = state.filter;
      draw();
    };
    const sort = key => {
      state.desc = key === state.sort ? !state.desc : !['article', 'm'].includes(key);
      state.sort = key;
      draw();
    };
    if (manager) el('period').onclick = () => choosePeriod(report, redraw);
    root.querySelectorAll('[data-st-channel]').forEach(btn => {
      btn.onclick = () => { state.channel = btn.dataset.stChannel; redraw(); };
    });
    el('search').oninput = e => { state.query = e.target.value; draw(); };
    el('filter').onchange = e => { state.filter = e.target.value; draw(); };
    el('order').onchange = e => sort(e.target.value);
    el('direction').onclick = () => sort(state.sort);
    el('list').onclick = event => {
      const button = event.target.closest('button');
      if (!button) return;
      if (button.dataset.stSort) {
        sort(button.dataset.stSort);
        el('list').querySelector('[aria-sort]:not([aria-sort="none"]) button').focus({preventScroll: true});
      }
      if (button.hasAttribute('data-st-reset')) {
        Object.assign(state, {filter: 'all', query: '', channel: 'both'});
        redraw();
        el('search').focus();
      }
    };
    redraw();
  };
})();
