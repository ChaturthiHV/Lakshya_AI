/**
 * Shared store for starred items (doubts, quiz questions, flashcards, courses, projects).
 * Backed by optimistic state + localStorage cache so stars render in 0ms and stay in sync with the server.
 */
import { useEffect, useSyncExternalStore } from 'react'
import { api } from './api'

const LS_KEYS = 'lakshya_stars_keys_v1'
const LS_LIST = (t) => `lakshya_stars_list_${t}_v1`

const readJson = (k, fb) => {
  try {
    const raw = localStorage.getItem(k)
    return raw ? JSON.parse(raw) : fb
  } catch {
    return fb
  }
}
const writeJson = (k, v) => {
  try {
    localStorage.setItem(k, JSON.stringify(v))
  } catch {
    /* ignore storage quota */
  }
}

let keys = readJson(LS_KEYS, {}) // ref_key -> starred id (optimistic 'pending' while saving)
let loaded = false
let loading = null
const lists = {} // item_type -> cached items array
const listLoaded = {}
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
      writeJson(LS_KEYS, keys)
      loaded = true
      emit()
    })
    .catch(() => {})
    .finally(() => {
      loading = null
    })
  return loading
}

export async function loadStarredList(itemType, force = false) {
  if (!itemType) return
  if (listLoaded[itemType] && !force) return
  try {
    const res = await api(`/api/student/history/starred?item_type=${encodeURIComponent(itemType)}`)
    const items = res?.items || []
    lists[itemType] = items
    listLoaded[itemType] = true
    writeJson(LS_LIST(itemType), items)
    emit()
  } catch {
    /* keep cached items */
  }
}

export function resetStars() {
  keys = {}
  loaded = false
  Object.keys(lists).forEach((k) => delete lists[k])
  Object.keys(listLoaded).forEach((k) => delete listLoaded[k])
  try {
    localStorage.removeItem(LS_KEYS)
    ;['doubt', 'quiz_question', 'flashcard', 'course', 'project'].forEach((t) => localStorage.removeItem(LS_LIST(t)))
  } catch {
    /* ignore */
  }
  emit()
}

export function useStarKeys() {
  const snap = useSyncExternalStore(subscribe, () => keys)
  useEffect(() => {
    if (!loaded) loadStars()
  }, [])
  return snap
}

const EMPTY_LIST = []
export function useStarredList(itemType) {
  if (itemType && !(itemType in lists)) {
    lists[itemType] = readJson(LS_LIST(itemType), EMPTY_LIST)
  }
  const snap = useSyncExternalStore(subscribe, () => (itemType ? lists[itemType] || EMPTY_LIST : EMPTY_LIST))
  useEffect(() => {
    if (itemType) loadStarredList(itemType)
  }, [itemType])
  return snap
}

export async function toggleStar({ item_type, ref_key, subject_id, module_id, title, payload }) {
  const prevKeys = keys
  const prevList = lists[item_type] || readJson(LS_LIST(item_type), [])
  const wasOn = ref_key in keys

  // Optimistic update for 0ms responsiveness
  const optKeys = { ...keys }
  if (wasOn) delete optKeys[ref_key]
  else optKeys[ref_key] = 'pending'
  keys = optKeys
  writeJson(LS_KEYS, keys)

  if (item_type in lists || wasOn || payload) {
    const nextList = wasOn
      ? prevList.filter((x) => x.ref_key !== ref_key)
      : [{ id: Date.now(), item_type, ref_key, title, payload: payload || {}, created_at: new Date().toISOString() }, ...prevList.filter((x) => x.ref_key !== ref_key)]
    lists[item_type] = nextList
    writeJson(LS_LIST(item_type), nextList)
  }
  emit()

  try {
    const res = await api('/api/student/history/starred/toggle', {
      method: 'POST',
      body: { item_type, ref_key, subject_id, module_id, title, payload },
    })
    const finalKeys = { ...keys }
    if (res.starred) finalKeys[ref_key] = res.id
    else delete finalKeys[ref_key]
    keys = finalKeys
    writeJson(LS_KEYS, keys)
    if (item_type in lists) {
      loadStarredList(item_type, true)
    }
    emit()
    return res.starred
  } catch (err) {
    keys = prevKeys
    writeJson(LS_KEYS, keys)
    lists[item_type] = prevList
    writeJson(LS_LIST(item_type), prevList)
    emit()
    throw err
  }
}

export function forgetStar(refKey) {
  const next = { ...keys }
  delete next[refKey]
  keys = next
  writeJson(LS_KEYS, keys)
  Object.keys(lists).forEach((t) => {
    if (Array.isArray(lists[t])) {
      lists[t] = lists[t].filter((x) => x.ref_key !== refKey)
      writeJson(LS_LIST(t), lists[t])
    }
  })
  emit()
}
