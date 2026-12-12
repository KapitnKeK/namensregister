// Früh geladen, damit die gewählte Darstellung (hell/dunkel) ohne Aufblitzen gilt.
try { const t = localStorage.getItem('dm-thema'); if (t === 'hell' || t === 'dunkel') document.documentElement.setAttribute('data-thema', t); } catch (e) { /* egal */ }
