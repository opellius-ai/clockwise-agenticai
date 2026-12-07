import { pgTable, text, numeric, timestamp, jsonb } from "drizzle-orm/pg-core";
import { createInsertSchema } from "drizzle-zod";
import { z } from "zod/v4";

export const ordersTable = pgTable("orders", {
  id: text("id").primaryKey(),
  orderNumber: text("order_number").notNull().unique(),
  email: text("email").notNull(),
  items: jsonb("items").notNull(),
  shippingAddress: jsonb("shipping_address").notNull(),
  subtotalEur: numeric("subtotal_eur", { precision: 12, scale: 2 }).notNull(),
  shippingEur: numeric("shipping_eur", { precision: 12, scale: 2 }).notNull(),
  totalEur: numeric("total_eur", { precision: 12, scale: 2 }).notNull(),
  status: text("status").notNull().default("confirmed"),
  notes: text("notes"),
  carrier: text("carrier"),
  trackingNumber: text("tracking_number"),
  deliveryCountry: text("delivery_country"),
  estimatedDelivery: text("estimated_delivery"),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export const insertOrderSchema = createInsertSchema(ordersTable).omit({ createdAt: true });
export type InsertOrder = z.infer<typeof insertOrderSchema>;
export type Order = typeof ordersTable.$inferSelect;
