---
name: drizzle
description: Use when writing Drizzle ORM PostgreSQL schemas, pgTable indexes/constraints, onConflictDoUpdate upserts, or $with CTE queries.
---

# Drizzle ORM PostgreSQL Conventions

## Table Indexes & Check Constraints

- Always return an **array** (never an object) from the third argument of `pgTable`:
  ```ts
  export const posts = pgTable(
    "posts",
    { /* columns */ },
    (t) => [
      index("posts_author_idx").on(t.authorId),
      check("posts_likes_non_negative", sql`${t.likes} >= 0`),
    ],
  );
  ```

## Upserts with Returning

- Use `onConflictDoUpdate` referencing `sql\`excluded.<col>\`` and chain `.returning()`:
  ```ts
  db.insert(users)
    .values(input)
    .onConflictDoUpdate({
      target: users.email,
      set: { name: sql`excluded.name` },
    })
    .returning();
  ```

## Common Table Expressions (`$with`)

- Build CTEs with `const cte = db.$with("active_authors").as(db.selectDistinct({ authorId: posts.authorId }).from(posts).where(gte(posts.likes, minLikes)))`, then query via `db.with(cte).select(...).from(posts).innerJoin(cte, eq(posts.authorId, cte.authorId))`.
