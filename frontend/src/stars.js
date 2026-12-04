/**
 * Tiny shared store for starred items (doubts, quiz questions, flashcards).
 * Keeps a ref_key -> starred id map so every star button on screen stays in sync.
 */
import { useSyncExternalStore } from 'react'
import { api } from './api'

let keys = {} // ref_key -> starred id
let loaded = false
let loading = null
const listeners = new Set()

const emit = () => listeners.forEach((l) => l())
const subscribe = (l) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

export const norm = (t) =>
  String(t || '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 160)

// The same item always gets the same key, so starring twice un-stars instead of duplicating.
export const starKey = (type, moduleId, text) => `${type}:${moduleId || 0}:${norm(text)}`

export async function loadStars(force = false) {
  if (loaded && !force) return
  if (loading) return loading
  loading = api('/api/student/history/starred/keys')
    .then((res) => {
      keys = res?.keys || {}
      loaded = true
      emit()
    })
    .catch(() => {})
    .finally(() => {
      loading = null
    })
  return loading
}

export function resetStars() {
  keys = {}
  loaded = false
  emit()
}

export function useStarKeys() {
  const snap = useSyncExternalStore(subscribe, () => keys)
  if (!loaded) loadStars()
  return snap
}

export async function toggleStar({ item_type, ref_key, subject_id, module_id, title, payload }) {
  const res = await api('/api/student/history/starred/toggle', {
    method: 'POST',
    body: { item_type, ref_key, subject_id, module_id, title, payload },
  })
  const next = { ...keys }
  if (res.starred) next[ref_key] = res.id
  else delete next[ref_key]
  keys = next
  emit()
  return res.starred
}

export function forgetStar(refKey) {
  const next = { ...keys }
  delete next[refKey]
  keys = next
  emit()
}
