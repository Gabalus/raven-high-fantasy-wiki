(() => {
  const root = document.documentElement.dataset.root;
  const data = window.ravenItems || [];
  const tooltips = window.ravenTooltips || {};
  const itemView = document.querySelector('[data-item-browser]');
  const element = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const tooltipSection = (caption, lines) => {
    const section = element('div', undefined, 'item-tooltip-section');
    section.append(element('h4', caption));
    const list = element('ul', undefined, 'tooltip-lines');
    for (const line of lines) list.append(element('li', line));
    section.append(list);
    return section;
  };
  const makeCard = (item) => {
    const tooltip = tooltips[item.id];
    const card = element('article', undefined, 'item-card');
    const heading = element('header', undefined, 'item-card-header');
    const frame = element('div', undefined, 'item-icon-frame');
    frame.setAttribute('aria-hidden', 'true');
    if (item.icon >= 0) {
      const image = element('span', undefined, 'item-icon');
      image.style.setProperty('--item-x', `${-(item.icon % 32) * 32}px`);
      image.style.setProperty('--item-y', `${-Math.floor(item.icon / 32) * 32}px`);
      frame.append(image);
    } else {
      frame.append(element('span', '◇', 'item-icon-fallback'));
    }
    const labels = element('div', undefined, 'item-labels');
    const title = element('h3', item.name);
    const type = tooltip?.craftingComponent ? 'Crafting component' : item.kind || item.category;
    labels.append(title, element('span', type, 'item-type'));
    if (tooltip?.badges?.length) {
      const badges = [...new Set(tooltip.badges)].filter(badge => badge.toLowerCase() !== type.toLowerCase());
      for (const badge of badges.slice(0, 3)) labels.append(element('span', badge, 'item-type item-runtime-badge'));
    }
    heading.append(frame, labels);
    card.append(heading);
    for (const [caption, key] of [['Stats', 'stats'], ['Requirements', 'requirements'], ['Effects and abilities', 'effects'], ['Set bonuses', 'setBonuses'], ['Item details', 'native'], ['How to get it', 'obtain']]) {
      if (tooltip?.[key]?.length) card.append(tooltipSection(caption, tooltip[key]));
    }
    if (tooltip?.expanded?.length) {
      const detail = element('details', undefined, 'live-tooltip-details');
      const list = element('ul', undefined, 'tooltip-lines');
      for (const text of tooltip.expanded) list.append(element('li', text));
      detail.append(element('summary', 'Shift details'), list);
      card.append(detail);
    }
    for (const [label, body] of item.sections) {
      if (label === 'Base recipe' && tooltip?.recipes) continue;
      if (label === 'Defense' && tooltip?.stats?.length) continue;
      if (label === 'When equipped' && (tooltip?.stats?.length || tooltip?.effects?.length)) continue;
      if (tooltip?.effects?.length && ['Seraph’s Draw', 'Release timing'].includes(label)) continue;
      const section = element('div', undefined, 'item-tooltip-section');
      section.append(element('h4', label), element('p', body));
      card.append(section);
    }
    const details = element('footer', undefined, 'item-source');
    if (tooltip?.recipes) {
      const recipe = element('a', `View recipes (${tooltip.recipes})`, 'item-recipe-link');
      recipe.href = `${root}reference/recipes.html#${encodeURIComponent(item.id)}`;
      details.append(recipe);
    }
    const permalink = element('a', item.id);
    permalink.href = `${root}reference/items.html#${encodeURIComponent(item.id)}`;
    details.append(permalink);
    card.append(details);
    return card;
  };

  for (const featured of document.querySelectorAll('[data-featured-items]')) {
    for (const id of featured.dataset.featuredItems.split(' ')) {
      const item = data.find(row => row.id === id);
      if (item) featured.append(makeCard(item));
    }
  }
  if (!itemView) return;

  const query = itemView.querySelector('#item-query');
  const category = itemView.querySelector('#item-category');
  const grid = itemView.querySelector('#item-results');
  const count = itemView.querySelector('#item-count');
  const previous = itemView.querySelector('#item-prev');
  const next = itemView.querySelector('#item-next');
  const pageSize = 24;
  let page = 0;
  function render() {
    const terms = query.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
    const results = data.filter(row => {
      const tooltip = tooltips[row.id];
      const details = [tooltip?.effects, tooltip?.requirements, tooltip?.setBonuses, tooltip?.native].flat().filter(Boolean);
      if (tooltip?.craftingComponent) details.push('Crafting component');
      const text = `${row.name} ${row.ru} ${row.id} ${row.sections.flat().join(' ')} ${details.join(' ')}`.toLocaleLowerCase();
      return (!category.value || row.category === category.value) && terms.every(term => text.includes(term));
    });
    page = Math.min(page, Math.max(0, Math.ceil(results.length / pageSize) - 1));
    const first = page * pageSize;
    count.textContent = results.length ? `${first + 1}–${Math.min(first + pageSize, results.length)} of ${results.length} items` : 'No matching items';
    grid.replaceChildren(...results.slice(first, first + pageSize).map(makeCard));
    previous.disabled = page === 0;
    next.disabled = first + pageSize >= results.length;
  }
  function reset() { page = 0; render(); }
  function showLinkedItem() {
    const fragment = location.hash.slice(1);
    const item = data.find(row => row.id === fragment || encodeURIComponent(row.id) === fragment);
    if (item) {
      category.value = '';
      query.value = item.id;
      reset();
    }
  }
  query.addEventListener('input', reset);
  category.addEventListener('change', reset);
  previous.addEventListener('click', () => { page -= 1; render(); grid.scrollIntoView({block: 'nearest'}); });
  next.addEventListener('click', () => { page += 1; render(); grid.scrollIntoView({block: 'nearest'}); });
  window.addEventListener('hashchange', showLinkedItem);
  const requestedCategory = new URLSearchParams(location.search).get('category');
  if (requestedCategory && Array.from(category.options).some(option => option.value === requestedCategory)) category.value = requestedCategory;
  render();
  showLinkedItem();
})();
