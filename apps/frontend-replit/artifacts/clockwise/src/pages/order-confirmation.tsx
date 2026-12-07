import { useSearchParams, Link } from "wouter";
import { Button } from "@/components/ui/button";
import { CheckCircle2, Copy } from "lucide-react";
import { useToast } from "@/hooks/use-toast";
import { useLanguage } from "@/lib/i18n/context";
import { useGetOrder } from "@workspace/api-client-react";

export default function OrderConfirmation() {
  // Plain useLocation() returns only the pathname in wouter v3, never the
  // query string — useSearchParams() is wouter's own hook for reading it.
  const [searchParams] = useSearchParams();
  const orderNumber = searchParams.get("order") || "ORD-XXXX-XXXX";
  const { toast } = useToast();
  const { t } = useLanguage();

  const { data: order } = useGetOrder(orderNumber, {
    query: { retry: false, queryKey: ["order", orderNumber] },
  });

  const handleCopy = () => {
    navigator.clipboard.writeText(orderNumber);
    toast({ title: t.orderConfirmation.copiedToast, description: t.orderConfirmation.copiedDesc });
  };

  return (
    <div className="min-h-[70vh] flex items-center justify-center py-24">
      <div className="container mx-auto px-4 max-w-2xl text-center">
        <div className="w-20 h-20 bg-primary/10 border border-primary/30 rounded-full flex items-center justify-center mx-auto mb-8">
          <CheckCircle2 className="w-10 h-10 text-primary" />
        </div>

        <h1 className="font-serif text-4xl mb-4">{t.orderConfirmation.title}</h1>
        <p className="text-muted-foreground mb-8 leading-relaxed font-light">
          {t.orderConfirmation.body}
        </p>

        <div className="bg-secondary/50 border border-white/10 p-8 mb-10">
          <div className="text-xs tracking-widest uppercase text-muted-foreground mb-2">{t.orderConfirmation.referenceNumber}</div>
          <div className="flex items-center justify-center gap-3 mb-4">
            <span className="font-mono text-2xl text-primary">{orderNumber}</span>
            <button onClick={handleCopy} className="text-muted-foreground hover:text-foreground transition-colors">
              <Copy className="w-5 h-5" />
            </button>
          </div>

          {order && (
            <div className="mt-6 border-t border-white/10 pt-6 text-left space-y-4">
              <div>
                <div className="text-xs tracking-widest uppercase text-muted-foreground mb-2">{t.orderConfirmation.itemsAcquired}</div>
                {order.items.map((item, i) => (
                  <div key={i} className="flex justify-between text-sm py-1">
                    <span className="font-serif">{item.brand} — {item.model} <span className="text-muted-foreground">×{item.quantity}</span></span>
                    <span className="font-mono text-primary">€{(item.unitPriceEur * item.quantity).toLocaleString()}</span>
                  </div>
                ))}
              </div>

              <div className="border-t border-white/5 pt-4 flex justify-between text-sm">
                <span className="tracking-widest uppercase text-muted-foreground text-xs">{t.orderConfirmation.total}</span>
                <span className="font-serif text-primary text-base">€{order.totalEur.toLocaleString()}</span>
              </div>

              <div className="border-t border-white/5 pt-4">
                <div className="text-xs tracking-widest uppercase text-muted-foreground mb-1">{t.orderConfirmation.deliveryTo}</div>
                <div className="text-sm font-serif text-muted-foreground">
                  {order.shippingAddress.fullName} · {order.shippingAddress.city}, {order.shippingAddress.country}
                </div>
              </div>

              <div className="border-t border-white/5 pt-4">
                <div className="text-xs tracking-widest uppercase text-muted-foreground mb-1">{t.orderConfirmation.status}</div>
                <div className="text-sm font-mono uppercase tracking-wider text-primary">{order.status}</div>
              </div>
            </div>
          )}

          <p className="text-xs text-muted-foreground mt-6">
            {t.orderConfirmation.retainNote}
          </p>
        </div>

        <div className="flex flex-col sm:flex-row justify-center gap-4">
          <Link href="/track">
            <Button className="w-full sm:w-auto rounded-none px-8 py-6 text-sm tracking-widest uppercase bg-primary text-primary-foreground hover:bg-primary/90">
              {t.orderConfirmation.trackOrder}
            </Button>
          </Link>
          <Link href="/collection">
            <Button variant="outline" className="w-full sm:w-auto rounded-none px-8 py-6 text-sm tracking-widest uppercase border-white/20 hover:bg-white/5">
              {t.orderConfirmation.returnToCollection}
            </Button>
          </Link>
        </div>
      </div>
    </div>
  );
}
