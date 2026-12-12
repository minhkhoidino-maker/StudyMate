import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type Book = Model<'Book'>
export type BookCard = Model<'BookCard'>
export type Course = Model<'Course'>
export type Asset = Model<'Asset'>
export type AssetLink = Model<'AssetLink'>
export type BookUpload = Model<'BookUpload'>

/** Book cards for the shelf and the Courses page (BK-01). */
export function useBookCards(courseId?: number, sort?: string) {
  const q = new URLSearchParams()
  if (courseId) q.set('course_id', String(courseId))
  if (sort) q.set('sort', sort)
  return useQuery({
    queryKey: ['book-cards', courseId ?? 'all', sort ?? ''],
    queryFn: () => api<BookCard[]>(`/books/cards${q.size ? `?${q}` : ''}`),
  })
}

export function useBookCard(bookId: number) {
  return useQuery({
    queryKey: ['book-cards', 'one', bookId],
    queryFn: () => api<BookCard>(`/books/${bookId}/card`),
  })
}

/** Books in the trash (30 days). */
export function useTrashBooks(enabled: boolean) {
  return useQuery({
    queryKey: ['books', 'trash'],
    queryFn: () => api<Book[]>('/books?trash=true'),
    enabled,
  })
}

/** Courses, with the archived ones when asked (SET-01). */
export function useCourses(includeArchived = false) {
  return useQuery({
    queryKey: ['courses', includeArchived],
    queryFn: () => api<Course[]>(`/courses${includeArchived ? '?include_archived=true' : ''}`),
  })
}

function invalidateBooks(qc: ReturnType<typeof useQueryClient>) {
  for (const k of ['book-cards', 'books', 'book', 'today', 'plan', 'sessions']) {
    void qc.invalidateQueries({ queryKey: [k] })
  }
}

export function useCreateCourse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'CourseCreate'>) => api<Course>('/courses', { method: 'POST', body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['courses'] }),
  })
}

export function useUpdateCourse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'CourseUpdate'> & { id: number }) =>
      api<Course>(`/courses/${id}`, { method: 'PATCH', body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['courses'] })
      invalidateBooks(qc)
    },
  })
}

/** An empty Book (BK-02). */
export function useCreateBook() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'BookCreate'>) => api<Book>('/books', { method: 'POST', body }),
    onSuccess: () => invalidateBooks(qc),
  })
}

/** File → Book, into a Book, or merged into an asset (BK-03). */
export function useUploadToBook() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: {
      file: File
      mode: Model<'UploadMode'>
      bookId?: number
      assetId?: number
      courseId?: number
    }) => {
      const form = new FormData()
      form.set('file', v.file)
      form.set('mode', v.mode)
      if (v.bookId) form.set('book_id', String(v.bookId))
      if (v.assetId) form.set('asset_id', String(v.assetId))
      if (v.courseId) form.set('course_id', String(v.courseId))
      return api<BookUpload>('/books/upload', { method: 'POST', form })
    },
    onSuccess: () => invalidateBooks(qc),
  })
}

/** A pasted web course or syllabus → Book (BK-04). */
export function useBookFromCourse() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Model<'CourseBookCreate'>) =>
      api<BookUpload>('/books/from-course', { method: 'POST', body }),
    onSuccess: () => invalidateBooks(qc),
  })
}

export function useBook(bookId: number) {
  return useQuery({ queryKey: ['book', bookId], queryFn: () => api<Book>(`/books/${bookId}`) })
}

export function useUpdateBook() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: Model<'BookUpdate'> & { id: number }) =>
      api<Book>(`/books/${id}`, { method: 'PATCH', body }),
    onSuccess: (book) => {
      qc.setQueryData(['book', book.id], book)
      invalidateBooks(qc)
    },
  })
}

/** Flag the Book done: its asset stars are totalled into today (A15). */
export function useBookDone() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Book>(`/books/${id}/done`, { method: 'POST' }),
    onSuccess: () => {
      invalidateBooks(qc)
      void qc.invalidateQueries({ queryKey: ['progress'] })
    },
  })
}

/** Move a Book to the trash (30 days) or bring it back. */
export function useDeleteBook() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<void>(`/books/${id}`, { method: 'DELETE' }),
    onSuccess: () => invalidateBooks(qc),
  })
}

export function useRestoreBook() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: number) => api<Book>(`/books/${id}/restore`, { method: 'POST' }),
    onSuccess: () => invalidateBooks(qc),
  })
}
