import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type StoredFile = Model<'StoredFile'>
export type Folder = Model<'Folder'>
export type SearchHit = Model<'SearchHit'>
export type PageText = Model<'PageText'>
export type FileSummary = Model<'FileSummary'>
export type FileCheatSheet = Model<'FileCheatSheet'>
export type StorageUsage = Model<'StorageUsage'>

/** Get folders (LIB-04). */
export function useFolders() {
  return useQuery({
    queryKey: ['folders'],
    queryFn: () => api<Folder[]>('/folders'),
  })
}

/** Create folder (LIB-04). */
export function useCreateFolder() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'FolderCreate'>) => api<Folder>('/folders', { method: 'POST', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folders'] })
    },
  })
}

/** Rename folder (LIB-04). */
export function useRenameFolder() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'FolderCreate'> }) =>
      api<Folder>(`/folders/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folders'] })
    },
  })
}

/** Delete folder (LIB-04). */
export function useDeleteFolder() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, files }: { id: number; files: 'move_to_root' | 'delete' }) =>
      api<void>(`/folders/${id}?files=${files}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['folders'] })
      qc.invalidateQueries({ queryKey: ['files'] })
      qc.invalidateQueries({ queryKey: ['storage'] })
    },
  })
}

/** Get files (LIB-02). */
export function useFiles(filters: { folderId?: number | null; tag?: string | null }) {
  const params = new URLSearchParams()
  if (filters.folderId !== null && filters.folderId !== undefined) {
    params.append('folder_id', String(filters.folderId))
  }
  if (filters.tag !== null && filters.tag !== undefined) {
    params.append('tag', filters.tag)
  }
  return useQuery({
    queryKey: ['files', filters],
    queryFn: () => api<StoredFile[]>(`/files?${params}`),
    refetchInterval: (query) =>
      query.state.data?.some((f) => f.status === 'processing') ? 2000 : false,
  })
}

/** Record that a file was opened, resetting its review reminder timer. */
export function useMarkFileOpened() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<StoredFile>(`/files/${id}/open`, { method: 'POST' }),
    onSuccess: (data, id) => {
      qc.setQueryData(['files', 'one', id], data)
      qc.invalidateQueries({ queryKey: ['files'] })
    },
  })
}

/** Get file by id (LIB-05). */
export function useFile(id: number | null) {
  return useQuery({
    queryKey: ['files', 'one', id],
    queryFn: () => api<StoredFile>(`/files/${id}`),
    enabled: id !== null,
  })
}

/** Upload file (LIB-01). */
export function useUploadFile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      file,
      folderId,
      courseId,
    }: {
      file: File
      folderId?: number | null
      courseId?: number | null
    }) => {
      const form = new FormData()
      form.append('file', file)
      if (folderId !== null && folderId !== undefined) {
        form.append('folder_id', String(folderId))
      }
      if (courseId !== null && courseId !== undefined) {
        form.append('course_id', String(courseId))
      }
      return api<StoredFile>('/files', { method: 'POST', form })
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['files'] })
      qc.invalidateQueries({ queryKey: ['storage'] })
    },
  })
}

/** Update file (LIB-04). */
export function useUpdateFile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Model<'StoredFileUpdate'> }) =>
      api<StoredFile>(`/files/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['files'] })
    },
  })
}

/** Delete file (LIB-07). */
export function useDeleteFile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/files/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['files'] })
      qc.invalidateQueries({ queryKey: ['storage'] })
    },
  })
}

/** Retry file (LIB-02). */
export function useRetryFile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<StoredFile>(`/files/${id}/retry`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['files'] })
    },
  })
}

/** Get page text (LIB-05). */
export function usePageText(fileId: number | null, page: number) {
  return useQuery({
    queryKey: ['page-text', fileId, page],
    queryFn: () => api<PageText>(`/files/${fileId}/pages/${page}`),
    enabled: fileId !== null,
  })
}

/** Get file summary (LIB-08). */
export function useSummary(fileId: number | null, enabled: boolean) {
  return useQuery({
    queryKey: ['summary', fileId],
    queryFn: () => api<FileSummary>(`/files/${fileId}/summary`),
    enabled: fileId !== null && enabled,
  })
}

/** Get extracted formulas and definitions (cheat sheet). */
export function useCheatSheet(fileId: number | null, enabled: boolean) {
  return useQuery({
    queryKey: ['cheat-sheet', fileId],
    queryFn: () => api<FileCheatSheet>(`/files/${fileId}/cheat-sheet`),
    enabled: fileId !== null && enabled,
  })
}

/** Manually add or remove formulas and definitions in a file's cheat sheet. */
export function useUpdateCheatSheet() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ fileId, body }: { fileId: number; body: Model<'FileCheatSheetUpdate'> }) =>
      api<FileCheatSheet>(`/files/${fileId}/cheat-sheet`, { method: 'PATCH', body }),
    onSuccess: (data, { fileId }) => {
      qc.setQueryData(['cheat-sheet', fileId], data)
    },
  })
}

/** Search files (LIB-06). */
export function useSearch(q: string, tag: string | null) {
  const params = new URLSearchParams({ q })
  if (tag !== null && tag !== undefined) {
    params.append('tag', tag)
  }
  return useQuery({
    queryKey: ['search', q, tag],
    queryFn: () => api<SearchHit[]>(`/search?${params}`),
    enabled: q.trim().length >= 2,
  })
}

/** Get storage usage (LIB-09). */
export function useStorage() {
  return useQuery({
    queryKey: ['storage'],
    queryFn: () => api<StorageUsage>('/storage'),
  })
}

/** Get download URL (LIB-07). `inline` shows a PDF or photo in the viewer instead of saving it. */
export function downloadUrl(id: number, inline = false): string {
  return `/api/v1/files/${id}/download${inline ? '?inline=true' : ''}`
}
