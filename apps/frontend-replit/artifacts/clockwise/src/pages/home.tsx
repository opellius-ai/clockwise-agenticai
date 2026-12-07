import { Link } from "wouter";
import { useListFeaturedProducts, useListNewArrivals, useListCollectorGrade, useSubscribeNewsletter } from "@workspace/api-client-react";
import { useState } from "react";
import { useToast } from "@/hooks/use-toast";
import { useLanguage } from "@/lib/i18n/context";
import { motion, AnimatePresence } from "framer-motion";

export default function Home() {
  const { t } = useLanguage();
  // Guarded with Array.isArray rather than trusting the declared response
  // type: if a non-JSON response ever slips through with an HTTP 200 (e.g.
  // an auth/gate page served in place of the real API response), `data`
  // would otherwise be a string, and `.slice(...).map(...)` on a string
  // silently returns another string instead of throwing where you'd notice.
  const { data: rawFeaturedProducts } = useListFeaturedProducts();
  const { data: rawNewArrivals } = useListNewArrivals();
  const { data: rawCollectorGrade } = useListCollectorGrade();
  const featuredProducts = Array.isArray(rawFeaturedProducts) ? rawFeaturedProducts : undefined;
  const newArrivals = Array.isArray(rawNewArrivals) ? rawNewArrivals : undefined;
  const collectorGrade = Array.isArray(rawCollectorGrade) ? rawCollectorGrade : undefined;
  
  const [email, setEmail] = useState("");
  const [showForm, setShowForm] = useState(false);
  const subscribeMutation = useSubscribeNewsletter();
  const { toast } = useToast();

  const handleSubscribe = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email) return;
    
    subscribeMutation.mutate(
      { data: { email } },
      {
        onSuccess: () => {
          toast({
            title: t.home.toastSuccessTitle,
            description: t.home.toastSuccessDesc,
          });
          setEmail("");
          setShowForm(false);
        },
        onError: () => {
          toast({
            variant: "destructive",
            title: t.home.toastErrorTitle,
            description: t.home.toastErrorDesc,
          });
        }
      }
    );
  };

  const containerVariants: any = {
    initial: { opacity: 0, y: 16 },
    animate: { 
      opacity: 1, 
      y: 0,
      transition: { duration: 0.7, ease: [0.25, 0.46, 0.45, 0.94] }
    }
  };

  return (
    <motion.div 
      initial="initial"
      animate="animate"
      variants={containerVariants}
      className="flex flex-col w-full"
    >
      {/* Hero Section */}
      <section className="relative h-screen flex items-center overflow-hidden">
        <div className="absolute inset-0 z-0">
          <img 
            src="/images/hero.webp" 
            alt="Luxury Watch Background" 
            className="w-full h-full object-cover object-center"
          />
          <div className="absolute bottom-0 left-0 right-0 h-[40%] bg-gradient-to-t from-background/95 to-transparent" />
        </div>
        
        <div className="relative z-10 container mx-auto px-4 md:px-8 lg:px-16 absolute bottom-16 left-0">
          <h1 className="font-display text-4xl md:text-5xl lg:text-6xl leading-[1] md:leading-[0.95] tracking-[0.02em] text-left max-w-3xl text-foreground">
            {t.home.heroTitle}
          </h1>
          <div className="w-16 h-px bg-primary/70 my-5" />
          <p
            className="text-2xl md:text-[1.6rem] leading-relaxed text-foreground/80 max-w-lg mb-7"
            style={{ fontFamily: '"Cormorant Garamond", serif', fontStyle: 'italic' }}
          >
            {t.home.heroSubtitle}
          </p>
          <div className="flex flex-col items-start gap-4 mt-6">
            <Link href="/collection" className="group flex items-center text-sm tracking-[0.2em] uppercase text-foreground/90 hover:text-primary transition-colors">
              <span className="mr-2 text-primary/70">—</span> {t.home.exploreCollection}
            </Link>
            <Link href="/concierge" className="group flex items-center text-sm tracking-[0.2em] uppercase text-foreground/90 hover:text-primary transition-colors">
              <span className="mr-2 text-primary/70">—</span> {t.home.speakWithConcierge}
            </Link>
          </div>
        </div>
      </section>

      {/* Trust Section */}
      <section className="py-28 bg-card">
        <div className="container mx-auto px-4">
          <div className="flex flex-col md:flex-row items-stretch justify-center gap-12 text-center">
            <div className="flex-1 px-6">
              <div className="text-xs tracking-[0.28em] text-primary/60 mb-3 uppercase">I</div>
              <h3 className="font-display text-2xl mb-4">{t.home.trust1Title}</h3>
              <p className="font-serif font-light text-lg leading-relaxed text-muted-foreground">
                {t.home.trust1Body}
              </p>
            </div>
            <div className="w-px bg-primary/25 self-stretch mx-auto hidden md:block" />
            <div className="flex-1 px-6">
              <div className="text-xs tracking-[0.28em] text-primary/60 mb-3 uppercase">II</div>
              <h3 className="font-display text-2xl mb-4">{t.home.trust2Title}</h3>
              <p className="font-serif font-light text-lg leading-relaxed text-muted-foreground">
                {t.home.trust2Body}
              </p>
            </div>
            <div className="w-px bg-primary/25 self-stretch mx-auto hidden md:block" />
            <div className="flex-1 px-6">
              <div className="text-xs tracking-[0.28em] text-primary/60 mb-3 uppercase">III</div>
              <h3 className="font-display text-2xl mb-4">{t.home.trust3Title}</h3>
              <p className="font-serif font-light text-lg leading-relaxed text-muted-foreground">
                {t.home.trust3Body}
              </p>
            </div>
          </div>
        </div>
      </section>
      
      {/* Featured Watches */}
      <section className="py-32">
        <div className="container mx-auto px-4">
          <div className="mb-16 text-left">
            <div className="w-12 h-px bg-primary/50 mb-4" />
            <div className="text-[11px] tracking-[0.35em] uppercase text-primary/70 mb-2">{t.home.featuredEyebrow}</div>
            <h2 className="font-display text-5xl md:text-6xl">{t.home.featuredTitle}</h2>
          </div>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-12">
            {featuredProducts?.slice(0, 3).map((product, index) => (
              <ProductCard key={product.id} product={product} index={index} />
            ))}
          </div>
        </div>
      </section>

      {/* Collector Grade */}
      <section className="py-32">
        <div className="container mx-auto px-4">
          <div className="flex flex-col md:flex-row gap-12">
            {collectorGrade?.[0] && (
              <div className="flex-[2]">
                <Link href={`/collection/${collectorGrade[0].id}`} className="group block relative">
                  <div className="aspect-[3/4] overflow-hidden">
                    <img
                      src={collectorGrade[0].imageUrl || "/images/watch2.webp"}
                      alt={collectorGrade[0].name}
                      className="w-full h-full object-cover object-center group-hover:scale-[1.03] transition-transform duration-1000 ease-out"
                      onError={(e) => { (e.target as HTMLImageElement).src = `/images/watch${((parseInt(collectorGrade[0].id) % 8) || 8)}.png`; }}
                    />
                    <div className="absolute inset-x-0 bottom-0 h-1/3 bg-gradient-to-t from-black/80 to-transparent" />
                    <div className="absolute bottom-8 left-8">
                      <div className="text-[11px] tracking-[0.28em] uppercase text-primary/90 mb-2">{collectorGrade[0].brand}</div>
                      <h3 className="font-display text-3xl text-white">{collectorGrade[0].name}</h3>
                    </div>
                  </div>
                </Link>
              </div>
            )}
            <div className="flex-1 flex flex-col gap-12">
              {collectorGrade?.slice(1, 3).map((product, index) => (
                <ProductCard key={product.id} product={product} index={index + 3} />
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* New Arrivals */}
      <section className="py-32">
        <div className="container mx-auto px-4">
          <div className="mb-16">
            <div className="w-12 h-px bg-primary/50 mb-4" />
            <div className="text-[11px] tracking-[0.35em] uppercase text-primary/70 mb-2">{t.home.newArrivalsEyebrow}</div>
            <h2 className="font-display text-5xl md:text-6xl">{t.home.newArrivalsTitle}</h2>
          </div>
          
          <div className="grid grid-cols-2 md:grid-cols-4 gap-12">
            {newArrivals?.slice(0, 4).map((product, index) => (
              <ProductCard key={product.id} product={product} index={index} aspect="aspect-[3/4]" />
            ))}
          </div>
        </div>
      </section>

      {/* Newsletter */}
      <section className="py-32 bg-card relative overflow-hidden">
        <div className="container mx-auto px-4 relative z-10 max-w-xl text-center">
          <div className="w-16 h-px bg-primary/50 mx-auto mb-6" />
          <div className="text-[11px] tracking-[0.35em] uppercase text-primary/70 mb-4 font-display">{t.home.newsletterEyebrow}</div>
          <h2 className="font-display text-5xl md:text-6xl mb-6">{t.home.newsletterTitle}</h2>
          <p className="font-serif font-light italic text-xl text-foreground/70 mb-10 leading-relaxed">
            {t.home.newsletterSubtitle}
          </p>

          <AnimatePresence mode="wait">
            {!showForm ? (
              <motion.button
                key="link"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                onClick={() => setShowForm(true)}
                className="text-[12px] tracking-[0.25em] uppercase text-foreground/80 hover:text-primary transition-colors"
              >
                — {t.home.applyForMembership}
              </motion.button>
            ) : (
              <motion.form
                key="form"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                className="flex flex-col gap-8 max-w-md mx-auto"
                onSubmit={handleSubscribe}
              >
                <div className="relative">
                  <label className="block text-[11px] tracking-[0.2em] uppercase text-muted-foreground/70 mb-2 text-left">
                    {t.home.emailLabel}
                  </label>
                  <input
                    type="email"
                    className="w-full bg-transparent border-b border-white/20 py-3 outline-none focus:border-primary/50 transition-colors font-serif text-lg"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    disabled={subscribeMutation.isPending}
                    autoFocus
                  />
                </div>
                <button
                  type="submit"
                  disabled={subscribeMutation.isPending}
                  className="border border-primary/80 text-primary bg-transparent hover:bg-primary hover:text-background transition-all duration-300 py-4 text-[12px] tracking-[0.25em] uppercase"
                >
                  {subscribeMutation.isPending ? t.home.processing : t.home.submitApplication}
                </button>
              </motion.form>
            )}
          </AnimatePresence>
        </div>
      </section>
    </motion.div>
  );
}

function ProductCard({ product, index, aspect = "aspect-[4/5]" }: { product: any, index: number, aspect?: string }) {
  const { t } = useLanguage();
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.7, delay: index * 0.07, ease: [0.25, 0.46, 0.45, 0.94] }}
    >
      <Link href={`/collection/${product.id}`} className="group block">
        <div className={`${aspect} overflow-hidden mb-4 relative`}>
          <img
            src={product.imageUrl || "/images/watch1.webp"}
            alt={product.name}
            className="w-full h-full object-cover object-center group-hover:scale-[1.03] transition-transform duration-1000 ease-out"
            onError={(e) => { (e.target as HTMLImageElement).src = `/images/watch${((parseInt(product.id) % 8) || 8)}.png`; }}
          />
          {product.availability === "Reserved" && (
            <div className="absolute inset-0 bg-background/40 flex items-center justify-center overflow-hidden">
               <div className="absolute inset-0 flex items-center justify-center rotate-[-45deg] pointer-events-none">
                <span className="text-white/20 text-4xl font-display tracking-[0.5em] uppercase whitespace-nowrap">{t.home.reserved}</span>
              </div>
            </div>
          )}
        </div>
        <div className="space-y-1.5">
          <div className="text-xs tracking-[0.24em] uppercase text-muted-foreground mt-4">{product.brand}</div>
          <h3 className="font-display text-lg text-foreground leading-snug mt-1 relative inline-block">
            {product.name}
            <div className="absolute -bottom-1 left-0 h-px bg-primary/70 w-0 group-hover:w-12 transition-all duration-500" />
          </h3>
          <div className="flex justify-between items-baseline mt-1">
            <div className="font-serif text-xl font-light text-foreground/90">€{product.priceEur.toLocaleString()}</div>
            <div className="text-[12px] tracking-widest uppercase text-muted-foreground text-right">{t.product.conditionLabel(product.condition)}</div>
          </div>
        </div>
      </Link>
    </motion.div>
  );
}
