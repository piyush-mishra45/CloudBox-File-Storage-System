import { createRoot } from "react-dom/client";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Access } from "./access";
import { Drive } from "./drive";
import { api, setToken, Account } from "./api";
import "./style.css";
const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
function Private() {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api<Account>("/me") });
  if (me.isPending) return <div className="center">Opening CloudBox…</div>;
  if (me.error)
    return (me.error as any).status === 401 ? (
      <Navigate to="/login" replace />
    ) : (
      <div className="center">
        Unable to connect. <button onClick={() => me.refetch()}>Retry</button>
      </div>
    );
  setToken(me.data.csrf);
  return <Drive user={me.data} />;
}
function App() {
  const [offline, set] = useState(!navigator.onLine);
  useEffect(() => {
    const update = () => set(!navigator.onLine);
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  return (
    <>
      {offline && (
        <div className="error" role="alert">
          Offline · Reconnect to resume transfers.
        </div>
      )}
      <Routes>
        {[
          "login",
          "register",
          "forgot-password",
          "verify",
          "reset",
          "public",
        ].map((page) => (
          <Route
            key={page}
            path={"/" + page}
            element={<Access key={page} page={page} />}
          />
        ))}
        <Route path="/" element={<Navigate to="/drive" replace />} />
        <Route path="*" element={<Private />} />
      </Routes>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </QueryClientProvider>,
);
