import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import LandingPage from './pages/LandingPage'
import { IntegrationLayout } from './components/IntegrationLayout'
import { JourneyPage, JourneyProfilePage, JourneyDiscoveryPage, JourneyDetailPage, JourneyConnectionsPage } from './pages/JourneyPages'
import { JourneyReviewPage } from './pages/JourneyReviewPage'
import { ConversationPage, ConversationsPage, MatchDetailPage } from './pages/MatchesPages'
import { SettingsPage } from './pages/SettingsPage'
import { PrivacySafetyPage } from './pages/PrivacySafetyPage'
import { HelpSupportPage } from './pages/HelpSupportPage'
import { ThemeProvider } from './state/ThemeContext'
import { AuthProvider } from './state/AuthContext'
import { RequireAuth } from './components/RequireAuth'
import { LoginPage } from './pages/LoginPage'
import { RegisterPage } from './pages/RegisterPage'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { DatingProfileProvider } from './state/DatingProfileContext'
import AgeDetailsPage from './pages/AgeDetailsPage'
import VerificationPage from './pages/VerificationPage'
import { CommunityPage } from './components/MemberFeatures'

const OnboardingPage = lazy(() => import('./pages/OnboardingPage'))

export default function App() {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <AuthProvider>
        <DatingProfileProvider>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/auth/google/callback" element={<LoginPage />} />
          <Route path="/verification" element={<RequireAuth><VerificationPage /></RequireAuth>} />
          <Route path="/onboarding" element={<RequireAuth><Navigate to="/onboarding/era" replace /></RequireAuth>} />
          <Route path="/onboarding/:step" element={<RequireAuth><Suspense fallback={null}><OnboardingPage /></Suspense></RequireAuth>} />
          <Route path="/setup/age" element={<RequireAuth><AgeDetailsPage /></RequireAuth>} />
          <Route path="/setup/verification" element={<RequireAuth><VerificationPage /></RequireAuth>} />
          <Route path="/setup/:step" element={<RequireAuth><JourneyPage /></RequireAuth>} />
          <Route element={<RequireAuth><IntegrationLayout /></RequireAuth>}>
            <Route path="/discover" element={<JourneyDiscoveryPage />} />
            <Route path="/discover/:profileId" element={<JourneyDetailPage />} />
            <Route path="/matches/:profileId" element={<Navigate to="/matches" replace />} />
            <Route path="/matches" element={<JourneyConnectionsPage />} />
            <Route path="/matches/:matchId/details" element={<MatchDetailPage />} />
            <Route path="/conversations" element={<ConversationsPage />} />
            <Route path="/conversations/:conversationId" element={<ConversationPage />} />
            <Route path="/profile" element={<JourneyProfilePage />} />
            <Route path="/review" element={<JourneyReviewPage />} />
            <Route path="/profile/create" element={<Navigate to="/setup/resume" replace />} />
            <Route path="/profile/edit" element={<Navigate to="/setup/identity" replace />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/preferences" element={<Navigate to="/setup/preferences" replace />} />
            <Route path="/community" element={<CommunityPage />} />
            <Route path="/privacy" element={<PrivacySafetyPage />} />
            <Route path="/help" element={<HelpSupportPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </DatingProfileProvider>
        </AuthProvider>
      </ThemeProvider>
    </BrowserRouter>
  )
}
