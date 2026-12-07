import {
  useListProducts,
  useGetCatalogStats,
  type ListProductsGender,
  type ListProductsParams,
} from "@workspace/api-client-react";
import { Link, useSearchParams } from "wouter";
import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { useLanguage } from "@/lib/i18n/context";

type CollectionFilters = Omit<ListProductsParams, "gender" | "page" | "limit"> & {
  gender: "" | ListProductsGender;
};

const PAGE_SIZE = 24;

function normalizeGender(value: string | null): CollectionFilters["gender"] {
  return value === "men" || value === "women" || value === "unisex" ? value : "";
}

export default function Collection() {
  const { t } = useLanguage();
  // wouter's plain useLocation() returns only the pathname, never the query
  // string (that's what broke this originally — location.split("?")[1] was
  // always undefined) — useSearchParams() is wouter's own hook for reading
  // it, and it reacts correctly to query-only navigations too.
  const [urlParams] = useSearchParams();
  const [filters, setFilters] = useState<CollectionFilters>({
    brand: urlParams.get("brand") ?? "",
    search: urlParams.get("search") ?? "",
    minPrice: undefined as number | undefined,
    maxPrice: undefined as number | undefined,
    movement: "",
    caseMaterial: "",
    gender: normalizeGender(urlParams.get("gender")),
    condition: "",
    availability: ""
  });

  // The useState initializer above only runs once, at mount — wouter doesn't
  // remount this page when only the query string changes (the path is still
  // "/collection"), so a second header search while already on this page
  // updated the URL but never reached filters.search. Re-sync both whenever
  // the query string changes instead.
  useEffect(() => {
    const urlBrand = urlParams.get("brand") ?? "";
    const urlSearch = urlParams.get("search") ?? "";
    const urlGender = normalizeGender(urlParams.get("gender"));
    setFilters(f =>
      f.brand === urlBrand && f.search === urlSearch && f.gender === urlGender
        ? f
        : { ...f, brand: urlBrand, search: urlSearch, gender: urlGender }
    );
  }, [urlParams]);

  // The catalogue has more pieces than fit on one page. `page` is kept out of
  // `filters` so that any filter change can reset it back to 1 — landing a
  // narrowed result set on page 4 would otherwise show nothing.
  const [page, setPage] = useState(1);
  useEffect(() => {
    setPage(1);
  }, [filters]);

  const { data: stats } = useGetCatalogStats();
  const { data: rawProductsData, isLoading } = useListProducts({
    ...filters,
    gender: filters.gender || undefined,
    page,
    limit: PAGE_SIZE,
  });
  // Guarded rather than trusting the declared response type: a non-JSON
  // response with an HTTP 200 (e.g. an auth/gate page served in place of
  // the real API response) has no real .products array, so treat it the
  // same as "no data yet" instead of letting a malformed shape reach
  // .map() below.
  const productsData = Array.isArray(rawProductsData?.products) ? rawProductsData : undefined;

  const totalPages = productsData ? Math.max(1, Math.ceil(productsData.total / PAGE_SIZE)) : 1;
  const rangeFrom = productsData?.products.length ? (page - 1) * PAGE_SIZE + 1 : 0;
  const rangeTo = (page - 1) * PAGE_SIZE + (productsData?.products.length ?? 0);

  function goToPage(next: number) {
    setPage(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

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
      className="container mx-auto px-4 py-16"
    >
      <div className="mb-12">
        <h1 className="font-display text-4xl mb-4">{t.collection.title}</h1>
        <p className="font-serif font-light text-lg text-muted-foreground max-w-xl">
          {t.collection.subtitle}
        </p>
        {filters.search && (
          <div className="flex items-center gap-3 mt-4 text-xs tracking-widest uppercase text-muted-foreground/70">
            <span>{t.collection.searchResultsFor(filters.search)}</span>
            <button
              type="button"
              onClick={() => setFilters(f => ({ ...f, search: "" }))}
              className="text-primary hover:text-primary/80 underline underline-offset-4 normal-case tracking-normal"
            >
              {t.collection.clearSearch}
            </button>
          </div>
        )}
      </div>

      <div className="flex flex-col lg:flex-row gap-12">
        {/* Sidebar */}
        <aside className="w-full lg:w-72 shrink-0 space-y-8">
          <div>
            <h3 className="font-display text-sm tracking-[0.16em] uppercase mb-4 border-b border-white/5 pb-2 text-primary/70">{t.collection.category}</h3>
            <div className="space-y-3">
              {[
                { value: "", label: t.collection.all },
                { value: "men", label: t.collection.men },
                { value: "women", label: t.collection.women },
                { value: "unisex", label: t.collection.mixed },
              ].map((category) => (
                <label key={category.value || "all"} className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                  <input
                    type="radio"
                    name="gender"
                    checked={filters.gender === category.value}
                    onChange={() => setFilters(f => ({
                      ...f,
                      gender: category.value as CollectionFilters["gender"],
                    }))}
                    className="accent-primary w-4 h-4"
                  />
                  {category.label}
                </label>
              ))}
            </div>
          </div>

          <div>
            <h3 className="font-display text-sm tracking-[0.16em] uppercase mb-4 border-b border-white/5 pb-2 text-primary/70">{t.collection.availability}</h3>
            <div className="space-y-3">
              <label className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                <input type="radio" name="availability" checked={filters.availability === ""} onChange={() => setFilters(f => ({ ...f, availability: "" }))} className="accent-primary w-4 h-4" />
                {t.collection.all}
              </label>
              <label className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                <input type="radio" name="availability" checked={filters.availability === "In Stock"} onChange={() => setFilters(f => ({ ...f, availability: "In Stock" }))} className="accent-primary w-4 h-4" />
                {t.collection.availableNow}
              </label>
              <label className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                <input type="radio" name="availability" checked={filters.availability === "Reserved"} onChange={() => setFilters(f => ({ ...f, availability: "Reserved" }))} className="accent-primary w-4 h-4" />
                {t.collection.reserved}
              </label>
            </div>
          </div>

          <div>
            <h3 className="font-display text-sm tracking-[0.16em] uppercase mb-4 border-b border-white/5 pb-2 text-primary/70">{t.collection.condition}</h3>
            <div className="space-y-3">
              <label className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                <input type="radio" name="condition" checked={filters.condition === ""} onChange={() => setFilters(f => ({ ...f, condition: "" }))} className="accent-primary w-4 h-4" />
                {t.collection.all}
              </label>
              <label className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                <input type="radio" name="condition" checked={filters.condition === "New"} onChange={() => setFilters(f => ({ ...f, condition: "New" }))} className="accent-primary w-4 h-4" />
                {t.collection.newUnworn}
              </label>
              <label className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                <input type="radio" name="condition" checked={filters.condition === "Excellent"} onChange={() => setFilters(f => ({ ...f, condition: "Excellent" }))} className="accent-primary w-4 h-4" />
                {t.collection.excellent}
              </label>
              <label className="flex items-center gap-2.5 text-sm tracking-[0.12em] uppercase text-muted-foreground hover:text-foreground cursor-pointer transition-colors">
                <input type="radio" name="condition" checked={filters.condition === "Very Good"} onChange={() => setFilters(f => ({ ...f, condition: "Very Good" }))} className="accent-primary w-4 h-4" />
                {t.collection.veryGood}
              </label>
            </div>
          </div>

          <button
            className="w-full border border-primary/30 text-primary/80 py-4 text-xs tracking-[0.22em] uppercase hover:bg-primary/5 transition-colors"
            onClick={() => setFilters({ brand: "", search: "", minPrice: undefined, maxPrice: undefined, movement: "", caseMaterial: "", gender: "", condition: "", availability: "" })}
          >
            {t.collection.clearFilters}
          </button>
        </aside>

        {/* Product Grid */}
        <div className="flex-1">
          {isLoading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-12">
              {[1, 2, 3, 4, 5, 6].map(i => (
                <div key={i} className="animate-pulse">
                  <div className="bg-white/5 aspect-[4/5] mb-4"></div>
                  <div className="h-3 bg-white/5 w-1/4 mb-2"></div>
                  <div className="h-5 bg-white/5 w-3/4 mb-2"></div>
                  <div className="h-4 bg-white/5 w-1/3"></div>
                </div>
              ))}
            </div>
          ) : !productsData?.products?.length ? (
            <div className="flex flex-col items-center justify-center py-32 text-center">
              <h2 className="font-display text-2xl mb-4">{t.collection.notFoundTitle}</h2>
              <p className="font-serif font-light text-lg text-muted-foreground max-w-md">
                {t.collection.notFoundBody}
              </p>
              <Link href="/concierge" className="mt-8">
                <button className="border border-primary/80 text-primary bg-transparent hover:bg-primary hover:text-background transition-all duration-300 py-6 px-12 text-[12px] tracking-[0.25em] uppercase">
                  {t.collection.contactConcierge}
                </button>
              </Link>
            </div>
          ) : (
            <>
              <div className="flex justify-between items-center mb-12 text-xs tracking-[0.18em] uppercase text-muted-foreground/70">
                <span>{t.collection.showing(rangeFrom, rangeTo, productsData.total)}</span>
                {totalPages > 1 && (
                  <span>{t.collection.pageLabel(page, totalPages)}</span>
                )}
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-12">
                {productsData.products.map((product, index) => (
                  <ProductCard key={product.id} product={product} index={index} />
                ))}
              </div>
              {totalPages > 1 && (
                <div className="mt-20 flex items-center justify-center gap-2 text-xs tracking-[0.22em] uppercase">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => goToPage(page - 1)}
                    className="px-4 py-3 text-muted-foreground hover:text-primary disabled:opacity-30 disabled:pointer-events-none transition-colors"
                  >
                    {t.collection.previousPage}
                  </button>
                  <div className="flex items-center gap-1">
                    {Array.from({ length: totalPages }, (_, i) => i + 1).map(p => (
                      <button
                        key={p}
                        type="button"
                        onClick={() => goToPage(p)}
                        aria-current={p === page ? "page" : undefined}
                        className={
                          "w-10 h-10 border transition-colors " +
                          (p === page
                            ? "border-primary/60 text-primary"
                            : "border-transparent text-muted-foreground hover:text-foreground hover:border-white/10")
                        }
                      >
                        {p}
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    disabled={page >= totalPages}
                    onClick={() => goToPage(page + 1)}
                    className="px-4 py-3 text-muted-foreground hover:text-primary disabled:opacity-30 disabled:pointer-events-none transition-colors"
                  >
                    {t.collection.nextPage}
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </motion.div>
  );
}

function ProductCard({ product, index }: { product: any, index: number }) {
  const { t } = useLanguage();
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.7, delay: index * 0.07, ease: [0.25, 0.46, 0.45, 0.94] }}
    >
      <Link href={`/collection/${product.id}`} className="group block">
        <div className="aspect-[4/5] overflow-hidden mb-4 relative">
          <img
            src={product.imageUrl || "/images/watch1.webp"}
            alt={product.name}
            className="w-full h-full object-cover object-center group-hover:scale-[1.03] transition-transform duration-1000 ease-out"
            onError={(e) => { (e.target as HTMLImageElement).src = `/images/watch${((parseInt(product.id) % 8) || 8)}.png`; }}
          />
          {product.availability === "Reserved" && (
            <div className="absolute inset-0 bg-background/40 flex items-center justify-center overflow-hidden">
               <div className="absolute inset-0 flex items-center justify-center rotate-[-45deg] pointer-events-none">
                <span className="text-white/20 text-4xl font-display tracking-[0.5em] uppercase whitespace-nowrap">{t.collection.reserved}</span>
              </div>
            </div>
          )}
          {product.availability === "Sold" && (
            <div className="absolute inset-0 bg-background/60 flex items-center justify-center overflow-hidden">
               <div className="absolute inset-0 flex items-center justify-center rotate-[-45deg] pointer-events-none">
                <span className="text-white/20 text-4xl font-display tracking-[0.5em] uppercase whitespace-nowrap">{t.collection.sold}</span>
              </div>
            </div>
          )}
        </div>
        <div className="space-y-1">
          <div className="flex items-center justify-between gap-4 mt-4 text-[11px] tracking-[0.28em] uppercase text-muted-foreground">
            <span>{product.brand}</span>
            <span className="text-primary/60 tracking-[0.18em]">{t.collection.audienceLabel(product.gender)}</span>
          </div>
          <h3 className="font-display text-base text-foreground leading-snug mt-1 relative inline-block">
            {product.name}
            <div className="absolute -bottom-1 left-0 h-px bg-primary/70 w-0 group-hover:w-12 transition-all duration-500" />
          </h3>
          <div className="flex justify-between items-baseline mt-1">
            <div className="font-serif text-lg font-light text-foreground/90">€{product.priceEur.toLocaleString()}</div>
            <div className="text-[12px] tracking-widest uppercase text-muted-foreground/70 text-right">{t.product.conditionLabel(product.condition)}</div>
          </div>
        </div>
      </Link>
    </motion.div>
  );
}
