import { useGetCart, useRemoveCartItem, getGetCartQueryKey } from "@workspace/api-client-react";
import { getSessionId } from "@/lib/session";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import { Trash2, ShieldCheck, ArrowRight, ShoppingBag } from "lucide-react";
import { useToast } from "@/hooks/use-toast";
import { useLanguage } from "@/lib/i18n/context";
import { useQueryClient } from "@tanstack/react-query";

export default function Cart() {
  const sessionId = getSessionId();
  const { data: cart, isLoading } = useGetCart(
    { sessionId },
    { query: { enabled: true, queryKey: getGetCartQueryKey({ sessionId }) } }
  );
  const removeMutation = useRemoveCartItem();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const { t } = useLanguage();

  const handleRemove = (itemId: string) => {
    removeMutation.mutate(
      { itemId },
      {
        onSuccess: () => {
          queryClient.invalidateQueries({ queryKey: getGetCartQueryKey({ sessionId }) });
          toast({ title: t.cart.removedToast });
        },
        onError: () => {
          toast({ variant: "destructive", title: t.cart.removeErrorToast });
        }
      }
    );
  };

  if (isLoading) {
    return (
      <div className="container mx-auto px-4 py-16 animate-pulse">
        <h1 className="font-serif text-4xl mb-12">{t.cart.title}</h1>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-12">
          <div className="lg:col-span-2 space-y-6">
            {[1, 2].map(i => <div key={i} className="h-40 bg-white/5" />)}
          </div>
          <div className="h-64 bg-white/5" />
        </div>
      </div>
    );
  }

  if (!cart || cart.items.length === 0) {
    return (
      <div className="container mx-auto px-4 py-32 text-center max-w-lg">
        <ShoppingBag className="w-16 h-16 mx-auto mb-8 text-muted-foreground opacity-20" />
        <h1 className="font-serif text-4xl mb-6">{t.cart.emptyTitle}</h1>
        <p className="text-muted-foreground mb-10 leading-relaxed font-light">
          {t.cart.emptyBody}
        </p>
        <Link href="/collection">
          <Button className="rounded-none px-12 py-6 text-sm tracking-widest uppercase bg-primary text-primary-foreground hover:bg-primary/90">
            {t.cart.exploreCollection}
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-16 max-w-6xl">
      <h1 className="font-serif text-4xl mb-12">{t.cart.title}</h1>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-12 lg:gap-16 items-start">

        <div className="lg:col-span-2 space-y-6">
          {cart.items.map((item) => (
            <div key={item.id} className="flex flex-col sm:flex-row gap-6 bg-secondary/30 border border-white/5 p-6 group">
              <Link href={`/collection/${item.productId}`} className="shrink-0 w-32 h-32 sm:w-40 sm:h-40 bg-background overflow-hidden relative block">
                <img
                  src={item.product.imageUrl || "/images/watch1.webp"}
                  alt={item.product.name}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-700"
                />
              </Link>

              <div className="flex-1 flex flex-col justify-between py-2">
                <div>
                  <div className="flex justify-between items-start mb-2">
                    <div className="text-xs tracking-widest uppercase text-primary">{item.product.brand}</div>
                    <button
                      onClick={() => handleRemove(item.id)}
                      disabled={removeMutation.isPending}
                      className="text-muted-foreground hover:text-destructive transition-colors p-2 -m-2"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                  <Link href={`/collection/${item.productId}`} className="font-serif text-xl hover:text-primary transition-colors line-clamp-1 block mb-2">
                    {item.product.name}
                  </Link>
                  <p className="text-sm text-muted-foreground">{t.cart.reference} {item.product.referenceNumber || t.cart.notApplicable}</p>
                </div>

                <div className="flex justify-between items-end mt-6">
                  <div className="text-sm text-muted-foreground">{t.cart.qty} {item.quantity}</div>
                  <div className="text-lg font-light">€{item.unitPriceEur.toLocaleString()}</div>
                </div>
              </div>
            </div>
          ))}

          <div className="mt-8 p-6 bg-primary/5 border border-primary/20 flex gap-4 items-start">
            <ShieldCheck className="w-6 h-6 text-primary shrink-0" />
            <div>
              <h4 className="text-sm font-medium uppercase tracking-widest mb-1 text-primary">{t.cart.authGuaranteedTitle}</h4>
              <p className="text-sm text-muted-foreground font-light leading-relaxed">
                {t.cart.authGuaranteedBody}
              </p>
            </div>
          </div>
        </div>

        {/* Sticky Summary */}
        <div className="lg:sticky lg:top-32 bg-secondary/50 border border-white/5 p-8">
          <h2 className="font-serif text-2xl mb-8 border-b border-white/10 pb-4">{t.cart.summaryTitle}</h2>

          <div className="space-y-4 mb-8 text-sm font-light">
            <div className="flex justify-between text-muted-foreground">
              <span>{t.cart.subtotal}</span>
              <span>€{cart.subtotalEur.toLocaleString()}</span>
            </div>
            <div className="flex justify-between text-muted-foreground">
              <span>{t.cart.insuredShipping}</span>
              <span>{cart.shippingEur === 0 ? t.cart.complimentary : `€${cart.shippingEur.toLocaleString()}`}</span>
            </div>
            <div className="flex justify-between text-lg pt-4 border-t border-white/10 text-foreground">
              <span>{t.cart.total}</span>
              <span>€{cart.totalEur.toLocaleString()}</span>
            </div>
          </div>

          <Link href="/checkout" className="block w-full">
            <Button className="w-full rounded-none py-8 text-sm tracking-widest uppercase bg-primary text-primary-foreground hover:bg-primary/90 flex items-center justify-center gap-2">
              {t.cart.proceedToCheckout} <ArrowRight className="w-4 h-4" />
            </Button>
          </Link>

          <p className="text-xs text-center text-muted-foreground mt-6 font-light">
            {t.cart.taxesNote}
          </p>
        </div>

      </div>
    </div>
  );
}
