import { createContext, useContext, useState, type ReactNode } from "react";

type ConciergeWidgetContextValue = {
  open: boolean;
  setOpen: (open: boolean) => void;
};

const ConciergeWidgetContext = createContext<ConciergeWidgetContextValue | null>(null);

// Lifted out of the widget itself so the full /concierge page can open the
// floating widget (e.g. a "switch to widget" control) even though it lives
// outside the widget's own component tree. Layout renders <ConciergeWidget />
// once, alongside — not inside — the routed page content, so this provider
// just needs to wrap both.
export function ConciergeWidgetProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <ConciergeWidgetContext.Provider value={{ open, setOpen }}>
      {children}
    </ConciergeWidgetContext.Provider>
  );
}

export function useConciergeWidgetOpen(): ConciergeWidgetContextValue {
  const ctx = useContext(ConciergeWidgetContext);
  if (!ctx) throw new Error("useConciergeWidgetOpen must be used within a ConciergeWidgetProvider");
  return ctx;
}
