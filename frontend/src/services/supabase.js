import { createClient } from '@supabase/supabase-js'

const supabaseUrl  = import.meta.env.VITE_SUPABASE_URL
const supabaseAnon = import.meta.env.VITE_SUPABASE_ANON_KEY

if (!supabaseUrl || !supabaseAnon) {
  throw new Error(
    'Missing Supabase environment variables.\n' +
    'Copy .env.local.example → .env.local and fill in VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY.'
  )
}
console.log('Supabase URL:', import.meta.env.VITE_SUPABASE_URL)
console.log('Anon key set:', !!import.meta.env.VITE_SUPABASE_ANON_KEY)
console.log('URL:', import.meta.env.VITE_SUPABASE_URL)
export const supabase = createClient(supabaseUrl, supabaseAnon)
