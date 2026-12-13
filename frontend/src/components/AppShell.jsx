import { useEffect } from "react";
import { Outlet, useLocation } from "react-router-dom";
import Layout from "./Layout";

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [pathname]);
  return null;
}

export default function AppShell() {
  return (
    <Layout>
      <ScrollToTop />
      <Outlet />
    </Layout>
  );
}
