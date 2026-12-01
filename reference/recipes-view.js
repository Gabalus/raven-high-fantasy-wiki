(() => {
  const page = document.querySelector('[data-recipe-browser]');
  if (!page) return;
  const base = document.documentElement.dataset.root;
  const query = page.querySelector('#recipe-query');
  const station = page.querySelector('#recipe-station');
  const results = page.querySelector('#recipe-results');
  const status = page.querySelector('#recipe-count');
  const previous = page.querySelector('#recipe-prev');
  const next = page.querySelector('#recipe-next');
  const pageSize = 12;
  const node = (tag, text, className) => {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  };
  let dataset;
  let activePage = 0;
  let itemFilter = '';

  function sprite(id) {
    const entry = dataset.items[id];
    const image = node('span', undefined, 'crafting-icon');
    image.setAttribute('aria-hidden', 'true');
    if (entry?.[1] >= 0) {
      image.style.setProperty('--item-x', `${-(entry[1] % 64) * 32}px`);
      image.style.setProperty('--item-y', `${-Math.floor(entry[1] / 64) * 32}px`);
    } else {
      image.classList.add('crafting-icon-missing');
      image.textContent = '◇';
    }
    return image;
  }

  const name = id => dataset.items[id]?.[0] || id;
  function slot(id, quantity = 1, output = false) {
    const square = node('div', undefined, 'crafting-slot');
    if (!id) return square;
    square.title = name(id) + (quantity > 1 ? ` ×${quantity}` : '');
    const link = node('a');
    const target = output && dataset.items[id]?.[2] ? 'items' : 'recipes';
    link.href = `${base}reference/${target}.html#${encodeURIComponent(id)}`;
    link.setAttribute('aria-label', name(id));
    link.append(sprite(id));
    square.append(link);
    if (quantity > 1) square.append(node('span', String(quantity), 'crafting-count'));
    return square;
  }

  function makeRecipe(row) {
    const card = node('article', undefined, 'recipe-card');
    const [id, output, quantity, type, width, height, slots, extras, quantities = []] = row;
    const title = node('h3', output ? name(output) : id);
    const method = node('p', dataset.stations[type], 'recipe-station');
    card.append(title, method);
    if (slots.length || output) {
      const flow = node('div', undefined, 'crafting-flow');
      const grid = node('div', undefined, 'crafting-grid');
      const shaped = width > 0 && height > 0;
      const shapeless = dataset.stations[type] === 'Crafting Table · Shapeless' && slots.length <= 9;
      if (shaped || shapeless) {
        grid.style.setProperty('--crafting-columns', '3');
        for (let y = 0; y < 3; y += 1) {
          for (let x = 0; x < 3; x += 1) {
            const index = shapeless ? y * 3 + x : y < height && x < width ? y * width + x : -1;
            grid.append(slot(dataset.choices[slots[index]]?.[0], quantities[index]));
          }
        }
      } else {
        grid.style.setProperty('--crafting-columns', String(Math.min(3, Math.max(1, slots.length))));
        slots.forEach((group, index) => grid.append(slot(dataset.choices[group]?.[0], quantities[index])));
      }
      const arrow = node('span', '→', 'crafting-arrow');
      arrow.setAttribute('aria-hidden', 'true');
      flow.append(grid, arrow, slot(output, quantity, true));
      card.append(flow);
    }
    const ingredients = [...new Set(slots.filter(Boolean))];
    if (ingredients.length) {
      const details = node('details', undefined, 'recipe-ingredients');
      details.append(node('summary', 'Accepted ingredients'));
      const list = node('ul');
      for (const group of ingredients) {
        const choices = dataset.choices[group] || [];
        if (choices.length) list.append(node('li', choices.map(name).join(' · ')));
      }
      details.append(list);
      card.append(details);
    }
    if (extras) card.append(node('p', extras, 'recipe-notes'));
    card.append(node('p', id, 'recipe-id'));
    return card;
  }

  function render() {
    const terms = query.value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
    const matches = dataset.recipes.filter(row => {
      if (itemFilter && row[1] !== itemFilter) return false;
      if (station.value && dataset.stations[row[3]] !== station.value) return false;
      if (!terms.length) return true;
      const text = `${row[0]} ${name(row[1])} ${row[1]} ${dataset.stations[row[3]]}`.toLocaleLowerCase();
      return terms.every(term => text.includes(term));
    });
    activePage = Math.min(activePage, Math.max(0, Math.ceil(matches.length / pageSize) - 1));
    const first = activePage * pageSize;
    status.textContent = matches.length ? `${first+1}–${Math.min(first+pageSize,matches.length)} of ${matches.length} recipes` : 'No matching recipes';
    results.replaceChildren(...matches.slice(first, first+pageSize).map(makeRecipe));
    previous.disabled = !activePage;
    next.disabled = first+pageSize >= matches.length;
  }

  function fromLink() {
    const fragment = location.hash.slice(1);
    itemFilter = Object.keys(dataset.items).find(id => fragment === id || fragment === encodeURIComponent(id)) || '';
    query.value = itemFilter ? name(itemFilter) : '';
    station.value = '';
    activePage = 0;
    render();
  }

  fetch(`${base}reference/crafting-data.json`).then(response => {
    if (!response.ok) throw new Error('Recipe data is unavailable.');
    return response.json();
  }).then(data => {
    dataset = data;
    for (const type of [...dataset.stations].sort()) {
      const option = node('option', type);
      option.value = type;
      station.append(option);
    }
    query.disabled = false;
    station.disabled = false;
    query.addEventListener('input', () => { itemFilter = ''; activePage = 0; render(); });
    station.addEventListener('change', () => { activePage = 0; render(); });
    previous.addEventListener('click', () => { activePage -= 1; render(); results.scrollIntoView({block:'nearest'}); });
    next.addEventListener('click', () => { activePage += 1; render(); results.scrollIntoView({block:'nearest'}); });
    window.addEventListener('hashchange', fromLink);
    fromLink();
  }).catch(() => {
    status.textContent = 'Recipe data could not load. Reload the page to try again.';
  });
})();
