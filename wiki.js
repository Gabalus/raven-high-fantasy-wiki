
const dialog = document.querySelector('#wiki-search');
const input = document.querySelector('#query');
const results = document.querySelector('#results');
const home = document.documentElement.dataset.root;
const entries = window.wikiIndex || [];
const clean = text => text.toLowerCase().normalize('NFKD').replace(/\p{Mark}/gu, '');

function renderResults() {
  const words = clean(input.value.trim()).split(/\s+/).filter(Boolean);
  results.replaceChildren();
  if (!words.length) {
    results.textContent = 'Search for a guide, spell, class, trait, or item.';
    return;
  }
  const hits = entries.map(entry => {
    const title = clean(entry[0]);
    const details = clean(entry[2]);
    const score = words.every(word => title.includes(word) || details.includes(word))
      ? 1 + words.reduce((sum, word) => sum + (title.includes(word) ? 5 : 0), 0)
      : 0;
    return {entry, score};
  }).filter(hit => hit.score).sort((a,b) => b.score-a.score).slice(0,12);
  if (!hits.length) {
    results.textContent = 'No results. Try a spell, class, or shorter phrase.';
    return;
  }
  for (const {entry} of hits) {
    const [title, target, description] = entry;
    const link = document.createElement('a');
    link.className = 'result';
    link.href = home + target;
    const heading = document.createElement('strong');
    heading.textContent = title;
    const body = document.createElement('small');
    body.textContent = description;
    link.append(heading, body);
    results.append(link);
  }
}

function openSearch() {
  if (!dialog.open) dialog.showModal();
  input.focus();
  input.select();
}

document.querySelector('.search-trigger').addEventListener('click', openSearch);
document.querySelector('.dialog-close').addEventListener('click', () => dialog.close());
input.addEventListener('input', renderResults);
input.addEventListener('keydown', event => {
  if (event.key === 'ArrowDown') {
    event.preventDefault();
    results.querySelector('a')?.focus();
  }
  if (event.key === 'Enter') results.querySelector('a')?.click();
});
results.addEventListener('click', event => { if (event.target.closest('a')) dialog.close(); });
results.addEventListener('keydown', event => {
  const link = event.target.closest('a');
  if (!link || !['ArrowDown','ArrowUp'].includes(event.key)) return;
  event.preventDefault();
  if (event.key === 'ArrowDown') link.nextElementSibling?.focus();
  else (link.previousElementSibling || input).focus();
});
dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
document.addEventListener('keydown', event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault();
    openSearch();
  }
});
const menu = document.querySelector('.menu-toggle');
const sidebar = document.querySelector('.sidebar');
function setMenu(open) {
  sidebar.classList.toggle('open', open);
  menu.setAttribute('aria-expanded', String(open));
}
menu.addEventListener('click', () => setMenu(!sidebar.classList.contains('open')));
document.addEventListener('keydown', event => { if (event.key === 'Escape') setMenu(false); });
renderResults();

