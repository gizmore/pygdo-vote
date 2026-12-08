document.querySelectorAll('.gdt-stars').forEach(starbox => {
  const stars = starbox.querySelectorAll('span');
  const input = starbox.querySelector('input');

  function setStars(val) {
    stars.forEach(star => {
      star.textContent = parseInt(star.dataset.value) <= val ? '★' : '☆';
      star.classList.toggle('selected', parseInt(star.dataset.value) === val);
    });
    input.value = val;
  }

  stars.forEach(star => {
    star.addEventListener('mouseover', () => {
      const val = parseInt(star.dataset.value);
      stars.forEach(s => s.textContent = parseInt(s.dataset.value) <= val ? '★' : '☆');
    });
    star.addEventListener('mouseout', () => {
      setStars(parseInt(input.value));
    });
    star.addEventListener('click', () => {
      setStars(parseInt(star.dataset.value));
    });
  });

  // Init
  setStars(parseInt(input.value));
});

(() => {
  let pending = false;

  document.addEventListener('submit', async event => {
    const form = event.target;
    const button = event.submitter;
    if (!form.matches('form.gdt-vote-buttons') || button?.name !== 'score') return;
    const url = new URL(form.action, document.baseURI);
    if (url.origin !== window.location.origin) return;
    event.preventDefault();
    if (pending) return; // Vote forms on the page share a one-use CSRF token.

    const body = new URLSearchParams(new FormData(form));
    body.set('score', button.value);
    const csrf = body.get('csrf');
    const feedback = form.querySelector('[data-vote-feedback]');
    pending = true;
    form.setAttribute('aria-busy', 'true');
    button.disabled = true;
    if (feedback) feedback.textContent = '';

    try {
      const response = await fetch(url, {
        method: 'POST', credentials: 'same-origin', redirect: 'error',
        headers: {'Accept': 'application/json'}, body,
      });
      if (!response.headers.get('Content-Type')?.toLowerCase().startsWith('application/json')) {
        throw new Error('Expected a JSON vote response');
      }
      const result = await response.json();
      if (typeof result.csrf === 'string' && result.csrf) {
        for (const input of document.querySelectorAll('form.gdt-vote-buttons input[name="csrf"]')) {
          if (input.value === csrf) input.value = result.csrf;
        }
      }
      if (response.ok && result.ok) {
        const scope = form.closest('[data-vote-scope]');
        const outcome = scope?.querySelector('[data-vote-outcome]');
        const count = scope?.querySelector('[data-vote-count]');
        if (outcome && Number.isFinite(result.score) && Number.isFinite(result.maximum)) {
          outcome.textContent = `${result.score.toFixed(1)}/${result.maximum.toFixed(1)}`;
        }
        if (count && Number.isInteger(result.votes)) count.textContent = String(result.votes);
      }
      if (feedback) feedback.textContent = result.message || form.dataset.voteFailed;
    } catch {
      if (feedback) feedback.textContent = form.dataset.voteFailed;
    } finally {
      form.removeAttribute('aria-busy');
      button.disabled = false;
      pending = false;
    }
  });
})();
