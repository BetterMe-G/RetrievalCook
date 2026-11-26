const $ = id => document.getElementById(id);
const name = value => value;
// Format display text only; keep source recipe text and saved records unchanged.
const recipeTitle = text => text.replace(/\p{L}[\p{L}\p{M}\p{N}]*(?:['’][\p{L}\p{M}\p{N}]+)*/gu,
  word => word[0].toUpperCase() + word.slice(1));
const stepSentence = text => text.replace(/\p{L}/u, letter => letter.toUpperCase());
let ingredients = [];
const ingredientLabels = {};
let current = [];
let previousNeeds = null;
let busy = false;
let detailVersion = 0;
let conversation = [];
let activeTab = 'pantry';
let currentRecovery = null;
let currentPlanning = null;
let restoring = true;
const sessionKey = 'retrievalcook.conversation.v1';
// Use DOM text nodes for all API-supplied content.
function el(tag, text, cls) { const n = document.createElement(tag); if (text !== undefined) n.textContent=text; if(cls)n.className=cls; return n; }
function renderIngredients(){ $('ingredients').replaceChildren(...ingredients.map(value=>{const b=el('button',`${name(value)} ×`,'chip');b.type='button';b.setAttribute('aria-label',`Remove ${name(value)}`);b.onclick=()=>{ingredients=ingredients.filter(x=>x!==value);renderIngredients();};return b;})); updateBasketSummary(); syncIngredientChoices(); saveSession(); }
function add(value){value=value.trim();if(!value)return;value=Object.keys(ingredientLabels).find(k=>ingredientLabels[k]===value)||value;if(!ingredients.includes(value))ingredients.push(value);renderIngredients();}
$('ingredient-form').onsubmit=e=>{e.preventDefault();add($('ingredient').value);$('ingredient').value='';loadCatalog();};
function recommendationReason(text) {
  const reason = el('p', undefined, 'recommendation-reason');
  const avatar = el('img', undefined, 'reason-avatar');
  avatar.src = '/assets/avatars/retrievalcook.jpeg';
  avatar.alt = 'RetrievalCook'; avatar.width = 26; avatar.height = 26; avatar.decoding = 'async';
  reason.append(avatar, document.createTextNode(': ' + text));
  return reason;
}

function ratingBadge(recipe) {
  const count = recipe.rating_count;
  const mean = recipe.rating_mean;
  if (!Number.isInteger(count) || count <= 0 || !Number.isFinite(mean) || mean < 0 || mean > 5) return null;
  const badge = el('span', undefined, 'recipe-rating');
  const star = el('span', '★', 'rating-star'); star.setAttribute('aria-hidden', 'true');
  badge.setAttribute('aria-label', `${mean.toFixed(1)} out of 5, ${count} ${count === 1 ? 'rating' : 'ratings'}`);
  badge.append(star, el('span', `${mean.toFixed(1)}/5`), el('span', `${count} ${count === 1 ? 'rating' : 'ratings'}`, 'rating-count'));
  return badge;
}
async function loadDetailReviews(recipe, box, version) {
  try {
    let data = recipe;
    if (!Array.isArray(data.reviews)) {
      const response = await fetch('/api/recipes/' + encodeURIComponent(recipe.recipe_id));
      if (!response.ok) return;
      data = await response.json();
    }
    if (version !== detailVersion) return;
    if (data.reviews_unavailable) { box.append(el('p', 'Reader reviews are unavailable right now.', 'muted')); return; }
    if (!(data.reviews || []).length) return;
    box.append(el('h3', 'Reader reviews'));
    for (const review of data.reviews.slice(0, 2)) {
      const entry = el('figure', undefined, 'reader-review');
      const meta = ['Food.com reader', review.date];
      if (review.rating > 0) meta.push(`${review.rating}/5`);
      entry.append(el('blockquote', `“${review.review}”`), el('figcaption', meta.filter(Boolean).join(' · ')));
      box.append(entry);
    }
  } catch (_) { /* Recipe details remain usable if the optional review request fails. */ }
}

function detail(item) {
  const version = ++detailVersion;
  const r = item.recipe;
  const box = $('detail-content');
  const title = el('h2', recipeTitle(r.title));
  title.id = 'detail-title';
  box.replaceChildren(el('p', 'Recipe', 'section-caption'), title,
    el('p', r.minutes === null ? 'Time not listed' : `${r.minutes} minutes · ${r.steps.length} steps`));
  const ingredients = el('p', r.ingredients.map(name).join(', '), 'ingredient-list');
  const rating = ratingBadge(r);
  if (rating) box.append(rating);
  box.append(el('h3', 'Ingredients'), ingredients, el('h3', 'Method'));
  const list = el('ol', undefined, 'recipe-steps');
  r.steps.forEach(step => {
    const li = el('li');
    const label = el('label');
    const check = el('input');
    check.type = 'checkbox';
    label.append(check, document.createTextNode(' ' + stepSentence(step)));
    li.append(label);
    list.append(li);
  });
  box.append(list);
  if (item.explanation) box.append(recommendationReason(item.explanation));
  if (r.source_url && /^https?:\/\//i.test(r.source_url)) {
    const a = el('a', 'View source recipe');
    a.href = r.source_url; a.target = '_blank'; a.rel = 'noopener noreferrer';
    box.append(a);
  } else box.append(el('p', r.source === 'food_com' ? `Food.com · Recipe ${r.recipe_id}` : 'Sample recipe', 'muted'));
  $('detail').showModal();
  loadDetailReviews(r, box, version);
}
$('close-detail').onclick=()=>$('detail').close();
$('detail').addEventListener('click',e=>{if(e.target===$('detail')){const r=$('detail').getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)$('detail').close();}});
// Use the cover illustrations as category artwork for clearly named dishes.
const pastaTitle = /\b(?:pasta|spaghetti|fettuccine|linguine|penne|rigatoni|macaroni|tagliatelle|farfalle|fusilli|ravioli|tortellini)\b/i;
function pastaIllustration(ingredients) {
  if (ingredients.some(ingredient => /\btomato(?:es)?\b/i.test(ingredient))) return 'spaghetti';
  if (ingredients.some(ingredient => /\bpepper(?:s|corns?)?\b/i.test(ingredient))) return 'pepper_pasta';
  return 'cream_pasta';
}
const dishIllustrations = [
  [/\blasagna\b/i, 'lasagna'], [/\bpizza\b/i, 'pizza'],
  [pastaTitle, 'spaghetti'],
  [/\bsalads?\b/i, 'salad'], [/\bsandwich(?:es)?\b/i, 'sandwich'],
  [/\btacos?\b/i, 'taco'], [/\bchicken\b/i, 'chicken'],
  [/\bsteaks?\b/i, 'steak'], [/\b(?:shrimp|prawns?|seafood|mussels)\b/i, 'seafood'],
  [/\bcupcakes?\b/i, 'cupcake'], [/\bdou?ghnuts?\b|\bdonuts?\b/i, 'doughnut'],
  [/\bpies?\b/i, 'pie'],
  [/\b(?:soups?|stews?|chowders?)\b/i, 'soup'],
  [/\b(?:cakes?|muffins?)\b/i, 'cake'], [/\bcookies?\b/i, 'cookies'],
  [/\b(?:bread|rolls|biscuits)\b/i, 'bread'],
  [/\b(?:rice|risotto|pilaf)\b/i, 'rice'], [/\bnoodles?\b/i, 'noodles'],
  [/\b(?:fish|salmon|tuna|cod|tilapia)\b/i, 'fish'],
  [/\b(?:eggs?|omelettes?|omelets?|frittatas?)\b/i, 'eggs'],
  [/\btofu\b/i, 'tofu'], [/\b(?:potato|potatoes)\b/i, 'potato'],
  [/\bsmoothies?\b/i, 'smoothie'],
  [/\b(?:vegetables?|broccoli|carrots?|zucchini|cauliflower)\b/i, 'vegetables']
];
function render(results) {
  for (const target of ['results', 'kitchen-results']) {
  $(target).replaceChildren();
  results.forEach(item => {
    const r = item.recipe;
    const card = el('article', undefined, 'recipe');
    const heading = el('div', undefined, 'recipe-heading');
    heading.append(el('h3', recipeTitle(r.title)), el('span', r.minutes === null ? 'Time not listed' : `${r.minutes} min`, 'recipe-time'));
    const rating = ratingBadge(r);
    if (rating) heading.append(rating);
    const body = el('div', undefined, 'recipe-body');
    body.append(el('p', item.missing.length ? 'To buy: ' + item.missing.map(name).join(', ') : 'No shopping needed.', 'missing'));
    if (item.explanation) body.append(recommendationReason(item.explanation));
    const button = el('button', 'See recipe');
    button.type = 'button';
    button.setAttribute('aria-label', `View ${recipeTitle(r.title)}`);
    button.onclick = () => detail(item);
    body.append(button);
    const dishCategory = dishIllustrations.find(([pattern]) => pattern.test(r.title))?.[1];
    const illustration = dishCategory === 'spaghetti' ? pastaIllustration(r.ingredients) : dishCategory;
    if (illustration) {
      const art = el('img', undefined, 'recipe-illustration');
      art.src = '/assets/dishes/' + illustration + '.png';
      art.alt = '';
      art.loading = 'lazy';
      art.decoding = 'async';
      heading.append(art);
      heading.className = 'recipe-heading has-illustration';
      art.onerror = () => { art.hidden = true; heading.className = 'recipe-heading'; };
    }
    card.append(heading, body);
    $(target).append(card);
  });
  }
  $('kitchen-empty').hidden = results.length > 0;
}

function changeDescription(action) {
  const parts = [];
  if (action.changes.max_minutes) parts.push(`Allow ${action.changes.max_minutes.to} minutes (+${action.changes.max_minutes.delta})`);
  else parts.push('Keep the current time limit');
  if (action.changes.max_missing) parts.push(`allow up to ${action.changes.max_missing.to} extra ingredients (+${action.changes.max_missing.delta})`);
  else parts.push('keep the current shopping limit');
  return parts.join(' · ');
}
function recoveryCard(action) {
  const card = el('article', undefined, 'recovery-card');
  card.append(el('p', action.label, 'section-caption'), el('h3', recipeTitle(action.recipe.title)),
    el('p', changeDescription(action), 'recovery-change'),
    el('p', action.shopping.length ? 'Buy: ' + action.shopping.map(name).join(', ') : 'No additional shopping.', 'missing'));
  const evidence = el('p', `${action.recipe.minutes} minutes · Verified against exclusions and dietary requirements.`, 'muted');
  const buttons = el('div', undefined, 'recovery-buttons');
  const view = el('button', 'See recipe', 'text-link'); view.type = 'button';
  view.onclick = () => detail({recipe:action.recipe, missing:action.shopping, matched:action.matched, explanation:''});
  const apply = el('button', 'Use this adjustment', 'primary'); apply.type = 'button';
  apply.onclick = () => applyRecovery(action);
  buttons.append(view, apply); card.append(evidence, buttons);
  return card;
}
function renderRecovery(recovery) {
  currentRecovery = recovery || null;
  for (const id of ['kitchen-recovery', 'menu-recovery']) {
    const target = $(id); target.replaceChildren();
    if (!recovery) continue;
    target.append(el('h2', recovery.summary));
    if (recovery.reason === 'constraint_conflict') {
      const ingredients = (recovery.conflicts[0]?.ingredients || []).map(name).join(', ');
      target.append(el('p', `Remove ${ingredients || 'the conflicting ingredient'} from either “on hand” or “avoid” before searching again.`, 'muted'));
    } else if (recovery.reason === 'retrieval_miss') {
      target.append(el('p', 'Your limits do not need to change. Try a broader meal description.', 'muted'));
    } else if (recovery.reason === 'insufficient_metadata') {
      target.append(el('p', `${recovery.unknown_time_candidates} relevant candidate(s) have no verified cooking time, so the time promise cannot be made.`, 'muted'));
    }
    recovery.actions.forEach(action => target.append(recoveryCard(action)));
  }
}
function renderPlanning(planning) {
  currentPlanning = planning || null;
  for (const id of ['kitchen-planning', 'menu-planning']) {
    const target = $(id); target.replaceChildren();
    if (!planning) continue;
    target.append(el('h2', 'Shopping plans within your limit'), el('p', planning.summary, 'muted'));
    for (const plan of planning.plans) {
      const item = el('article', undefined, 'planning-card');
      item.append(el('strong', 'Buy: ' + plan.shopping.map(name).join(', ')),
        el('p', 'Supports: ' + plan.recipes.map(recipe => recipeTitle(recipe.title)).join(', ')));
      target.append(item);
    }
  }
}
function applyRecovery(action) {
  if (busy) return;
  if (action.changes.max_minutes) ensureOption($('minutes'), action.changes.max_minutes.to, `${action.changes.max_minutes.to} minutes or less`);
  if (action.changes.max_missing) ensureOption($('missing'), action.changes.max_missing.to, `Up to ${action.changes.max_missing.to} ingredients`);
  recommend('');
}

// Each view has its own URL fragment; browser back/forward preserves the local state.
const views = ['home', 'kitchen', 'menu'];
let activeView = 'home';
function showView() {
  const requested = location.hash.slice(1) || 'home';
  activeView = views.includes(requested) ? requested : 'home';
  for (const view of views) $(view + '-view').hidden = view !== activeView;
  document.querySelectorAll('[data-nav]').forEach(link => {
    if (link.dataset.nav === activeView) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  $('menu-nav').hidden = previousNeeds === null && activeView !== 'menu';
  if (activeView === 'menu') $('empty-menu').hidden = current.length > 0;
  const title = $(activeView === 'home' ? 'home-title' : activeView + '-title');
  title.focus({preventScroll:true});
  window.scrollTo({top:0, behavior:'instant'});
  syncBackgroundMotion();
  scrollChat();
}
function go(view) {
  if (location.hash === '#' + view) showView();
  else location.hash = view;
}
window.addEventListener('hashchange', showView);

function selectTab(tab, focus = false) {
  activeTab = tab;
  for (const value of ['pantry', 'recipes']) {
    const selected = value === tab;
    $(value + '-tab').setAttribute('aria-selected', String(selected));
    $(value + '-tab').tabIndex = selected ? 0 : -1;
    $(value + '-panel').hidden = !selected;
  }
  $('generate').hidden = tab === 'recipes';
  if (focus) $(tab + '-tab').focus();
  scrollChat(); saveSession();
}
for (const tab of ['pantry', 'recipes']) {
  $(tab + '-tab').onclick = () => selectTab(tab);
  $(tab + '-tab').addEventListener('keydown', event => {
    if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
      event.preventDefault();
      selectTab(event.key === 'Home' ? 'pantry' : event.key === 'End' ? 'recipes' : tab === 'pantry' ? 'recipes' : 'pantry', true);
    }
  });
}
$('open-chat').onclick = () => { $('query').focus(); $('query').scrollIntoView({behavior:'smooth', block:'nearest'}); };
$('edit-basket').onclick = () => { selectTab('pantry'); go('kitchen'); };
$('refine-menu').onclick = () => { go('kitchen'); $('query').focus(); };
document.querySelectorAll('[data-prompt]').forEach(button => {
  button.onclick = () => { $('query').value = button.dataset.prompt; saveSession(); $('query').focus(); };
});

function updateBasketSummary() {
  if (!$('basket-summary')) return;
  $('basket-summary').textContent = ingredients.length ? 'On hand: ' + ingredients.map(name).join(', ') : 'Add ingredients or describe your meal.';
}
function conditionSummary(needs) {
  const parts = [];
  if (needs.available.length) parts.push('On hand: ' + needs.available.map(name).join(', '));
  if (needs.max_minutes !== null) parts.push(needs.max_minutes + ' minutes or less');
  if (needs.max_missing !== null) parts.push('Up to ' + needs.max_missing + ' extra ingredients');
  if (needs.vegetarian) parts.push('Vegetarian');
  if (needs.excluded.length) parts.push('Avoid: ' + needs.excluded.map(name).join(', '));
  return parts.join(' · ') || 'A few ideas for your next meal.';
}
function scrollChat() {
  setTimeout(() => { $('chat-history').scrollTop = $('chat-history').scrollHeight; }, 0);
}
function saveSession() {
  if (restoring) return;
  try {
    window.localStorage.setItem(sessionKey, JSON.stringify({version:1, conversation, current,
      previousNeeds, recovery:currentRecovery, planning:currentPlanning, conditions:formConditions(), draft:$('query').value, activeTab}));
    $('history-save-status').hidden = true;
  } catch (_) {
    $('history-save-status').textContent = 'History could not be saved in this browser. Keep this tab open.';
    $('history-save-status').hidden = false;
  }
}
async function openSavedRecipe(item, button) {
  button.disabled = true;
  try {
    const response = await fetch('/api/recipes/' + encodeURIComponent(item.id));
    const recipe = await response.json();
    if (!response.ok) throw new Error(recipe.error || 'Recipe unavailable');
    detail({recipe, explanation:item.explanation});
  } catch (error) { $('kitchen-status').textContent = error.message; }
  finally { button.disabled = false; }
}
function renderConversation() {
  $('chat-history').replaceChildren();
  for (const entry of conversation) {
    const message = el('div', undefined, 'chat-message ' + entry.role);
    const avatar = el('img', undefined, 'message-avatar');
    avatar.src = entry.role === 'user' ? '/assets/avatars/user.jpeg' : '/assets/avatars/retrievalcook.jpeg';
    avatar.alt = ''; avatar.width = 36; avatar.height = 36; avatar.decoding = 'async';
    const bubble = el('div', undefined, 'message-bubble');
    bubble.append(el('span', entry.role === 'user' ? 'You' : 'RetrievalCook', 'message-author sr-only'), el('p', entry.text));
    for (const item of entry.recipes || []) {
      const recipe = el('article', undefined, 'chat-recipe');
      const introduction = el('p', undefined, 'chat-recipe-text');
      introduction.append(el('strong', recipeTitle(item.title)),
        document.createTextNode(item.explanation ? '. ' + item.explanation : '.'));
      recipe.append(introduction);
      const button = el('button', 'See recipe', 'text-link'); button.type = 'button';
      button.onclick = () => openSavedRecipe(item, button);
      recipe.append(button); bubble.append(recipe);
    }
    if (entry.status === 'pending') bubble.append(el('p', 'Finding recipes…', 'muted'));
    if (entry.status === 'failed') bubble.append(el('p', entry.error || 'This request was interrupted. Please send it again.', 'message-error'));
    message.append(avatar, bubble);
    $('chat-history').append(message);
  }
  $('latest-recipes').hidden = !current.length;
  scrollChat();
}
function appendMessage(role, text, extra = {}) {
  const entry = {role, text, ...extra};
  conversation.push(entry); renderConversation(); saveSession(); return entry;
}
function historyContext() {
  const messages = conversation.filter(entry => entry.status !== 'failed' && entry.status !== 'pending')
    .map(entry => ({role:entry.role, content:(entry.text + (entry.summary ? '\n' + entry.summary : '') +
      (entry.recipes || []).map((r,i) => `\n${i+1}. ${r.title} [${r.id}]: ${r.explanation || ''}`).join('')).slice(0,4000)}))
    .filter(entry => entry.content.trim()).slice(-12);
  let total = messages.reduce((sum, entry) => sum + entry.content.length, 0);
  while (total > 12000) total -= messages.shift().content.length;
  return messages;
}
function restoreSession() {
  try {
    const raw = window.localStorage.getItem(sessionKey);
    if (!raw) return;
    const saved = JSON.parse(raw);
    if (saved.version !== 1 || !Array.isArray(saved.conversation) || !Array.isArray(saved.current) ||
        !saved.conditions || !Array.isArray(saved.conditions.available) || !Array.isArray(saved.conditions.pantry) ||
        !Array.isArray(saved.conditions.excluded) || saved.conversation.some(entry =>
          !entry || !['user','assistant'].includes(entry.role) || typeof entry.text !== 'string' ||
          (entry.recipes && (!Array.isArray(entry.recipes) || entry.recipes.some(r => !r || typeof r.id !== 'string' || typeof r.title !== 'string'))))) throw Error('Invalid saved conversation');
    conversation = saved.conversation;
    for (const entry of conversation) if (entry.status === 'pending') entry.status = 'failed';
    current = saved.current; previousNeeds = saved.previousNeeds || null; currentRecovery = saved.recovery || null;
    currentPlanning = saved.planning || null;
    syncConditions(saved.conditions);
    $('query').value = typeof saved.draft === 'string' ? saved.draft : '';
    selectTab(saved.activeTab === 'recipes' ? 'recipes' : 'pantry');
    render(current);
    renderRecovery(currentRecovery);
    renderPlanning(currentPlanning);
    if (previousNeeds) {
      $('menu-summary').textContent = conditionSummary(previousNeeds);
      $('kitchen-menu-summary').textContent = conditionSummary(previousNeeds);
    }
  } catch (_) {
    conversation = []; current = []; previousNeeds = null;
    $('history-save-status').textContent = 'Saved history could not be restored.';
    $('history-save-status').hidden = false;
  }
}
$('latest-recipes').onclick = () => selectTab('recipes');
for (const id of ['minutes','missing','vegetarian','pantry','excluded']) $(id).addEventListener('change', saveSession);
$('query').addEventListener('input', saveSession);
function ensureOption(select, value, label) {
  const key = value === null ? '' : String(value);
  if (!Array.from(select.options).some(option => option.value === key)) {
    const option = el('option', label);
    option.value = key;
    select.append(option);
  }
  select.value = key;
}
function syncConditions(needs) {
  ingredients = [...needs.available];
  renderIngredients();
  ensureOption($('minutes'), needs.max_minutes, `${needs.max_minutes} minutes or less`);
  ensureOption($('missing'), needs.max_missing, `Up to ${needs.max_missing} ingredients`);
  $('vegetarian').checked = needs.vegetarian;
  $('pantry').checked = pantryDefaults.every(value => needs.pantry.includes(value));
  $('excluded').value = needs.excluded.map(name).join(', ');
}
function formConditions() {
  return {
    available: [...ingredients],
    max_minutes: $('minutes').value === '' ? null : Number($('minutes').value),
    max_missing: $('missing').value === '' ? null : Number($('missing').value),
    vegetarian: $('vegetarian').checked,
    pantry: $('pantry').checked ? [...pantryDefaults] : [],
    excluded: $('excluded').value.split(/[、，,]/).map(x => x.trim()).filter(Boolean)
  };
}
function setBusy(value) {
  busy = value;
  for (const id of ['submit', 'generate', 'reset-session']) $(id).disabled = value || !serviceReady;
  $('recommend-form').setAttribute('aria-busy', String(value));
}
async function recommend(text) {
  if (busy) return;
  if (!serviceReady) { $('kitchen-status').textContent = 'The server is not ready. Check the connection status above.'; checkService(); return; }
  const history = historyContext();
  const userEntry = appendMessage('user', text || 'What can I make with these ingredients?', {status:'pending', summary:conditionSummary(formConditions())});
  if (text && $('query').value.trim() === text) $('query').value = '';
  saveSession();
  setBusy(true);
  $('kitchen-status').textContent = 'Finding recipes…';
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 90000);
  try {
    const response = await fetch('/api/recommend', {
      method:'POST', headers:{'Content-Type':'application/json'}, signal:controller.signal,
      body:JSON.stringify({text, previous:previousNeeds, overrides:formConditions(), count:4, history})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Request failed');
    previousNeeds = data.needs;
    current = data.results;
    syncConditions(data.needs);
    userEntry.status = 'done';
    appendMessage('assistant', current.length ? 'Here are a few recipes to try.' : (data.message || 'No recipes matched.'), {
      summary:conditionSummary(data.needs), recipes:current.map(item => ({id:item.recipe.recipe_id,
        title:item.recipe.title, explanation:item.explanation || ''})), recovery:data.recovery || null
    });
    render(current);
    renderRecovery(data.recovery);
    renderPlanning(data.planning);
    $('menu-summary').textContent = conditionSummary(data.needs);
    $('kitchen-menu-summary').textContent = conditionSummary(data.needs);
    $('status').textContent = data.message || `Here are a few ideas.`;
    $('diagnostics').textContent = JSON.stringify({needs:data.needs,...data.diagnostics}, null, 2);
    $('kitchen-status').textContent = '';
    $('menu-nav').hidden = false;
    saveSession();
    selectTab('recipes');
  } catch (error) {
    if (error instanceof TypeError || error.name === 'AbortError') checkService();
    const message = error.name === 'AbortError' ? 'The request timed out. Please try again.' : error.message;
    userEntry.status = 'failed'; userEntry.error = message;
    renderConversation(); saveSession();
    $('kitchen-status').textContent = message;
  } finally {
    clearTimeout(timeout);
    setBusy(false);
  }
}
$('recommend-form').onsubmit = event => { event.preventDefault(); recommend($('query').value.trim()); };
$('generate').onclick = () => recommend('');
$('reset-session').onclick = () => {
  if (busy) return;
  previousNeeds = null; current = []; currentRecovery = null; currentPlanning = null; ingredients = [];
  $('minutes').value = '30'; $('missing').value = '';
  $('vegetarian').checked = false; $('pantry').checked = true;
  $('excluded').value = ''; $('query').value = '';
  conversation = [];
  appendMessage('assistant', 'What would you like to cook?');
  $('menu-nav').hidden = true;
  $('menu-summary').textContent = ''; $('kitchen-menu-summary').textContent = ''; $('status').textContent = '';
  selectTab('pantry');
  $('kitchen-status').textContent = 'Ready for a new meal.';
  $('diagnostics').textContent = 'Run a search to see the details.'; render([]); renderRecovery(null); renderPlanning(null); renderIngredients();
  activeCategory = 'all'; $('ingredient').value = ''; syncCategoryButtons(); loadCatalog();
  renderConversation(); saveSession();
};

// Background markup lives in HTML: images and CSS motion do not depend on app startup.
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
let motionPaused = reducedMotion.matches;
function syncBackgroundMotion() {
  const stopped = motionPaused || activeView !== 'home' || document.hidden;
  $('food-background').classList.toggle('is-paused', stopped);
  $('food-background').classList.toggle('motion-enabled', !motionPaused);
  $('motion-toggle').textContent = motionPaused ? 'Play animation' : 'Pause animation';
  $('motion-toggle').setAttribute('aria-pressed', String(motionPaused));
}
const backgroundImages = Array.from(document.querySelectorAll('#food-background img'));
function updateArtStatus() {
  const loaded = backgroundImages.some(image => image.complete && image.naturalWidth > 0);
  const failed = backgroundImages.some(image => image.complete && image.naturalWidth === 0);
  $('art-status').hidden = loaded || !failed;
}
backgroundImages.forEach(image => {
  image.addEventListener('load', updateArtStatus);
  image.addEventListener('error', updateArtStatus);
});
updateArtStatus();
$('motion-toggle').onclick = () => { motionPaused = !motionPaused; syncBackgroundMotion(); };
document.addEventListener('visibilitychange', syncBackgroundMotion);
reducedMotion.addEventListener('change', event => { motionPaused = event.matches; syncBackgroundMotion(); });

// Server status is real, and data loading is distinct from a disconnected server.
let serviceReady = false;
let pantryDefaults = ['salt', 'water', 'oil', 'black pepper', 'white pepper'];
let healthTimer;
let healthChecking = false;
let catalogVersion = 0;
let ingredientTimer;
let activeCategory = 'all';
let catalogCategories = [];
function syncIngredientChoices() {
  for (const button of $('suggestions').children) {
    if (button.dataset.ingredient) button.setAttribute('aria-pressed', String(ingredients.includes(button.dataset.ingredient)));
  }
}
function syncCategoryButtons() {
  for (const button of $('ingredient-categories').children) {
    button.setAttribute('aria-pressed', String(button.dataset.category === activeCategory));
  }
}
function renderCategoryButtons() {
  if (!$('ingredient-categories').children.length) {
    for (const category of [{id:'all', label:'All'}, ...catalogCategories]) {
      const button = el('button', category.label);
      button.type = 'button'; button.dataset.category = category.id;
      button.onclick = () => {
        activeCategory = category.id;
        $('ingredient').value = '';
        clearTimeout(ingredientTimer);
        syncCategoryButtons(); loadCatalog();
      };
      $('ingredient-categories').append(button);
    }
  }
  syncCategoryButtons();
}
async function loadCatalog(query = '') {
  const version = ++catalogVersion;
  try {
    const response = await fetch('/api/ingredients?q=' + encodeURIComponent(query) + '&limit=16&category=' + encodeURIComponent(activeCategory));
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Ingredient library unavailable');
    if (version !== catalogVersion) return;
    if (Array.isArray(data.categories)) { catalogCategories = data.categories; renderCategoryButtons(); }
    $('ingredient-options').replaceChildren();
    $('suggestions').replaceChildren();
    for (const item of data.items) {
      ingredientLabels[item.id] = item.label;
      const option = el('option'); option.value = item.label; option.label = item.id;
      $('ingredient-options').append(option);
      const button = el('button', item.label, 'ingredient-choice');
      button.dataset.ingredient = item.id;
      button.setAttribute('aria-pressed', String(ingredients.includes(item.id)));
      button.type = 'button';
      button.onclick = () => {
        if (ingredients.includes(item.id)) { ingredients = ingredients.filter(value => value !== item.id); renderIngredients(); }
        else add(item.id);
      };
      $('suggestions').append(button);
    }
    $('ingredient-search-status').textContent = data.items.length ? '' : 'No matches. Try another ingredient.';
  } catch (error) {
    if (version === catalogVersion) $('ingredient-search-status').textContent = error.message;
  }
}
$('ingredient').addEventListener('input', () => {
  clearTimeout(ingredientTimer);
  ingredientTimer = setTimeout(() => {
    activeCategory = 'all'; syncCategoryButtons(); loadCatalog($('ingredient').value);
  }, 180);
});
async function checkService() {
  if (healthChecking) return;
  healthChecking = true;
  clearTimeout(healthTimer);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 4000);
  try {
    const response = await fetch('/api/health', {signal:controller.signal, cache:'no-store'});
    const data = await response.json();
    if (data.status === 'loading') {
      serviceReady = false;
      $('service-state').textContent = 'Loading recipes';
      $('dataset-notice').textContent = 'Building the recipe index…';
    } else if (!response.ok) throw new Error(data.error || 'Server error');
    else if (data.api_version !== 2) throw new Error('Server version is out of date. Restart with start.command.');
    else {
      if (Array.isArray(data.pantry_defaults)) pantryDefaults = data.pantry_defaults;
      const wasReady = serviceReady;
      serviceReady = true;
      $('service-state').textContent = `${data.recipes.toLocaleString()} recipes · Connected`;
      $('dataset-notice').textContent = data.data_source === 'food_com' ? `Food.com · ${data.recipes.toLocaleString()} recipes` : `Sample or custom library · ${data.recipes} recipes`;
      if (!wasReady) loadCatalog();
    }
  } catch (error) {
    serviceReady = false;
    $('service-state').textContent = 'Disconnected';
    $('dataset-notice').textContent = error.message.includes('version') ? error.message : 'Run start.command to start the local server.';
  } finally {
    clearTimeout(timer); healthChecking = false;
    $('service-state').classList.toggle('is-error', !serviceReady);
    setBusy(busy);
    if (!serviceReady) healthTimer = setTimeout(checkService, 3000);
  }
}
window.addEventListener('focus', checkService);
restoreSession();
renderIngredients();
if (!conversation.length) appendMessage('assistant', 'Tell me what you have and what you’re in the mood for.');
renderConversation(); showView();
restoring = false;
checkService();
