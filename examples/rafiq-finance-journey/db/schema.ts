import { sqliteTable, text, integer, primaryKey } from "drizzle-orm/sqlite-core";
// The database stores only aggregate counters. No responses, device IDs,
// user IDs, IP addresses, timestamps finer than month, or financial profile.
export const feedbackCounts = sqliteTable("feedback_counts", {
  month: text("month").notNull(),
  metric: text("metric").notNull(),
  answer: text("answer").notNull(),
  count: integer("count").notNull().default(0),
}, t => [primaryKey({columns:[t.month,t.metric,t.answer]})]);
