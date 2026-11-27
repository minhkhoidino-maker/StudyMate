import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'

import { ApiError } from './api/client'
import { meKey } from './api/hooks/auth'
import { App } from './app/App'
import { applyTheme } from './app/theme'
import './i18n'
import './index.css'

applyTheme('system')

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.status === 401

/**
 * ACC-03: a 401 while signed in means the session is gone (signed out, expired, or signed out in
 * another tab). Drop every cached private page and mark the user signed out, so RequireAuth
 * sends them to sign-in instead of leaving the old data on screen.
 */
function onError(error: unknown) {
  if (isUnauthorized(error) && queryClient.getQueryData(meKey)) {
    queryClient.clear()
    queryClient.setQueryData(meKey, null)
  }
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError }),
  mutationCache: new MutationCache({ onError }),
  defaultOptions: {
    queries: {
      retry: (failures, error) => !isUnauthorized(error) && failures < 1,
      refetchOnWindowFocus: false,
    },
  },
})

// ACC-03: Back can restore a whole page from the browser's back-forward cache, with the data it
// showed before a sign-out. Reset every query then, so the session is checked again before
// anything private is shown.
window.addEventListener('pageshow', (event) => {
  if (event.persisted) void queryClient.resetQueries()
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        {/* Reduced motion for every Motion component: no transforms, opacity stays (frontend-design) */}
        <MotionConfig reducedMotion="user">
          <App />
        </MotionConfig>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
