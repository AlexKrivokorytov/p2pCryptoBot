import { lazy, Suspense, useEffect } from "react";
import { BrowserRouter, Routes, Route, useNavigate } from "react-router-dom";
import { useAppStore } from "./store/useAppStore";
import { AppLayout } from "./components/layout/AppLayout";
import { tg, tgExpand, tgReady, tgBindTheme, tgInitData } from "./lib/tg";

// Each page is its own chunk, so the Mini App opens quickly
const Catalog = lazy(() => import("./pages/Catalog").then((m) => ({ default: m.Catalog })));
const SearchPage = lazy(() => import("./pages/Search").then((m) => ({ default: m.SearchPage })));
const DealsPage = lazy(() => import("./pages/Deals").then((m) => ({ default: m.DealsPage })));
const ProfilePage = lazy(() => import("./pages/Profile").then((m) => ({ default: m.ProfilePage })));
const ProductDetails = lazy(() => import("./pages/ProductDetails").then((m) => ({ default: m.ProductDetails })));
const Checkout = lazy(() => import("./pages/Checkout").then((m) => ({ default: m.Checkout })));
const SellerDashboard = lazy(() => import("./pages/Seller").then((m) => ({ default: m.SellerDashboard })));
const ChatPage = lazy(() => import("./pages/Chat").then((m) => ({ default: m.ChatPage })));
const AdminPanel = lazy(() => import("./pages/AdminPanel").then((m) => ({ default: m.AdminPanel })));
const NotificationsPage = lazy(() => import("./pages/Notifications").then((m) => ({ default: m.NotificationsPage })));

function AppInner() {
  const { setInitData } = useAppStore();

  const navigate = useNavigate();

  useEffect(() => {
    tgReady();
    tgExpand();
    tgBindTheme();
    setInitData(tgInitData());

    const startParam = tg()?.initDataUnsafe?.start_param;
    if (startParam && startParam.startsWith("deal_")) {
      const dealId = startParam.replace("deal_", "");
      navigate(`/checkout/${dealId}`);
    }
  }, [setInitData, navigate]);

  return (
    <Suspense fallback={<div className="p-4 opacity-50">Loading...</div>}>
    <Routes>
      <Route element={<AppLayout />}>
        <Route path="/" element={<Catalog />} />
        <Route path="/search" element={<SearchPage />} />
        <Route path="/deals" element={<DealsPage />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>
      {/* Full-screen routes (no bottom nav) */}
      <Route path="/product/:id" element={<ProductDetails />} />
      <Route path="/checkout/:dealId" element={<Checkout />} />
      <Route path="/seller" element={<SellerDashboard />} />
      <Route path="/chat/:dealId" element={<ChatPage />} />
      <Route path="/admin" element={<AdminPanel />} />
      <Route path="/notifications" element={<NotificationsPage />} />
    </Routes>
    </Suspense>
  );
}

function App() {
  return (
    <BrowserRouter>
      <AppInner />
    </BrowserRouter>
  );
}

export default App;
