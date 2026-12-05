import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "./index.css";
import { Dashboard } from "./pages/Dashboard";
import { Landing } from "./pages/Landing";
import { RoomPage } from "./pages/RoomPage";
import { useAuth } from "./store/auth";

function RequireAuth({ children }: { children: JSX.Element }) {
  const token = useAuth((s) => s.token);
  return token ? children : <Navigate to="/" replace />;
}

function Home() {
  const token = useAuth((s) => s.token);
  return token ? <Navigate to="/play" replace /> : <Landing />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/play" element={<RequireAuth><Dashboard /></RequireAuth>} />
        <Route path="/rooms/:roomId" element={<RequireAuth><RoomPage /></RequireAuth>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
