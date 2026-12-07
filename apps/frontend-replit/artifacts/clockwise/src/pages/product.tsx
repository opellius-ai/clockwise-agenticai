import { useParams, Link, useLocation } from "wouter";
import { useGetProduct, useAddCartItem, getGetProductQueryKey } from "@workspace/api-client-react";
import { getSessionId } from "@/lib/session";
import { useToast } from "@/hooks/use-toast";
import { useLanguage } from "@/lib/i18n/context";
import { ArrowLeft } from "lucide-react";
import { motion } from "framer-motion";

export default function Product() {
  const { id } = useParams<{ id: string }>();
  const [, setLocation] = useLocation();
  const { toast } = useToast();
  const { t } = useLanguage();
  const sessionId = getSessionId();

  const { data: product, isLoading, isError } = useGetProduct(id!, {
    query: {
      enabled: !!id,
      queryKey: getGetProductQueryKey(id!),
    }
  });

  const addCartMutation = useAddCartItem();

  const handleAddToCart = () => {
    if (!product || product.availability !== "In Stock") return;

    addCartMutation.mutate({
      data: {
        sessionId,
        productId: product.id,
        quantity: 1
      }
    }, {
      onSuccess: () => {
        toast({
          title: t.product.toastAddedTitle,
          description: t.product.toastAddedDesc(`${product.brand} ${product.name}`),
        });
        setLocation("/cart");
      },
      onError: () => {
        toast({
          variant: "destructive",
          title: t.product.toastErrorTitle,
          description: t.product.toastErrorDesc,
        });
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
    return (
      <div className="container mx-auto px-4 py-16 animate-pulse">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-16">
          <div className="aspect-[4/5] bg-white/5"></div>
          <div className="space-y-6 py-12">
            <div className="h-4 bg-white/5 w-1/4"></div>
            <div className="h-12 bg-white/5 w-3/4"></div>
            <div className="h-6 bg-white/5 w-1/3"></div>
            <div className="h-32 bg-white/5 w-full mt-12"></div>
          </div>
        </div>
      </div>
    );
  }

  if (isError || !product) {
    return (
      <div className="container mx-auto px-4 py-32 text-center">
        <h1 className="font-display text-4xl mb-6">{t.product.notFoundTitle}</h1>
        <p className="font-serif font-light text-lg text-muted-foreground mb-8 max-w-lg mx-auto">
          {t.product.notFoundBody}
        </p>
        <Link href="/collection">
          <button className="border border-primary/80 text-primary bg-transparent hover:bg-primary hover:text-background transition-all duration-300 py-6 px-12 text-[12px] tracking-[0.25em] uppercase">
            {t.product.returnToCollection}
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
      className="bg-background"
    >
      <div className="container mx-auto px-4 py-8">
        <Link href="/collection" className="inline-flex items-center gap-2 text-[11px] tracking-[0.25em] uppercase text-muted-foreground hover:text-primary transition-colors mb-8">
          <ArrowLeft className="w-4 h-4" /> {t.product.backToCollection}
        </Link>
        
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-16 items-start">
          {/* Image Gallery */}
          <div className="sticky top-24 bg-card p-12 flex items-center justify-center aspect-[4/5]">
            <img 
              src={product.imageUrl || "/images/watch1.webp"} 
              alt={product.name} 
              className="max-w-full max-h-full object-contain"
            />
          </div>

          {/* Details */}
          <div className="py-4 space-y-10">
            <div>
              <div className="text-xs tracking-[0.28em] uppercase text-primary/80 mb-2">{product.brand}</div>
              <div className="w-8 h-px bg-primary/60 mb-4" />
              <h1 className="font-display text-5xl md:text-6xl leading-[0.9] tracking-[0.01em] text-foreground mb-4">{product.name}</h1>
              <div className="font-serif text-3xl font-extralight text-foreground/90 mt-4" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                €{product.priceEur.toLocaleString()}
              </div>
            </div>

            <div className="space-y-4">
              <button 
                onClick={handleAddToCart}
                disabled={product.availability !== "In Stock" || addCartMutation.isPending}
                className="w-full border border-primary/80 text-primary bg-transparent hover:bg-primary hover:text-background transition-all duration-300 py-8 text-[12px] tracking-[0.25em] uppercase disabled:opacity-50 disabled:bg-secondary disabled:text-muted-foreground"
              >
                {product.availability === "In Stock"
                  ? (addCartMutation.isPending ? t.product.processing : t.product.acquireTimepiece)
                  : t.product.availabilityLabel(product.availability)}
              </button>
              <Link href={`/concierge?product=${product.id}`} className="block w-full text-center">
                <span className="text-[12px] tracking-widest uppercase text-foreground/60 hover:text-primary transition-colors mt-3 block">
                  → {t.product.consultConcierge}
                </span>
              </Link>
            </div>

            <p className="font-serif text-xl font-light leading-relaxed text-foreground/80 mt-6" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
              {t.product.describe(product)}
            </p>

            <div className="space-y-8">
               <div>
                <h2 className="text-xs tracking-[0.3em] uppercase text-primary/70 mb-3">{t.product.technicalSpecification}</h2>
                <div className="w-full h-px bg-white/5" />
              </div>
              <dl className="space-y-0">
                <SpecRow label={t.product.specReference} value={product.referenceNumber || t.product.uponRequest} />
                <SpecRow label={t.product.specYear} value={product.year} />
                <SpecRow label={t.product.specMovement} value={t.product.movementLabel(product.movement)} />
                <SpecRow label={t.product.specCaseMaterial} value={t.product.caseMaterialLabel(product.caseMaterial)} />
                <SpecRow label={t.product.specDiameter} value={product.caseDiameter ? t.product.diameterLabel(product.caseDiameter) : t.product.notSpecified} />
                <SpecRow label={t.product.specCondition} value={t.product.conditionLabel(product.condition)} />
                <SpecRow label={t.product.specIncludesBox} value={product.includesBox ? t.product.yes : t.product.no} />
                <SpecRow label={t.product.specIncludesPapers} value={product.includesPapers ? t.product.yes : t.product.no} />
                <SpecRow label={t.product.specWarrantyStatus} value={t.product.warrantyStatusLabel(product.warrantyStatus)} />
              </dl>
            </div>

            <div className="pt-8 border-t border-white/5 space-y-4">
              <p className="font-serif text-base font-light italic text-muted-foreground">{t.product.authNote1}</p>
              <p className="font-serif text-base font-light italic text-muted-foreground">{t.product.authNote2}</p>
              <p className="font-serif text-base font-light italic text-muted-foreground">{t.product.authNote3}</p>
            </div>
          </div>
        </div>
      </div>
    </motion.div>
  );
}

function SpecRow({ label, value }: { label: string, value: string | number | undefined }) {
  return (
    <div className="flex items-baseline gap-8 py-3.5 border-b border-white/5">
      <dt className="text-xs tracking-[0.2em] uppercase text-muted-foreground/80 w-44 shrink-0">{label}</dt>
      <dd className="font-serif text-xl text-foreground" style={{ fontFamily: '"Cormorant Garamond", serif' }}>{value}</dd>
    </div>
  );
}
