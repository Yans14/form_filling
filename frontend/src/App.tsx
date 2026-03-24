import { BrowserRouter, Route, Routes } from "react-router-dom";

import { AdminLayoutsPage } from "./pages/admin-layouts-page";
import { LawyerWorkspacePage } from "./pages/lawyer-workspace-page";
import { LoginPage } from "./pages/login-page";
import { RootRedirectPage } from "./pages/root-redirect-page";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<RootRedirectPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/matters" element={<LawyerWorkspacePage />} />
        <Route path="/matters/:matterId" element={<LawyerWorkspacePage />} />
        <Route path="/admin/layouts" element={<AdminLayoutsPage />} />
        <Route path="*" element={<RootRedirectPage />} />
      </Routes>
    </BrowserRouter>
  );
}
