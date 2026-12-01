(() => {
  const target = document.querySelector('[data-campaign]');
  if (!target || !window.ravenQuests) return;
  const all = new Map(window.ravenQuests.flatMap(chapter => chapter.quests.flatMap(quest => [quest.id, ...quest.taskIds].map(id => [id, quest]))));
  const make = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const root = document.documentElement.dataset.root;
  const russian = document.documentElement.lang === 'ru';
  const title = quest => (russian && quest.ru) || quest.name;
  const chapterNames = {
    forgotten_realms: 'Введение', chapter_1_ghosts_of_ages_past: 'Смерть и Вознесение',
    chapter_2_above_all_else: 'Сердце Небес', chapter_3_out_of_the_frying_pan: 'Ядро мира',
    chapter_4_buried_secrets: 'Погребённые тайны', chapter_5_dragons_and_deities: 'Драконы и божества',
    chapter_6_at_the_end_of_all_things: 'В конце всего', magic: 'Магия и навыки',
    rune_combat_guide: 'Рунический бой', artificers_almanac: 'Альманах изобретателя',
  };
  for (const chapter of window.ravenQuests) {
    const panel = make('details', undefined, 'quest-chapter');
    panel.id = chapter.id;
    const summary = make('summary');
    summary.append(make('strong', russian ? chapterNames[chapter.id] || chapter.name : chapter.name), make('span', String(chapter.quests.length)));
    const quests = make('ol', undefined, 'quest-list');
    for (const quest of chapter.quests) {
      const row = make('li');
      row.id = `quest-${quest.id}`;
      row.append(make('h3', title(quest)));
      if (quest.objectives.length) {
        const goals = make('ul', undefined, 'quest-objectives');
        for (const [verb, text] of quest.objectives) {
          const goal = make('li');
          goal.append(make('strong', verb), document.createTextNode(` ${text}`));
          goals.append(goal);
        }
        row.append(goals);
      }
      if (quest.requires.length) {
        const prerequisites = make('p', undefined, 'quest-requires');
        prerequisites.append(document.createTextNode(russian ? 'Требуется ' : 'Requires '));
        quest.requires.forEach((id, index) => {
          if (index) prerequisites.append(document.createTextNode(' · '));
          const entry = all.get(id);
          if (entry) {
            const link = make('a', title(entry));
            link.href = `#quest-${entry.id}`;
            prerequisites.append(link);
          } else {
            prerequisites.append(document.createTextNode(id));
          }
        });
        row.append(prerequisites);
      }
      quests.append(row);
    }
    panel.append(summary, quests);
    target.append(panel);
  }
  function openQuest() {
    const id = location.hash.slice(1);
    const entry = document.getElementById(id);
    const panel = entry?.closest('.quest-chapter');
    if (panel) {
      panel.open = true;
      entry.scrollIntoView({block: 'start'});
    }
  }
  window.addEventListener('hashchange', openQuest);
  if (location.hash) openQuest();
})();
