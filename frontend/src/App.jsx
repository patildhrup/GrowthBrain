import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { ArrowLeft, Compass } from "lucide-react";
import AppShell from "./components/AppShell";
import Home from "./pages/Home";
import Dashboard from "./pages/Dashboard";
import Marketing from "./pages/Marketing";
import Research from "./pages/Research";
import Campaigns from "./pages/Campaigns";
import ResearchHistory from "./pages/ResearchHistory";
import Approvals from "./pages/Approvals";
import WorkflowDetail from "./pages/WorkflowDetail";
import Settings from "./pages/Settings";

function NotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <span className="mb-4 grid size-14 place-items-center rounded-2xl border border-white/8 bg-white/[0.03]">
        <Compass className="size-6 text-slate-ink" />
      </span>
      <p className="font-mono text-xs uppercase tracking-[0.2em] text-mint-400">404</p>
      <h1 className="mt-2 text-2xl font-bold">This route does not exist</h1>
      <p className="mt-2 max-w-sm text-sm text-slate-ink">
        The page may have moved, or the link is wrong. Your workflows are safe.
      </p>
      <Link to="/dashboard" className="btn-primary mt-6">
        <ArrowLeft className="size-4" /> Back to dashboard
      </Link>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route element={<AppShell />}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/marketing" element={<Marketing />} />
          <Route path="/research" element={<Research />} />
          <Route path="/campaigns" element={<Campaigns />} />
          <Route path="/research-history" element={<ResearchHistory />} />
          <Route path="/approvals" element={<Approvals />} />
          <Route path="/workflows/:id" element={<WorkflowDetail />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
