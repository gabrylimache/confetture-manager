import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import './index.css'
import App from './App.tsx'
import { ApiError } from '@/lib/api'
import { restoreLastPage } from '@/lib/last-page'

restoreLastPage()

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Riaprendo l'app la rete può mancare per un attimo: solo in quel caso riprova.
      retry: (failures, error) =>
        error instanceof ApiError && error.status === 0 && failures < 2,
      staleTime: 60_000,
    },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    void navigator.serviceWorker.register('/sw.js')
  })
}
