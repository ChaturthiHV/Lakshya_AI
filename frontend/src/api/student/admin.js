import { api } from '../client'

export const getDatasets = () => api.get('/admin/import/datasets')

function formFor(file) {
  const form = new FormData()
  form.append('file', file)
  return form
}

export const dryRunImport = (dataset, file) => api.upload('/admin/import/dry-run', formFor(file), { dataset })
export const commitImport = (dataset, file) => api.upload('/admin/import', formFor(file), { dataset })
