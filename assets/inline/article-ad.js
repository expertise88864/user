// One manual unit at the bottom of an article page, after the related articles (D-42).
// No ad requests until the reader approaches it.
(function () {
  'use strict';
var BOT_RE = /bot|crawl|spider|slurp|mediapartners|adsbot|yandex|bingbot|googlebot|duckduckbot|baiduspider|facebookexternalhit|twitterbot|telegrambot|whatsapp|linkedinbot|applebot|petalbot|ahrefsbot|semrushbot|mj12bot|dotbot|seznambot|gptbot|chatgpt|ccbot|claudebot|claude-web|anthropic-ai|perplexitybot|bytespider|amazonbot|cohere-ai|diffbot|datasforseo|blexbot|zoominfobot|barkrowler|timpibot|omgili|headlesschrome|phantomjs|puppeteer|electron|jsdom/i;
function isBot(){ try{ return BOT_RE.test(navigator.userAgent || ''); }catch(e){ return false; } }
function isLocalStaticHost(){
  return /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname);
}
function isProductionOrigin(){
  return location.origin === 'https://chendermatologist.com';
}

function load() {
  if (isBot() || isLocalStaticHost()) return;
  if (!isProductionOrigin() || location.search || location.hash) return;
  if (document.prerendering) {
    document.addEventListener('prerenderingchange', load, {once: true});
    return;
  }
  if (!/^\/(?:(?:en|zh-hans|ja|ko)\/)?blog\/[a-z0-9-]+\/?$/.test(location.pathname)) return;
  const article = document.querySelector('main article.max-w-3xl');
  const main = article && article.closest('main');
  if (!main || !window.IntersectionObserver || document.getElementById('dn-article-ad')) return;
  if (document.querySelector('meta[name="robots" i][content*="noindex" i]')) return;
  try {
    if (localStorage.getItem('dn-ga-internal') === '1') return;
  } catch (_) { return; }

  const position = document.createElement('aside');
  position.id = 'dn-article-ad';
  const labels = {en: 'Advertisement', ko: '광고', ja: '広告', 'zh-hans': '广告'};
  const name = labels[document.documentElement.lang.toLowerCase()] || '廣告';
  position.setAttribute('aria-label', name);
  position.setAttribute('data-pagefind-ignore', '');
  position.className = 'dn-ad-unit max-w-3xl mx-auto px-5 sm:px-8';
  main.appendChild(position);

  const observer = new IntersectionObserver(entries => {
    if (!entries.some(entry => entry.isIntersecting) || position.clientWidth < 250) return;
    observer.disconnect();
    if (location.search || location.hash || !position.isConnected) return;
    const unit = document.createElement('ins');
    unit.className = 'adsbygoogle';
    unit.style.display = 'block';
    unit.dataset.adClient = 'ca-pub-8223268344248663';
    unit.dataset.adSlot = '6895441057';
    unit.dataset.adFormat = 'horizontal';
    unit.dataset.fullWidthResponsive = 'false';
    // Shown only once an ad has arrived (tw-mini.css).
    const label = document.createElement('div');
    label.className = 'dn-ad-label text-ink-500';
    label.textContent = name;
    position.appendChild(label);
    position.appendChild(unit);
    const script = document.createElement('script');
    script.async = true;
    script.crossOrigin = 'anonymous';
    script.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=' + unit.dataset.adClient;
    script.onerror = () => position.remove();
    const queue = window.adsbygoogle = window.adsbygoogle || [];
    queue.requestNonPersonalizedAds = 1;
    document.head.appendChild(script);
    queue.push({});
  }, {rootMargin: '400px 0px'});
  observer.observe(position);
}
if ('requestIdleCallback' in window) requestIdleCallback(load, {timeout: 2500});
else setTimeout(load, 1500);
})();
