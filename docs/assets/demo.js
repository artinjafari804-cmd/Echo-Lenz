'use strict';
(async () => {
  const status = document.querySelector('#status');
  const results = document.querySelector('#results');
  const queries = document.querySelector('#queries');
  try {
    const response = await fetch('assets/demo-vectors.json');
    if (!response.ok) throw new Error('Example data could not be loaded.');
    const data = await response.json();
    const unit = vector => {
      const length = Math.hypot(...vector);
      if (vector.length !== 512 || !Number.isFinite(length) || length < 1e-8) throw new Error('Invalid example vector.');
      return vector.map(value => value / length);
    };
    const references = data.images.map(image => ({...image, vector: unit(image.vector)}));
    const prompts = data.queries.map(query => ({...query, vector: unit(query.vector)}));
    function render(query, type) {
      const vector = unit(query.vector);
      const ranked = references.map(image => ({...image, score: image.vector.reduce((sum, value, i) => sum + value * vector[i], 0)})).sort((a, b) => b.score - a.score);
      results.replaceChildren();
      status.textContent = `${type === 'text' ? 'Text' : 'Image'} query: “${query.text || query.title}” · 4 references · cosine similarity`;
      queries.querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', String(type === 'text' && button.dataset.query === query.id)));
      ranked.forEach((item, index) => {
        const card = document.createElement('article'); card.className = 'demo-result';
        const image = document.createElement('img'); image.src = item.src; image.alt = item.title; image.width = 600; image.height = 400;
        const body = document.createElement('div');
        const title = document.createElement('h2'); title.textContent = `${index + 1}. ${item.title}`;
        const score = document.createElement('span'); score.className = 'score'; score.textContent = `cosine ${item.score.toFixed(4)}`;
        const bar = document.createElement('span'); bar.className = 'score-bar'; bar.setAttribute('aria-hidden', 'true');
        const fill = document.createElement('i'); fill.style.width = `${Math.max(0, Math.min(1, item.score)) * 100}%`; bar.append(fill);
        const button = document.createElement('button'); button.className = 'button'; button.style.marginTop = '14px'; button.textContent = 'Search from this image';
        button.addEventListener('click', () => render(item, 'image'));
        body.append(title, score, bar, button); card.append(image, body); results.append(card);
      });
    }
    prompts.forEach(query => {
      const button = document.createElement('button'); button.className = 'query-button'; button.textContent = query.text; button.dataset.query = query.id; button.setAttribute('aria-pressed', 'false');
      button.addEventListener('click', () => render(query, 'text')); queries.append(button);
    });
    render(prompts[0], 'text');
  } catch (error) {
    status.classList.add('error'); status.textContent = 'The example could not load. Refresh the page or open the project overview.';
  }
})();
