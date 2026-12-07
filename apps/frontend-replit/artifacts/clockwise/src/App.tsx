import { Switch, Route, Router as WouterRouter } from "wouter";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/tooltip";
import { Layout } from "@/components/layout";
import { LanguageProvider } from "@/lib/i18n/context";
import { ConciergeWidgetProvider } from "@/lib/concierge-widget-context";
import { setAuthTokenGetter } from "@workspace/api-client-react";

setAuthTokenGetter(() => {
  try {
    const raw = localStorage.getItem("clockwise_user");
    return raw ? (JSON.parse(raw)?.accessToken ?? null) : null;
  } catch {
    return null;
  }
});

import Home from "@/pages/home";
import Collection from "@/pages/collection";
import Product from "@/pages/product";
import Brands from "@/pages/brands";
import About from "@/pages/about";
import Concierge from "@/pages/concierge";
import Cart from "@/pages/cart";
import Checkout from "@/pages/checkout";
import OrderConfirmation from "@/pages/order-confirmation";
import Track from "@/pages/track";
import Account from "@/pages/account";
import Returns from "@/pages/returns";
import Faq from "@/pages/faq";
import Admin from "@/pages/admin";
import SystemAccessKeys from "@/pages/system-access-keys";
import Showcase from "@/pages/showcase";
import NotFound from "@/pages/not-found";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function Router() {
  return (
    <ConciergeWidgetProvider>
      <Layout>
        <Switch>
          <Route path="/" component={Home} />
          <Route path="/collection" component={Collection} />
          <Route path="/collection/:id" component={Product} />
          <Route path="/brands" component={Brands} />
          <Route path="/about" component={About} />
          <Route path="/concierge" component={Concierge} />
          <Route path="/cart" component={Cart} />
          <Route path="/checkout" component={Checkout} />
          <Route path="/order-confirmation" component={OrderConfirmation} />
          <Route path="/track" component={Track} />
          <Route path="/account" component={Account} />
          <Route path="/returns" component={Returns} />
          <Route path="/faq" component={Faq} />
          <Route path="/admin" component={Admin} />
          <Route path="/system/access-keys" component={SystemAccessKeys} />
          <Route path="/showcase" component={Showcase} />
          <Route component={NotFound} />
        </Switch>
      </Layout>
    </ConciergeWidgetProvider>
  );
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <LanguageProvider>
        <TooltipProvider>
          <WouterRouter base={import.meta.env.BASE_URL.replace(/\/$/, "")}>
            <Router />
          </WouterRouter>
          <Toaster />
        </TooltipProvider>
      </LanguageProvider>
    </QueryClientProvider>
  );
}

export default App;
