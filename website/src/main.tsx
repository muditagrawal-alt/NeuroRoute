import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router";
import "./index.css";
import { AuthProvider } from "./lib/auth";
import { ByokProvider } from "./lib/byok";
import { ThemeProvider } from "./lib/theme";
import MarketingLayout from "./marketing/Layout";
import Home from "./marketing/Home";

// The landing page is in the first chunk; other marketing pages, sign-in and the console load on demand.
const pages = () => import("./marketing/Pages");
const Platform = lazy(() => pages().then((m) => ({ default: m.Platform })));
const Benchmarks = lazy(() => pages().then((m) => ({ default: m.Benchmarks })));
const Security = lazy(() => pages().then((m) => ({ default: m.Security })));
const Developers = lazy(() => pages().then((m) => ({ default: m.Developers })));
const auth = () => import("./auth/AuthPages");
const Login = lazy(() => auth().then((m) => ({ default: m.Login })));
const Signup = lazy(() => auth().then((m) => ({ default: m.Signup })));
const AppLayout = lazy(() => import("./app/Layout"));
const Overview = lazy(() => import("./app/Overview"));
const Playground = lazy(() => import("./app/Playground"));
const Traces = lazy(() => import("./app/Traces"));
const other = () => import("./app/Other");
const Compare = lazy(() => import("./app/Compare"));
const Knowledge = lazy(() => import("./app/Knowledge"));
const Providers = lazy(() => other().then((m) => ({ default: m.Providers })));
const Keys = lazy(() => other().then((m) => ({ default: m.Keys })));
const Admin = lazy(() => import("./app/Admin"));
const Settings = lazy(() => other().then((m) => ({ default: m.Settings })));

function NotFound() {
  return (
    <div className="mx-auto max-w-xl px-6 py-32">
      <p className="font-mono text-sm text-muted">404</p>
      <h1 className="mt-3 text-4xl font-semibold tracking-[-0.03em]">This page doesn&rsquo;t exist.</h1>
      <Link to="/" className="mt-6 inline-block underline underline-offset-4">Back to the home page</Link>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <AuthProvider>
        <ByokProvider>
          <BrowserRouter>
          <Suspense fallback={<div className="min-h-[100dvh]" />}>
            <Routes>
              <Route element={<MarketingLayout />}>
                <Route index element={<Home />} />
                <Route path="platform" element={<Platform />} />
                <Route path="benchmarks" element={<Benchmarks />} />
                <Route path="security" element={<Security />} />
                <Route path="developers" element={<Developers />} />
                <Route path="*" element={<NotFound />} />
              </Route>
              <Route path="login" element={<Login />} />
              <Route path="signup" element={<Signup />} />
              <Route path="app" element={<AppLayout />}>
                <Route index element={<Overview />} />
                <Route path="playground" element={<Playground />} />
                <Route path="traces" element={<Traces />} />
                <Route path="compare" element={<Compare />} />
                <Route path="knowledge" element={<Knowledge />} />
                <Route path="benchmarks" element={<Navigate to="/benchmarks" replace />} />
                <Route path="providers" element={<Providers />} />
                <Route path="keys" element={<Keys />} />
                <Route path="settings" element={<Settings />} />
                <Route path="admin" element={<Admin />} />
                <Route path="*" element={<NotFound />} />
              </Route>
            </Routes>
          </Suspense>
        </BrowserRouter>
        </ByokProvider>
      </AuthProvider>
    </ThemeProvider>
  </StrictMode>,
);
