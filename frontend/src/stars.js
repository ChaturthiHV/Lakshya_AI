/**
 * Shared store for starred items (doubts, quiz questions, flashcards, courses, projects).
 * Cached in localStorage so starred courses and projects display instantly with zero latency.
 */
import { useEffect, useState, useSyncExternalStore } from 'react'
import { api } from './api'

const KEYS_CACHE = 'lakshya_star_keys_v1'
const LIST_CACHE_PREFIX = 'lakshya_star_list_v1_'

const readJson = (k, fallback) => {
  try {
    const raw = localStorage.getItem(k)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

const writeJson = (k, val) => {
  try {
    localStorage.setItem(k, JSON.stringify(val))
  } catch {
    /* storage quota optional */
  }
}

let keys = readJson(KEYS_CACHE, {}) // ref_key -> starred id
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
      writeJson(KEYS_CACHE, keys)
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
  try {
    localStorage.removeItem(KEYS_CACHE)
    Object.keys(localStorage).forEach((k) => {
      if (k.startsWith(LIST_CACHE_PREFIX)) localStorage.removeItem(k)
    })
  } catch {
    /* ignore */
  }
  emit()
}

export function useStarKeys() {
  const snap = useSyncExternalStore(subscribe, () => keys)
  if (!loaded) loadStars()
  return snap
}

export function useStarredList(itemType) {
  const cacheKey = `${LIST_CACHE_PREFIX}${itemType}`
  const [items, setItems] = useState(() => readJson(cacheKey, []))
  const [busy, setBusy] = useState(false)
  const starSnap = useStarKeys()

  const refreshList = async () => {
    setBusy(true)
    try {
      const res = await api(`/api/student/history/starred?item_type=${encodeURIComponent(itemType)}`)
      const list = res?.items || []
      setItems(list)
      writeJson(cacheKey, list)
    } catch {
      /* keep cached list */
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    refreshList()
  }, [itemType, Object.keys(starSnap).length])

  return { items, busy, refreshList }
}

export async function toggleStar({ item_type, ref_key, subject_id, module_id, title, payload }) {
  // Optimistic toggle so stars feel instant
  const prev = { ...keys }
  const wasStarred = Boolean(prev[ref_key])
  const optimistic = { ...prev }
  if (wasStarred) delete optimistic[ref_key]
  else optimistic[ref_key] = -1
  keys = optimistic
  writeJson(KEYS_CACHE, keys)
  emit()

  // Optimistically update cached item list for courses & projects
  if (item_type === 'course' || item_type === 'project') {
    const cacheKey = `${LIST_CACHE_PREFIX}${item_type}`
    const cur = readJson(cacheKey, [])
    const nextList = wasStarred
      ? cur.filter((x) => x.ref_key !== ref_key)
      : [{ id: Date.now(), item_type, ref_key, title, payload, created_at: new Date().toISOString() }, ...cur.filter((x) => x.ref_key !== ref_key)]
    writeJson(cacheKey, nextList)
  }

  try {
    const res = await api('/api/student/history/starred/toggle', {
      method: 'POST',
      body: { item_type, ref_key, subject_id, module_id, title, payload },
    })
    const next = { ...keys }
    if (res.starred) next[ref_key] = res.id
    else delete next[ref_key]
    keys = next
    writeJson(KEYS_CACHE, keys)
    emit()
    return res.starred
  } catch (err) {
    keys = prev
    writeJson(KEYS_CACHE, keys)
    emit()
    throw err
  }
}

export function forgetStar(refKey) {
  const next = { ...keys }
  delete next[refKey]
  keys = next
  writeJson(KEYS_CACHE, keys)
  emit()
}
