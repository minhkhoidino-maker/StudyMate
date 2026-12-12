import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Asset = Model<'Asset'>
export type AssetLink = Model<'AssetLink'>
export type AssetVersion = Model<'AssetVersion'>
export type BookGraph = Model<'BookGraph'>
export type BookMember = Model<'BookMember'>
export type AssetFormat = Model<'AssetFormat'>

const assetsKey = (bookId: number) => ['book', bookId, 'assets']
const linksKey = (bookId: number) => ['book', bookId, 'links']

function refreshBook(qc: ReturnType<typeof useQueryClient>, bookId: number) {
  for (const k of [
    assetsKey(bookId),
    linksKey(bookId),
    ['book', bookId],
    ['book-cards'],
    ['book', bookId, 'graph'],
  ]) {
    void qc.invalidateQueries({ queryKey: k })
  }
}

export function useAssets(bookId: number, trash = false) {
  return useQuery({
    queryKey: [...assetsKey(bookId), trash],
    queryFn: () => api<Asset[]>(`/books/${bookId}/assets${trash ? '?trash=true' : ''}`),
  })
}

export function useAsset(assetId: number | null) {
  return useQuery({
    queryKey: ['asset', assetId],
    queryFn: () => api<Asset>(`/assets/${assetId}`),
    enabled: assetId !== null,
  })
}

export function useLinks(bookId: number) {
  return useQuery({
    queryKey: linksKey(bookId),
    queryFn: () => api<AssetLink[]>(`/books/${bookId}/links`),
  })
}

export function useGraph(bookId: number, enabled: boolean) {
  return useQuery({
    queryKey: ['book', bookId, 'graph'],
    queryFn: () => api<BookGraph>(`/books/${bookId}/graph`),
    enabled,
  })
}

/** A new asset of any format (BK-05). */
export function useCreateAsset(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'AssetCreate'>) =>
      api<Asset>(`/books/${bookId}/assets`, { method: 'POST', body }),
    onSuccess: () => refreshBook(qc, bookId),
  })
}

/** Save an asset; the backend re-measures it (A01, A21) and keeps a version. */
export function useUpdateAsset(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'AssetUpdate'> & { id: number }) =>
      api<Asset>(`/assets/${id}`, { method: 'PATCH', body }),
    onSuccess: (a) => {
      qc.setQueryData(['asset', a.id], a)
      refreshBook(qc, bookId)
    },
  })
}

export function useTrashAsset(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/assets/${id}`, { method: 'DELETE' }),
    onSuccess: () => refreshBook(qc, bookId),
  })
}

export function useRestoreAsset(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Asset>(`/assets/${id}/restore`, { method: 'POST' }),
    onSuccess: () => refreshBook(qc, bookId),
  })
}

export function useCreateLink(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'AssetLinkCreate'>) =>
      api<AssetLink>(`/books/${bookId}/links`, { method: 'POST', body }),
    onSuccess: () => refreshBook(qc, bookId),
  })
}

export function useDeleteLink(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/links/${id}`, { method: 'DELETE' }),
    onSuccess: () => refreshBook(qc, bookId),
  })
}

/** Organize: suggested arrows and a new layout at once, with Undo (A02). */
export function useOrganize(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<Model<'OrganizeResult'>>(`/books/${bookId}/organize`, { method: 'POST' }),
    onSuccess: () => refreshBook(qc, bookId),
  })
}

export function useUndoOrganize(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<unknown>(`/books/${bookId}/organize/undo`, { method: 'POST' }),
    onSuccess: () => refreshBook(qc, bookId),
  })
}

export function useVersions(assetId: number, enabled: boolean) {
  return useQuery({
    queryKey: ['asset', assetId, 'versions'],
    queryFn: () => api<AssetVersion[]>(`/assets/${assetId}/versions`),
    enabled,
  })
}

export function useRestoreVersion(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, version }: { id: number; version: number }) =>
      api<Asset>(`/assets/${id}/versions/${version}/restore`, { method: 'POST' }),
    onSuccess: (a) => {
      qc.setQueryData(['asset', a.id], a)
      void qc.invalidateQueries({ queryKey: ['asset', a.id, 'versions'] })
      refreshBook(qc, bookId)
    },
  })
}

export function useCopyAsset() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, bookId }: { id: number; bookId: number }) =>
      api<Asset>(`/assets/${id}/copy`, { method: 'POST', body: { book_id: bookId } }),
    onSuccess: (a) => refreshBook(qc, a.book_id),
  })
}

export function useAcceptNote(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, noteId }: { id: number; noteId: string }) =>
      api<Asset>(`/assets/${id}/ai-notes/${noteId}/accept`, { method: 'POST' }),
    onSuccess: (a) => {
      qc.setQueryData(['asset', a.id], a)
      refreshBook(qc, bookId)
    },
  })
}

/** Read a picture with the OCR engines on the server (A03). */
export function useReadImage(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Asset>(`/assets/${id}/read`, { method: 'POST' }),
    onSuccess: (a) => {
      qc.setQueryData(['asset', a.id], a)
      refreshBook(qc, bookId)
    },
  })
}

/** Grade a comparison's panels against the reference panel (A16). */
export function useGradeComparison() {
  return useMutation({
    mutationFn: (id: number) =>
      api<Model<'ComparisonGrade'>>(`/assets/${id}/grade`, { method: 'POST', body: {} }),
  })
}

export function useMembers(bookId: number, enabled: boolean) {
  return useQuery({
    queryKey: ['book', bookId, 'members'],
    queryFn: () => api<BookMember[]>(`/books/${bookId}/members`),
    enabled,
  })
}

export function useInvite(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'BookMemberCreate'>) =>
      api<BookMember>(`/books/${bookId}/members`, { method: 'POST', body }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['book', bookId, 'members'] }),
  })
}

export function useRemoveMember(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (userId: number) =>
      api<void>(`/books/${bookId}/members/${userId}`, { method: 'DELETE' }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['book', bookId, 'members'] }),
  })
}

export function useSetRole(bookId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ userId, role }: { userId: number; role: Model<'BookRole'> }) =>
      api<BookMember>(`/books/${bookId}/members/${userId}`, { method: 'PATCH', body: { role } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['book', bookId, 'members'] }),
  })
}

/** Make a lecture from one or more Books (A12). */
export function useCreateLecture() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'LectureCreate'>) =>
      api<Model<'LectureView'>>('/lectures', { method: 'POST', body }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['lectures'] }),
  })
}
