import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@fontsource-variable/manrope'
import '@fontsource/instrument-serif/400.css'
import '@fontsource/instrument-serif/400-italic.css'
import { App } from './App'
import { useAuthStore } from './stores/auth.store'
import { resetChat } from './stores/chat.store'
import { useUiStore } from './stores/ui.store'
import { ApiError } from './utils/errors'
import './index.css'
import './workspace.css'
import './pages.css'
const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: (failures, error) =>
        failures < 1 && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500),
    },
    mutations: { retry: false },
  },
})
useAuthStore.subscribe((state, previous) => {
  if (state.scope !== previous.scope) {
    resetChat()
    useUiStore.setState({ drawer: null, cartBusy: false })
    queryClient.clear()
  }
})
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
