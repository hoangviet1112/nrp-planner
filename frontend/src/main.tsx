import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import "./styles.css";
import ProjectsPage from "./pages/Projects";
import ProjectPage from "./pages/Project";
import RunPage from "./pages/RunView";
import RunsPage from "./pages/Runs";
import AboutPage from "./pages/About";

function App() {
  return (
    <BrowserRouter>
      <header className="topbar">
        <NavLink to="/" className="logo">
          <svg width="22" height="22" viewBox="0 0 32 32" aria-hidden>
            <rect width="32" height="32" rx="7" fill="#2456d6" />
            <path d="M6 24 L12 15 L18 18 L26 8" stroke="white" strokeWidth="3" fill="none" />
          </svg>
          NRP Planner
        </NavLink>
        <nav>
          <NavLink to="/" end>Dự án</NavLink>
          <NavLink to="/runs">Lần chạy</NavLink>
          <NavLink to="/about">Hướng dẫn &amp; phương pháp</NavLink>
        </nav>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<ProjectsPage />} />
          <Route path="/projects/:id" element={<ProjectPage />} />
          <Route path="/runs" element={<RunsPage />} />
          <Route path="/runs/:id" element={<RunPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="*" element={<p>Không tìm thấy trang.</p>} />
        </Routes>
      </main>
    </BrowserRouter>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
