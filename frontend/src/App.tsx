import { Suspense, lazy } from "react";
import { createBrowserRouter, Navigate, RouterProvider } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Toaster } from "@/components/ui/sonner";
import { Skeleton } from "@/components/ui/skeleton";
import { useSettings } from "@/hooks/use-settings";
import { AppLayout } from "@/components/layout/app-layout";

const OverviewPage = lazy(() => import("@/pages/overview"));
const LandingPage = lazy(() => import("@/pages/landing"));
const ChatPage = lazy(() => import("@/pages/chat"));
const UploadPage = lazy(() => import("@/pages/upload"));
const DocumentsPage = lazy(() => import("@/pages/documents"));
const RepositoriesPage = lazy(() => import("@/pages/repositories"));
const SettingsPage = lazy(() => import("@/pages/settings"));
const SharedPage = lazy(() => import("@/pages/shared"));
const EvalPage = lazy(() =>
  import("@/pages/eval-page").then((mod) => ({ default: mod.EvalPage }))
);

function PageFallback() {
  return (
    <div className="flex h-full flex-col gap-4 p-6">
      <Skeleton className="h-8 w-48" />
      <Skeleton className="h-32 w-full rounded-xl" />
      <Skeleton className="h-64 w-full rounded-xl" />
    </div>
  );
}

function LazyRoute({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<PageFallback />}>{children}</Suspense>;
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 10_000, retry: 1 },
  },
});

const router = createBrowserRouter([
  {
    Component: AppLayout,
    children: [
      { index: true, element: <Navigate to="/chat" replace /> },
      { path: "overview", element: <LazyRoute><OverviewPage /></LazyRoute> },
      { path: "welcome", element: <LazyRoute><LandingPage /></LazyRoute> },
      { path: "chat/:conversationId?", element: <LazyRoute><ChatPage /></LazyRoute> },
      { path: "upload", element: <LazyRoute><UploadPage /></LazyRoute> },
      { path: "documents", element: <LazyRoute><DocumentsPage /></LazyRoute> },
      { path: "repositories", element: <LazyRoute><RepositoriesPage /></LazyRoute> },
      { path: "eval/*", element: <LazyRoute><EvalPage /></LazyRoute> },
      { path: "settings", element: <LazyRoute><SettingsPage /></LazyRoute> },
    ],
  },
  { path: "shared/:token", element: <LazyRoute><SharedPage /></LazyRoute> },
]);

export default function App() {
  const { settings } = useSettings();
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delay={300}>
        <RouterProvider router={router} />
        <Toaster theme={settings.theme} />
      </TooltipProvider>
    </QueryClientProvider>
  );
}
