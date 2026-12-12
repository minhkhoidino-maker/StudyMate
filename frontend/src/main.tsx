import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'

import { meKey } from './api/hooks/auth'
import { App } from './app/App'
import { applyTheme } from './app/theme'
import './i18n'
import './index.css'
import { isSessionLost } from './lib/apiError'

applyTheme('system')

/** A 401 while signed in means the session is gone: drop every cached private page (ACC-03). */
function onError(error: unknown) {
  if (isSessionLost(error) && queryClient.getQueryData(meKey)) {
    queryClient.clear()
    queryClient.setQueryData(meKey, null)
  }
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: {
    queries: {
      retry: (failures, error) => !isSessionLost(error) && failures < 1,
      refetchOnWindowFocus: false,
    },
  },
})

// Back can restore a page from the back-forward cache after a sign-out: check the session again.
window.addEventListener('pageshow', (event) => {
  if (event.persisted) void queryClient.resetQueries()
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <MotionConfig reducedMotion="user">
          <App />
        </MotionConfig>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
