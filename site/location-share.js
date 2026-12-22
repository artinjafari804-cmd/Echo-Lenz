(() => {
  const results = document.querySelector('#resultsContent');
  if (!results) return;
  const translations = {
    en: ['Share location', 'Open your device share sheet and choose Bluetooth if offered.', 'Location link copied.', 'Sharing cancelled.', 'Sharing failed. Copy the link below.', 'Copy location link', 'No location to share.'],
    ar: ['مشاركة الموقع', 'اختر البلوتوث من قائمة المشاركة إذا كان متاحًا.', 'تم نسخ رابط الموقع.', 'أُلغيت المشاركة.', 'فشلت المشاركة. انسخ الرابط أدناه.', 'نسخ رابط الموقع', 'لا يوجد موقع للمشاركة.'],
    fr: ['Partager la position', 'Choisissez Bluetooth dans le menu de partage si disponible.', 'Lien copié.', 'Partage annulé.', 'Échec du partage. Copiez le lien ci-dessous.', 'Copier le lien', 'Aucune position à partager.'],
    hi: ['स्थान साझा करें', 'उपलब्ध होने पर शेयर मेनू में ब्लूटूथ चुनें।', 'स्थान लिंक कॉपी हुआ।', 'शेयर रद्द हुआ।', 'शेयर विफल। नीचे लिंक कॉपी करें।', 'स्थान लिंक कॉपी करें', 'साझा करने के लिए स्थान नहीं है।'],
    zh: ['分享位置', '若设备支持，请在系统分享菜单中选择蓝牙。', '位置链接已复制。', '已取消分享。', '分享失败。请复制下方链接。', '复制位置链接', '没有可分享的位置。'],
    es: ['Compartir ubicación', 'Elige Bluetooth en el menú del dispositivo si está disponible.', 'Enlace copiado.', 'Compartir cancelado.', 'No se pudo compartir. Copia el enlace.', 'Copiar enlace', 'No hay ubicación para compartir.'],
    de: ['Standort teilen', 'Wähle Bluetooth im Teilen-Menü, falls verfügbar.', 'Standortlink kopiert.', 'Teilen abgebrochen.', 'Teilen fehlgeschlagen. Kopiere den Link.', 'Standortlink kopieren', 'Kein Standort zum Teilen.']
  };
  const t = () => translations[document.documentElement.lang] || translations.en;
  const icon = '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 10.5 6.8-4M8.6 13.5l6.8 4"/></svg>';
  function details(card) {
    const name = (card.dataset.storeName || card.querySelector('.rank-meta strong')?.textContent || '').trim();
    const address = (card.dataset.storeAddress || '').trim();
    const latitude = Number(card.dataset.storeLat), longitude = Number(card.dataset.storeLon);
    const coordinates = card.dataset.storeLat !== '' && card.dataset.storeLon !== '' && Number.isFinite(latitude) && Number.isFinite(longitude) && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
    const query = coordinates ? `${latitude},${longitude}` : address || name;
    return query ? {name: name || address || 'Location', latitude: coordinates ? latitude : null, longitude: coordinates ? longitude : null, url: 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(query)} : null;
  }
  function addControls(panel) {
    if (panel.hidden || panel.querySelector('.location-share')) return;
    const card = panel.closest('.rank-card'), info = card && details(card);
    if (!info) return;
    const wrap = document.createElement('div'); wrap.className = 'location-share';
    const share = document.createElement('button'); share.type = 'button'; share.className = 'location-share-button'; share.innerHTML = icon + '<span></span>'; share.querySelector('span').textContent = t()[0];share.title=t()[0];share.setAttribute('aria-label',t()[0]);
    const copy = document.createElement('button'); copy.type = 'button'; copy.className = 'location-copy-button'; copy.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="3"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/></svg>';copy.title=t()[5];copy.setAttribute('aria-label',t()[5]);
    const status = document.createElement('small'); status.className = 'location-share-status'; status.setAttribute('role','status');
    const fallback = document.createElement('input'); fallback.readOnly = true; fallback.value = info.url; fallback.setAttribute('aria-label',t()[5]); fallback.hidden = true;
    wrap.append(share, copy, status, fallback); panel.append(wrap);
    share.addEventListener('click', async () => {
      share.disabled = true; status.textContent = '';
      const text = [info.name, info.latitude === null ? '' : `Latitude: ${info.latitude}`, info.longitude === null ? '' : `Longitude: ${info.longitude}`, info.url].filter(Boolean).join('\n');
      try {
        if (typeof navigator.share === 'function') {
          await navigator.share({title: info.name, text, url: info.url});
          status.textContent = t()[1];
        } else if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(text);
          status.textContent = t()[2];
        } else { fallback.hidden = false; fallback.focus(); fallback.select(); status.textContent = t()[4]; }
      } catch (error) {
        status.textContent = error?.name === 'AbortError' ? t()[3] : t()[4];
        if (error?.name !== 'AbortError') { fallback.hidden = false; fallback.focus(); fallback.select(); }
      } finally { share.disabled = false; }
    });
    copy.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(info.url); status.textContent = t()[2]; }
      catch { fallback.hidden = false; fallback.focus(); fallback.select(); status.textContent = t()[4]; }
    });
  }
  results.addEventListener('click', event => { if (event.target.closest('.store-location-button')) queueMicrotask(() => results.querySelectorAll('.store-location-panel:not([hidden])').forEach(addControls)); });
  document.querySelector('#languageSelect')?.addEventListener('change', () => results.querySelectorAll('.location-share').forEach(node => node.remove()));
})();
