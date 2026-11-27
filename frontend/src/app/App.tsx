import { Navigate, Outlet, Route, Routes } from 'react-router'

import { useMe } from '../api/hooks/auth'
import { ErrorState, Loading } from '../components/ui/States'
import {
  ForgotPasswordPage,
  ResetPasswordPage,
  ForceChangePasswordPage
} from '../pages/auth/PasswordPages'
import SignInPage from '../pages/auth/SignInPage'
import SignUpPage from '../pages/auth/SignUpPage'
import ChatPage from '../pages/chat/ChatPage'
import DashboardPage from '../pages/dashboard/DashboardPage'
import ExamResultPage from '../pages/exams/ExamResultPage'
import ExamReviewPage from '../pages/exams/ExamReviewPage'
import ExamsPage from '../pages/exams/ExamsPage'
import TakeExamPage from '../pages/exams/TakeExamPage'
import LandingPage from '../pages/landing/LandingPage'
import LibraryPage from '../pages/library/LibraryPage'
import OnboardingPage from '../pages/onboarding/OnboardingPage'
import ProgressPage from '../pages/progress/ProgressPage'
import SchedulePage from '../pages/schedule/SchedulePage'
import SettingsPage from '../pages/settings/SettingsPage'
import ShopPage from '../pages/shop/ShopPage'
import { AppShell } from './AppShell'

/** Private pages: signed-out users go to sign-in (ACC-03: back button can't reopen them). */
function RequireAuth() {
  const { data: user, isLoading, isError, refetch } = useMe()
  if (isLoading) return <Loading />
  if (isError) return <ErrorState onRetry={() => void refetch()} />
  if (!user) {
  return <Navigate to="/signin" replace />
}
  if (user.must_change_password) {
    return <Navigate to="/change-password" replace />
  }

  return <Outlet />
}

/** Public pages: signed-in users skip straight to the app. */
function PublicOnly() {
  const { data: user, isLoading } = useMe()
  if (isLoading) return <Loading />
  if (user) {
    return (
      <Navigate
        to={
          user.must_change_password
            ? '/change-password'
            : user.onboarding_done
              ? '/dashboard'
              : '/onboarding'
            }
        replace
      />
    )
  }
  return <Outlet />
}


export function App() {
  return (
    <Routes>
      <Route element={<PublicOnly />}>
        <Route path="/" element={<LandingPage />} />
        <Route path="/signin" element={<SignInPage />} />
        <Route path="/signup" element={<SignUpPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      </Route>

      <Route
        path="/reset-password"
        element={<ResetPasswordPage />}
      />

      <Route
        path="/change-password"
        element={<ForceChangePasswordPage />}
      />

      <Route element={<RequireAuth />}>
        <Route path="/onboarding" element={<OnboardingPage />} />

        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/schedule" element={<SchedulePage />} />
          <Route path="/exams" element={<ExamsPage />} />
          <Route path="/exams/:examId" element={<ExamReviewPage />} />
          <Route path="/exams/take/:attemptId" element={<TakeExamPage />} />
          <Route path="/exams/result/:attemptId" element={<ExamResultPage />} />
          <Route path="/library" element={<LibraryPage />} />
          <Route path="/progress" element={<ProgressPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/shop" element={<ShopPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
