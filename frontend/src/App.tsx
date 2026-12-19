import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AuditHistoryPage } from "./pages/AuditHistoryPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EvaluationPage } from "./pages/EvaluationPage";
import { ExceptionsQueuePage } from "./pages/ExceptionsQueuePage";
import { InvoiceReviewPage } from "./pages/InvoiceReviewPage";
import { UploadPage } from "./pages/UploadPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<DashboardPage />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/exceptions" element={<ExceptionsQueuePage />} />
          <Route path="/review" element={<InvoiceReviewPage />} />
          <Route path="/review/:id" element={<InvoiceReviewPage />} />
          <Route path="/evaluation" element={<EvaluationPage />} />
          <Route path="/audit" element={<AuditHistoryPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
