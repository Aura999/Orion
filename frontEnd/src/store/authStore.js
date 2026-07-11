import { create } from 'zustand'
import { authEnabled, isSupabaseConfigured, supabase } from '../services/supabaseClient'

const displayNameFor = (user) =>
  user?.user_metadata?.full_name ||
  user?.user_metadata?.name ||
  user?.email ||
  'ProjectX user'

export const useAuthStore = create((set, get) => ({
  user: null,
  session: null,
  accessToken: null,
  loading: authEnabled,
  error: '',
  initialized: !authEnabled,
  isAuthenticated: !authEnabled,
  isConfigured: !authEnabled || isSupabaseConfigured,
  displayName: '',
  initializeAuth: async () => {
    if (!authEnabled) {
      set({
        user: null,
        session: null,
        accessToken: null,
        loading: false,
        initialized: true,
        isAuthenticated: true,
        isConfigured: true,
        displayName: 'Local Workspace'
      })
      return
    }
    if (!supabase) {
      set({
        loading: false,
        initialized: true,
        isAuthenticated: false,
        isConfigured: false,
        error: 'Supabase auth is enabled but VITE_SUPABASE_URL or VITE_SUPABASE_ANON_KEY is missing.'
      })
      return
    }

    set({ loading: true, error: '' })
    const { data, error } = await supabase.auth.getSession()
    if (error) {
      set({ error: error.message, loading: false, initialized: true })
      return
    }
    const session = data?.session || null
    set({
      session,
      user: session?.user || null,
      accessToken: session?.access_token || null,
      isAuthenticated: Boolean(session?.user),
      displayName: displayNameFor(session?.user),
      loading: false,
      initialized: true,
      isConfigured: true
    })

    supabase.auth.onAuthStateChange((_event, nextSession) => {
      set({
        session: nextSession,
        user: nextSession?.user || null,
        accessToken: nextSession?.access_token || null,
        isAuthenticated: Boolean(nextSession?.user),
        displayName: displayNameFor(nextSession?.user),
        loading: false,
        initialized: true
      })
    })
  },
  signInWithGoogle: async () => {
    if (!supabase) {
      set({ error: 'Supabase auth is not configured.' })
      return
    }
    set({ error: '' })
    const { error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: {
        redirectTo: window.location.origin
      }
    })
    if (error) set({ error: error.message })
  },
  signOut: async () => {
    if (!supabase) return
    const { error } = await supabase.auth.signOut()
    if (error) {
      set({ error: error.message })
      return
    }
    set({
      user: null,
      session: null,
      accessToken: null,
      isAuthenticated: false,
      displayName: ''
    })
  },
  getAccessToken: () => get().accessToken
}))

