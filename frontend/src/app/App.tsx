import { lazy, Suspense, useEffect, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router'

import { useMe } from '../api/hooks/auth'
import { Loading } from '../components/ui/States'
import { setLanguage } from '../i18n'
import { SignInPage } from '../pages/auth/SignInPage'
import { SignUpPage } from '../pages/auth/SignUpPage'
import { Shell } from './Shell'
import { applyTheme } from './theme'

const DashboardPage = lazy(() => import('../pages/dashboard/DashboardPage'))
const CoursesPage = lazy(() => import('../pages/courses/CoursesPage'))
const BookPage = lazy(() => import('../pages/books/BookPage'))
const SchedulePage = lazy(() => import('../pages/schedule/SchedulePage'))
const LecturePage = lazy(() => import('../pages/lecture/LecturePage'))
const ExamsPage = lazy(() => import('../pages/exams/ExamsPage'))
const ProgressPage = lazy(() => import('../pages/progress/ProgressPage'))
const AccountPage = lazy(() => import('../pages/account/AccountPage'))
const ChatPage = lazy(() => import('../pages/chat/ChatPage'))

/** Pages behind sign-in: sends a signed-out visitor to /signin and back afterwards (ACC-02). */
function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe()
  const location = useLocation()
  if (me.isPending) return <Loading full />
  if (!me.data) return <Navigate to="/signin" replace state={{ from: location.pathname }} />
  return <>{children}</>
}

/** Follows the account's language and theme once signed in (SET-03). */
function useAccountLook() {
  const me = useMe()
  const language = me.data?.language
  const theme = me.data?.theme
  useEffect(() => {
    if (language) setLanguage(language)
  }, [language])
  useEffect(() => {
    if (theme) applyTheme(theme)
  }, [theme])
}

export function App() {
  useAccountLook()
  return (
    <Routes>
      <Route path="/signin" element={<SignInPage />} />
      <Route path="/signup" element={<SignUpPage />} />
      <Route
        element={
          <RequireAuth>
            <Shell />
          </RequireAuth>
        }
      >
        <Route index element={<Lazy page={<DashboardPage />} />} />
        <Route path="courses" element={<Lazy page={<CoursesPage />} />} />
        <Route path="courses/:courseId" element={<Lazy page={<CoursesPage />} />} />
        <Route path="books/:bookId" element={<Lazy page={<BookPage />} />} />
        <Route path="books/:bookId/assets/:assetId" element={<Lazy page={<BookPage />} />} />
        <Route path="schedule" element={<Lazy page={<SchedulePage />} />} />
        <Route path="lecture" element={<Lazy page={<LecturePage />} />} />
        <Route path="lecture/:lectureId" element={<Lazy page={<LecturePage />} />} />
        <Route path="exams" element={<Lazy page={<ExamsPage />} />} />
        <Route path="exams/:tab" element={<Lazy page={<ExamsPage />} />} />
        <Route path="progress" element={<Lazy page={<ProgressPage />} />} />
        <Route path="account" element={<Lazy page={<AccountPage />} />} />
        <Route path="chat" element={<Lazy page={<ChatPage />} />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

function Lazy({ page }: { page: ReactNode }) {
  return <Suspense fallback={<Loading />}>{page}</Suspense>
}
