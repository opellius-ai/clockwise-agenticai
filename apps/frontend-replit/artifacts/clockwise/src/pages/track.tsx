import { useState } from "react";
import { useTrackOrder, getTrackOrderQueryKey } from "@workspace/api-client-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useLanguage } from "@/lib/i18n/context";
import { Package, Truck, CheckCircle2, ArrowRight } from "lucide-react";

export default function Track() {
  const { t } = useLanguage();
  const [params, setParams] = useState({ email: "", orderNumber: "" });
  const [submitted, setSubmitted] = useState(false);

  const { data: tracking, isLoading, isError, refetch } = useTrackOrder(params, {
    query: {
      enabled: false,
      retry: false,
      queryKey: getTrackOrderQueryKey(params)
    }
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (params.email && params.orderNumber) {
      setSubmitted(true);
      refetch();
    }
  };

  const getStatusStep = (status: string) => {
    const s = status.toLowerCase();
    if (s.includes("delivered")) return 4;
    if (s.includes("transit") || s.includes("shipped")) return 3;
    if (s.includes("process") || s.includes("pack")) return 2;
    return 1;
  };

  return (
    <div className="container mx-auto px-4 py-16 max-w-4xl min-h-[70vh]">
      <div className="text-center mb-12">
        <h1 className="font-serif text-4xl mb-4">{t.track.title}</h1>
        <p className="text-muted-foreground font-light max-w-xl mx-auto">
          {t.track.subtitle}
        </p>
      </div>

      <div className="bg-secondary/30 border border-white/5 p-8 mb-12">
        <form onSubmit={handleSubmit} className="flex flex-col sm:flex-row gap-4 items-end">
          <div className="flex-1 w-full space-y-2">
            <Label htmlFor="orderNumber" className="text-xs uppercase tracking-widest text-muted-foreground">{t.track.orderReference}</Label>
            <Input
              id="orderNumber"
              value={params.orderNumber}
              onChange={e => setParams({...params, orderNumber: e.target.value})}
              placeholder={t.track.orderReferencePlaceholder}
              className="rounded-none bg-background border-white/20 h-12 font-mono uppercase"
              required
            />
          </div>
          <div className="flex-1 w-full space-y-2">
            <Label htmlFor="email" className="text-xs uppercase tracking-widest text-muted-foreground">{t.track.emailAddress}</Label>
            <Input
              id="email" type="email"
              value={params.email}
              onChange={e => setParams({...params, email: e.target.value})}
              placeholder={t.track.emailPlaceholder}
              className="rounded-none bg-background border-white/20 h-12"
              required
            />
          </div>
          <Button type="submit" disabled={isLoading} className="w-full sm:w-auto rounded-none h-12 px-8 bg-primary text-primary-foreground hover:bg-primary/90 tracking-widest uppercase text-sm">
            {isLoading ? t.track.searching : t.track.track}
          </Button>
        </form>
      </div>

      {submitted && isLoading && (
        <div className="text-center py-12 animate-pulse">
          <div className="h-4 w-32 bg-white/10 mx-auto mb-4"></div>
          <div className="h-8 w-64 bg-white/10 mx-auto"></div>
        </div>
      )}

      {submitted && isError && (
        <div className="text-center py-12 bg-destructive/10 border border-destructive/20 text-destructive p-6">
          <p>{t.track.notFound}</p>
        </div>
      )}

      {submitted && tracking && (
        <div className="bg-secondary/50 border border-white/10 p-8">
          <div className="flex flex-col md:flex-row justify-between md:items-center gap-4 border-b border-white/10 pb-6 mb-8">
            <div>
              <div className="text-xs uppercase tracking-widest text-muted-foreground mb-1">{t.track.status}</div>
              <h2 className="font-serif text-3xl text-primary">{tracking.status}</h2>
            </div>
            <div className="text-left md:text-right">
              <div className="text-xs uppercase tracking-widest text-muted-foreground mb-1">{t.track.estimatedDelivery}</div>
              <div className="font-serif text-xl">{tracking.estimatedDelivery}</div>
            </div>
          </div>

          <div className="mb-12">
            <h3 className="font-serif text-lg mb-4">{t.track.acquisitionDetails}</h3>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-6 text-sm">
              <div>
                <div className="text-muted-foreground mb-1">{t.track.item}</div>
                <div className="font-medium">{tracking.watchName}</div>
              </div>
              <div>
                <div className="text-muted-foreground mb-1">{t.track.destination}</div>
                <div className="font-medium">{tracking.deliveryCountry}</div>
              </div>
              <div>
                <div className="text-muted-foreground mb-1">{t.track.secureCourier}</div>
                <div className="font-medium">{tracking.carrier}</div>
              </div>
              <div>
                <div className="text-muted-foreground mb-1">{t.track.trackingNumber}</div>
                <div className="font-mono">{tracking.trackingNumber || t.track.pending}</div>
              </div>
            </div>
          </div>

          <div className="relative">
            <div className="absolute left-4 top-0 bottom-0 w-px bg-white/10"></div>
            <div className="space-y-8">
              {tracking.events && tracking.events.length > 0 ? (
                tracking.events.map((event, i) => (
                  <div key={i} className="relative pl-12">
                    <div className={`absolute left-[11px] top-1 w-[10px] h-[10px] rounded-full border-2 ${i === 0 ? 'bg-primary border-primary' : 'bg-background border-white/20'}`}></div>
                    <div className="text-sm font-medium">{event.status}</div>
                    <div className="text-xs text-muted-foreground mt-1">{new Date(event.date).toLocaleDateString(t.track.dateLocale, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })} • {event.location}</div>
                  </div>
                ))
              ) : (
                <div className="relative pl-12">
                  <div className="absolute left-[11px] top-1 w-[10px] h-[10px] rounded-full border-2 bg-primary border-primary"></div>
                  <div className="text-sm font-medium">{t.track.orderConfirmed}</div>
                  <div className="text-xs text-muted-foreground mt-1">{t.track.pendingInspection}</div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
