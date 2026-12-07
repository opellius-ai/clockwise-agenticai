import { pgTable, text, integer, numeric, boolean, timestamp } from "drizzle-orm/pg-core";
import { createInsertSchema } from "drizzle-zod";
import { z } from "zod/v4";

export const productsTable = pgTable("products", {
  id: text("id").primaryKey(),
  name: text("name").notNull(),
  brand: text("brand").notNull(),
  model: text("model").notNull(),
  priceEur: numeric("price_eur", { precision: 12, scale: 2 }).notNull(),
  caseMaterial: text("case_material").notNull(),
  movement: text("movement").notNull(),
  year: integer("year").notNull(),
  condition: text("condition").notNull(),
  availability: text("availability").notNull().default("In Stock"),
  description: text("description").notNull(),
  warrantyStatus: text("warranty_status").notNull(),
  shippingEstimate: text("shipping_estimate").notNull(),
  imageUrl: text("image_url").notNull(),
  isNewArrival: boolean("is_new_arrival").notNull().default(false),
  isFeatured: boolean("is_featured").notNull().default(false),
  isCollectorGrade: boolean("is_collector_grade").notNull().default(false),
  caseDiameter: text("case_diameter"),
  waterResistance: text("water_resistance"),
  powerReserve: text("power_reserve"),
  referenceNumber: text("reference_number"),
  serialNumber: text("serial_number"),
  includesBox: boolean("includes_box"),
  includesPapers: boolean("includes_papers"),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

export const insertProductSchema = createInsertSchema(productsTable).omit({ createdAt: true });
export type InsertProduct = z.infer<typeof insertProductSchema>;
export type Product = typeof productsTable.$inferSelect;
