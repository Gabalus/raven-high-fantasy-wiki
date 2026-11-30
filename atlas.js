
const explorer = document.querySelector('.atlas-tool');
const byId = id => document.getElementById(id);
const typeNames = {class: 'Starting point', keystone: 'Keystone', notable: 'Notable', lesser: 'Minor', gateway: 'Crossroads'};
const colors = {class: '#fff0b9', keystone: '#efa867', notable: '#b8a2e2', lesser: '#847d9f', gateway: '#95c1ce'};
const radii = {class: 4.8, keystone: 3.25, notable: 2, lesser: 1.2, gateway: 3.2};
const pageSize = 12;
const format = new Intl.NumberFormat(undefined, {maximumFractionDigits: 4});
const label = key => key.split(':').at(-1).replace(/^generic[._]/, '').replace(/[._/]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
const normalize = value => value.toLowerCase().replace(/[_./:-]+/g, ' ');

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function describe(bonus) {
  const type = bonus.type.split(':').at(-1);
  let name = label(bonus.attribute || type);
  let value;
  if (type === 'attribute' || type === 'damage') {
    if (type === 'damage' && bonus.damage_condition?.type !== 'skilltree:none' && bonus.damage_condition?.type) {
      name = label(bonus.damage_condition.type) + ' damage';
    }
    value = bonus.operation === 0 ? format.format(bonus.amount) : format.format(bonus.amount * 100) + '%';
    if (bonus.amount >= 0) value = '+' + value;
  } else if (type === 'mob_effect') {
    return label(bonus.effect) + ' · ' + format.format(bonus.chance * 100) + '% chance · ' + format.format(bonus.duration / 20) + 's';
  } else if ('chance' in bonus) {
    value = format.format(bonus.chance * 100) + '% chance';
    if ('amount' in bonus) value += ' · ' + format.format(bonus.amount);
  } else if ('multiplier' in bonus) {
    value = (bonus.multiplier >= 0 ? '+' : '') + format.format(bonus.multiplier * 100) + '%';
    if (bonus.experience_source) name += ' (' + label(bonus.experience_source) + ')';
  }
  return value ? name + ' · ' + value : name;
}

function init({nodes, links}) {
  const canvas = byId('atlas-canvas');
  const ctx = canvas.getContext('2d');
  const search = byId('atlas-search');
  const region = byId('atlas-region');
  const type = byId('atlas-type');
  const results = byId('atlas-results');
  const detail = byId('atlas-detail');
  const prev = byId('atlas-prev');
  const next = byId('atlas-next');
  const regions = [...new Set(nodes.map(n => n.region))].sort();
  for (const r of regions) region.add(new Option(label(r), r));
  for (const [id, name] of Object.entries(typeNames)) type.add(new Option(name, id));

  const neighbors = Array.from(nodes, () => []);
  for (const [a, b, oneWay] of links) {
    neighbors[a].push({id: b, direction: oneWay ? 'Outgoing' : ''});
    neighbors[b].push({id: a, direction: oneWay ? 'Incoming' : ''});
  }
  const keywords = nodes.map(n => normalize([
    n.id, n.title, label(n.region), typeNames[n.kind], ...n.bonuses.map(describe)
  ].join(' ')));
  const bounds = nodes.reduce((b, n) => ({
    minX: Math.min(b.minX,n.x), maxX: Math.max(b.maxX,n.x),
    minY: Math.min(b.minY,n.y), maxY: Math.max(b.maxY,n.y),
  }), {minX:Infinity,maxX:-Infinity,minY:Infinity,maxY:-Infinity});
  const centerX = (bounds.minX + bounds.maxX) / 2;
  const centerY = (bounds.minY + bounds.maxY) / 2;
  let scale, minimum, offsetX, offsetY, width, height, ratio;
  let selected = -1;
  let page = 0;
  let matches = [];
  let active = new Set();
  let drag;
  let frame;

  function place(n) {
    return [n.x * scale + offsetX, n.y * scale + offsetY];
  }

  function draw() {
    frame = undefined;
    ctx.setTransform(ratio,0,0,ratio,0,0);
    ctx.clearRect(0,0,width,height);
    const points = nodes.map(place);
    ctx.strokeStyle = '#8780a4';
    ctx.lineWidth = .8;
    for (const visible of [false,true]) {
      ctx.globalAlpha = visible ? .43 : .13;
      ctx.beginPath();
      for (const [a,b] of links) {
        if ((active.has(a) && active.has(b)) !== visible) continue;
        ctx.moveTo(...points[a]);
        ctx.lineTo(...points[b]);
      }
      ctx.stroke();
    }
    nodes.forEach((n,i) => {
      const [x,y] = points[i];
      if (x<-9 || y<-9 || x>width+9 || y>height+9) return;
      ctx.globalAlpha = active.has(i) ? 1 : .20;
      ctx.fillStyle = colors[n.kind] || colors.lesser;
      ctx.beginPath();
      ctx.arc(x,y,n.start ? 5 : (radii[n.kind] || 1.2),0,Math.PI*2);
      ctx.fill();
    });
    if (selected !== -1) {
      const [x,y] = points[selected];
      ctx.globalAlpha = 1;
      ctx.strokeStyle = '#fff0be';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(x,y,8,0,Math.PI*2);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
  }

  function paint() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  function fit() {
    const rect = canvas.getBoundingClientRect();
    width = rect.width;
    height = rect.height;
    if (!width || !height) return;
    ratio = Math.min(window.devicePixelRatio || 1,2);
    canvas.width = Math.round(width*ratio);
    canvas.height = Math.round(height*ratio);
    scale = Math.min((width-36)/(bounds.maxX-bounds.minX),(height-48)/(bounds.maxY-bounds.minY));
    minimum = scale * .65;
    offsetX = width/2 - centerX*scale;
    offsetY = height/2 - centerY*scale;
    paint();
  }

  function zoom(factor,x=width/2,y=height/2) {
    const updated = Math.min(minimum*32,Math.max(minimum,scale*factor));
    const change = updated/scale;
    offsetX = x-(x-offsetX)*change;
    offsetY = y-(y-offsetY)*change;
    scale = updated;
    paint();
  }

  function createNodeControl(index, directionalLabel) {
    const node = nodes[index];
    const button = element('button',null);
    button.type = 'button';
    button.dataset.node = index;
    button.append(element('span',node.title));
    if (directionalLabel === undefined) {
      button.append(element('small', label(node.region)+' · '+typeNames[node.kind]));
    } else if (directionalLabel) {
      button.append(element('small',directionalLabel));
    }
    if (index === selected) button.setAttribute('aria-current','true');
    return button;
  }

  function resultsPage() {
    results.replaceChildren();
    results.scrollTop = 0;
    const pageCount = Math.max(1,Math.ceil(matches.length/pageSize));
    byId('atlas-count').textContent = format.format(matches.length) + (matches.length === 1 ? ' node' : ' nodes');
    byId('atlas-page').textContent = (page+1)+' / '+pageCount;
    prev.disabled = page === 0;
    next.disabled = page+1 >= pageCount;
    for (const index of matches.slice(page*pageSize,(page+1)*pageSize)) {
      const row = element('li');
      row.append(createNodeControl(index));
      results.append(row);
    }
    if (!matches.length) results.append(element('li','No matches. Try another name or clear a filter.'));
  }

  function filter() {
    const term = normalize(search.value).trim().split(/\s+/).filter(Boolean);
    matches = nodes.flatMap((n,i) => (!region.value || n.region === region.value) &&
      (!type.value || n.kind === type.value) && term.every(t => keywords[i].includes(t)) ? [i] : []);
    matches.sort((a,b) => Number(nodes[b].start)-Number(nodes[a].start) ||
      nodes[a].title.localeCompare(nodes[b].title) || nodes[a].id.localeCompare(nodes[b].id));
    active = new Set(matches);
    page = 0;
    resultsPage();
    paint();
  }

  function select(index,recenter=false) {
    const node = nodes[index];
    if (!node) return;
    selected = index;
    for (const button of results.querySelectorAll('button')) {
      if (Number(button.dataset.node) === index) button.setAttribute('aria-current','true');
      else button.removeAttribute('aria-current');
    }
    const fragment = '#node=' + encodeURIComponent(node.id);
    if (location.hash !== fragment) {
      try {
        history.replaceState(null, '', fragment);
      } catch {
        location.hash = fragment;
      }
    }
    detail.replaceChildren(element('h3',node.title),element('code',node.id),
      element('p',label(node.region)+' · '+typeNames[node.kind]+' · '+neighbors[index].length+' linked nodes'));
    if (node.bonuses.length) {
      const list = element('ul');
      for (const bonus of node.bonuses) list.append(element('li',describe(bonus)));
      const data = element('details');
      const pre = element('pre');
      pre.append(element('code', JSON.stringify(node.bonuses,null,2)));
      data.append(element('summary','Conditions and source values'),pre);
      detail.append(list,data);
    }
    const connections = element('div',null,'atlas-links');
    for (const n of neighbors[index]) connections.append(createNodeControl(n.id,n.direction));
    if (neighbors[index].length) detail.append(element('p','Connected nodes'),connections);
    if (recenter) {
      offsetX = width/2-node.x*scale;
      offsetY = height/2-node.y*scale;
    }
    paint();
  }

  for (const control of [search,region,type]) control.addEventListener('input',filter);
  prev.addEventListener('click',()=>{page--;resultsPage();});
  next.addEventListener('click',()=>{page++;resultsPage();});
  for (const container of [results,detail]) container.addEventListener('click',e=>{
    const node = e.target.closest('[data-node]');
    if (node) select(Number(node.dataset.node),true);
  });
  for (const button of explorer.querySelectorAll('[data-zoom]')) {
    button.addEventListener('click',()=>zoom(button.dataset.zoom === '1' ? 1.33 : 1/1.33));
  }
  byId('atlas-fit').addEventListener('click',fit);
  canvas.addEventListener('wheel',event=>{
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    zoom(event.deltaY<0 ? 1.18 : 1/1.18,event.offsetX,event.offsetY);
  },{passive:false});
  canvas.addEventListener('pointerdown',event=>{
    if (event.button !== 0 || drag) return;
    drag = {id:event.pointerId,x:event.clientX,y:event.clientY,offsetX,offsetY,moved:false};
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove',event=>{
    if (drag?.id !== event.pointerId) return;
    const dx = event.clientX-drag.x, dy = event.clientY-drag.y;
    if (Math.hypot(dx,dy)>4) drag.moved=true;
    if (drag.moved) {
      offsetX=drag.offsetX+dx;
      offsetY=drag.offsetY+dy;
      paint();
    }
  });
  canvas.addEventListener('pointerup',event=>{
    if (drag?.id !== event.pointerId) return;
    const wasMoved = drag.moved;
    drag = null;
    if (wasMoved) return;
    const rect=canvas.getBoundingClientRect();
    const x=event.clientX-rect.left, y=event.clientY-rect.top;
    let closest=-1, distance=9;
    for (const i of active) {
      const [px,py]=place(nodes[i]);
      const d=Math.hypot(px-x,py-y);
      if (d<distance) {closest=i;distance=d;}
    }
    if (closest!==-1) select(closest);
  });
  canvas.addEventListener('pointercancel',()=>{drag=null;});
  explorer.hidden = false;
  fit();
  filter();
  new ResizeObserver(()=>{
    const rect=canvas.getBoundingClientRect();
    if (rect.width!==width || rect.height!==height) fit();
  }).observe(canvas);
  function selectFromLocation() {
    const target = new URLSearchParams(location.hash.slice(1)).get('node');
    const index = nodes.findIndex(n=>n.id===target);
    if (index!==-1 && index!==selected) select(index,true);
  }
  selectFromLocation();
  window.addEventListener('hashchange', selectFromLocation);
}

if (explorer) {
  try {
    init(window.offlineAtlasData);
  } catch (error) {
    console.error(error);
    explorer.hidden = true;
    byId('atlas-unavailable').hidden = false;
  }
}
