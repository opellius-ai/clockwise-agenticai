import { ShieldAlert } from "lucide-react";

export default function Admin() {
  return (
    <div className="container mx-auto px-4 py-16 max-w-6xl">
      <div className="flex items-center gap-4 mb-12 border-b border-white/10 pb-6">
        <ShieldAlert className="w-8 h-8 text-primary" />
        <div>
          <h1 className="font-serif text-3xl">Admin Portal</h1>
          <p className="text-sm text-muted-foreground tracking-widest uppercase mt-1">Authorized Personnel Only</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-12">
        <div className="bg-secondary/30 border border-white/5 p-6">
          <div className="text-xs text-muted-foreground uppercase tracking-widest mb-2">Total Inventory Value</div>
          <div className="font-serif text-3xl">€4,250,000</div>
        </div>
        <div className="bg-secondary/30 border border-white/5 p-6">
          <div className="text-xs text-muted-foreground uppercase tracking-widest mb-2">Active Orders</div>
          <div className="font-serif text-3xl">12</div>
        </div>
        <div className="bg-secondary/30 border border-white/5 p-6">
          <div className="text-xs text-primary uppercase tracking-widest mb-2">Pending Concierge Escalations</div>
          <div className="font-serif text-3xl text-primary">3</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-12">
        <div>
          <h3 className="font-serif text-xl mb-6">Recent Acquisitions (Stub)</h3>
          <div className="space-y-4">
            {[1, 2, 3].map(i => (
              <div key={i} className="bg-background border border-white/10 p-4 flex justify-between items-center opacity-50 grayscale pointer-events-none">
                <div>
                  <div className="font-medium text-sm">ORD-2023-{8400 + i}</div>
                  <div className="text-xs text-muted-foreground">Sévigné Chronométrie Grand Salon</div>
                </div>
                <div className="text-right">
                  <div className="text-sm">€85,000</div>
                  <div className="text-[11px] uppercase text-primary">Processing</div>
                </div>
              </div>
            ))}
          </div>
        </div>
        
        <div>
          <h3 className="font-serif text-xl mb-6">Concierge Queue (Stub)</h3>
          <div className="space-y-4">
            {[1, 2].map(i => (
              <div key={i} className="bg-background border border-white/10 p-4 opacity-50 grayscale pointer-events-none">
                <div className="flex justify-between mb-2">
                  <div className="font-medium text-sm">Client Request #{i}</div>
                  <div className="text-[11px] uppercase text-destructive">Awaiting Reply</div>
                </div>
                <div className="text-xs text-muted-foreground line-clamp-1">
                  "I am looking for an unpolished 1016 from 1988..."
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
