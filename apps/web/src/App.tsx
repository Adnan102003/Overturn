import React from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { useAuth } from "./lib/auth";
import {
  AlertsPage,
  AnswersPage,
  AskPage,
  AuthPage,
  CapabilitiesPage,
  ClaimsPage,
  DefeatersPage,
  DocumentDetailPage,
  DocumentsPage,
  DocumentUploadPage,
  GenericListPage,
  GraphPage,
  HelpPage,
  IntegrationsPage,
  OverviewPage,
  ResearchPage,
  WorkspacesPage,
} from "./pages/Pages";

const Protected: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, loading } = useAuth();
  if (loading) return <div className="p-8 text-sm text-slate-500">Loading session...</div>;
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
};

export const App: React.FC = () => (
  <Routes>
    <Route path="/login" element={<AuthPage mode="login" />} />
    <Route path="/register" element={<AuthPage mode="register" />} />
    <Route
      element={
        <Protected>
          <Layout />
        </Protected>
      }
    >
      <Route path="/" element={<OverviewPage />} />
      <Route path="/workspaces" element={<WorkspacesPage />} />
      <Route path="/documents" element={<DocumentsPage />} />
      <Route path="/documents/upload" element={<DocumentUploadPage />} />
      <Route path="/documents/:id" element={<DocumentDetailPage />} />
      <Route path="/documents/:id/versions" element={<DocumentDetailPage />} />
      <Route path="/ask" element={<AskPage />} />
      <Route path="/conversations" element={<GenericListPage title="Conversation History" endpoint="/conversations" />} />
      <Route path="/answers" element={<AnswersPage />} />
      <Route path="/answers/:id" element={<AnswersPage />} />
      <Route path="/claims" element={<ClaimsPage />} />
      <Route path="/defeaters" element={<DefeatersPage />} />
      <Route path="/alerts" element={<AlertsPage />} />
      <Route path="/alerts/:id" element={<AlertsPage />} />
      <Route path="/graph" element={<GraphPage />} />
      <Route path="/revisions" element={<AnswersPage />} />
      <Route path="/research/benchmarks" element={<ResearchPage />} />
      <Route path="/research/experiments" element={<ResearchPage />} />
      <Route path="/integrations" element={<IntegrationsPage />} />
      <Route path="/admin/jobs" element={<GenericListPage title="Background Jobs" endpoint="/admin/jobs" scoped={false} />} />
      <Route path="/admin/audit" element={<GenericListPage title="Audit Logs" endpoint="/admin/audit-logs" scoped={false} />} />
      <Route path="/admin" element={<GenericListPage title="Administration" endpoint="/admin/stats" scoped={false} />} />
      <Route path="/settings/user" element={<GenericListPage title="User Settings" endpoint="/auth/me" scoped={false} />} />
      <Route path="/settings/system" element={<CapabilitiesPage />} />
      <Route path="/help" element={<HelpPage />} />
    </Route>
    <Route path="*" element={<Navigate to="/" replace />} />
  </Routes>
);

export default App;
