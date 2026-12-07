import { useGetCart, useCreateOrder, getGetCartQueryKey } from "@workspace/api-client-react";
import { getSessionId } from "@/lib/session";
import { Link, useLocation } from "wouter";
import { useToast } from "@/hooks/use-toast";
import { useLanguage } from "@/lib/i18n/context";
import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Sparkles } from "lucide-react";

// Portfolio/demo site — no real orders or payments should ever be created.
// Flip to false if this project is ever wired to a real payment provider.
const CHECKOUT_DISABLED = true;

export default function Checkout() {
  const sessionId = getSessionId();
  const [, setLocation] = useLocation();
  const { toast } = useToast();
  const { t } = useLanguage();
  const queryClient = useQueryClient();

  const { data: cart, isLoading } = useGetCart(
    { sessionId },
    { query: { enabled: true, queryKey: getGetCartQueryKey({ sessionId }) } }
  );

  const createOrderMutation = useCreateOrder();

  const [formData, setFormData] = useState({
    email: "",
    fullName: "",
    addressLine1: "",
    addressLine2: "",
    city: "",
    postalCode: "",
    country: "",
    phone: "",
    notes: ""
  });

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (CHECKOUT_DISABLED) return;
    if (!cart || cart.items.length === 0) return;

    createOrderMutation.mutate({
      data: {
        sessionId,
        email: formData.email,
        shippingAddress: {
          fullName: formData.fullName,
          addressLine1: formData.addressLine1,
          addressLine2: formData.addressLine2,
          city: formData.city,
          postalCode: formData.postalCode,
          country: formData.country,
          phone: formData.phone
        },
        notes: formData.notes
      }
    }, {
      onSuccess: (order) => {
        // Clear local storage session to simulate empty cart for next visit
        localStorage.removeItem("clockwise_session_id");
        queryClient.invalidateQueries({ queryKey: getGetCartQueryKey({ sessionId }) });
        setLocation(`/order-confirmation?order=${order.orderNumber}`);
      },
      onError: () => {
        toast({ variant: "destructive", title: t.checkout.errorTitle, description: t.checkout.errorBody });
      }
    });
  };

  const containerVariants: any = {
    initial: { opacity: 0, y: 16 },
    animate: {
      opacity: 1,
      y: 0,
      transition: { duration: 0.7, ease: [0.25, 0.46, 0.45, 0.94] }
    }
  };

  if (isLoading) {
    return <div className="container mx-auto px-4 py-32 text-center font-serif italic text-muted-foreground" style={{ fontFamily: '"Cormorant Garamond", serif' }}>{t.checkout.preparingTransmission}</div>;
  }

  if (!cart || cart.items.length === 0) {
    return (
      <div className="container mx-auto px-4 py-32 text-center">
        <h1 className="font-display text-3xl mb-4">{t.checkout.emptyTitle}</h1>
        <p className="font-serif italic text-lg text-muted-foreground mb-8" style={{ fontFamily: '"Cormorant Garamond", serif' }}>{t.checkout.emptyBody}</p>
        <Link href="/collection">
          <button className="border border-primary/80 text-primary bg-transparent hover:bg-primary hover:text-background transition-all duration-300 py-6 px-12 text-[12px] tracking-[0.25em] uppercase">
            {t.checkout.returnToCollection}
          </button>
        </Link>
      </div>
    );
  }

  return (
    <motion.div
      initial="initial"
      animate="animate"
      variants={containerVariants}
      className="bg-background min-h-screen pb-24"
    >
      <div className="border-b border-white/5">
        <div className="container mx-auto px-4 py-8 flex justify-center">
          <div className="flex items-center gap-8 text-[11px] tracking-[0.25em] uppercase">
            <Link href="/cart" className="text-muted-foreground hover:text-foreground transition-colors">{t.checkout.stepCart}</Link>
            <span className="text-white/20">—</span>
            <span className="text-foreground">{t.checkout.stepShipping}</span>
            <span className="text-white/20">—</span>
            <span className="text-muted-foreground">{t.checkout.stepConfirmation}</span>
          </div>
        </div>
      </div>

      {CHECKOUT_DISABLED && (
        <div className="container mx-auto px-4 pt-12 max-w-6xl">
          <div className="flex items-start gap-3 border border-primary/30 bg-primary/5 px-6 py-5">
            <Sparkles className="w-4 h-4 text-primary mt-0.5 shrink-0" />
            <div>
              <h2 className="text-xs tracking-widest uppercase text-primary mb-2">{t.checkout.demoDisabledTitle}</h2>
              <p className="text-sm text-muted-foreground font-light leading-relaxed">
                {t.checkout.demoDisabledBody}
              </p>
              <Link
                href="/concierge"
                className="inline-block mt-3 text-[11px] tracking-widest uppercase text-primary hover:text-primary/80 transition-colors"
              >
                {t.checkout.demoDisabledAskConcierge} →
              </Link>
            </div>
          </div>
        </div>
      )}

      <div className="container mx-auto px-4 py-12 max-w-6xl">
        <form onSubmit={handleSubmit} className="grid grid-cols-1 lg:grid-cols-2 gap-16">

          {/* Form Side */}
          <div className="space-y-12">
            <div>
              <div className="text-[12px] tracking-[0.35em] uppercase text-primary/70 mb-2">{t.checkout.contactDetails}</div>
              <div className="w-full h-px bg-white/5 mb-6" />
              <div className="space-y-6">
                <div className="space-y-2">
                  <label htmlFor="email" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.emailAddress}</label>
                  <input
                    id="email" name="email" type="email" required
                    value={formData.email} onChange={handleChange}
                    className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                  />
                </div>
                <div className="space-y-2">
                  <label htmlFor="phone" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.phoneNumber}</label>
                  <input
                    id="phone" name="phone" type="tel" required
                    value={formData.phone} onChange={handleChange}
                    className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                  />
                </div>
              </div>
            </div>

            <div>
              <div className="text-[12px] tracking-[0.35em] uppercase text-primary/70 mb-2">{t.checkout.shippingAddress}</div>
              <div className="w-full h-px bg-white/5 mb-6" />
              <div className="space-y-6">
                <div className="space-y-2">
                  <label htmlFor="fullName" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.fullName}</label>
                  <input
                    id="fullName" name="fullName" required
                    value={formData.fullName} onChange={handleChange}
                    className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                  />
                </div>

                <div className="space-y-2">
                  <label htmlFor="addressLine1" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.addressLine1}</label>
                  <input
                    id="addressLine1" name="addressLine1" required
                    value={formData.addressLine1} onChange={handleChange}
                    className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                  />
                </div>

                <div className="space-y-2">
                  <label htmlFor="addressLine2" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.addressLine2}</label>
                  <input
                    id="addressLine2" name="addressLine2"
                    value={formData.addressLine2} onChange={handleChange}
                    className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                  />
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <label htmlFor="city" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.city}</label>
                    <input
                      id="city" name="city" required
                      value={formData.city} onChange={handleChange}
                      className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                    />
                  </div>
                  <div className="space-y-2">
                    <label htmlFor="postalCode" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.postalCode}</label>
                    <input
                      id="postalCode" name="postalCode" required
                      value={formData.postalCode} onChange={handleChange}
                      className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                    />
                  </div>
                </div>

                <div className="space-y-2">
                  <label htmlFor="country" className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70">{t.checkout.country}</label>
                  <input
                    id="country" name="country" required
                    value={formData.country} onChange={handleChange}
                    className="w-full border-0 border-b border-white/20 rounded-none bg-transparent h-12 px-0 focus:ring-0 focus-visible:ring-0 focus:border-primary/50 transition-colors font-serif text-lg"
                    placeholder={t.checkout.countryPlaceholder}
                  />
                </div>
              </div>
            </div>

            <div className="pt-6">
              <button
                type="submit"
                disabled={CHECKOUT_DISABLED || createOrderMutation.isPending}
                className="w-full border border-primary/80 text-primary bg-transparent hover:bg-primary hover:text-background transition-all duration-300 py-8 text-[12px] tracking-[0.25em] uppercase disabled:opacity-50 disabled:hover:bg-transparent disabled:hover:text-primary disabled:cursor-not-allowed"
              >
                {CHECKOUT_DISABLED
                  ? t.checkout.demoDisabledButton
                  : createOrderMutation.isPending ? t.checkout.processing : t.checkout.completeAcquisition}
              </button>
              <p className="font-serif italic text-xs text-muted-foreground/60 text-center mt-6" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                {t.checkout.paymentNote}
              </p>
            </div>
          </div>

          {/* Summary Side */}
          <div className="lg:border-l lg:border-white/5 lg:pl-8">
            <div className="sticky top-24">
              <div className="text-[12px] tracking-[0.35em] uppercase text-primary/70 mb-2">{t.checkout.orderSummary}</div>
              <div className="w-full h-px bg-white/5 mb-8" />

              <div className="space-y-8 mb-12">
                {cart.items.map(item => (
                  <div key={item.id} className="flex gap-4">
                    <div className="w-16 h-20 bg-card shrink-0">
                      <img src={item.product.imageUrl || "/images/watch1.webp"} alt={item.product.name} className="w-full h-full object-cover" />
                    </div>
                    <div className="flex-1">
                      <div className="text-[12px] tracking-[0.28em] uppercase text-primary/80 mb-1">{item.product.brand}</div>
                      <div className="text-base font-display text-foreground leading-tight">{item.product.name}</div>
                      <div className="text-[11px] tracking-widest text-muted-foreground/60 mt-1 uppercase">{t.checkout.quantity} {item.quantity}</div>
                    </div>
                    <div className="font-serif text-base font-light text-right" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                      €{(item.quantity * item.unitPriceEur).toLocaleString()}
                    </div>
                  </div>
                ))}
              </div>

              <div className="space-y-4 mb-8 pt-8 border-t border-white/5">
                <div className="flex justify-between text-[12px] tracking-widest uppercase text-muted-foreground/70">
                  <span>{t.checkout.subtotal}</span>
                  <span className="font-serif normal-case text-base" style={{ fontFamily: '"Cormorant Garamond", serif' }}>€{cart.subtotalEur.toLocaleString()}</span>
                </div>
                <div className="flex justify-between text-[12px] tracking-widest uppercase text-muted-foreground/70">
                  <span>{t.checkout.insuredCourier}</span>
                  <span className="font-serif normal-case text-base" style={{ fontFamily: '"Cormorant Garamond", serif' }}>{cart.shippingEur === 0 ? t.checkout.complimentary : `€${cart.shippingEur.toLocaleString()}`}</span>
                </div>
                <div className="flex justify-between pt-6 border-t border-white/5 items-baseline">
                  <span className="text-[12px] tracking-[0.25em] uppercase text-foreground">{t.checkout.totalDue}</span>
                  <span className="font-serif text-3xl font-extralight text-primary" style={{ fontFamily: '"Cormorant Garamond", serif' }}>€{cart.totalEur.toLocaleString()}</span>
                </div>
              </div>

              <div className="pt-8">
                <p className="font-serif italic text-sm text-muted-foreground/80 leading-relaxed" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                  {t.checkout.postCheckoutNote}
                </p>
              </div>
            </div>
          </div>

        </form>
      </div>
    </motion.div>
  );
}
