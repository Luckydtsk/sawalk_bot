import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { Layout } from "./components";
import { AdminPage } from "./pages/Admin";
import { BerealPage } from "./pages/Bereal";
import { HomePage } from "./pages/Home";
import { LeaderboardPage } from "./pages/Leaderboard";
import { LoginPage } from "./pages/Login";
import { ReviewsPage } from "./pages/Reviews";

function AdminGate({ children }: { children: ReactNode }) {
  const { me } = useAuth();
  if (!me?.team.is_admin) return <Navigate to="/" replace />;
  return children;
}

function TeamGate({ children }: { children: ReactNode }) {
  const { me } = useAuth();
  if (me?.team.is_admin) return <Navigate to="/admin/reviews" replace />;
  return children;
}

export function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<Layout />}>
          <Route
            path="/"
            element={
              <TeamGate>
                <HomePage />
              </TeamGate>
            }
          />
          <Route
            path="/bereal"
            element={
              <TeamGate>
                <BerealPage />
              </TeamGate>
            }
          />
          <Route path="/leaderboard" element={<LeaderboardPage />} />
          <Route
            path="/admin"
            element={
              <AdminGate>
                <AdminPage />
              </AdminGate>
            }
          />
          <Route
            path="/admin/reviews"
            element={
              <AdminGate>
                <ReviewsPage />
              </AdminGate>
            }
          />
        </Route>
      </Routes>
    </AuthProvider>
  );
}
