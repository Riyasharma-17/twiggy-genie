CREATE TABLE IF NOT EXISTS users (id UUID PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT,
  token_hash TEXT UNIQUE, diet TEXT NOT NULL CHECK (diet IN ('veg','jain','eggetarian','nonveg')),
  allergens TEXT[] NOT NULL DEFAULT '{}', city TEXT NOT NULL, address TEXT, lat REAL, lng REAL,
  budget INT NOT NULL);
CREATE TABLE IF NOT EXISTS restaurants (id TEXT PRIMARY KEY, name TEXT, city TEXT, cuisine TEXT, description TEXT,
  lat REAL, lng REAL, rating REAL, open_hours TEXT, is_open BOOLEAN NOT NULL, price_band INT);
CREATE TABLE IF NOT EXISTS dishes (id TEXT PRIMARY KEY, restaurant_id TEXT REFERENCES restaurants, name TEXT,
  veg_type TEXT NOT NULL, jain_friendly BOOLEAN NOT NULL, spice_level INT, allergens TEXT[] NOT NULL,
  price INT NOT NULL, prep_minutes INT, rating REAL);
CREATE TABLE IF NOT EXISTS cart_items (user_id UUID REFERENCES users, dish_id TEXT REFERENCES dishes,
  qty INT NOT NULL CHECK (qty > 0), PRIMARY KEY (user_id, dish_id));
CREATE TABLE IF NOT EXISTS confirmations (id TEXT PRIMARY KEY, user_id UUID NOT NULL REFERENCES users,
  cart_hash TEXT NOT NULL, expires_at TIMESTAMPTZ NOT NULL, used_at TIMESTAMPTZ);
CREATE TABLE IF NOT EXISTS orders (id UUID PRIMARY KEY, user_id UUID NOT NULL REFERENCES users,
  confirmation_id TEXT UNIQUE NOT NULL REFERENCES confirmations, items JSONB NOT NULL,
  total INT NOT NULL, placed_at TIMESTAMPTZ NOT NULL DEFAULT now(), cancelled_at TIMESTAMPTZ);
CREATE TABLE IF NOT EXISTS chats (user_id UUID PRIMARY KEY REFERENCES users, state JSONB NOT NULL);
