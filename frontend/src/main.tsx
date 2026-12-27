import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { ReportPageEditorRoute } from "./components/ReportPageEditor";
import "./styles.css";
import "./components/report-cover-picker.css";

const query = new URLSearchParams(window.location.search);
const editReport = query.get("editReport");
const editPage = query.get("editPage");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {editReport && editPage ? <ReportPageEditorRoute reportId={editReport} pageId={editPage} /> : <App />}
  </StrictMode>
);
