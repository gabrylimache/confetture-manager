// Service worker minimo: serve solo a rendere l'app installabile su Android
// («Installa app» di Chrome). Non salva nulla in cache: voti e scaletta
// arrivano sempre freschi dal server.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (event) => event.waitUntil(self.clients.claim()))
self.addEventListener('fetch', () => {})
